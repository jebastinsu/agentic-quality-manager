#!/usr/bin/env node
/** Declarative functional UI execution. No code generation or arbitrary evaluation. */
import { createRequire } from 'node:module';
import { mkdir, writeFile } from 'node:fs/promises';
import { resolve, join, isAbsolute } from 'node:path';
import { pathToFileURL } from 'node:url';

const OPERATIONS = new Set(['goto', 'click', 'fill', 'expect_text', 'expect_visible', 'expect_url', 'screenshot']);
const ASSERTIONS = new Set(['expect_text', 'expect_visible', 'expect_url']);
const ELEMENT_OPERATIONS = new Set(['click', 'fill', 'expect_text', 'expect_visible']);
const STEP_TIMEOUT = 3000;
const CASE_TIMEOUT = 30000;

function requireString(value, label) {
  if (typeof value !== 'string' || !value.trim()) throw new Error(`${label} must be a nonempty string`);
}

function sameOriginPath(path, base) {
  requireString(path, 'path');
  if (!path.startsWith('/') || path.startsWith('//') || path.includes('\\')) {
    throw new Error('path must start with a single slash and contain no backslash');
  }
  const url = new URL(path, base);
  if (url.origin !== base.origin) throw new Error('path must stay on the configured target origin');
  return url.href;
}

export function validate(input) {
  if (!input || typeof input !== 'object') throw new Error('input must be an object');
  const test = input.case;
  if (!test || test.kind !== 'ui' || test.platform !== 'chromium') {
    throw new Error('UI adapter supports kind=ui and platform=chromium only');
  }
  requireString(test.id, 'case.id');
  if (!Array.isArray(test.requirement_ids) || test.requirement_ids.length === 0) {
    throw new Error('case.requirement_ids must be nonempty');
  }
  test.requirement_ids.forEach(id => requireString(id, 'requirement id'));
  requireString(input.target?.build_id, 'target.build_id');
  requireString(input.target?.base_url, 'target.base_url');
  const base = new URL(input.target.base_url);
  if (!['http:', 'https:'].includes(base.protocol) || base.username || base.password) {
    throw new Error('target must be an HTTP(S) URL without credentials');
  }
  requireString(input.evidence_dir, 'evidence_dir');
  if (!isAbsolute(input.evidence_dir)) throw new Error('evidence_dir must be absolute');
  if (!Array.isArray(test.steps) || test.steps.length === 0 || test.steps.length > 50) {
    throw new Error('case requires 1..50 steps');
  }
  if (test.steps[0]?.op !== 'goto') throw new Error('first step must be goto');
  if (!test.steps.some(step => ASSERTIONS.has(step?.op))) throw new Error('case must contain a functional assertion');
  for (const step of test.steps) {
    if (!step || !OPERATIONS.has(step.op)) throw new Error(`unsupported operation: ${step?.op}`);
    const allowedKeys = new Set(['op']);
    if (['goto', 'expect_url'].includes(step.op)) {
      allowedKeys.add('path');
      sameOriginPath(step.path, base);
    }
    if (ELEMENT_OPERATIONS.has(step.op)) {
      allowedKeys.add('locator');
      const locator = step.locator;
      if (!locator || typeof locator !== 'object') throw new Error('element step needs a locator');
      const keys = Object.keys(locator).sort().join(',');
      if (keys === 'test_id') requireString(locator.test_id, 'locator.test_id');
      else if (keys === 'name,role') {
        requireString(locator.role, 'locator.role');
        requireString(locator.name, 'locator.name');
      } else throw new Error('locator must be {test_id} or {role,name}');
    }
    if (step.op === 'fill') {
      allowedKeys.add('value');
      if (typeof step.value !== 'string') throw new Error('fill value must be a string');
    }
    if (step.op === 'expect_text') {
      allowedKeys.add('text');
      if (typeof step.text !== 'string') throw new Error('expected text must be a string');
    }
    if (Object.keys(step).some(key => !allowedKeys.has(key))) throw new Error('unsupported step field');
  }
  return base;
}

function playwright() {
  const require = process.env.AQM_NODE_MODULES
    ? createRequire(join(resolve(process.env.AQM_NODE_MODULES), '__aqm_loader.cjs'))
    : createRequire(import.meta.url);
  return require('playwright');
}

function locatorFor(page, locator) {
  return locator.test_id
    ? page.getByTestId(locator.test_id)
    : page.getByRole(locator.role, { name: locator.name, exact: true });
}

async function assertEventually(predicate, message) {
  const deadline = Date.now() + STEP_TIMEOUT;
  while (Date.now() < deadline) {
    if (await predicate()) return;
    await new Promise(resolve => setTimeout(resolve, 100));
  }
  throw new Error(message);
}

export async function execute(input) {
  const started = Date.now();
  const result = { case_id: input?.case?.id ?? null, platform: input?.case?.platform ?? 'chromium',
    status: 'error', assertions: [], artifacts: [], duration_ms: 0 };
  let browser;
  let context;
  let page;
  let timer;
  let executing = false;
  let deadlineExpired = false;
  const events = [];
  const blocked = [];
  let evidenceDirectory;
  try {
    const base = validate(input);
    evidenceDirectory = input.evidence_dir;
    await mkdir(evidenceDirectory, { recursive: true });
    const { chromium } = playwright();
    browser = await chromium.launch({ headless: true, timeout: 10000,
      ...(process.env.AQM_CHROMIUM_EXECUTABLE ? { executablePath: process.env.AQM_CHROMIUM_EXECUTABLE } : {}) });
    context = await browser.newContext({ serviceWorkers: 'block', acceptDownloads: false });
    context.setDefaultTimeout(STEP_TIMEOUT);
    context.setDefaultNavigationTimeout(STEP_TIMEOUT);
    await context.route('**/*', async route => {
      if (new URL(route.request().url()).origin !== base.origin) {
        blocked.push(route.request().url());
        await route.abort('blockedbyclient');
      } else await route.continue();
    });
    // This v0 does not exercise WebSocket features, including same-origin sockets.
    if (typeof context.routeWebSocket !== 'function') throw new Error('Playwright 1.48+ is required for network policy');
    await context.routeWebSocket('**/*', socket => {
      blocked.push(socket.url());
      socket.close();
    });
    page = await context.newPage();
    page.on('pageerror', error => events.push({ type: 'pageerror', message: error.message }));
    timer = setTimeout(() => {
      deadlineExpired = true;
      browser.close().catch(() => {});
    }, CASE_TIMEOUT);
    executing = true;
    for (let index = 0; index < input.case.steps.length; index++) {
      const step = input.case.steps[index];
      const element = step.locator ? locatorFor(page, step.locator) : null;
      try {
        switch (step.op) {
          case 'goto': {
            const response = await page.goto(sameOriginPath(step.path, base), { waitUntil: 'domcontentloaded' });
            if (response && response.status() >= 400) throw new Error(`navigation returned HTTP ${response.status()}`);
            break;
          }
          case 'click': await element.click(); break;
          case 'fill': await element.fill(step.value); break;
          case 'expect_text':
            await element.waitFor({ state: 'visible' });
            await assertEventually(async () => (await element.innerText()) === step.text, `expected exact text: ${step.text}`);
            break;
          case 'expect_visible': await element.waitFor({ state: 'visible' }); break;
          case 'expect_url':
            await assertEventually(async () => page.url() === sameOriginPath(step.path, base), `expected URL path: ${step.path}`);
            break;
          case 'screenshot': {
            const artifact = join(evidenceDirectory, `step-${index + 1}.png`);
            await page.screenshot({ path: artifact, fullPage: true });
            result.artifacts.push(artifact);
            break;
          }
        }
        if (ASSERTIONS.has(step.op)) result.assertions.push({ step: index + 1, operation: step.op, status: 'passed', passed: true });
      } catch (error) {
        if (ASSERTIONS.has(step.op)) result.assertions.push({ step: index + 1, operation: step.op, status: 'failed', passed: false, message: error.message });
        throw error;
      }
    }
    if (blocked.length) throw new Error('execution attempted unsupported network access');
    if (events.length) throw new Error('browser reported uncaught page errors');
    result.status = 'passed';
  } catch (error) {
    result.status = executing && !deadlineExpired && !blocked.length ? 'failed' : 'error';
    result.error = deadlineExpired ? 'case execution deadline exceeded' : error.message;
    if (page && !page.isClosed() && evidenceDirectory) {
      try {
        const artifact = join(evidenceDirectory, 'failure.png');
        await page.screenshot({ path: artifact, fullPage: true, timeout: 1000 });
        result.artifacts.push(artifact);
      } catch { /* A crashed browser still produces an error result. */ }
    }
  } finally {
    clearTimeout(timer);
    if (browser) await browser.close().catch(() => {});
    result.duration_ms = Date.now() - started;
    if (evidenceDirectory) {
      const artifact = join(evidenceDirectory, 'execution.json');
      try {
        await writeFile(artifact, JSON.stringify({ build_id: input.target.build_id, case_id: result.case_id,
          status: result.status, assertions: result.assertions, events, blocked_requests: blocked, error: result.error }, null, 2));
        result.artifacts.push(artifact);
      } catch (error) {
        result.status = 'error';
        result.error = `evidence write failed: ${error.message}`;
      }
    }
  }
  return result;
}

async function main() {
  let data = '';
  try {
    for await (const chunk of process.stdin) {
      data += chunk;
      if (Buffer.byteLength(data) > 1024 * 1024) throw new Error('input exceeds 1 MiB');
    }
    process.stdout.write(JSON.stringify(await execute(JSON.parse(data))) + '\n');
  } catch (error) {
    process.stdout.write(JSON.stringify({ case_id: null, platform: 'chromium', status: 'error',
      assertions: [], artifacts: [], duration_ms: 0, error: error.message }) + '\n');
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) await main();
