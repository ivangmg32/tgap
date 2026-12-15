"""Auditable intensity-holdout response evaluation, not known-truth recovery."""
import math
from collections import defaultdict


def response_evaluation(reference, sweep, reference_delta):
    fit={}
    for r in reference:
        achieved=r.get('achieved_delta')
        if r.get('valid_for_analysis') and not r.get('noop') and achieved and r.get('impact') is not None:
            fit[(r['concept'],r['direction'],r.get('delta_mode'))]=r
    tests=[];excluded=defaultdict(int)
    for r in sweep:
        if math.isclose(abs(r['requested_delta']),reference_delta,abs_tol=1e-12):continue
        base=fit.get((r['concept'],r['direction'],r.get('delta_mode')))
        if not base:excluded['no_valid_reference']+=1;continue
        achieved=r.get('achieved_delta')
        if not r.get('valid_for_analysis') or not achieved or r.get('prediction_change') is None:
            excluded['invalid_or_noop_test']+=1;continue
        expected=base['impact']*abs(achieved)
        observed=r['prediction_change']
        tests.append(dict(concept=r['concept'],direction=r['direction'],delta_mode=r.get('delta_mode'),
                          fit_requested_delta=base['requested_delta'],test_requested_delta=r['requested_delta'],
                          fit_achieved_delta=base['achieved_delta'],test_achieved_delta=achieved,
                          predicted_change=expected,observed_change=observed,error=expected-observed))
    errors=[r['error'] for r in tests]
    result=dict(available=bool(tests),method='Intensity-holdout local response: fit signed impact at the selected intensity; predict response at other intensities using their achieved concept change.',
                fit_delta=reference_delta,tests=tests,excluded=dict(excluded),
                mae=sum(abs(e) for e in errors)/len(errors) if errors else None,
                rmse=math.sqrt(sum(e*e for e in errors)/len(errors)) if errors else None,
                limitations=['Test intensities are held out from the response fit; graph, model, and transformation seed are shared.',
                             'This tests local response extrapolation, not recovery of a known true explanation or out-of-dataset generalization.',
                             'Equal achieved changes are excluded conservatively; equality of concept values does not prove that the graphs are identical.',
                             'No-op, invalid, missing, and incompatible-unit rows are excluded. Detailed-analysis budgets can limit coverage.'])
    # Repeated achieved changes with repeated outputs offer no independent test.
    independent=[r for r in tests if not (math.isclose(r['fit_achieved_delta'],r['test_achieved_delta'],rel_tol=1e-10,abs_tol=1e-12))]
    result['repeated_achieved_change_excluded']=len(tests)-len(independent)
    result['tests']=independent
    errors=[r['error'] for r in independent]
    result.update(available=bool(errors),mae=sum(abs(e) for e in errors)/len(errors) if errors else None,
                  rmse=math.sqrt(sum(e*e for e in errors)/len(errors)) if errors else None)
    return result


def threshold_sparsity(reference):
    grouped=defaultdict(lambda:defaultdict(list))
    for r in reference:
        impact=r.get('impact')
        if r.get('valid_for_analysis') and not r.get('noop') and impact is not None and math.isfinite(impact):
            unit=('rewiring_fraction' if r['concept']=='Centralization' else 'relative_property' if r.get('delta_mode')=='relative' else 'absolute:'+r['concept'])
            grouped[unit][r['concept']].append(abs(impact))
    reports=[]
    for unit,concepts in grouped.items():
        magnitudes={k:sum(v)/len(v) for k,v in concepts.items()}
        peak=max(magnitudes.values(),default=0)
        reports.append(dict(delta_mode=unit,concept_magnitudes=magnitudes,concepts=len(magnitudes),
            gummadi_curve=[dict(threshold=i/10,sparsity=sum(v<i/10 for v in magnitudes.values())/len(magnitudes)) for i in range(11)],
            curve=[dict(threshold=i/10,sparsity=sum(v/peak<=i/10 for v in magnitudes.values())/len(magnitudes)) for i in range(11)] if peak else [],
            undefined_reason=None if peak else 'All measured responses are zero; max-normalized threshold curve is undefined.'))
    return dict(gummadi_method='Gummadi-style threshold sparsity adapted to TGAP: fraction of mean absolute concept impacts strictly below each raw threshold (0, 0.1, …, 1). Thresholds retain impact units. This replaces IG/SHAP feature inputs with measured TGAP concept impacts.',
                source='https://github.com/agummadi1/Evaluating_Whitebox_XAI/blob/main/4%20Metrics/IG/d7_dnn_4m_ig.py',
                method='Mean absolute impact across valid non-noop directions per concept, grouped by achieved-change units, divided by the largest magnitude within each group. Sparsity is the fraction at or below each threshold.',
                groups=reports,note='Descriptive threshold sparsity of TGAP concept impacts, not SHAP values or a quality verdict. Concepts with incompatible intervention units are not pooled.')
