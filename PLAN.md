# Version 0 implementation plan and status

1. Define approved requirements packet, requirement/platform matrix, declarative cases, and frozen digests. Implemented.
2. Separate tool-free planner requests from implementation-aware functional reviewer requests. Implemented using explicit HTTP JSON gateways; fresh remote-session handling is the gateway operator's responsibility. No live model was configured in this environment.
3. Implement bounded Chromium and HTTP/JSON executors. Implemented. Protocol and injected-transport tests run locally; live service/browser integration is pending an environment that permits loopback services.
4. Coordinate cases through bounded workers with per-case evidence directories. Implemented. Independent state is required for parallel cases.
5. Search registered repositories and select reviewed mandatory/affected regression cases. Implemented through explicit dependency manifests and literal git search. Dynamic dependency discovery is future work.
6. Produce deterministic functional gates, risk tiers, and coverage reports. Implemented in shadow mode. Weights require empirical calibration.
7. Expose configured executors through a stdio MCP tool. Implemented against protocol 2025-06-18. External client compatibility remains to be tested.
8. Package a reusable skill, runnable example, regression tests, prior-art review, manuscript, and evaluation protocol. Implemented locally.
9. Run live models, Chromium/service integration, real PR pilots, and controlled comparisons. Pending. These are prerequisites for effectiveness claims.
10. Select a public repository and scholarly host, verify author/release details, submit, and check indexing. Pending account/venue decisions and author review. Google Scholar does not directly publish manuscripts.

## Design decisions

The first framework targets Chromium browser UI and HTTP JSON services. Browser locators use approved accessible names or test identifiers. Assertions are explicit and executable. The example plan is authored from a synthetic product brief. There is no automated production deployment. Native mobile, performance testing, mutation execution, a calibrated risk model, and authentication workflows are extensions.
