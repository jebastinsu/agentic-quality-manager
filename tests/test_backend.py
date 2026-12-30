import copy
import io
import json
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from aqm.adapters.backend import execute
from examples.backend_fixture import serve_fixture


class EdgeHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:1/private")
            self.end_headers()
            return
        if self.path == "/slow":
            time.sleep(.2)
        body = b"true" if self.path == "/boolean" else b'{"secret":"do-not-persist"}'
        if self.path == "/oversized":
            body = b"x" * 1_048_577
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass


class BackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.good = serve_fixture()
        except PermissionError as error:
            raise unittest.SkipTest("Sandbox prohibits local TCP listeners") from error
        cls.bad = serve_fixture(defective=True)
        cls.edge = ThreadingHTTPServer(("127.0.0.1", 0), EdgeHandler)
        for server in (cls.good, cls.bad, cls.edge):
            threading.Thread(target=server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        for server in (cls.good, cls.bad, cls.edge):
            server.shutdown()
            server.server_close()

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.case = {
            "id": "orders-valid", "requirement_ids": ["ORDER-1"],
            "kind": "backend", "platform": "http",
            "request": {"method": "POST", "path": "/orders", "json": {"quantity": 2}},
            "assertions": [{"type": "status", "equals": 201},
                           {"type": "json", "path": "$.total_cents", "equals": 2000}],
        }

    def run_case(self, server=None, case=None):
        server = server or self.good
        target = {"base_url": f"http://127.0.0.1:{server.server_port}", "build_id": "fixture-build"}
        return execute(case or self.case, target, self.directory)

    def test_passes_actual_order_and_writes_evidence(self):
        result = self.run_case()
        self.assertEqual(result["status"], "passed")
        evidence = json.loads(Path(result["artifacts"][0]).read_text())
        self.assertEqual(evidence["build_id"], "fixture-build")
        self.assertEqual(len(result["assertions"]), 2)

    def test_reproduces_injected_zero_quantity_bug(self):
        self.case["request"]["json"] = {"quantity": 0}
        self.case["assertions"] = [{"type": "status", "equals": 422}]
        self.assertEqual(self.run_case()["status"], "passed")
        self.assertEqual(self.run_case(self.bad)["status"], "failed")

    def test_invalid_cases_never_pass(self):
        alterations = [
            {"assertions": []},
            {"assertions": [{"type": "execute_python", "equals": 1}]},
            {"assertions": [{"type": "json", "path": "$[0]", "equals": 1}]},
            {"assertions": [{"type": "status", "equals": True}]},
            {"request": {"method": "GET", "path": "http://example.com"}},
            {"request": {"method": "GET", "path": "//example.com"}},
            {"request": {"method": "GET", "path": "/", "headers": {"Host": "evil.example"}}},
            {"request": {"method": "GET", "path": "/", "timeout_seconds": float("nan")}},
        ]
        for update in alterations:
            with self.subTest(update=update):
                case = copy.deepcopy(self.case)
                case.update(update)
                self.assertEqual(self.run_case(case=case)["status"], "error")

    def edge_case(self, path):
        self.case["request"] = {"method": "GET", "path": path}
        self.case["assertions"] = [{"type": "status", "equals": 200}]

    def test_redirect_is_not_followed(self):
        self.edge_case("/redirect")
        self.assertEqual(self.run_case(self.edge)["status"], "error")

    def test_timeout_is_error(self):
        self.edge_case("/slow")
        self.case["request"]["timeout_seconds"] = .03
        self.assertEqual(self.run_case(self.edge)["status"], "error")

    def test_response_size_limit(self):
        self.edge_case("/oversized")
        self.assertEqual(self.run_case(self.edge)["status"], "error")

    def test_json_type_mismatch_does_not_pass(self):
        self.edge_case("/boolean")
        self.case["assertions"] = [{"type": "json", "path": "$", "equals": 1}]
        self.assertEqual(self.run_case(self.edge)["status"], "failed")

    def test_missing_json_path_is_failure(self):
        self.case["assertions"] = [{"type": "json", "path": "$.missing", "equals": None}]
        self.assertEqual(self.run_case()["status"], "failed")

    def test_response_and_credentials_are_not_in_evidence(self):
        self.edge_case("/secret?token=do-not-persist")
        self.case["request"]["headers"] = {"Authorization": "Bearer do-not-persist"}
        self.case["assertions"].append({"type": "json", "path": "$.secret", "equals": "do-not-persist"})
        result = self.run_case(self.edge)
        self.assertEqual(result["status"], "passed")
        self.assertNotIn("do-not-persist", json.dumps(result))
        self.assertNotIn("do-not-persist", Path(result["artifacts"][0]).read_text())

    def test_request_payload_limit(self):
        self.case["request"]["json"] = {"data": "x" * 1_048_577}
        self.assertEqual(self.run_case()["status"], "error")



class Response(io.BytesIO):
    code = 200


class FakeOpener:
    def __init__(self, response):
        self.response = response

    def open(self, request, timeout):
        return self.response


class BackendWithoutSocketsTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.case = {
            "id": "example", "kind": "backend", "platform": "http",
            "request": {"method": "GET", "path": "/orders"},
            "assertions": [{"type": "status", "equals": 200},
                           {"type": "json", "path": "$.quantity", "equals": 2}],
        }
        self.target = {"base_url": "http://127.0.0.1:9999", "build_id": "fixture-build"}

    def run_response(self, body):
        with patch("aqm.adapters.backend.build_opener", return_value=FakeOpener(Response(body))):
            return execute(self.case, self.target, self.directory)

    def test_status_and_json_pass(self):
        result = self.run_response(b'{"quantity":2}')
        self.assertEqual(result["status"], "passed")
        self.assertEqual(len(result["assertions"]), 2)
        self.assertTrue(Path(result["artifacts"][0]).is_file())

    def test_incorrect_json_value_fails(self):
        self.assertEqual(self.run_response(b'{"quantity":0}')["status"], "failed")

    def test_missing_path_fails(self):
        self.assertEqual(self.run_response(b'{}')["status"], "failed")

    def test_invalid_json_errors(self):
        self.assertEqual(self.run_response(b'not-json')["status"], "error")

    def test_no_assertions_errors_before_network(self):
        self.case["assertions"] = []
        with patch("aqm.adapters.backend.build_opener") as opener:
            self.assertEqual(execute(self.case, self.target, self.directory)["status"], "error")
            opener.assert_not_called()

    def test_unknown_assertion_errors_before_network(self):
        self.case["assertions"] = [{"type": "python", "equals": True}]
        with patch("aqm.adapters.backend.build_opener") as opener:
            self.assertEqual(execute(self.case, self.target, self.directory)["status"], "error")
            opener.assert_not_called()

    def test_origin_escape_errors_before_network(self):
        for path in ("//evil.example", "http://evil.example", "/\\evil", "/ok#fragment"):
            self.case["request"]["path"] = path
            with patch("aqm.adapters.backend.build_opener") as opener:
                self.assertEqual(execute(self.case, self.target, self.directory)["status"], "error")
                opener.assert_not_called()

    def test_body_limit_errors(self):
        self.assertEqual(self.run_response(b"x" * 1_048_577)["status"], "error")

    def test_type_sensitive_json_equality(self):
        self.case["assertions"] = [{"type": "json", "path": "$", "equals": 1}]
        self.assertEqual(self.run_response(b'true')["status"], "failed")

    def test_artifact_excludes_body_and_payload(self):
        result = self.run_response(b'{"quantity":2,"secret":"confidential-marker"}')
        self.assertNotIn("confidential-marker", Path(result["artifacts"][0]).read_text())


if __name__ == "__main__":
    unittest.main()
