"""Bounded case workers and evidence reports."""
import concurrent.futures
import json
import os
from pathlib import Path
import subprocess
import time

from .adapters.backend import execute as execute_backend
from .core import require, verify_frozen, write_json


def execute_case(case, target, evidence_dir):
    started = time.monotonic()
    try:
        if case["kind"] == "backend":
            result = execute_backend(case, target, evidence_dir)
        else:
            node = os.environ.get("AQM_NODE", "node")
            adapter = Path(__file__).parent / "adapters" / "ui.mjs"
            response = subprocess.run([node, str(adapter)], input=json.dumps({"case": case, "target": target, "evidence_dir": str(evidence_dir.resolve())}),
                                      text=True, capture_output=True, timeout=50, check=False)
            result = json.loads(response.stdout)
            require(isinstance(result, dict), "UI adapter returned a non-object")
            require(response.returncode == 0 or result.get("status") != "passed", "UI process failed but returned passed")
        require(result.get("case_id") == case["id"] and result.get("platform") == case["platform"], "worker returned mismatched identity")
        return result
    except Exception as error:
        return {"case_id": case["id"], "platform": case["platform"], "status": "error", "assertions": [], "artifacts": [],
                "duration_ms": round((time.monotonic() - started) * 1000), "error": f"{type(error).__name__}: worker could not complete; inspect adapter configuration"}


def run_plan(frozen, targets, build_id, evidence_dir, workers=2):
    verify_frozen(frozen)
    require(isinstance(build_id, str) and bool(build_id), "build_id required")
    require(isinstance(workers, int) and 1 <= workers <= 16, "workers must be between 1 and 16")
    require(isinstance(targets, dict), "targets must map platforms to explicit URLs")
    cases = frozen["plan"]["cases"]
    required_platforms = {c["platform"] for c in cases}
    require(required_platforms <= set(targets), "missing execution target platform")
    root = Path(evidence_dir).resolve()
    root.mkdir(parents=True, exist_ok=False)
    jobs = []
    # Workers may share application state: callers must use a disposable environment
    # and independent case data, or choose workers=1 for stateful suites.
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for case in cases:
            target = {"base_url": targets[case["platform"]], "build_id": build_id}
            jobs.append(pool.submit(execute_case, case, target, root / case["id"]))
        results = [job.result() for job in jobs]
    report = {"schema_version": 1, "plan_digest": frozen["plan_digest"], "build_id": build_id, "targets": targets,
              "workers": workers, "results": results}
    write_json(root / "run.json", report)
    return report


def markdown_report(gate, run):
    coverage = gate["coverage"]
    lines = ["# Functional quality report", "", f"Decision **{gate['decision']}**", "",
             f"Build `{gate['build_id']}` · Risk {gate['risk']['tier']} ({gate['risk']['score']}/100)", "",
             "Shadow mode. This report does not authorize deployment. Risk weights are provisional.", "",
             f"Requirements/platform pairs planned {coverage['planned_obligations']}/{coverage['required_obligations']}; verified {coverage['verified_obligations']}/{coverage['required_obligations']}.",
             "", "| Case | Platform | Result |", "|---|---|---|"]
    for result in run["results"]:
        lines.append(f"| {result['case_id']} | {result['platform']} | {result['status']} |")
    lines += ["", "## Findings", ""]
    reasons = gate["failures"] + gate["review_reasons"]
    lines += ["- " + reason for reason in reasons] or ["All required evidence satisfied the prototype policy."]
    lines += ["", "## Coverage gaps", ""]
    lines += [f"- {g['requirement_id']} on {g['platform']}" for g in gate["coverage_gaps"]] or ["No gaps against the supplied requirements matrix. Requirement completeness itself is not established."]
    return "\n".join(lines) + "\n"
