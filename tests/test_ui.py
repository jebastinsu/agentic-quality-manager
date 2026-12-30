"""UI protocol checks and opt-in real Chromium tests.

AQM_UI_INTEGRATION=1 enables browser execution against a local fixture server.
"""
import copy
import http.server
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
NODE = os.environ.get('AQM_NODE', shutil.which('node') or '')


def request(evidence, base='http://127.0.0.1:8765', bug=False):
    return {
        'case': {'id': 'UI-SUBSCRIBE', 'requirement_ids': ['REQ-SUBSCRIBE'], 'kind': 'ui',
                 'platform': 'chromium', 'steps': [
                     {'op': 'goto', 'path': '/ui_fixture.html' + ('?bug=1' if bug else '')},
                     {'op': 'fill', 'locator': {'role': 'textbox', 'name': 'Email'}, 'value': 'jd@example.test'},
                     {'op': 'click', 'locator': {'role': 'button', 'name': 'Subscribe'}},
                     {'op': 'expect_text', 'locator': {'test_id': 'result'}, 'text': 'Subscribed'},
                     {'op': 'screenshot'},
                 ]},
        'target': {'base_url': base, 'build_id': 'fixture-defective' if bug else 'fixture-good'},
        'evidence_dir': evidence,
    }


@unittest.skipUnless(NODE, 'set AQM_NODE to a Node.js executable')
class UiProtocolTests(unittest.TestCase):
    def invoke(self, payload):
        run = subprocess.run([NODE, str(ROOT / 'aqm/adapters/ui.mjs')], input=json.dumps(payload),
                             text=True, capture_output=True, timeout=45)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def test_unknown_operation_fails_before_browser(self):
        with tempfile.TemporaryDirectory() as folder:
            payload = request(folder)
            payload['case']['steps'].append({'op': 'evaluate', 'script': 'true'})
            result = self.invoke(payload)
            self.assertEqual(result['status'], 'error')
            self.assertIn('unsupported operation', result['error'])

    def test_missing_assertions_cannot_pass(self):
        with tempfile.TemporaryDirectory() as folder:
            payload = request(folder)
            payload['case']['steps'] = payload['case']['steps'][:3]
            self.assertEqual(self.invoke(payload)['status'], 'error')

    def test_external_navigation_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            payload = request(folder)
            payload['case']['steps'][0]['path'] = '//example.com/'
            self.assertEqual(self.invoke(payload)['status'], 'error')

    def test_unknown_step_field_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            payload = request(folder)
            payload['case']['steps'][-2]['ignore_failure'] = True
            self.assertEqual(self.invoke(payload)['status'], 'error')

    def test_unsupported_platform_is_error(self):
        with tempfile.TemporaryDirectory() as folder:
            payload = request(folder)
            payload['case']['platform'] = 'ios'
            self.assertEqual(self.invoke(payload)['status'], 'error')

    @unittest.skipUnless(os.environ.get('AQM_UI_INTEGRATION') == '1', 'opt-in browser integration')
    def test_real_browser_pass_and_bug_detection(self):
        class Handler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(ROOT / 'examples'), **kwargs)

            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f'http://127.0.0.1:{server.server_port}'
            with tempfile.TemporaryDirectory() as folder:
                passing = self.invoke(request(str(Path(folder) / 'good'), base))
                self.assertEqual(passing['status'], 'passed', passing)
                self.assertTrue(passing['assertions'])
                defective = self.invoke(request(str(Path(folder) / 'bug'), base, bug=True))
                self.assertEqual(defective['status'], 'failed', defective)
                self.assertTrue(any(path.endswith('failure.png') for path in defective['artifacts']))
                self.assertEqual(defective['assertions'][0]['status'], 'failed')
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


if __name__ == '__main__':
    unittest.main()
