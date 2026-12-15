import itertools
import random
from copy import deepcopy
import networkx as nx
import pytest
from core.Cycles import SequentialCycleTransformation, ProjectionCycleTransformation, WindowCycleTransformation
from core.PaperCycles import sequential_count


def ring(times):
    g=nx.DiGraph()
    for i,ts in enumerate(times):g.add_edge(i,(i+1)%len(times),events=[[t,10+i] for t in ts],weight=(10+i)*len(ts))
    g.graph['time_range']=(0,30)
    return g


def brute(times):
    return sum(sum(t[i]>t[(i+1)%len(t)] for i in range(len(t)))<=1 for t in itertools.product(*times))


def test_event_count_against_cartesian_oracle():
    rng=random.Random(44)
    for length in range(2,7):
        for _ in range(30):
            times=[[rng.randrange(4) for _ in range(rng.randint(1,4))] for i in range(length)]
            assert sequential_count(ring(times),list(range(length)))[0]==brute(times)


def test_equal_times_multiplicity_legacy_is_unchanged():
    g=ring([[1,1],[1,1,1],[1]])
    old=SequentialCycleTransformation().report([g])
    new=SequentialCycleTransformation(protocol='manuscript_v3').report([g])
    assert old['panels'][0]['count']==0
    assert new['panels'][0]['count']==6
    assert new['value']==pytest.approx(6/9)
    assert ProjectionCycleTransformation(protocol='manuscript_v3').report([g])['value']==pytest.approx(1/9)


def test_non_decreasing_no_duration_limit():
    g=ring([[1],[1],[2000000]])
    assert SequentialCycleTransformation().propertyValue([g])==0
    assert SequentialCycleTransformation(protocol='manuscript_v3').report([g])['panels'][0]['count']==1


def test_closed_windows_and_active_nodes():
    g=ring([[0],[10],[10]]);g.add_node(99);g.graph['time_range']=(0,20)
    report=WindowCycleTransformation(protocol='manuscript_v3',window_seconds=10,stride_seconds=10).report([g])
    p=report['panels'][0]
    assert p['count']==1 and p['nodes']==3 and p['events']==3
    assert p['normalized']==pytest.approx(1/6)


def test_intervention_determinism_neutral_and_budget():
    g=ring([[1],[2],[3]]);before=deepcopy(g)
    t=ProjectionCycleTransformation(protocol='manuscript_v3',paper_budget=4)
    neutral=t.transform([g],0)[0]
    assert nx.utils.graphs_equal(neutral,g)
    output=t.transform([g],.5)
    assert output[0].graph['paper_intervention']['requested']==2
    assert output[0].graph['paper_intervention']['applied']==2
    assert nx.utils.graphs_equal(output[0],t.transform([g],.5)[0])
    assert nx.utils.graphs_equal(g,before)


def test_window_removal_preserves_events_outside_window():
    g=ring([[1,25],[2,26],[3,27]])
    t=WindowCycleTransformation(protocol='manuscript_v3',paper_budget=1,window_seconds=10,stride_seconds=30)
    changed=t.transform([g],-.5)[0]
    assert sum(len(d['events']) for _,_,d in changed.edges(data=True))==5
    assert {e[0] for _,_,d in changed.edges(data=True) for e in d['events'] if e[0]>20}=={25,26,27}


def test_work_budget_exposes_truncation():
    assert sequential_count(ring([[1],[2]]),[0,1],operation_limit=1)==(0,True)


def test_window_synthetic_events_do_not_extend_observation_or_future_history():
    g=ring([[1],[2],[3]]);g.graph['time_range']=(0,5)
    t=WindowCycleTransformation(protocol='manuscript_v3',window_seconds=20,stride_seconds=2,paper_budget=2)
    out=t.transform([g],.5)
    assert all(0<=e[0]<5 for h in out for _,_,d in h.edges(data=True) for e in d['events'])
    assert all(g.graph['time_range']==h.graph['time_range'] for h in out)


def test_undirected_max_length_two_saturates_safely():
    g=ring([[1],[2],[3]]).to_undirected()
    t=ProjectionCycleTransformation(protocol='manuscript_v3',max_length=2)
    assert t.propertyValue([g])==0
    assert t.propertyValue(t.transform([g],.5))==0
