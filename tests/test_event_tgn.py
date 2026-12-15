import json
from pathlib import Path
import time
import networkx as nx
import pytest
pytest.importorskip('torch');pytest.importorskip('torch_geometric')
from core.EventTgnModel import EventTgnModel
from core.TransactionPredictor import events_from_graphs

ROOT=Path(__file__).resolve().parents[1]


def fixture(mode):
    model=EventTgnModel(ROOT/f'workbench/fixtures/models/event_tgn_{mode}.json')
    c=model.checkpoint;g=nx.DiGraph() if mode=='directed' else nx.Graph()
    g.add_nodes_from(c['nodes']);u,v,w=c['nodes'][:3];t=c['forecast_origin']
    g.graph['time_range']=(t-100000,t)
    g.add_edge(u,v,events=[[t-50,10],[t-10,15]],weight=25)
    g.add_edge(v,w,events=[[t-20,20]],weight=20)
    return model,g


@pytest.mark.parametrize('mode',['directed','undirected'])
def test_frozen_queries_reset_future_exclusion_and_deletion(mode):
    m,g=fixture(mode);before=m.net.frozen_state();a=m.predict([g]);m.predict([g.copy()]);b=m.predict([g])
    assert a==b and 0<=a<=1
    assert m.net.frozen_state()==before
    c=m.checkpoint;u,v=c['nodes'][3:5]
    h=g.copy();h.add_edge(u,v,events=[[c['forecast_origin'],100]],weight=100)
    assert m.predict([h])==a
    h=g.copy();h.remove_edges_from(list(h.edges()))
    assert m.predict([h])!=a
    assert all(p.grad is None for p in m.net.parameters())
    assert len(m.report()['training_seeds'])==3
    assert c['training']['refit_end']==c['forecast_origin']
    assert c['training']['training_end']<c['training']['refit_end']


def test_direction_time_and_amount_sensitivity():
    m,g=fixture('directed');a=m.predict([g]);rev=g.reverse(copy=True)
    assert m.predict([rev])!=a
    h=g.copy()
    for u,v in h.edges():h[u][v]['events']=[[t-80000,w] for t,w in h[u][v]['events']]
    assert m.predict([h])!=a


def test_undirected_node_insertion_order_does_not_change_score():
    m,g=fixture('undirected');h=nx.Graph();h.add_nodes_from(reversed(list(g.nodes())));h.graph.update(g.graph)
    for u,v,d in g.edges(data=True):h.add_edge(v,u,**d)
    # Canonicalize event endpoints before replay, since undirected observations have no direction.
    assert m.predict([g])==m.predict([h])
