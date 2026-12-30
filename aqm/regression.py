"""Explicit connected-repository impact mapping. Never sends code to the planner."""
import fnmatch
import subprocess
from pathlib import Path

from .core import require


def select_regressions(manifest, changes):
    """Transitively follow registered consumers and retain mandatory suites."""
    components = manifest.get("components", [])
    require(isinstance(components, list), "components must be a list")
    by_id = {c["id"]: c for c in components}
    require(len(by_id) == len(components), "duplicate component ids")
    require(all(dep in by_id for c in components for dep in c.get("consumers", [])), "unknown consumer component")
    selected = set(manifest.get("mandatory_case_ids", []))
    reasons = {cid: ["mandatory baseline"] for cid in selected}
    affected = set()
    unmapped = []
    for repo, paths in changes.items():
        for path in paths:
            matches = [c["id"] for c in components if c["repository"] == repo and any(fnmatch.fnmatchcase(path, pattern) for pattern in c["paths"])]
            affected.update(matches)
            if not matches:
                unmapped.append({"repository": repo, "path": path})
    queue = list(affected)
    while queue:
        cid = queue.pop()
        for consumer in by_id[cid].get("consumers", []):
            if consumer not in affected:
                affected.add(consumer)
                queue.append(consumer)
    for cid in sorted(affected):
        for case in by_id[cid].get("case_ids", []):
            selected.add(case)
            reasons.setdefault(case, []).append(f"affected component {cid}")
    return {"selected_case_ids": sorted(selected), "reasons": reasons, "affected_components": sorted(affected),
            "unmapped_changes": unmapped, "impact_complete": bool(manifest.get("mapping_reviewed")) and not unmapped,
            "limitation": "Selection follows registered dependencies only; dynamic or missing consumers remain possible."}


def git_context(repo, base, head):
    root = Path(repo).resolve()
    require(root.is_dir(), "repository does not exist")
    commits = []
    for ref in (base, head):
        require(isinstance(ref, str) and not ref.startswith("-"), "invalid git revision")
        result = subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", ref + "^{commit}"], text=True, capture_output=True, timeout=20, check=True)
        commits.append(result.stdout.strip())
    diff = subprocess.run(["git", "-C", str(root), "diff", "--no-ext-diff", "--no-textconv", "--unified=5", *commits, "--"], text=True, capture_output=True, timeout=30, check=True).stdout
    require(len(diff.encode()) <= 1_000_000, "diff exceeds review limit; provide a curated context")
    return {"base": commits[0], "head": commits[1], "diff": diff}


def search_repositories(repositories, symbol):
    require(isinstance(symbol, str) and 0 < len(symbol) <= 120 and "\n" not in symbol, "invalid search symbol")
    findings = []
    for name, path in sorted(repositories.items()):
        result = subprocess.run(["git", "-C", str(Path(path).resolve()), "grep", "-n", "-I", "-F", "-e", symbol, "--", "."], text=True, capture_output=True, timeout=20, check=False)
        require(result.returncode in {0, 1}, f"could not search repository {name}")
        matches = result.stdout.splitlines()
        findings.append({"repository": name, "matches": matches[:100], "truncated": len(matches) > 100})
    return findings


def selected_plan(frozen_catalog, selection):
    """Create a separately traced executable regression subset from a frozen catalog."""
    from .core import freeze, verify_frozen
    verify_frozen(frozen_catalog)
    ids = selection.get("selected_case_ids")
    require(isinstance(ids, list) and ids and len(ids) == len(set(ids)), "selection must contain unique case identifiers")
    cases = {c["id"]: c for c in frozen_catalog["plan"]["cases"]}
    require(set(ids) <= set(cases), "selected regression is absent from the catalog")
    chosen = [cases[cid] for cid in ids]
    requirement_ids = {rid for c in chosen for rid in c["requirement_ids"]}
    packet = dict(frozen_catalog["packet"])
    packet["requirements"] = [r for r in packet["requirements"] if r["id"] in requirement_ids]
    return freeze(packet, {"cases": chosen, "unresolved_questions": frozen_catalog["plan"]["unresolved_questions"]})
