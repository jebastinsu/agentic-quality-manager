# Evaluation protocol

Status: proposed protocol. No comparative experiment or production deployment study has been completed for this report.

## Questions and hypotheses

- RQ1: Does implementation-blind planning reduce incorrect acceptance relative to implementation-aware generation with the same model, budget, execution tools, and gate policy?
- RQ2: How much execution cost can regression selection save at a specified missed-defect rate?
- RQ3: Does an explicit abstention decision reduce incorrect approvals while retaining useful automatic decision coverage?
- RQ4: What manual work is shifted to requirements clarification, fixture maintenance, and failure investigation?

The directional hypotheses are H1 lower incorrect approvals with independent planning, H2 lower cost with selected regressions, and H3 a favorable abstention-versus-error tradeoff. These are hypotheses that can fail. UI and backend results must be reported separately.

## Study units and sampling

The unit is a change at a pinned base and head revision, together with product requirements that were available before implementation. Include correct changes, naturally occurring defective changes, and seeded defective variants. Analyze real and seeded defects separately. Include bugs that current CI detects and bugs it misses. Sample multiple repositories and requirement qualities, including ambiguous requirements. Do not select only changes the adapters can already solve without reporting the exclusions.

Use a small feasibility pilot to discover integration problems. Determine the final sample size from a prespecified error target and desired interval width. For example, with zero observed incorrect approvals, approximately 299 independent approved cases are needed before the one-sided exact 95% binomial upper bound falls below 1%. Repository correlation weakens the independent-trials assumption, so the real study should include multiple projects and clustered uncertainty estimates. This calculation is a design illustration, not a reliability result.

## Conditions

| Condition | Inputs and behavior |
|---|---|
| Existing CI | Run the repository's established checks. |
| LLM functional review | Same requirements plus patch, without newly generated executable tests. |
| Generated tests | Requirements-only planning, full permitted execution, no risk adaptation. |
| Full proposed method | Requirements-only planning, functional reviewer, regression selection, tiered evidence policy. |
| Visibility ablation | Full method but the initial planner receives implementation code. |
| Regression ablation | Full method but run the entire available regression suite. |
| Policy ablation | Same evidence but binary accept/reject without abstention. |

Apply equal model and token budgets where meaningful. Log model identifier, system instructions, input bytes, sampling parameters, tool versions, retries, timeouts, and environment. Repeat stochastic conditions with prespecified seeds or repeated independent runs. Count unsuccessful runs in the analysis.

## Leakage controls

Hold out entire repositories when feasible and use temporal splits within the remainder. Freeze prompts, test selection policy, and risk thresholds before final evaluation. Keep developer gold tests, final review discussions, and known bug explanations out of the planner packet. Record document creation times and content hashes. Training-data contamination cannot be fully excluded for public repositories, so disclose it and consider newly authored, independently adjudicated tasks as a supplement.

Have independent adjudicators establish expected behavior from requirements and hold-out tests. The agent's own test results cannot define ground truth. Adjudicators should be blind to system condition when practicable. Record disagreements and unresolved cases, and include sensitivity analysis rather than quietly discarding difficult cases.

## Measures

Use explicit denominators:

- Incorrect approval among approved changes = defective changes receiving ALLOW / all changes receiving ALLOW.
- Missed-defect rate = defective changes receiving ALLOW / all defective changes.
- Incorrect block rate = correct changes receiving BLOCK / all correct changes.
- Automatic decision coverage = changes receiving ALLOW or BLOCK / all evaluated changes.
- Escalation rate = REVIEW_REQUIRED / all evaluated changes.
- Requirement coverage = independently adjudicated obligations with a mapped test / all adjudicated obligations.
- Evidence coverage = required obligation-platform pairs with qualifying passing evidence / all required pairs.
- Regression detection = detected known regression defects / all known regression defects.
- Human effort = measured minutes spent on requirements, plan validation, execution support, and final decisions.
- Cost = provider usage cost, worker time, and elapsed wall time, reported separately.

“100% coverage” must identify its denominator. Confidence supplied by an LLM is not an empirical probability of correctness. Risk values are ordinal policy inputs until calibrated against outcomes.

## Analysis and reporting

Use paired comparisons over identical changes. Report per-repository and per-platform results, exact or Wilson intervals for proportions, and project-clustered bootstrap intervals for paired differences and timing. Show the complete error-versus-coverage curve when varying escalation thresholds. Prespecify the operating point using development data. Report model and framework failures, unreachable targets, setup errors, and flaky outcomes as operational failures or escalations according to the frozen policy.

Inspect false approvals by failure class: missing requirement, incorrect oracle, poor test grounding, unexercised dependency, environment mismatch, and faulty evidence evaluation. Measure test adequacy using targeted mutations separately from real-defect effectiveness. Record unsupported mutants and equivalent-mutant handling.

## Release qualification

Run the system in shadow mode before making deployment decisions. Reconcile its output with existing human decisions and later defects. Keep deployment authority with the existing process until the organization establishes acceptable error thresholds, capabilities, and accountability. This protocol does not claim that any proposed threshold is validated for production.
