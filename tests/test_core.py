import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from aqm.core import ContractError, evaluate, freeze, read_json, verify_frozen
from aqm.execution import run_plan
from aqm.planning import planner_request
from aqm.regression import select_regressions
from aqm.mcp_server import Server

ROOT = Path(__file__).resolve().parents[1]


class QualityTests(unittest.TestCase):
    def setUp(self):
        self.packet = read_json(ROOT / 'examples/requirements.json')
        self.plan = read_json(ROOT / 'examples/plan.json')
        self.frozen = freeze(self.packet, self.plan)
        self.change = read_json(ROOT / 'examples/change.json')
        self.run = {'plan_digest': self.frozen['plan_digest'], 'build_id': 'head-abc', 'results': []}
        for case in self.plan['cases']:
            count = len(case['assertions']) if case['kind'] == 'backend' else 1
            self.run['results'].append({'case_id':case['id'], 'platform':case['platform'], 'status':'passed', 'assertions':[{'passed':True} for _ in range(count)]})
        self.review = {'plan_digest':self.frozen['plan_digest'],'build_id':'head-abc','functional_only':True,
                       'assessments':[{'requirement_id':r['id'],'status':'supported','evidence':'Explicit synthetic test evidence'} for r in self.packet['requirements']]}

    def gate(self):
        return evaluate(self.frozen, self.run, self.review, self.change)

    def test_complete_evidence_is_shadow_allow(self):
        result = self.gate()
        self.assertEqual(result['decision'], 'ALLOW')
        self.assertFalse(result['deployment_authorized'])
        self.assertEqual(result['coverage']['verified_percent'], 100)

    def test_failure_overrides_high_coverage(self):
        self.run['results'][1]['status'] = 'failed'
        self.assertEqual(self.gate()['decision'], 'BLOCK')

    def test_error_requires_review(self):
        self.run['results'][1]['status'] = 'error'
        self.assertEqual(self.gate()['decision'], 'REVIEW_REQUIRED')

    def test_missing_platform_obligation_cannot_pass(self):
        self.plan['cases'].pop()
        self.frozen = freeze(self.packet, self.plan)
        self.run['plan_digest'] = self.frozen['plan_digest']
        self.review['plan_digest'] = self.frozen['plan_digest']
        self.run['results'].pop()
        result = self.gate()
        self.assertEqual(result['decision'], 'REVIEW_REQUIRED')
        self.assertEqual(result['coverage_gaps'], [{'requirement_id':'ORDER-2','platform':'http'}])

    def test_missing_case_results_require_review(self):
        self.run['results'].pop()
        self.assertEqual(self.gate()['decision'], 'REVIEW_REQUIRED')

    def test_false_pass_without_assertions_requires_review(self):
        self.run['results'][0]['assertions'] = []
        self.assertEqual(self.gate()['decision'], 'REVIEW_REQUIRED')
        self.assertLess(self.gate()['coverage']['verified_percent'], 100)

    def test_partially_executed_assertions_cannot_pass(self):
        self.run['results'][1]['assertions'].pop()
        self.assertEqual(self.gate()['decision'], 'REVIEW_REQUIRED')

    def test_stale_build_review_requires_review(self):
        self.review['build_id'] = 'older'
        self.assertEqual(self.gate()['decision'], 'REVIEW_REQUIRED')

    def test_stale_plan_execution_is_rejected(self):
        self.run['plan_digest'] = 'wrong'
        with self.assertRaises(ContractError): self.gate()

    def test_freeze_detects_tampering(self):
        self.frozen['plan']['cases'][0]['steps'][-1]['text'] = 'Changed expected result'
        with self.assertRaises(ContractError): verify_frozen(self.frozen)

    def test_code_fields_rejected_before_planning(self):
        self.packet['diff'] = 'SOURCE-CODE-MARKER'
        with self.assertRaises(ContractError): planner_request(self.packet)

    def test_planner_has_no_workspace_or_code_context(self):
        request = planner_request(self.packet)
        self.assertEqual(set(request), {'stage','instructions','requirements_packet','packet_digest','adapter_contracts'})

    def test_unknown_requirement_is_rejected(self):
        self.plan['cases'][0]['requirement_ids'] = ['UNKNOWN']
        with self.assertRaises(ContractError): freeze(self.packet,self.plan)

    def test_unresolved_requirement_requires_review(self):
        self.plan['unresolved_questions'] = ['What happens when payment fails?']
        self.frozen = freeze(self.packet,self.plan)
        self.run['plan_digest'] = self.review['plan_digest'] = self.frozen['plan_digest']
        self.assertEqual(self.gate()['decision'],'REVIEW_REQUIRED')

    def test_high_risk_needs_human_review(self):
        self.change['security_sensitive'] = True
        self.assertEqual(self.gate()['decision'],'REVIEW_REQUIRED')

    def test_unknown_impact_needs_review(self):
        self.change['impact_complete'] = False
        self.assertEqual(self.gate()['decision'],'REVIEW_REQUIRED')

    def test_duplicate_result_is_rejected(self):
        self.run['results'].append(copy.deepcopy(self.run['results'][0]))
        with self.assertRaises(ContractError): self.gate()

    def test_review_gap_blocks(self):
        self.review['assessments'][0]['status'] = 'gap'
        self.assertEqual(self.gate()['decision'],'BLOCK')

    def test_cross_repo_regression_preserves_baseline(self):
        manifest = read_json(ROOT/'examples/regression-manifest.json')
        result = select_regressions(manifest, {'backend':['service/orders/handler.py']})
        self.assertEqual(result['selected_case_ids'],['order-valid','order-zero','subscribe'])
        self.assertEqual(result['affected_components'],['checkout','orders'])

    def test_unmapped_change_marks_impact_incomplete(self):
        result = select_regressions(read_json(ROOT/'examples/regression-manifest.json'), {'backend':['unknown.py']})
        self.assertFalse(result['impact_complete'])
        self.assertIn('order-valid',result['selected_case_ids'])

    def test_workers_persist_case_results_and_refuse_run_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp)/'run'
            by_id = {r['case_id']:r for r in self.run['results']}
            with patch('aqm.execution.execute_case',side_effect=lambda case,target,evidence: by_id[case['id']]):
                result = run_plan(self.frozen,{'http':'http://localhost:1','chromium':'http://localhost:2'},'head-abc',out)
            self.assertEqual(len(result['results']),3)
            self.assertTrue((out/'run.json').exists())
            with self.assertRaises(FileExistsError): run_plan(self.frozen,{'http':'http://localhost:1','chromium':'http://localhost:2'},'head-abc',out)

    def test_mcp_rejects_unconfigured_target(self):
        server = Server({},'/tmp/aqm-unused')
        server.dispatch({'jsonrpc':'2.0','method':'notifications/initialized'})
        response = server.dispatch({'jsonrpc':'2.0','id':2,'method':'tools/call','params':{'name':'execute_functional_case','arguments':{'target_id':'prod','case':{}}}})
        self.assertIn('error',response)


if __name__ == '__main__': unittest.main()
