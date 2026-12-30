"""Run isolated toy services and compare good and defective builds.

The plan and functional review are authored fixtures, not live model output.
"""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading
import sys

from aqm.core import evaluate, freeze, read_json, write_json
from aqm.execution import markdown_report, run_plan
from examples.backend_fixture import serve_fixture


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        if self.server.defective and self.path == "/ui_fixture.html":
            content = (Path(__file__).parent / "ui_fixture.html").read_text().replace("get('bug') === '1'", "get('bug') !== 'impossible'").encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
        else:
            super().do_GET()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="demo-results")
    args = parser.parse_args()
    examples = Path(__file__).parent
    frozen = freeze(read_json(examples / "requirements.json"), read_json(examples / "plan.json"))
    directory = Path(args.out)
    directory.mkdir(parents=True, exist_ok=False)
    write_json(directory / "frozen-plan.json", frozen)
    summary = []
    for defective in (False, True):
        services = []
        try:
            backend = serve_fixture(defective=defective)
            services.append(backend)
            ui = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(examples)))
            ui.defective = defective
            services.append(ui)
            for service in services:
                threading.Thread(target=service.serve_forever, daemon=True).start()
            build = "synthetic-defective" if defective else "synthetic-good"
            targets = {"http": f"http://127.0.0.1:{backend.server_port}", "chromium": f"http://127.0.0.1:{ui.server_port}"}
            run = run_plan(frozen, targets, build, directory / build)
            # Fixture review deliberately allows runtime tests to detect the injected defect.
            review = {"plan_digest": frozen["plan_digest"], "build_id": build, "functional_only": True,
                      "assessments": [{"requirement_id": r["id"], "status": "supported", "evidence": "Authored fixture review for exercising the gate; not an LLM finding."} for r in frozen["packet"]["requirements"]]}
            gate = evaluate(frozen, run, review, read_json(examples / "change.json"))
            write_json(directory / build / "gate.json", gate)
            (directory / build / "report.md").write_text(markdown_report(gate, run))
            summary.append({"build": build, "decision": gate["decision"], "cases": [r["status"] for r in run["results"]]})
        except PermissionError:
            print("Local TCP listeners are prohibited in this environment. Run this demo on a machine that permits loopback services.", file=sys.stderr)
            return 2
        finally:
            for service in services:
                # shutdown only when serve_forever was started
                if len(services) == 2:
                    service.shutdown()
                service.server_close()
    write_json(directory / "summary.json", summary)
    print(summary)
    return 0 if [r["decision"] for r in summary] == ["ALLOW", "BLOCK"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
