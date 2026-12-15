"""Independent checks for directional tables and complete transaction exports."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
import networkx as nx
from core import Partition
from sandbox.engine import execute
from sandbox.graph_views import community_flow_comparison
from sandbox.export_measurements import additional_measurements

ROOT=Path(__file__).resolve().parents[2]

class CommunityFlowTests(unittest.TestCase):
    def test_directed_reversals_are_separate_cells(self):
        comm=Partition([{0,1},{2,3}])
        a=nx.DiGraph([(0,2),(1,3),(2,0),(0,1)])
        b=a.copy();b.remove_edge(0,2);b.add_edge(3,1)
        rows={(r['source'],r['target']):r for r in community_flow_comparison(a,b,comm)}
        self.assertEqual((rows[0,1]['before'],rows[0,1]['after']),(2,1))
        self.assertEqual((rows[1,0]['before'],rows[1,0]['after']),(1,2))
        self.assertEqual(sum(r['before'] for r in rows.values()),a.number_of_edges())

    def test_undirected_counts_mirror_without_doubling_internal_edges(self):
        comm=Partition([{0,1},{2,3}]);g=nx.Graph([(0,1),(1,2)])
        rows={(r['source'],r['target']):r['before'] for r in community_flow_comparison(g,g,comm)}
        self.assertEqual(rows,{(0,0):1,(0,1):1,(1,0):1})

class TransactionExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();data=Path(cls.temp.name)
        shutil.copytree(ROOT/'workbench/fixtures',data/'datasets')
        cls.result=execute(dict(dataset='ethereum_bytom',model='trend_clustering',transformations=['cycle_sequential'],
            delta=.25,seed=42,custom_code='',graph_mode='directed'),ROOT,data)

    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()

    def test_every_live_measurement_family_is_exported(self):
        rows=additional_measurements(self.result)
        stages={r['stage'] for r in rows}
        self.assertTrue({'cycle_summary','cycle_panel','cycle_witness','cycle_length','cycle_intervention',
            'cycle_counterfactual_panel','cycle_timeline','account_flows','node_occlusion','edge_occlusion',
            'edge_time_occlusion','original_trajectory','transformed_trajectory'} <= stages)
        self.assertEqual(sum(r.get('transactions') or 0 for r in rows if r['stage']=='cycle_timeline'),9796)
        self.assertTrue(all(isinstance(r['incoming_amount'],str) for r in rows if r['stage']=='account_flows'))
        coverage=[r['observed_fraction'] for r in rows if r['stage']=='cycle_panel' and r['observed_fraction'] is not None]
        self.assertTrue(coverage)
        self.assertTrue(all(0 <= fraction <= 1 for fraction in coverage))
        self.assertTrue(any(fraction < 1 for fraction in coverage))

    def test_counterfactual_windows_align_with_original_and_history_is_measured(self):
        a=self.result['cycle_analysis'];before=[p['time_range'] for p in a['reports']['Window Cycles']['panels']]
        for effect in a['effects']:
            self.assertEqual(before,[p['time_range'] for p in effect['cycle_metrics']['Window Cycles']['after_panels']])
        for snapshot,window in zip(self.result['trajectory'],a['timeline']):
            self.assertEqual(snapshot['projection_cycles'],window['cycles'])
            self.assertIn('sequential_cycles',snapshot)
        json.dumps(self.result,allow_nan=False)

    def test_old_saved_runs_without_added_fields_still_export(self):
        self.assertEqual(additional_measurements({'rows':[]}),[])

class CachedMeasurementTests(unittest.TestCase):
    def test_only_immutable_run_inputs_and_cached_outputs_are_memoized(self):
        from sandbox.guided import CachedTransformation
        class Counting:
            name='Counting';calls=0
            def propertyValue(self,x):self.calls+=1;return sum(g.number_of_edges() for g in x)
            def transform(self,x,delta):return [g.copy() for g in x]
        inner=Counting();baseline=[nx.path_graph(3)]
        cached=CachedTransformation(inner,{},baseline)
        self.assertEqual(cached.propertyValue(baseline),2)
        self.assertEqual(cached.propertyValue(baseline),2)
        self.assertEqual(inner.calls,1)
        changed=cached.transform(baseline,.1)
        self.assertIs(changed,cached.transform(baseline,.1))
        self.assertEqual(cached.propertyValue(changed),2)
        self.assertEqual(cached.propertyValue(changed),2)
        self.assertEqual(inner.calls,2)
        other=[nx.path_graph(3)];cached.propertyValue(other)
        other[0].add_edge(0,2)
        self.assertEqual(cached.propertyValue(other),3)


class StructuralCohesionTests(unittest.TestCase):
    def test_large_transaction_amounts_do_not_change_topological_cohesion(self):
        import math
        from core import CohesionMetric
        from sandbox.guided import ExactCohesion
        # A four-node path has a known Fiedler value 2 - sqrt(2).
        for directed in (False,True):
            graph=nx.path_graph(4,create_using=nx.DiGraph if directed else nx.Graph)
            for i,(_,_,attrs) in enumerate(graph.edges(data=True)):
                attrs.update(weight=10**30*(i+1),events=[[i,10**30*(i+1)]])
            original=json.dumps(nx.node_link_data(graph),sort_keys=True)
            for metric in (ExactCohesion(),CohesionMetric()):
                self.assertAlmostEqual(metric.measure(graph),2-math.sqrt(2),places=10)
            self.assertEqual(json.dumps(nx.node_link_data(graph),sort_keys=True),original)
            graph.add_node('isolated')
            self.assertEqual(ExactCohesion().measure(graph),0)
            self.assertEqual(CohesionMetric().measure(graph),0)
