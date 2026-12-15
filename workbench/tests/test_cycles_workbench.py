"""Direction and temporal data integration regression checks."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
import shutil
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sandbox.engine import world,load_core,execute,catalogue,generated_program

ROOT=Path(__file__).resolve().parents[2]

class DirectedWorkbenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.data=Path(cls.temp.name)
        shutil.copytree(ROOT/'workbench/fixtures',cls.data/'datasets')
        cls.core=load_core(ROOT)

    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()

    def test_fixture_preserves_all_events_and_direction(self):
        graphs,_,_,meta=world(dict(dataset='ethereum_bytom',seed=42),self.core,self.data)
        self.assertTrue(all(g.is_directed() for g in graphs))
        self.assertEqual(len(graphs[0]),100)
        events=[e for g in graphs for _,_,d in g.edges(data=True) for e in d['events']]
        self.assertEqual(len(events),9796)
        self.assertFalse(meta['ground_truth_available'])
        for g in graphs:
            for _,_,d in g.edges(data=True):self.assertEqual(d['weight'],sum(e[1] for e in d['events']))

    def test_undirected_projection_retains_transaction_volume(self):
        x,_,_,_=world(dict(dataset='ethereum_bytom',seed=42,graph_mode='undirected'),self.core,self.data)
        self.assertTrue(all(not g.is_directed() for g in x))
        self.assertEqual(sum(len(d['events']) for g in x for _,_,d in g.edges(data=True)),9796)

    def test_legacy_fixture_stays_undirected_by_default(self):
        x,_,_,_=world(dict(dataset='bitcoin_alpha',seed=42),self.core,self.data)
        self.assertTrue(all(not g.is_directed() for g in x))
        y,_,_,meta=world(dict(dataset='bitcoin_alpha',seed=42,graph_mode='directed'),self.core,self.data)
        self.assertTrue(all(g.is_directed() for g in y))
        self.assertIn('unavailable',meta['direction_provenance'])

    def test_catalogue_and_live_outputs(self):
        self.assertIn('ethereum_bytom',[d['id'] for d in catalogue(self.data)['datasets']])
        spec=dict(dataset='ethereum_bytom',model='trend_clustering',transformations=['cycle_projection','cycle_sequential','cycle_window'],delta=.25,seed=42,custom_code='',graph_mode='directed')
        result=execute(spec,ROOT,self.data)
        self.assertTrue(result['graph']['directed'])
        self.assertEqual(len(result['rows']),6)
        self.assertTrue(all(row['valid_for_analysis'] for row in result['rows']))
        self.assertTrue(result['cycle_analysis']['reports']['Sequential Cycles']['panels'][0]['witnesses'])
        self.assertEqual(len(result['cycle_analysis']['effects']),6)
        compile(generated_program(spec),'<generated>','exec')
        json.dumps(result,allow_nan=False)

    def test_nonfinancial_graphs_do_not_invent_transaction_amounts(self):
        from sandbox.cycle_analysis import cycle_analysis
        spec=dict(dataset='stable',seed=42,graph_mode='directed')
        x,comm,_,_=world(spec,self.core,self.data)
        result=cycle_analysis(self.core,x,comm,[],{},[],spec)
        self.assertFalse(result['financial_events_available'])
        self.assertTrue(all(r['amount'] is None and r['transactions'] is None for r in result['timeline']))
        self.assertTrue(all(r['incoming_amount'] is None and r['outgoing_amount'] is None for r in result['accounts']))
