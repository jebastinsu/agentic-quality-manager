"""Adapter control-flow tests with an explicit fake browser; not browser validation."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
NODE = os.environ.get('AQM_NODE')
STUB = r'''
const fs = require('node:fs/promises');
let current = '';
const element = {
  click: async () => {}, fill: async () => {},
  waitFor: async () => {if(process.env.AQM_STUB_FAIL === '1') throw Error('synthetic missing element')},
  innerText: async () => 'Subscribed'
};
const page = {
 on: () => {}, goto: async url => {current=url; return {status:()=>200}},
 getByRole:()=>element,getByTestId:()=>element,url:()=>current,isClosed:()=>false,
 screenshot:async ({path}) => fs.writeFile(path,'synthetic screenshot placeholder')
};
const context = {setDefaultTimeout:()=>{},setDefaultNavigationTimeout:()=>{},route:async()=>{},
 routeWebSocket:async()=>{},newPage:async()=>page};
module.exports = {chromium:{launch:async()=>({newContext:async()=>context,close:async()=>{}})}};
'''


@unittest.skipUnless(NODE, 'set AQM_NODE to a Node executable')
class UiControlFlowTests(unittest.TestCase):
    def run_case(self, failing):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            package = root/'node_modules'/'playwright'
            package.mkdir(parents=True)
            (package/'index.js').write_text(STUB)
            case = json.loads((ROOT/'examples/plan.json').read_text())['cases'][0]
            payload = {'case':case,'target':{'base_url':'http://localhost:9999','build_id':'synthetic'},'evidence_dir':str(root/'evidence')}
            env = dict(os.environ, AQM_NODE_MODULES=str(root/'node_modules'), AQM_STUB_FAIL='1' if failing else '0')
            process = subprocess.run([NODE,str(ROOT/'aqm/adapters/ui.mjs')],input=json.dumps(payload),text=True,capture_output=True,env=env,timeout=10)
            self.assertEqual(process.returncode,0,process.stderr)
            result = json.loads(process.stdout)
            self.assertTrue(Path(result['artifacts'][-1]).exists())
            return result

    def test_complete_ui_assertion_returns_gate_compatible_evidence(self):
        result = self.run_case(False)
        self.assertEqual(result['status'],'passed')
        self.assertEqual([a['passed'] for a in result['assertions']],[True])

    def test_assertion_failure_is_preserved(self):
        result = self.run_case(True)
        self.assertEqual(result['status'],'failed')
        self.assertEqual([a['passed'] for a in result['assertions']],[False])


if __name__ == '__main__': unittest.main()
