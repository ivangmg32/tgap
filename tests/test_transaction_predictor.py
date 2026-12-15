"""Independent temporal, direction, leakage and frozen-query checks."""
import importlib.util
import json
from pathlib import Path
import unittest
import numpy as np
import networkx as nx
from core.TransactionPredictor import features,fit_logistic,probabilities,metrics,TransactionPredictor,FEATURES
ROOT=Path(__file__).resolve().parents[1]

class TemporalFeaturesTests(unittest.TestCase):
    def test_order_changes_only_temporal_path_feature(self):
        chronological=[(0,1,100,10),(1,2,200,20)]
        reversed_times=[(0,1,200,10),(1,2,100,20)]
        a=features(chronological,[(2,0)],3,300);b=features(reversed_times,[(2,0)],3,300)
        self.assertAlmostEqual(a[0,10],np.log(2));self.assertAlmostEqual(b[0,10],np.log(2))
        self.assertAlmostEqual(a[0,12],np.log(2));self.assertEqual(b[0,12],0)
        self.assertEqual(features(chronological,[(0,2)],3,300)[0,10],0)

    def test_ties_future_and_old_paths_are_not_time_respecting(self):
        self.assertEqual(features([(0,1,100,1),(1,2,100,1)],[(2,0)],3,300)[0,12],0)
        self.assertEqual(features([(0,1,100,1),(1,2,300,1)],[(2,0)],3,300)[0,10],0)
        self.assertEqual(features([(0,1,100,1),(1,2,200,1)],[(2,0)],3,100000)[0,12],0)

    def test_undirected_features_are_symmetric_and_three_step_paths_are_simple(self):
        events=[(0,1,100,1),(1,2,110,1),(2,3,120,1)]
        x=features(events,[(3,0),(0,3)],4,200,False)
        np.testing.assert_array_equal(x[0],x[1]);self.assertAlmostEqual(x[0,11],np.log(2))
        self.assertEqual(features([(0,1,100,1),(1,0,110,1)],[(1,0)],2,200)[0,11],0)

    def test_logistic_training_is_deterministic_and_learns_a_separable_signal(self):
        x=np.array([[-3],[-2],[-1],[1],[2],[3]],dtype=float);y=np.array([0,0,0,1,1,1])
        a=fit_logistic(x,y);self.assertEqual(a,fit_logistic(x,y))
        p=probabilities(x,np.array(a['coefficients']),a['intercept'],np.array(a['mean']),np.array(a['scale']))
        self.assertEqual(metrics(y,p)['roc_auc'],1);self.assertEqual(metrics(y,p)['average_precision'],1)
        tied=metrics([0,1,0,1],[.5]*4);self.assertEqual(tied['roc_auc'],.5);self.assertEqual(tied['average_precision'],.5)

class CheckpointTests(unittest.TestCase):
    def test_frozen_queries_future_invariance_and_real_timestamps(self):
        checkpoint=ROOT/'workbench/fixtures/models/transaction_predictor_directed.json';model=TransactionPredictor(checkpoint)
        f=json.loads((ROOT/'workbench/fixtures/ethereum_bytom.json').read_text());graphs=[]
        for edges,span in zip(f['snapshots'],f['time_ranges']):
            g=nx.DiGraph();g.add_nodes_from(f['nodes']);g.add_edges_from(edges);g.graph['time_range']=span;graphs.append(g)
        score=model.predict(graphs);queries=json.dumps(model.pairs);state=model.sha256
        changed=[g.copy() for g in graphs]
        # Append an enormous future event: it must have no access to the predictor.
        u,v=next(iter(nx.non_edges(changed[-1])))
        changed[-1].add_edge(u,v,events=[[model.cutoff+1,10**40]],weight=10**40)
        self.assertEqual(score,model.predict(changed))
        self.assertEqual(score,model.predict(graphs));self.assertEqual(queries,json.dumps(model.pairs));self.assertEqual(state,model.sha256)
        c=model.checkpoint;self.assertLess(c['training']['training_end'],c['training']['refit_end']);self.assertEqual(c['training']['refit_end'],c['forecast_origin'])
        self.assertTrue(all(w['start']>=c['forecast_origin'] for w in c['evaluation']['per_window']))
        json.dumps(model.report(),allow_nan=False)

    def test_checkpoint_training_reproduces_weights_and_evaluation(self):
        spec=importlib.util.spec_from_file_location('train_light',ROOT/'workbench/scripts/train_transaction_predictor.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        for mode in ('directed','undirected'):
            fresh=module.train(ROOT/'realdata/datasets/ethereum_bytom.txt',mode=='directed')
            saved=json.loads((ROOT/f'workbench/fixtures/models/transaction_predictor_{mode}.json').read_text())
            fresh=json.loads(json.dumps(fresh))
            for key in ('coefficients','mean','scale'):
                np.testing.assert_allclose(saved[key],fresh[key],rtol=1e-10,atol=1e-10)
            self.assertAlmostEqual(saved['intercept'],fresh['intercept'],places=9)
            for key in ('version','directed','nodes','features','source_sha256','forecast_origin','forecast_end','query_pairs','training'):
                self.assertEqual(saved[key],fresh[key])
            for key in ('roc_auc','average_precision'):
                self.assertAlmostEqual(saved['evaluation']['test'][key],fresh['evaluation']['test'][key],places=9)
            self.assertEqual(fresh['evaluation']['test']['n'],502)
            self.assertEqual(fresh['features'],list(FEATURES))
