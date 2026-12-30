"""Command line workflow. All network/model endpoints are explicit opt-in inputs."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from .core import ContractError, evaluate, freeze, read_json, write_json
from .execution import markdown_report, run_plan
from .planning import call_gateway, generate_plan, planner_request, reviewer_request
from .regression import git_context, search_repositories, select_regressions, selected_plan


def parser():
    root = argparse.ArgumentParser(prog="aqm", description="Requirements-first functional quality review in shadow mode")
    commands = root.add_subparsers(dest="command", required=True)
    for name in ("prepare", "plan", "freeze"):
        cmd = commands.add_parser(name)
        cmd.add_argument("--requirements", required=True)
        cmd.add_argument("--out", required=True)
        if name == "plan":
            cmd.add_argument("--endpoint", required=True, help="approved JSON model gateway")
        if name == "freeze":
            cmd.add_argument("--cases", required=True, help="reviewed/generated JSON plan")
    cmd = commands.add_parser("review")
    cmd.add_argument("--plan", required=True)
    cmd.add_argument("--build", required=True)
    cmd.add_argument("--context", required=True, help="JSON implementation context, supplied only to the reviewer")
    cmd.add_argument("--endpoint", help="omit to export the separate reviewer request")
    cmd.add_argument("--out", required=True)
    cmd = commands.add_parser("context")
    cmd.add_argument("--repo", required=True)
    cmd.add_argument("--base", required=True)
    cmd.add_argument("--head", required=True)
    cmd.add_argument("--out", required=True)
    cmd = commands.add_parser("search")
    cmd.add_argument("--repositories", required=True, help="JSON mapping names to connected repository paths")
    cmd.add_argument("--symbol", required=True)
    cmd.add_argument("--out", required=True)
    cmd = commands.add_parser("regression")
    cmd.add_argument("--manifest", required=True)
    cmd.add_argument("--changes", required=True)
    cmd.add_argument("--out", required=True)
    cmd = commands.add_parser("select-plan")
    cmd.add_argument("--catalog", required=True, help="frozen approved regression catalog")
    cmd.add_argument("--selection", required=True)
    cmd.add_argument("--out", required=True)
    cmd = commands.add_parser("run")
    cmd.add_argument("--plan", required=True)
    cmd.add_argument("--targets", required=True, help="JSON platform-to-base-URL map")
    cmd.add_argument("--build", required=True)
    cmd.add_argument("--out", required=True, help="new directory for this run")
    cmd.add_argument("--workers", type=int, default=2)
    cmd = commands.add_parser("gate")
    cmd.add_argument("--plan", required=True)
    cmd.add_argument("--run", required=True)
    cmd.add_argument("--review", required=True)
    cmd.add_argument("--change", required=True)
    cmd.add_argument("--out", required=True)
    return root


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        command = args.command
        if command in {"prepare", "plan", "freeze"}:
            packet = read_json(args.requirements)
            if command == "prepare":
                result = planner_request(packet)
            elif command == "plan":
                result = generate_plan(packet, args.endpoint)
            else:
                result = freeze(packet, read_json(args.cases))
        elif command == "review":
            result = reviewer_request(read_json(args.plan), args.build, read_json(args.context))
            if args.endpoint:
                result = call_gateway(args.endpoint, result)
        elif command == "context":
            result = git_context(args.repo, args.base, args.head)
        elif command == "search":
            result = search_repositories(read_json(args.repositories), args.symbol)
        elif command == "regression":
            result = select_regressions(read_json(args.manifest), read_json(args.changes))
        elif command == "select-plan":
            result = selected_plan(read_json(args.catalog), read_json(args.selection))
        elif command == "run":
            result = run_plan(read_json(args.plan), read_json(args.targets), args.build, args.out, args.workers)
            print(json.dumps({"run": str(Path(args.out) / "run.json"), "results": len(result["results"])}))
            return 0 if all(r["status"] == "passed" for r in result["results"]) else 1
        elif command == "gate":
            run = read_json(args.run)
            result = evaluate(read_json(args.plan), run, read_json(args.review), read_json(args.change))
            write_json(args.out, result)
            Path(args.out).with_suffix(".md").write_text(markdown_report(result, run), encoding="utf-8")
            print(result["decision"])
            return {"ALLOW": 0, "BLOCK": 1, "REVIEW_REQUIRED": 2}[result["decision"]]
        write_json(args.out, result)
        print(args.out)
        return 0
    except (ContractError, OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(f"aqm: {type(error).__name__}: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
