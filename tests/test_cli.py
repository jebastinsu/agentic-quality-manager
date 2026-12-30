import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class CliTests(unittest.TestCase):
    def test_freeze_and_select_regression_through_cli(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            frozen = folder/'frozen.json'
            selection = folder/'selection.json'
            selected = folder/'selected.json'
            commands = [
                ['freeze','--requirements','examples/requirements.json','--cases','examples/plan.json','--out',str(frozen)],
                ['regression','--manifest','examples/regression-manifest.json','--changes','examples/changes.json','--out',str(selection)],
                ['select-plan','--catalog',str(frozen),'--selection',str(selection),'--out',str(selected)],
            ]
            for args in commands:
                process = subprocess.run([sys.executable,'-m','aqm',*args],cwd=ROOT,text=True,capture_output=True)
                self.assertEqual(process.returncode,0,process.stderr)
            self.assertEqual(len(json.loads(selected.read_text())['plan']['cases']),3)

    def test_mcp_stdio_handshake_and_tool_inventory(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = Path(temporary)/'config.json'
            config.write_text('{}')
            messages = [
                {'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-06-18','capabilities':{},'clientInfo':{'name':'test','version':'1'}}},
                {'jsonrpc':'2.0','method':'notifications/initialized'},
                {'jsonrpc':'2.0','id':2,'method':'tools/list'},
            ]
            process = subprocess.run([sys.executable,'-m','aqm.mcp_server','--config',str(config),'--evidence',temporary],cwd=ROOT,input='\n'.join(json.dumps(m) for m in messages)+'\n',text=True,capture_output=True)
            self.assertEqual(process.returncode,0,process.stderr)
            replies = [json.loads(line) for line in process.stdout.splitlines()]
            self.assertEqual(len(replies),2)
            self.assertEqual(replies[0]['result']['protocolVersion'],'2025-06-18')
            self.assertEqual(replies[1]['result']['tools'][0]['name'],'execute_functional_case')


if __name__ == '__main__': unittest.main()
