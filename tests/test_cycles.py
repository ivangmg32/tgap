import copy
import unittest
import networkx as nx
from core.Cycles import (enumerate_cycles, ProjectionCycleTransformation,
                         SequentialCycleTransformation, WindowCycleTransformation)
from core import graphDifference, DegreeCentralizationMetric


class CycleTests(unittest.TestCase):
    def triangle(self,times=(1,2,3)):
        g=nx.DiGraph()
        for (u,v),t in zip([(0,1),(1,2),(2,0)],times):g.add_edge(u,v,events=[[t,10]],weight=10)
        return g

    def test_directed_rotations_reversals_and_reciprocal_pairs(self):
        g=self.triangle();self.assertEqual(len(enumerate_cycles(g)[0]),1)
        g.add_edges_from([(1,0),(2,1),(0,2)])
        self.assertEqual(len(enumerate_cycles(g)[0]),5)
        self.assertEqual(len(enumerate_cycles(g.to_undirected())[0]),1)

    def test_temporal_witness_rejects_noncausal_and_equal_times(self):
        metric=SequentialCycleTransformation(max_span=10)
        self.assertEqual(metric.report(self.triangle())['panels'][0]['count'],1)
        self.assertEqual(metric.report(self.triangle((1,3,2)))['panels'][0]['count'],0)
        self.assertEqual(metric.report(self.triangle((1,1,1)))['panels'][0]['count'],0)
        self.assertEqual(SequentialCycleTransformation(max_span=1).propertyValue(self.triangle()),0)

    def test_repeated_events_find_feasible_assignment(self):
        g=self.triangle((10,2,3));g[0][1]['events'].append([1,20])
        self.assertEqual(SequentialCycleTransformation(max_span=4).report(g)['panels'][0]['count'],1)

    def test_directed_difference_keeps_reversal(self):
        a=nx.DiGraph([(0,1)]);b=nx.DiGraph([(1,0)])
        d=graphDifference(a,b);self.assertEqual(d['removed'],[(0,1)]);self.assertEqual(d['added'],[(1,0)])

    def test_search_budget_is_explicit(self):
        _,cut,_=enumerate_cycles(nx.complete_graph(12,create_using=nx.DiGraph),limit=3)
        self.assertTrue(cut)

    def test_overlapping_windows(self):
        g=self.triangle((4,5,6))
        r=WindowCycleTransformation(window_seconds=5,stride_seconds=2).report(g)
        self.assertEqual([p['count'] for p in r['panels']],[1,0])
        self.assertEqual(r['panels'][0]['time_range'],(4,9))

    def test_transform_is_deterministic_signed_and_nonmutating(self):
        for cls in (ProjectionCycleTransformation,SequentialCycleTransformation,WindowCycleTransformation):
            x=[self.triangle()];before=copy.deepcopy(x[0].edges(data=True))
            t=cls(max_span=100)
            down=t.transform(x,-.5)
            self.assertLess(t.propertyValue(down),t.propertyValue(x))
            up=t.transform(x,.5)
            self.assertGreater(t.propertyValue(up),t.propertyValue(x))
            self.assertEqual(list(up[0].edges(data=True)),list(t.transform(x,.5)[0].edges(data=True)))
            self.assertEqual(list(x[0].edges(data=True)),list(before))
            self.assertEqual(set(up[0]),set(x[0]))

    def test_total_directed_centralization_is_normalized(self):
        g=nx.DiGraph();g.add_edges_from((0,i) for i in range(1,5));g.add_edges_from((i,0) for i in range(1,5))
        self.assertEqual(DegreeCentralizationMetric().measure(g),1)

class CycleAuditTests(unittest.TestCase):
    def test_enumerator_matches_independent_networkx_counts(self):
        for directed in (False,True):
            for seed in range(20):
                g=nx.gnp_random_graph(6,.4,seed=seed,directed=directed)
                actual,truncated,_=enumerate_cycles(g,max_length=4)
                expected=list(nx.simple_cycles(g,length_bound=4))
                self.assertFalse(truncated)
                self.assertEqual(len(actual),len(expected),(directed,seed))

    def test_undirected_sequential_cycle_checks_reverse_traversal(self):
        g=nx.Graph()
        for u,v,t in [(0,1,1),(1,2,4),(2,3,3),(3,0,2)]:g.add_edge(u,v,events=[[t,1]])
        report=SequentialCycleTransformation(max_span=10).report(g)
        self.assertEqual(report['panels'][0]['count'],1)
        witness=report['panels'][0]['witnesses'][0]
        self.assertEqual(witness['timestamps'],[1,2,3,4])

    def test_sliding_grid_stays_fixed_after_removing_earliest_events(self):
        g=nx.DiGraph()
        for u,v,t in [(0,1,2),(1,2,1),(2,0,3),(0,3,10),(3,2,11)]:g.add_edge(u,v,events=[[t,1]],weight=1)
        t=WindowCycleTransformation(window_seconds=5,stride_seconds=2)
        before=t.report(g)
        out=t.transform([g],-1)[0]
        after=t.report(out)
        self.assertEqual([p['time_range'] for p in before['panels']], [p['time_range'] for p in after['panels']])
        self.assertEqual(before['observation_range'],after['observation_range'])
        self.assertLess(after['value'],before['value'])
        self.assertNotIn('_cycle_window_range',g.graph)
        self.assertNotIn(1,[e[0] for _,_,d in out.edges(data=True) for e in d['events']])

    def test_all_events_can_be_removed_without_losing_the_grid(self):
        g=nx.DiGraph();g.add_nodes_from(range(3));g.graph['time_range']=(0,12)
        for u,v,t in [(0,1,1),(1,2,2),(2,0,3)]:g.add_edge(u,v,events=[[t,1]])
        metric=WindowCycleTransformation(window_seconds=4,stride_seconds=3)
        before=metric.report(g)
        empty=g.copy();empty.remove_edges_from(list(empty.edges()))
        after=metric.report(empty)
        self.assertEqual([p['time_range'] for p in before['panels']],[p['time_range'] for p in after['panels']])
        self.assertEqual(after['value'],0)

    def test_no_timestamp_inputs_keep_snapshot_semantics(self):
        g=nx.DiGraph([(0,1),(1,2)])
        metric=WindowCycleTransformation()
        out=metric.transform([g,g.copy()],.1)
        self.assertEqual(metric.report(out)['window_basis'],'snapshots')
        self.assertEqual(len(metric.report(out)['panels']),2)

    def test_window_limit_is_not_labelled_a_global_lower_bound(self):
        g=nx.DiGraph();g.add_edge(0,1,events=[[0,1],[100,1]])
        report=WindowCycleTransformation(window_seconds=2,stride_seconds=1).report(g)
        self.assertTrue(report['window_truncated'])
        self.assertTrue(report['truncated'])
        self.assertFalse(report['value_is_lower_bound'])

    def test_invalid_durations_and_empty_inputs_fail_clearly(self):
        for kwargs in ({'window_seconds':0},{'stride_seconds':0},{'max_span':0},{'max_length':1}):
            with self.assertRaises(ValueError):WindowCycleTransformation(**kwargs)
        with self.assertRaises(ValueError):WindowCycleTransformation().report([])

    def test_node_named_ring_is_a_regular_node(self):
        g=nx.DiGraph();g.add_nodes_from(['ring','a','b','c']);g.add_edges_from([('a','ring'),('ring','b')])
        metric=ProjectionCycleTransformation()
        out=metric.transform([g],.1)
        self.assertEqual(set(out[0]),set(g))
        self.assertGreater(metric.propertyValue(out),metric.propertyValue([g]))

    def test_synthetic_events_do_not_extend_the_observed_interval(self):
        g=nx.DiGraph();g.add_nodes_from(range(4));g.add_edge(0,1,events=[[1,1]],weight=1)
        metric=WindowCycleTransformation(window_seconds=5,stride_seconds=2)
        out=metric.transform([g],.1)
        from core.Cycles import observation_range
        lo,hi=observation_range([g])
        for h in out:
            for _,_,d in h.edges(data=True):
                for t,_ in d.get('events',[]):self.assertTrue(lo <= t < hi)

    def test_sequential_witness_matches_brute_force_event_assignments(self):
        import itertools
        import random
        for directed in (False,True):
            for size in (3,4,5):
                for seed in range(10):
                    rng=random.Random(seed)
                    g=nx.cycle_graph(size,create_using=nx.DiGraph if directed else nx.Graph)
                    for u,v in g.edges():g[u][v]['events']=[[rng.randrange(8),1] for _ in range(2)]
                    cycle=list(range(size))
                    orientations=[cycle] if directed else [cycle,list(reversed(cycle))]
                    expected=False
                    for nodes in orientations:
                        for shift in range(size):
                            ordered=nodes[shift:]+nodes[:shift]
                            choices=[[e[0] for e in g[u][v]['events']] for u,v in zip(ordered,ordered[1:]+ordered[:1])]
                            expected |= any(all(a<b for a,b in zip(times,times[1:])) and times[-1]-times[0]<=4
                                            for times in itertools.product(*choices))
                    observed=SequentialCycleTransformation(max_length=6,max_span=4).propertyValue(g)>0
                    self.assertEqual(observed,expected,(directed,size,seed))
