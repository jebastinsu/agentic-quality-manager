# Agentic Quality Manager

Experimental version 0.1.0 for requirements-first functional review of Chromium UI and HTTP backend changes. The project contains a reusable agent skill, a Python CLI, bounded execution workers, a stdio MCP tool server, and a research proposal.

The initial planner receives an approved requirements packet with no code fields, diffs, source paths, existing tests, or repository tools. A later functional reviewer receives a separate request with the frozen test plan and explicit implementation context. Execution produces per-case evidence. The policy returns ALLOW, BLOCK, or REVIEW_REQUIRED in shadow mode. There is no deployment action.

## Start here

Requires Python 3.11+, Node.js, Playwright 1.62.1, and Chromium. From this directory on a machine that permits local test services:

```bash
python3 -m pip install -e .
npm install
npx playwright install chromium
python3 -m unittest discover -s tests -v
AQM_NODE=node AQM_UI_INTEGRATION=1 python3 -m unittest discover -s tests -v
python3 -m examples.demo --out demo-results
```

`AQM_NODE` selects a Node executable. `AQM_NODE_MODULES` can point to a preinstalled package directory. `AQM_CHROMIUM_EXECUTABLE` can select a compatible installed Chrome/Chromium executable. The demo starts disposable loopback UI/backend fixtures and compares good and deliberately defective builds. Its authored test plan and authored functional review exercise wiring; they do not measure LLM planning effectiveness.

This sandbox prohibited local TCP listeners. Protocol, policy, CLI, and injected-transport tests were executed here. Live Chromium and HTTP integration remain to be run on an unrestricted local test machine. See [verification](research/verification.md) for precise results.

## Workflow

### 1 Prepare a requirements-only planner request

Use `examples/requirements.json` as the packet format. Each requirement has an ID, source, text, priority, and required platforms. `approved_by` records the curator. Only `http` and `chromium` platforms are supported in this release.

```bash
python3 -m aqm prepare --requirements examples/requirements.json --out runs/planner-request.json
```

The output is a tool-free request for a fresh planner session. Curation must exclude implementation knowledge in free-text fields; structural validation cannot detect every semantic leak. The planner endpoint must have no repository retrieval or shared coding-session memory. The local tool never supplies code to this request, but it cannot control the remote gateway's architecture or model training data.

### 2 Generate and freeze the test plan

A configured model gateway accepts the JSON request produced above and returns a JSON object with `cases` and `unresolved_questions`, using the included adapter contracts. This is a provider-neutral gateway contract, not a drop-in vendor endpoint. No model service or API credential is bundled.

```bash
export AQM_GATEWAY_TOKEN='your-approved-gateway-token'
python3 -m aqm plan --requirements examples/requirements.json --endpoint https://your-gateway.example/plan --out runs/frozen-plan.json
```

For a reviewed human/fixture plan, use:

```bash
python3 -m aqm freeze --requirements examples/requirements.json --cases examples/plan.json --out runs/frozen-plan.json
```

The packet and plan are hashed. Requirement identifiers and supported platforms are validated. A missing requirement is reported as a coverage gap by the gate. Unknown/ambiguous expected behavior belongs in `unresolved_questions`, which prevents ALLOW. Hashes detect input changes, but are not digital signatures or proof that a planner was independent.

### 3 Review functionality against the frozen obligations

```bash
python3 -m aqm context --repo /path/to/repository --base BASE_COMMIT --head HEAD_COMMIT --out runs/code-context.json
python3 -m aqm review --plan runs/frozen-plan.json --build HEAD_COMMIT --context runs/code-context.json --out runs/reviewer-request.json
```

The context command extracts a bounded git diff. Supply a curated JSON context with relevant source when the diff alone is insufficient. Add `--endpoint https://your-gateway.example/review` to invoke a separate model reviewer. Without an endpoint the command exports the request for inspection.

The reviewer returns the original `plan_digest`, exact `build_id`, `functional_only: true`, and one assessment per requirement:

```json
{
  "plan_digest": "digest from frozen plan",
  "build_id": "HEAD_COMMIT",
  "functional_only": true,
  "assessments": [
    {"requirement_id": "ORDER-1", "status": "supported", "evidence": "orders.py lines 15-24 implement the documented quantity and pricing rule"}
  ]
}
```

The values above illustrate the shape. Actual assessments must cover all requirements and cite real code locations. Status is `supported`, `gap`, or `unknown`. The reviewer performs functional conformance analysis only. Static support does not count as runtime verification, and the reviewer cannot silently change frozen assertions.

### 4 Execute against explicit test targets

Create a JSON file mapping platform to an approved disposable environment:

```json
{"http":"http://127.0.0.1:9000","chromium":"http://127.0.0.1:9001"}
```

```bash
python3 -m aqm run --plan runs/frozen-plan.json --targets targets.json --build HEAD_COMMIT --out runs/execution-001 --workers 2
```

Output directories must be new. The lead scheduler distributes independent cases across a bounded worker pool. Each case has a separate evidence directory; browser cases use isolated browser contexts. Shared application/test data is not automatically isolated. Use independent fixtures or `--workers 1` for stateful cases. Remote offshore agents can use the MCP execution interface below. The v0 scheduler is local, not a distributed task queue.

### 5 Select and execute regression cases

```bash
python3 -m aqm regression --manifest examples/regression-manifest.json --changes examples/changes.json --out runs/regression-selection.json
python3 -m aqm select-plan --catalog runs/frozen-plan.json --selection runs/regression-selection.json --out runs/regression-plan.json
python3 -m aqm run --plan runs/regression-plan.json --targets targets.json --build HEAD_COMMIT --out runs/regression-001
```

A real catalog is a separately approved frozen set of existing declarative regression cases. The example reuses the small demonstration catalog. Selection always keeps mandatory cases, follows registered consumers across repositories, and records unmapped changes. `select-plan` rejects selected cases absent from the catalog. Preserve the catalog, selection, and subset plan as separate provenance.

Use `aqm search --repositories repositories.json --symbol symbol_name --out runs/search.json` for bounded literal git searches across registered local repositories. The repositories file maps names to paths. These results inform a reviewer and must never be supplied to the initial planner. The selector uses explicit manifests; it does not discover every runtime dependency or invoke arbitrary existing pytest/Jest suites. Translate relevant cases to the declarative format or supply an external MCP executor for an existing framework.

### 6 Evaluate and inspect the report

```bash
python3 -m aqm gate --plan runs/frozen-plan.json --run runs/execution-001/run.json --review runs/functional-review.json --change examples/change.json --out runs/gate.json
```

Gate exit codes are 0 for ALLOW, 1 for BLOCK, and 2 for REVIEW_REQUIRED or invalid input. JSON and Markdown reports include requirement/platform coverage, execution results, gaps, risk tier, and reasons. Evaluate the regression subset against its own matching review and plan as well. A real release decision must require both acceptance and regression gates; this v0 reports them separately and never deploys.

Build IDs are supplied by the operator. Use immutable commit or artifact identifiers and independently verify the deployed target; v0 does not attest target binaries. Keep raw reports in trusted CI storage. A JSON record from an untrusted worker can be fabricated, even if its hashes are internally consistent.

## Risk policy and thresholds

Risk weights are transparent heuristics with no empirical calibration. UI starts at 5; backend/mixed starts at 15. Add security sensitivity 35, shared component 20, public API 25, data migration 35, irreversible operation 50, and cross-repository change 15, capped at 100. A curator must explicitly assess each flag.

- Low is below 20.
- Moderate is 20–39.
- High is 40–69 or any security-sensitive, public-API, or migration change.
- Critical is 70+ or any irreversible change.

High and critical tiers always require accountable human review. All tiers require every documented requirement/platform pair to be planned and verified, complete assertions, matching plan/build evidence, supported functional review, no unresolved requirements, and a reviewed complete impact assessment. Any explicit functional failure or review gap yields BLOCK. Missing/incomplete/errored evidence yields REVIEW_REQUIRED. Only complete low/moderate evidence can yield shadow ALLOW. No passing aggregate score overrides a failure.

Coverage denominators are documented requirement/platform pairs. They are not percentages of all possible product behavior or a probability of deployment safety. The `impact_complete` flag is a reviewed assertion, not automatic proof of dependency completeness. Required platform matrices and case selection should be supplied by the product owner and validated empirically.

## UI and backend contracts

UI operations are `goto`, `click`, `fill`, `expect_text`, `expect_visible`, `expect_url`, and `screenshot`. Locators use exact accessible role/name or `test_id`. Cases start with a relative navigation and must contain an assertion. No arbitrary JavaScript execution is exposed. HTTP traffic is restricted to the configured origin, and WebSockets are unsupported. This may require a local test deployment that serves assets from the same origin. Screenshots can contain test data, so use synthetic accounts and protect evidence.

Backend requests have an explicit method, relative path, optional headers and JSON, and optional timeout. Assertions are exact HTTP status or JSON value equality using paths such as `$.quantity` and `$.items.0`. Redirects and ambient proxies are disabled. Request/response sizes are capped. Evidence records hashes of JSON values rather than full response bodies, though low-entropy value hashes are not secrecy guarantees. Unsupported assertions and missing expected values return error.

## Custom MCP execution

`python3 -m aqm.mcp_server --config mcp-targets.json --evidence runs/mcp` implements newline-delimited stdio MCP, pinned to protocol `2025-06-18`. It exposes one tool, `execute_functional_case`, with arguments `case` and `target_id`.

```json
{
  "qa-api": {"platform":"http","base_url":"http://127.0.0.1:9000","build_id":"HEAD_COMMIT"},
  "qa-web": {"platform":"chromium","base_url":"http://127.0.0.1:9001","build_id":"HEAD_COMMIT"}
}
```

An MCP host can schedule these tools and collect `structuredContent` using the same result contract as local workers. Configure target addresses server-side; callers cannot inject a new target URL. This implementation covers initialize, initialized notification, ping, tools/list, and tools/call. HTTP MCP transport, remote worker dispatch, OAuth, native mobile adapters, and all external-client compatibility testing are pending. The command-line runner currently uses local adapters; it is not a universal MCP client.

## Skill, research, and publication

The product requirements are summarized in [PRD.md](PRD.md). The reusable skill is [skills/agentic-quality-manager/SKILL.md](skills/agentic-quality-manager/SKILL.md). [PLAN.md](PLAN.md) records implementation boundaries. Research files include the [manuscript source](research/manuscript.md) and [draft PDF](research/manuscript.pdf), [prior-art comparison](research/prior-art.md), [evaluation protocol](research/evaluation-protocol.md), [references](research/references.bib), and [publication plan](research/publication-plan.md).

The manuscript is a draft technical report/proposal with untested effectiveness hypotheses. No benchmark or production benefit is inferred from the fixture tests. Google Scholar indexes scholarly documents hosted elsewhere; it has no direct publication submission. GitHub hosting does not establish peer review. No scholarly venue submission, DOI, or Google Scholar indexing is claimed.
