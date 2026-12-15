"""The transaction study runs through the actual User Study API and pipeline."""
import json
from pathlib import Path
import unittest
from test_guided import SOURCE, DATA
from sandbox.app import GuidedExperiment, GuidedPreview, validate_guided, scenarios
from sandbox.engine import world, load_core
from sandbox.guided import execute_guided

class GuidedCycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scenario=next(s for s in scenarios() if s['id']=='directed-transaction-cycles')

    def test_scenario_is_valid_and_all_settings_reach_the_main_run(self):
        spec=validate_guided(GuidedExperiment(**self.scenario['spec'],scenario=self.scenario['id']))
        result=execute_guided(spec,SOURCE,DATA)
        self.assertEqual(result['guided']['stage_errors'],[])
        self.assertEqual(result['spec']['graph_mode'],'directed')
        self.assertTrue(result['graph']['directed'])
        self.assertIn('cycle_analysis',result)
        self.assertEqual(set(result['cycle_analysis']['reports']),{'Projection Cycles','Sequential Cycles','Window Cycles'})
        self.assertEqual(result['guided']['structure']['view']['directed'],True)
        self.assertEqual(result['guided']['spec']['scenario'],self.scenario['id'])

    def test_preview_accepts_the_same_direction_and_cycle_settings(self):
        settings={k:v for k,v in self.scenario['spec'].items() if k in GuidedPreview.model_fields}
        settings['graph_mode']='undirected'
        spec=GuidedPreview(**settings).model_dump()
        x,_,_,_=world(spec,load_core(SOURCE),DATA)
        self.assertFalse(x[-1].is_directed())
        self.assertEqual(spec['cycle_window_days'],60)

    def test_user_study_catalogue_lists_the_ready_made_scenario(self):
        from test_guided import GuidedAPITests
        GuidedAPITests.setUpClass()
        r=GuidedAPITests.carol.get('/api/guided/catalogue')
        self.assertEqual(r.status_code,200)
        c=r.json()
        self.assertIn(self.scenario['id'],[s['id'] for s in c['scenarios']])
        self.assertIn('ethereum_bytom',[d['id'] for d in c['datasets']])
