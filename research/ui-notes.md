# Functional UI executor

## Implemented scope

The UI worker executes a declarative functional plan using Playwright Chromium in a new nonpersistent browser context for each case. It receives no repository path, implementation source, or free-form code evaluation command. This adapter executes supplied tests. It does not generate tests or claim that the supplied assertions fully represent the requirements.

## Request protocol

Send one JSON object on standard input. The worker returns one JSON result on standard output. Errors are returned as `status: "error"`; process exit code alone is not a test result.

```json
{
  "case": {
    "id": "UI-SUBSCRIBE",
    "requirement_ids": ["REQ-SUBSCRIBE"],
    "kind": "ui",
    "platform": "chromium",
    "steps": [
      {"op": "goto", "path": "/ui_fixture.html"},
      {"op": "fill", "locator": {"role": "textbox", "name": "Email"}, "value": "jd@example.test"},
      {"op": "click", "locator": {"role": "button", "name": "Subscribe"}},
      {"op": "expect_text", "locator": {"test_id": "result"}, "text": "Subscribed"},
      {"op": "screenshot"}
    ]
  },
  "target": {"base_url": "http://127.0.0.1:8765", "build_id": "fixture-good"},
  "evidence_dir": "/tmp/aqm-run/UI-SUBSCRIBE"
}
```

Use a separate evidence directory for every execution attempt. Case identity and build identity must be bound to the frozen plan by the orchestrator. The adapter records supplied identity but cannot attest that an arbitrary URL serves that build.

## Operations

| Operation | Required additional fields | Meaning |
| --- | --- | --- |
| `goto` | `path` | Navigate to a root-relative path on the target origin |
| `fill` | `locator`, `value` | Fill a form field |
| `click` | `locator` | Click an accessible element |
| `expect_text` | `locator`, `text` | Wait for visibility and exact rendered text |
| `expect_visible` | `locator` | Wait for the element to be visible |
| `expect_url` | `path` | Wait for an exact target URL including query and fragment |
| `screenshot` | none | Capture a full-page screenshot |

A locator is exactly `{"role":"button","name":"Subscribe"}` or `{"test_id":"result"}`. Role names use exact accessible-name matching. CSS selectors, arbitrary scripts, optional assertions, unknown operators, and unknown step fields are rejected. A case needs at least one functional assertion and its first step must be `goto`. A screenshot alone is not a functional assertion.

## Outcomes and evidence

Results have `case_id`, `platform`, `status`, `assertions`, `artifacts`, and `duration_ms`, with an optional `error`. The statuses are `passed`, `failed`, and `error`. A failed functional assertion blocks the case. Invalid input, unavailable browser tooling, unsupported network activity, missing evidence, and the case deadline produce an error. Failures include a screenshot where the browser remains usable. Each valid attempt records `execution.json` with build identity, assertion results, page errors, and blocked requests.

## Network and execution boundaries

HTTP(S) requests are restricted to the configured target origin with context-wide routing. Service workers and downloads are disabled. WebSockets are blocked, including same-origin WebSockets, because that feature has not been implemented in v0. Browser contexts isolate cookies and storage between cases. The adapter has a three-second step timeout, a thirty-second case deadline after browser startup, and a ten-second browser startup timeout. The parent process should also impose an external deadline.

Playwright routing is an application-level restriction, not an operating-system network sandbox. Production runners need container or VM egress controls, resource quotas, and a trusted mapping from build identity to environment. Screenshots and execution artifacts may contain product data and need access control and retention policies. This prototype does not evaluate mobile devices, visual baselines, general accessibility conformance, or arbitrary network topologies.

## Runtime

Install a current Node.js version, Playwright 1.48 or later, and Chromium. Run `node aqm/adapters/ui.mjs`. For a preinstalled module directory, set `AQM_NODE_MODULES` to its absolute `node_modules` path. For an already installed Chromium-compatible browser, set `AQM_CHROMIUM_EXECUTABLE` to its executable path. This environment exposes Playwright 1.62.1 through the bundled runtime.

## Verification

Run `python -m unittest discover -s tests -p test_ui.py -v`. Set `AQM_NODE` when Node is outside PATH. Five protocol tests exercise rejection of unsupported operations, absent assertions, cross-origin navigation, extra step fields, and unsupported platforms. Set `AQM_UI_INTEGRATION=1` to run the real Chromium test against a loopback fixture server. The test expects the good fixture to pass and `/ui_fixture.html?bug=1` to fail the exact success-message assertion.

The five protocol tests passed in the authoring environment. Real browser integration was attempted and blocked before browser launch by a sandbox denial of loopback server creation (`PermissionError: [Errno 1] Operation not permitted`). Therefore, browser execution and fixture defect detection remain unverified in this environment. This is an environment limitation, not a passing browser result.

## Primary references

- Playwright documents nonpersistent browser contexts and independent session storage. https://playwright.dev/docs/api/class-browsercontext
- Playwright recommends role-based locators and explicit test IDs for stable element targeting. https://playwright.dev/docs/locators
- Playwright documents page navigation and screenshot capture. https://playwright.dev/docs/api/class-page
