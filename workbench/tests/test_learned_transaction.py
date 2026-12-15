"""Frozen learned predictor integration: cutoffs, comparisons, API and exports."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from test_workbench import TEMP,SOURCE
from sandbox.engine import world,load_core,execute,transaction_model,MODELS,TRANSFORMS
from sandbox.guided import execute_guided,preview
from sandbox.export_measurements import additional_measurements

DATA=TEMP/'data'

def spec(mode='directed',**kw):
    value=dict(dataset='ethereum_bytom',model='transaction_light',graph_mode=mode,seed=42,delta=.1,custom_code='',
               transformations=['cycle_projection','cycle_sequential','cycle_window'])
    value.update(kw);return value

class LearnedIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results={}
        for mode in ('directed','undirected'):
            request=spec(mode,concept='cycle_sequential',direction='increase',target_snapshot=None,
                         sweep=dict(models=list(MODELS)+['transaction_light'],concepts=list(TRANSFORMS),deltas=[.1,.25,.5],
                                    repeats=1,variation='transformation',sizes=[],matched=True))
            cls.results[mode]=execute_guided(request,SOURCE,DATA)

    def test_full_seven_model_eight_concept_matrix_and_fixed_checkpoint(self):
        for mode,r in self.results.items():
            self.assertFalse(r['guided']['stage_errors']);self.assertEqual(len(r['guided']['matrix']['rows']),336)
            self.assertEqual(len(r['guided']['matrix']['models']),7)
            self.assertTrue(r['meta']['future_events_excluded']);self.assertEqual(r['meta']['retained_events'],6100)
            self.assertEqual(r['learned_model']['checkpoint_sha256'],transaction_model(spec(mode)).sha256)
            self.assertEqual(r['learned_model']['queries'],42)
            json.dumps(r,allow_nan=False)

    def test_preview_and_every_model_share_pre_forecast_history(self):
        core=load_core(SOURCE)
        for mode,r in self.results.items():
            graphs,_,_,meta=world(spec(mode),core,DATA);cutoff=r['learned_model']['forecast_origin']
            self.assertTrue(all(t<cutoff for g in graphs for _,_,d in g.edges(data=True) for t,_ in d['events']))
            self.assertEqual(sum(row['transactions'] for row in r['cycle_analysis']['timeline']),6100)
            p=preview(dict(dataset='ethereum_bytom',seed=42,graph_mode=mode,transaction_history=True),core,DATA)
            values={row['model']:row['prediction'] for row in p['outputs']}
            self.assertEqual(values['transaction_light'],r['baseline'])
            base=execute(spec(mode,model='persistence_bridge',transaction_history=True,transformations=['cycle_projection']),SOURCE,DATA)
            self.assertEqual(base['baseline'],values['persistence_bridge'])

    def test_training_is_not_called_and_exports_include_validation(self):
        for mode,r in self.results.items():
            with patch('core.TransactionPredictor.fit_logistic',side_effect=AssertionError('No web training')):
                self.assertEqual(transaction_model(spec(mode)).predict(world(spec(mode),load_core(SOURCE),DATA)[0]),r['baseline'])
            stages={row['stage'] for row in additional_measurements(r)}
            self.assertTrue({'trained_protocol','model_evaluation','model_coefficients'}<=stages)

    def test_unsupported_dataset_and_earlier_target_are_rejected(self):
        from sandbox.app import validate_spec,validate_guided,Experiment,GuidedExperiment
        from fastapi import HTTPException
        with self.assertRaises(HTTPException):validate_spec(Experiment(**spec(dataset='stable')))
        with self.assertRaises(HTTPException):validate_guided(GuidedExperiment(dataset='ethereum_bytom',model='transaction_light',concept='cycle_sequential',direction='increase',delta=.1,target_snapshot=2))
