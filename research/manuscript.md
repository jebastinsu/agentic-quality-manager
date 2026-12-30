# Implementation Blind Test Planning for Agentic Functional Change Review

**Jebastin Sudhagar Dhanasinghrajan**

Draft technical report and research proposal, originally prepared 8 November 2026 and updated 29 December 2026. Author review pending. No institutional affiliation is asserted. This manuscript reports a proposed method and prototype scope. It contains no comparative effectiveness result, production reliability claim, or claim of peer-reviewed publication.

## Abstract

Software agents can produce changes faster than teams can inspect their functional consequences. Test generation offers executable review evidence, but tests derived from an implementation can reproduce the implementation's mistaken assumptions. We propose an Agentic Quality Manager that separates requirements-based test planning from implementation-aware review and execution. A planner receives a restricted product-requirements packet and emits traceable behavioral obligations before a reviewer can inspect the candidate code. UI and backend executors collect structured results against a named build. A separate regression stage uses change information to select additional checks, preserving the provenance of independently derived expectations. A deterministic policy distinguishes approval, blocking, and escalation using observed failures, evidence completeness, and change risk. We describe the architecture, a prototype implementation boundary, and a controlled evaluation protocol. The central hypothesis is that implementation-blind planning can reduce incorrect acceptance at an acceptable execution and human-review cost. This hypothesis remains untested. The contribution sought is an auditable separation of information and decisions, accompanied by measurements of the tradeoff between automatic decisions and uncertainty.

## 1 Introduction

A pull request can satisfy its existing automated suite while violating a product requirement that the suite does not express. AI-assisted development makes this gap operationally important because implementation and review may share the same model, assumptions, and context. An agent that reads a change and generates assertions from it can produce convincing execution evidence without independently establishing intended behavior.

The proposed system treats functional review as a sequence of evidence-producing tasks. Product expectations are recorded before code inspection. Executable checks are mapped to those expectations. Implementation-aware analysis identifies additional regression risks, and a policy evaluates whether the resulting evidence is sufficient for the change's risk category. Every stage must be inspectable and tied to a versioned input.

The work focuses on externally observable UI and backend functionality. Style preferences and general code-quality suggestions are outside the functional review remit. Security-sensitive product behavior, such as authorization, remains a functional obligation when specified. A functional decision is one input to an organization's wider release process, which can contain additional independent approvals.

The research question is whether independent obligation generation and explicit escalation improve review decisions under realistic cost constraints. The goal of reducing manual testing on eligible changes motivates the design, but no near-zero-effort outcome is asserted. Requirement preparation, failure diagnosis, and environment maintenance are counted as human work.

## 2 Related Work

Test-Driven Code Review (TDR) is direct prior work in this area. Spadini and colleagues studied a review strategy in which reviewers inspect changed test code before changed production code, using a controlled experiment, interviews, and a survey. AQM addresses a different design question: whether a requirements-derived plan, frozen before code context is provided, can be linked to functional review and runtime evidence with explicit escalation. AQM does not claim to invent test-driven code review, and this prototype has not established that its information boundary improves review outcomes. [Spadini et al. (ICSE 2019)](https://2019.icse-conferences.org/details/icse-2019-Technical-Papers/29/Test-Driven-Code-Review-An-Empirical-Study)

SWT-Bench evaluates agents that turn real issues into executable reproduction tests and studies the use of these tests to filter fixes. It establishes a direct precedent for test-based patch validation. Otter generates issue-based tests before a repair patch exists and introduces TDD-Bench-Verified. These approaches motivate our independence question, but absence of the candidate patch is not equivalent to excluding all implementation code from the planner. [SWT-Bench](https://arxiv.org/abs/2406.12952v3), [Otter](https://arxiv.org/abs/2502.05368v2)

Issue2Test gathers relevant context and refines reproducing tests through compilation and runtime feedback. TestPrune studies reuse and minimization of regression tests for issue reproduction and patch validation. Our proposed experiment must isolate the value of restricting planner inputs from the value of additional tests and better selection. [Issue2Test](https://arxiv.org/abs/2503.16320v4), [TestPrune](https://arxiv.org/abs/2510.18270v2)

The test oracle problem concerns deciding whether observed behavior is correct. Requirements-based generation moves oracle construction toward specifications, but incomplete or contradictory specifications still require clarification. Regression selection also has established non-agentic methods, including Ekstazi. A heuristic mapping of changed paths to tests provides weaker guarantees than a fully observed dependency model. [Oracle survey](https://discovery.ucl.ac.uk/id/eprint/1471263/1/06963470.pdf), [Ekstazi](https://github.com/gliga/ekstazi)

Mutation analysis provides one way to challenge assertion strength. Empirical work connects mutant detection with real-fault detection while documenting limitations. SWE-Gate separately evaluates functional correctness and review-derived constraints, reinforcing the need to state the boundaries of a functional approval. These sources support evaluation design without establishing that the proposed architecture is novel or superior. [Mutation study](https://homes.cs.washington.edu/~mernst/pubs/mutation-effectiveness-fse2014-abstract.html), [SWE-Gate](https://arxiv.org/abs/2609.04167v1)

## 3 Information Separation

The initial planner consumes only an approved packet containing product requirements, acceptance criteria, public interface contracts, supported platforms, and product constraints. Candidate code, diffs, existing implementation-derived tests, source search results, and execution observations are excluded from that request. The packet is serialized, hashed, and recorded. Requirements carry stable identifiers so that an auditor can recover the basis of each expected result.

Input separation must be enforced at the application boundary. A prompt that instructs an agent to ignore already-visible code does not establish independence. Similarly, a PR description can contain copied code or rationalizations based on the implementation. Packet curation therefore needs provenance and a policy about acceptable sources. Structural validation cannot prove that natural-language requirements are free of hidden implementation knowledge.

The planner produces a frozen set of obligations with requirement references, expected behavior, priority, and applicable platforms. Unresolved requirements are explicit. A later execution-binding stage may identify selectors, URLs, and fixtures from an approved interface description. If runtime inspection is required to bind a test, it must preserve the expected result and record the new information. Changes to assertions require a newly reviewed plan version.

A separate functional reviewer can inspect the implementation after plan freezing. It maps code paths to obligations and marks them as apparently supported, contradicted, or unverified. It can add implementation-discovered regression checks with separate provenance. This reviewer cannot silently rewrite the initial requirements-based oracle. Static review status and execution status remain separate in the final report.

## 4 Execution and Regression Architecture

A lead coordinator schedules cases by capability, functionality, or platform. Each worker receives an immutable case and a target identity. Results include the case identifier, platform, status, assertions, duration, and artifact references. Evidence is associated with the plan hash and target build so that a subsequent change invalidates an earlier decision. A production integration would need reliable build attestation rather than trusting a caller-supplied label.

The UI path operates through an allowlisted set of browser actions and assertions. It should exercise visible product behavior such as input validation, state transitions, and user-visible results. The backend path issues bounded HTTP requests and checks status codes and response properties against explicit expectations. Unsupported capabilities and malformed cases yield errors instead of passing evidence. A browser viewport is a web-platform condition and does not establish native mobile coverage.

Parallel execution requires isolated sessions and data ownership. A worker should not consume another worker's fixtures or mutate shared state unpredictably. Timeouts, unexpected origins, and unavailable tools must be recorded. The scheduling policy should bound concurrency and expose the distinction between failed product assertions and infrastructure problems. Broad retries can conceal flakes, so attempts need explicit limits and provenance.

Regression analysis receives changed-file information and an approved inventory of repositories, dependencies, and existing test suites. It selects a mandatory baseline plus tests associated with affected components and consumers. Searches and selections must be tied to repository revisions. Any uncovered affected area remains a gap. A manifest-driven selector is a useful first implementation, but it cannot infer every dynamic dependency or guarantee complete cross-repository impact analysis.

The designed extension point is a narrow execution interface that can be implemented by existing automation frameworks or custom MCP tools. The specification requires equivalent evidence semantics across transports. A claimed MCP integration must include a working transport and capability negotiation; naming an adapter as an MCP backend is insufficient evidence of interoperability.

## 5 Coverage and Decision Policy

Coverage is reported using explicit denominators. Requirements coverage counts obligations with mapped cases. Execution coverage counts required case-platform pairs that ran. Verified evidence coverage counts those pairs with qualifying passing observations. Regression coverage reports the identified affected areas exercised by selected tests. Code coverage can be additional evidence but does not measure complete product behavior.

Risk and evidence completeness remain separate. An initial risk model may classify localized visual changes as low risk, interaction or localized service changes as moderate, and shared authentication, public contracts, payment flows, or broad data changes as high risk. These assignments are policy hypotheses to calibrate. A UI change can have broad impact, and a backend change can be localized.

The decision function returns ALLOW, BLOCK, or REVIEW_REQUIRED. A verified release-blocking failure produces BLOCK. Missing obligations, unavailable execution capabilities, unresolved requirements, stale evidence, or unknown affected dependencies produce REVIEW_REQUIRED. ALLOW requires all mandatory obligations and baseline checks to have adequate evidence under the selected policy. The order of decisions prevents aggregate passing scores from canceling out critical failures.

Percentages are descriptive indicators rather than calibrated probabilities. In particular, a model's self-reported confidence cannot establish release safety. An organization adopting the system should choose error tolerances, track shadow-mode outcomes, and validate eligible change categories before connecting an automated decision to deployment authority.

## 6 Prototype and Evidence Boundary

The accompanying repository is intended to make the information boundary, case format, execution results, and gate behavior executable. The first scope is a browser UI adapter and an HTTP backend adapter with controlled local examples. Plans supplied by fixtures or humans exercise the runner without establishing that an LLM can produce adequate plans. Adapter tests establish behavior of the adapter on those cases, and a deliberately defective demo checks that expected failures propagate into the report.

Local prototype verification on 9 November 2026 recorded 40 passing test entries and two skipped entries in Python unittest. These checks cover deterministic gate behavior, input validation, CLI wiring, MCP handshake, and adapters using injected or simulated transports. The environment prohibited local TCP listeners, so live browser and HTTP fixture integration was not completed. The test log and machine-readable summary accompany the artifact. These counts are software checks, not observations of review effectiveness.

This manuscript does not report a live-model study, a comparative benchmark, a human-effort measurement, or a production deployment experiment. It does not claim native mobile support, complete dependency discovery, or autonomous approval reliability. Implementation details and run commands should be checked against the accompanying README and test output for the exact repository version. A future paper should identify a tagged artifact and include a reproducible results bundle.

## 7 Proposed Evaluation

The evaluation compares existing CI, functional LLM review, requirements-derived tests, and the complete method. The critical ablation grants the initial planner code access while holding the model, budget, executor, and policy constant. Additional ablations vary full versus selected regression execution and binary versus abstaining decisions. UI and backend performance are analyzed separately.

Each study item consists of a pinned change, requirements available before implementation, and independently adjudicated expected behavior. Include correct changes and real defects as well as seeded mutants, reporting the populations separately. Keep gold tests and later repair explanations hidden from the planner. Hold out repositories or later time periods, and freeze thresholds before final evaluation. Public benchmark contamination remains a threat and should be explicitly investigated.

Primary measures include incorrect approvals among approvals, missed defects among defective changes, incorrect blocks among correct changes, escalation rate, and automatic decision coverage. Report developer minutes spent on clarification, setup, review, and debugging, alongside execution time and model cost. Comparing only final review time could hide additional work shifted upstream.

Use paired comparisons and uncertainty intervals, with project-level clustering where changes share a codebase. Repeated model trials expose stochastic variation. Report all setup errors and excluded cases. A small successful demo cannot establish a low failure probability. For illustration, observing zero errors among approximately 299 independent approvals is required for a one-sided exact 95% upper bound below 1%; correlated changes require stronger study design.

A detailed preregistration-oriented protocol accompanies this manuscript. The acceptance threshold is chosen on development data. The final evaluation should report the error-versus-coverage curve, including cases on which the method abstains. A system that escalates every change may have few incorrect approvals while offering no automation benefit.

## 8 Threats and Research Outlook

Requirements may omit important behavior or encode incorrect expectations. Planner independence cannot repair that omission. UI grounding can introduce implementation knowledge, and model training may contain public repository artifacts even when the request excludes code. Existing suites may share assumptions with generated tests. Mutation adequacy may differ from real defect sensitivity. Runtime differences between the test environment and production can invalidate apparently complete evidence.

The immediate research objective is to measure these limitations and determine eligible change categories. An industrial shadow-mode study can examine whether the system catches meaningful gaps and reduces total human effort without exceeding a predefined incorrect-approval tolerance. Only subsequent evidence could support a stronger deployment claim.

## Research artifacts

Bibliographic records and stable URLs are supplied in [references.bib](references.bib). The comparison table and search limits are in [prior-art.md](prior-art.md), and the planned experiment is specified in [evaluation-protocol.md](evaluation-protocol.md).

## Disclosure

This draft was prepared with AI assistance and requires author verification of technical claims, citations, authorship, and release rights before submission. No employer affiliation or sponsorship is implied. Research hypotheses are distinguished from prototype verification and from empirical findings that have not yet been collected.
