import pytest
from sandbox.paper_evaluation import response_evaluation,threshold_sparsity


def row(achieved,impact=2,concept='A',valid=True):
    return dict(concept=concept,direction='increase',delta_mode='relative',requested_delta=achieved,
                achieved_delta=achieved,impact=impact,prediction_change=impact*achieved,valid_for_analysis=valid,noop=not achieved)


def test_exact_linear_response_and_non_linear_error():
    ref=[row(.1)]
    result=response_evaluation(ref,[row(.2),row(.3)],.1)
    assert result['available'] and result['rmse']==0
    assert len(result['tests'])==2
    result=response_evaluation(ref,[row(.2,4)],.1)
    assert result['mae']==pytest.approx(.4)


def test_excludes_repeats_invalid_and_zero():
    r=row(.2);r['achieved_delta']=.1;r['prediction_change']=.2
    result=response_evaluation([row(.1)],[r,row(.3,valid=False),row(0)],.1)
    assert not result['available'] and result['mae'] is None
    assert result['repeated_achieved_change_excluded']==1
    assert result['excluded']['invalid_or_noop_test']==2


def test_units_and_non_noop_concept_aggregation():
    other=row(.1,4,concept='B');other['delta_mode']='absolute'
    r=threshold_sparsity([row(.1),row(.2,0),other,row(0,concept='noop'),row(.1,valid=False,concept='invalid')])
    assert len(r['groups'])==2
    assert r['groups'][0]['concepts']==1
    assert r['groups'][0]['concept_magnitudes']['A']==1
    assert r['groups'][0]['curve'][-1]['sparsity']==1
    assert threshold_sparsity([row(.1,0)])['groups'][0]['curve']==[]


def test_gummadi_raw_threshold_strict_boundary_and_zero():
    g=threshold_sparsity([row(.1,0,concept='zero'),row(.1,.2,concept='boundary')])['groups'][0]
    assert g['gummadi_curve'][0]['sparsity']==0
    assert g['gummadi_curve'][1]['sparsity']==.5
    assert g['gummadi_curve'][2]['sparsity']==.5
    assert g['gummadi_curve'][3]['sparsity']==1


def test_rewiring_mechanism_and_absolute_concepts_are_not_pooled():
    a=row(.1,2,concept='Centralization');b=row(.1,2,concept='Density')
    c=row(.1,2,concept='Sequential Cycles');c['delta_mode']='absolute'
    d=row(.1,2,concept='Bridge Trend');d['delta_mode']='absolute'
    report=threshold_sparsity([a,b,c,d])
    assert len(report['groups'])==4
