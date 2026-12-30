"""Explicit data contracts and deterministic evidence policy.

No model runs inside this module. Requirements planning and implementation review
are separate requests. Hashes bind evidence to inputs, not to a trusted identity.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path


class ContractError(ValueError):
    pass


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def read_json(path):
    with Path(path).open(encoding="utf-8") as stream:
        return json.load(stream)


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def require(condition, message):
    if not condition:
        raise ContractError(message)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def identifier(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", value) is not None


def validate_packet(packet):
    require(isinstance(packet, dict), "requirements packet must be an object")
    permitted = {"schema_version", "product", "requirements", "product_context", "approved_by"}
    require(not set(packet) - permitted, "packet contains unapproved fields; code, PR diffs, and implementation paths are forbidden")
    require(packet.get("schema_version") == 1, "packet schema_version must be 1")
    require(nonempty(packet.get("product")), "product is required")
    require(nonempty(packet.get("approved_by")), "a requirements curator must approve the packet")
    context = packet.get("product_context", [])
    require(isinstance(context, list) and all(nonempty(x) for x in context), "product_context must be strings")
    requirements = packet.get("requirements")
    require(isinstance(requirements, list) and requirements, "requirements cannot be empty")
    ids = []
    for item in requirements:
        require(isinstance(item, dict), "requirement must be an object")
        require(not set(item) - {"id", "text", "source", "priority", "platforms"}, "unknown requirement field")
        require(identifier(item.get("id")), "requirement id must be a safe identifier")
        require(nonempty(item.get("text")) and nonempty(item.get("source")), "requirement text and source required")
        require(item.get("priority") in {"critical", "standard"}, "priority must be critical or standard")
        platforms = item.get("platforms")
        require(isinstance(platforms, list) and platforms and len(platforms) == len(set(platforms)), "platforms must be nonempty and unique")
        require(all(x in {"http", "chromium"} for x in platforms), "v0 supports http and chromium only")
        ids.append(item["id"])
    require(len(ids) == len(set(ids)), "duplicate requirement identifiers")
    return packet


def validate_case(case, requirements):
    require(isinstance(case, dict) and identifier(case.get("id")), "case id must be a safe identifier")
    require(case.get("kind") in {"ui", "backend"}, "case kind unsupported")
    require(case.get("platform") == {"ui": "chromium", "backend": "http"}[case["kind"]], "case platform mismatches adapter")
    ids = case.get("requirement_ids")
    require(isinstance(ids, list) and ids and all(x in requirements for x in ids), "case requires known requirement_ids")
    require(len(ids) == len(set(ids)), "case contains duplicate requirement ids")
    require(all(case["platform"] in requirements[x]["platforms"] for x in ids), "case platform is outside the requirement matrix")
    require(nonempty(case.get("purpose")), "case purpose required")
    if case["kind"] == "backend":
        require(isinstance(case.get("request"), dict), "backend request required")
        require(isinstance(case.get("assertions"), list) and case["assertions"], "backend assertions required")
    else:
        require(isinstance(case.get("steps"), list) and case["steps"], "UI steps required")
        require(any(isinstance(s, dict) and str(s.get("op", "")).startswith("expect_") for s in case["steps"]), "UI requires an assertion")


def freeze(packet, plan):
    validate_packet(packet)
    require(isinstance(plan, dict) and set(plan) <= {"cases", "unresolved_questions"}, "plan supports cases and unresolved_questions only")
    cases = plan.get("cases")
    require(isinstance(cases, list) and cases, "plan cases cannot be empty")
    requirements = {r["id"]: r for r in packet["requirements"]}
    for case in cases:
        validate_case(case, requirements)
    require(len({c["id"] for c in cases}) == len(cases), "duplicate case identifiers")
    questions = plan.get("unresolved_questions", [])
    require(isinstance(questions, list) and all(nonempty(q) for q in questions), "unresolved_questions must be strings")
    content = {"schema_version": 1, "packet": packet, "packet_digest": digest(packet), "plan": {"cases": cases, "unresolved_questions": questions}}
    return {**content, "plan_digest": digest(content)}


def verify_frozen(frozen):
    require(isinstance(frozen, dict), "frozen plan must be an object")
    expected = freeze(frozen.get("packet"), frozen.get("plan"))
    require(frozen == expected, "frozen plan or packet digest mismatch")
    return frozen


RISK_WEIGHTS = {"security_sensitive": 35, "shared_component": 20, "public_api": 25,
                "data_migration": 35, "irreversible": 50, "cross_repository": 15}


def assess_risk(change):
    require(isinstance(change, dict), "change assessment required")
    require(change.get("type") in {"ui", "backend", "mixed"}, "change type must be ui, backend, or mixed")
    for name in [*RISK_WEIGHTS, "impact_complete"]:
        require(type(change.get(name)) is bool, f"change assessment requires boolean {name}")
    require(nonempty(change.get("assessed_by")), "risk assessment provenance required")
    score = min(100, (5 if change["type"] == "ui" else 15) + sum(weight for key, weight in RISK_WEIGHTS.items() if change[key]))
    if change["irreversible"] or score >= 70:
        tier = "critical"
    elif change["security_sensitive"] or change["data_migration"] or change["public_api"] or score >= 40:
        tier = "high"
    elif score >= 20:
        tier = "moderate"
    else:
        tier = "low"
    return {"score": score, "tier": tier, "impact_complete": change["impact_complete"],
            "assessed_by": change["assessed_by"], "calibrated": False}


def sufficient_assertions(case, result):
    assertions = result.get("assertions")
    expected_count = (len(case["assertions"]) if case["kind"] == "backend" else
                      sum(str(s.get("op", "")).startswith("expect_") for s in case["steps"]))
    return (isinstance(assertions, list) and len(assertions) == expected_count and
            all(isinstance(a, dict) and a.get("passed") is True for a in assertions))


def evaluate(frozen, run, review, change):
    verify_frozen(frozen)
    risk = assess_risk(change)
    require(isinstance(run, dict), "run must be an object")
    require(run.get("plan_digest") == frozen["plan_digest"], "execution evidence belongs to a different plan")
    require(nonempty(run.get("build_id")), "execution build_id missing")
    cases = {c["id"]: c for c in frozen["plan"]["cases"]}
    results = run.get("results", [])
    require(isinstance(results, list), "results must be a list")
    expected = {(r["id"], p) for r in frozen["packet"]["requirements"] for p in r["platforms"]}
    planned = {(rid, c["platform"]) for c in cases.values() for rid in c["requirement_ids"]}
    result_map = {}
    problems = []
    failures = []
    for result in results:
        require(isinstance(result, dict), "invalid result object")
        cid = result.get("case_id")
        require(cid in cases and cid not in result_map, "unexpected or duplicate result")
        require(result.get("platform") == cases[cid]["platform"], "result platform mismatch")
        require(result.get("status") in {"passed", "failed", "error", "blocked", "inconclusive"}, "unknown execution status")
        if result["status"] == "passed":
            assertions = result.get("assertions", [])
            if not sufficient_assertions(cases[cid], result):
                problems.append(f"{cid}: passing result lacks successful assertion evidence")
        if result["status"] == "failed":
            failures.append(f"{cid}: functional assertion failed")
        elif result["status"] != "passed":
            problems.append(f"{cid}: {result['status']}")
        result_map[cid] = result
    missing_cases = sorted(set(cases) - set(result_map))
    if missing_cases:
        problems.append("missing case results: " + ", ".join(missing_cases))
    gaps = sorted(expected - planned)
    if gaps:
        problems.append("requirements/platform coverage gaps")
    if frozen["plan"]["unresolved_questions"]:
        problems.append("unresolved requirements questions")
    if not risk["impact_complete"]:
        problems.append("regression impact assessment incomplete")
    review_coverage = set()
    if not isinstance(review, dict) or review.get("plan_digest") != frozen["plan_digest"] or review.get("build_id") != run["build_id"] or review.get("functional_only") is not True:
        problems.append("missing functional review or mismatched plan/build")
    else:
        require(isinstance(review.get("assessments"), list), "review assessments must be a list")
        seen_review = set()
        for item in review["assessments"]:
            rid = item.get("requirement_id")
            require(rid in {r["id"] for r in frozen["packet"]["requirements"]} and rid not in seen_review, "unknown or duplicate review requirement")
            seen_review.add(rid)
            require(item.get("status") in {"supported", "gap", "unknown"}, "unknown functional review status")
            if item["status"] == "gap":
                failures.append(f"{rid}: functional implementation gap")
            if item["status"] == "supported" and nonempty(item.get("evidence")):
                review_coverage.add(rid)
        if review_coverage != {r["id"] for r in frozen["packet"]["requirements"]}:
            problems.append("functional review has unresolved or unsupported obligations")
    verified = set()
    for obligation in expected:
        relevant = [c for c in cases.values() if obligation[0] in c["requirement_ids"] and c["platform"] == obligation[1]]
        if relevant and all(c["id"] in result_map and result_map[c["id"]]["status"] == "passed" and sufficient_assertions(c, result_map[c["id"]]) for c in relevant):
            verified.add(obligation)
    if risk["tier"] in {"high", "critical"}:
        problems.append("risk tier requires accountable human approval")
    decision = "BLOCK" if failures else "REVIEW_REQUIRED" if problems else "ALLOW"
    return {"schema_version": 1, "decision": decision, "mode": "shadow", "deployment_authorized": False,
            "build_id": run["build_id"], "plan_digest": frozen["plan_digest"], "risk": risk,
            "coverage": {"required_obligations": len(expected), "planned_obligations": len(planned & expected),
                         "verified_obligations": len(verified), "total_cases": len(cases), "executed_cases": len(result_map),
                         "requirements_percent": round(100 * len(planned & expected) / len(expected), 2),
                         "verified_percent": round(100 * len(verified) / len(expected), 2)},
            "coverage_gaps": [{"requirement_id": x, "platform": y} for x, y in gaps],
            "failures": failures, "review_reasons": problems,
            "evidence_digest": digest({"run": run, "review": review, "change": change})}
