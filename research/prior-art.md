# Prior art and contribution assessment

Research checked on 8 November 2026 and supplemented on 29 December 2026. This is a targeted primary-source review, not an exhaustive systematic literature review. Publication status comes from the cited publisher or author record. Repository features are maintainer descriptions and have not been independently benchmarked here.

| Work | Verified status | Relevant method | Consequence for this project |
|---|---|---|---|
| [Test-Driven Code Review: An Empirical Study](https://2019.icse-conferences.org/details/icse-2019-Technical-Papers/29/Test-Driven-Code-Review-An-Empirical-Study), Spadini et al. | ICSE 2019 Technical Track | Studies reviewing changed test code before changed production code using an experiment, interviews, and survey | Direct prior art. AQM must distinguish its requirements-derived, implementation-separated planning and evidence workflow from test-first review order; no claim of inventing test-driven code review is made. |
| [SWT-Bench](https://proceedings.neurips.cc/paper_files/paper/2024/hash/94f093b41fc2666376fb1f667fe282f3-Abstract-Conference.html), Mündler et al. | NeurIPS 2024 | Repository-level issue reproduction tests and test-based filtering of candidate fixes | Executable tests as patch-review evidence already have research precedent. |
| [Otter](https://arxiv.org/abs/2502.05368v2), Ahmed et al. | ICML 2025, according to author record | Issue-derived tests generated before a repair patch exists, with planning and output repair | Patch-blind generation is closely related. Strict exclusion of all implementation code needs a separately evaluated boundary. |
| [Issue2Test](https://arxiv.org/abs/2503.16320v4), Nashid et al. | arXiv v4, 5 January 2026 | Issue context gathering, candidate tests, and execution-based refinement | Failure must reproduce the intended defect, rather than an unrelated setup problem. |
| [Can Old Tests Do New Tricks for Resolving SWE Issues?](https://arxiv.org/abs/2510.18270v2), Chen et al. | FSE 2026, according to author record | TestPrune selects a relevant subset of existing tests for reproduction and patch validation | Reusing regression tests is established. Selection quality and missed-impact rates need measurement. |
| [The Oracle Problem in Software Testing](https://discovery.ucl.ac.uk/id/eprint/1471263/1/06963470.pdf), Barr et al. | IEEE TSE 41(5), 2015 | Survey of ways to determine correct outputs, including specifications and contracts | Requirements-only generation still depends on an adequate oracle and cannot resolve unspecified behavior by itself. |
| [Ekstazi](https://github.com/gliga/ekstazi/blob/master/README.md), Gligoric et al. | ICSE demonstration paper, 2015, confirmed in [author publication list](https://mir.cs.illinois.edu/marinov/publications/) | Regression test selection for changed Java programs | Change-aware test selection predates agents. Manifest matching in v0 is a simpler mechanism with weaker completeness guarantees. |
| [Are Mutants a Valid Substitute for Real Faults in Software Testing?](https://homes.cs.washington.edu/~mernst/pubs/mutation-effectiveness-fse2014-abstract.html), Just et al. | FSE 2014 | Empirical comparison of mutant detection and real-fault detection | Mutation analysis can test assertion strength, but equivalent mutants and imperfect correspondence remain limitations. |
| [SWE-Gate](https://arxiv.org/abs/2609.04167v1), He et al. | arXiv preprint, September 2026 | Separates functional tests from review-derived acceptance constraints | Our functional scope must be explicit. Functional approval alone cannot certify every organizational release requirement. |

The TestPrune paper was originally titled “When Old Meets New: Evaluating the Impact of Regression Tests on SWE Issue Resolution.” The bibliography uses the revised title rather than mixing versions or numerical findings.

## Related open-source systems

[unit-test-agent](https://github.com/comain/unit-test-agent) describes generated tests combined with deterministic coverage and mutation gates and normalized evidence. [agentic-qa](https://github.com/anandtopu/agentic-qa) describes orchestration across testing roles, PR reporting, and release risk. These examples make a broad claim of inventing agentic quality gates untenable. We have not evaluated their implementation completeness or operational reliability.

## Proposed contribution

The research target is the effect of strict implementation-blind obligation generation combined with transparent escalation policies for UI and backend changes. The important comparison is between identical execution pipelines with different information available during planning. The protocol should independently vary plan visibility, regression selection, and gate policy. A demonstration that a manually authored test catches a deliberately broken fixture establishes wiring correctness only.

An implementation should distinguish three evidence classes: requirements-derived expectations, implementation-discovered regression risks, and independently held-out evaluation oracles. Combining these without provenance would make independence claims impossible to audit. Freeze requirement and plan versions before exposing the functional reviewer to code. Treat missing specifications, unknown platform capability, stale builds, and execution errors as incomplete evidence.

## Search scope and limits

Queries covered issue-to-test generation, patch validation, software test oracles, regression test selection, mutation testing, and review-derived acceptance constraints. Official publisher records, author manuscripts, and project repositories were preferred over rankings or secondary summaries. This review supports a focused research hypothesis, not a claim of being the first system or a claim of superiority.
