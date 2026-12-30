# Agentic Quality Manager Product Requirements

Version 0.1.0  
Status: Experimental prototype and research proposal  
Prepared from the implementation and repository documentation on 29 December 2026

## Product summary

Agentic Quality Manager (AQM) is an experimental workflow for checking functional changes against a frozen set of product requirements. It separates requirement-based test planning from code-aware review, runs bounded browser and HTTP checks, records evidence against a named build, selects additional regression cases from an explicit change map, and returns one of three outcomes: ALLOW, BLOCK, or REVIEW_REQUIRED.

The current implementation is a local prototype for Chromium UI and HTTP JSON services. It includes deterministic test fixtures and policy checks. It has not been evaluated on real pull requests, live models, or production systems. It does not make deployment decisions.

## Problem

An existing automated suite can pass while a change violates a documented product requirement. A code-aware generator can also reproduce assumptions already present in the candidate implementation. Reviewers need to see which product obligation each check represents, what build was exercised, what evidence was recorded, and where the available evidence is incomplete.

## Goals

1. Preserve traceability from each approved requirement to its planned cases, execution results, and functional review assessment.
2. Keep the initial planner request free of candidate implementation context.
3. Make failures, missing cases, unresolved requirements, stale evidence, and infrastructure errors visible to reviewers.
4. Select a reviewed regression subset from an explicit inventory while retaining mandatory baseline cases.
5. Make the decision policy deterministic, inspectable, and capable of escalating to a human reviewer.
6. Support a bounded Chromium UI adapter and an HTTP JSON adapter in the experimental release.

## Users

- **Requirements curator:** prepares the approved, versioned requirements packet and resolves ambiguity.
- **Quality engineer:** reviews the frozen plan, configures approved targets, and checks execution evidence.
- **Developer or code reviewer:** examines the functional assessment, diff, selected regressions, and unresolved gaps.
- **Release owner:** interprets AQM output as one input to the existing review and release process.

## Primary workflow

1. A curator creates a requirements packet with stable IDs, sources, priorities, and required platforms.
2. AQM validates and serializes the packet into a planner request that excludes code and repository context.
3. A planner returns test cases and unresolved questions. AQM validates the response and freezes the plan with a digest.
4. A separate functional review receives the frozen plan and an explicit code context. Each requirement receives a supported, gap, or unknown assessment tied to the build identifier.
5. Bounded UI or HTTP workers execute the cases against configured targets. Each case writes its own evidence record.
6. A regression selector combines mandatory cases with cases associated with affected components and consumers in an approved manifest.
7. A deterministic gate validates plan identity, build identity, requirement/platform coverage, assertions, risk, review findings, and execution results.
8. AQM writes a JSON and Markdown report. The gate never deploys software.

## Functional requirements

| ID | Requirement | Acceptance condition |
| --- | --- | --- |
| AQM-FR-01 | Validate requirements packets with stable IDs, source, text, priority, and platform obligations. | Invalid IDs, unsupported platforms, missing fields, and duplicate requirements fail validation. |
| AQM-FR-02 | Create a planner request containing approved requirement material without repository paths, diffs, existing tests, or implementation fields. | The serialized request is structurally checked before it is sent or exported. |
| AQM-FR-03 | Accept planned cases and unresolved questions, then freeze a validated plan. | The plan records a digest, maps to known requirements, and covers declared platform obligations. |
| AQM-FR-04 | Produce bounded implementation context for a later functional review. | Context is tied to explicit repository revisions and never changes the frozen expected behavior. |
| AQM-FR-05 | Represent review assessments as supported, gap, or unknown for every requirement. | Missing, duplicated, stale, or mismatched assessments cannot satisfy the gate. |
| AQM-FR-06 | Execute allowlisted Chromium UI and HTTP JSON cases with explicit assertions. | Cases without supported operations or assertions fail closed as errors. |
| AQM-FR-07 | Run independent cases through a bounded worker pool. | Each case has a separate evidence directory; browser cases use isolated browser contexts. |
| AQM-FR-08 | Select regression cases from a reviewed manifest while preserving mandatory baseline cases. | Unmapped changes are reported as incomplete impact; selected cases must exist in the approved catalog. |
| AQM-FR-09 | Evaluate evidence and return ALLOW, BLOCK, or REVIEW_REQUIRED. | A verified blocking failure returns BLOCK; incomplete or stale evidence returns REVIEW_REQUIRED; high or critical risk requires human review. |
| AQM-FR-10 | Export the evidence and gate explanation as machine-readable JSON and a Markdown report. | The report identifies the plan digest, build ID, case results, coverage denominators, gaps, and decision reasons. |
| AQM-FR-11 | Expose configured test execution through the experimental stdio MCP interface. | Callers can choose only server-configured targets and cannot inject an arbitrary target URL. |

## Nonfunctional requirements

- **Reproducibility:** retain immutable plan and build identifiers with each result.
- **Bounded execution:** cap worker concurrency, target scope, request size, and execution time.
- **Isolation:** separate per-case evidence and browser contexts; require independent fixtures or serialized execution for shared state.
- **Failure visibility:** distinguish a product assertion failure from an execution or infrastructure error.
- **Human control:** high and critical risk always requires accountable human review; the system has no deployment capability.
- **Reviewability:** policy weights and thresholds are explicit configuration, not opaque confidence scores.
- **Data handling:** examples use synthetic fixtures; production evidence needs a separately approved storage and retention design.

## Decision behavior

BLOCK is returned for a verified functional failure or a review gap that contradicts a required behavior. REVIEW_REQUIRED is returned when the system cannot establish sufficient evidence, including missing or stale results, unresolved requirements, unsupported capabilities, or incomplete impact mapping. ALLOW is a shadow-mode result that requires complete evidence under the configured policy. Risk weights are heuristics and require calibration before real operational use.

## Out of scope for version 0.1.0

- Native mobile execution, performance testing, or unrestricted browser automation.
- Automatic discovery of all dynamic dependencies or complete cross-repository impact.
- A bundled model, model provider, or credential.
- A distributed execution queue or universal CI integration.
- Automatic merge, release, or deployment.
- Claims of production safety or measured review-effectiveness gains.

## Evaluation plan

The proposed evaluation compares existing CI, implementation-aware functional review, requirement-derived tests, and the full AQM workflow on pinned changes. It measures incorrect approvals, missed defects, incorrect blocks, escalation rate, automatic decision coverage, requirement/evidence coverage, human effort, execution time, and model cost. Real and seeded defects are reported separately. The study protocol, hypotheses, and limitations are documented in research/evaluation-protocol.md; no comparative evaluation has been completed.

## Current implementation map

- Requirements filtering and plan freezing: aqm/planning.py
- Gate policy and evidence checks: aqm/core.py
- Worker execution and evidence persistence: aqm/execution.py
- Chromium and HTTP adapters: aqm/adapters/
- Regression selection: aqm/regression.py
- Command-line interface and MCP server: aqm/cli.py, aqm/mcp_server.py
- Synthetic fixtures and examples: examples/
- Test log and verification boundary: research/test-log.txt, research/verification.md

## Related work

The 2019 ICSE paper “Test-Driven Code Review: An Empirical Study” studies a reviewer reading changed test code before changed production code. AQM asks a different question: whether a requirements-derived plan, separated from implementation context, can provide traceable execution and review evidence. AQM does not claim to have invented test-driven code review. See research/prior-art.md and research/references.bib.
