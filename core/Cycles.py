"""Bounded simple-cycle concepts. Counts are structural cycles, not event combinations.

Directed rotations are equivalent; reversals are distinct. Undirected reversals
are equivalent and cycles have at least three vertices. Sequential cycles need
one rotation with strictly increasing observed event times within max_span.
Normalization is count / (nodes + unique edges); window mode averages ratios.
Every bounded search exposes truncation, including its traversal budget.
"""
from bisect import bisect_right
import math
import random
import networkx as nx
from .TemporalGraphTransformation import TemporalGraphTransformation


def projection(graphs):
    out = graphs[0].__class__()
    for g in graphs:
        out.add_nodes_from(g.nodes(data=True))
        for u, v, d in g.edges(data=True):
            events = list(d.get('events', []))
            if not events and 'timestamp' in d:
                events = [[d['timestamp'], d.get('weight', 1)]]
            if out.has_edge(u, v):
                out[u][v]['events'].extend(events)
                out[u][v]['weight'] += d.get('weight', 1)
            else:
                out.add_edge(u, v, **{**d, 'events': events, 'weight': d.get('weight', 1)})
    return out


def enumerate_cycles(g, max_length=4, limit=2000, budget=100000):
    nodes = sorted(g, key=str)
    rank = {n: i for i, n in enumerate(nodes)}
    found, visits = [], 0
    def walk(path):
        nonlocal visits
        for v in sorted(g[path[-1]], key=str):
            visits += 1
            if visits > budget or len(found) >= limit:
                return False
            if v == path[0]:
                if len(path) >= (2 if g.is_directed() else 3):
                    if g.is_directed() or rank[path[1]] < rank[path[-1]]:
                        found.append(list(path))
            elif len(path) < max_length and rank[v] > rank[path[0]] and v not in path:
                if not walk(path + [v]):
                    return False
        return True
    for n in nodes:
        if not walk([n]):
            return found, True, visits
    return found, False, visits


def sequential_witness(g, cycle, max_span):
    # An undirected structural cycle can be traversed in either direction.
    orientations = [cycle] if g.is_directed() else [cycle, list(reversed(cycle))]
    for orientation in orientations:
        for offset in range(len(orientation)):
            c = orientation[offset:] + orientation[:offset]
            times = [sorted({e[0] for e in g[u][v].get('events', [])})
                     for u, v in zip(c, c[1:] + c[:1])]
            if any(not t for t in times):
                continue
            for start in times[0]:
                previous = start
                chosen = [start]
                for candidates in times[1:]:
                    pos = bisect_right(candidates, previous)
                    if pos == len(candidates):
                        break
                    previous = candidates[pos]
                    chosen.append(previous)
                if len(chosen) == len(c) and previous - start <= max_span:
                    return dict(nodes=c, timestamps=chosen, duration=previous-start)
    return None


def observation_range(graphs):
    """Fixed half-open observation interval, preserved by counterfactuals.

    Prefer the recorded snapshot intervals. Event-only inputs use the observed
    min/max once; transform() carries that interval into every output snapshot.
    """
    fixed = [g.graph['_cycle_window_range'] for g in graphs if '_cycle_window_range' in g.graph]
    intervals = fixed or [g.graph['time_range'] for g in graphs if 'time_range' in g.graph]
    if intervals:
        return min(r[0] for r in intervals), max(r[1] for r in intervals)
    times = [e[0] for g in graphs for _,_,d in g.edges(data=True) for e in d.get('events', [])]
    times.extend(d['timestamp'] for g in graphs for _,_,d in g.edges(data=True)
                 if not d.get('events') and 'timestamp' in d)
    return (min(times), math.nextafter(float(max(times)), math.inf)) if times else None


class CycleTransformation(TemporalGraphTransformation):
    preservesEdgeCount = False
    def __init__(self, communities=None, seed=42, mode='projection', max_length=4,
                 max_span=86400, amount_strategy='global_mean', window_seconds=5184000, stride_seconds=2592000,
                 protocol='legacy_v2', paper_budget=12, window_kind='projection', **kwargs):
        if protocol not in ('legacy_v2','manuscript_v3'):raise ValueError('Unknown cycle protocol.')
        self.protocol,self.paper_budget,self.window_kind=protocol,paper_budget,window_kind
        if max_length < 2 or max_length > 6:
            raise ValueError('Cycle length must be between 2 and 6.')
        if max_span <= 0 or window_seconds <= 0 or stride_seconds <= 0:
            raise ValueError('Temporal durations and stride must be positive.')
        if amount_strategy not in ('global_mean','neighbor_mean','existing_cycle'):
            raise ValueError('Unknown transaction amount strategy.')
        self.seed, self.mode = seed, mode
        self.max_length, self.max_span = max_length, max_span
        self.amount_strategy = amount_strategy
        self.window_seconds, self.stride_seconds = window_seconds, stride_seconds
        self.name = {'projection':'Projection Cycles', 'sequential':'Sequential Cycles',
                     'window':'Window Cycles'}[mode]

    def paper_variant(self):
        from .PaperCycles import PaperCycleTransformation
        return PaperCycleTransformation(mode=self.mode,seed=self.seed,max_length=self.max_length,
            amount_strategy=self.amount_strategy,window_seconds=self.window_seconds,stride_seconds=self.stride_seconds,
            budget=self.paper_budget,window_kind=self.window_kind)

    def report(self, x):
        if self.protocol=='manuscript_v3':return self.paper_variant().report(x)
        graphs = x if isinstance(x, list) else [x]
        if not graphs:raise ValueError('At least one snapshot is required.')
        panels = graphs if self.mode == 'window' else [projection(graphs)]
        window_truncated = False
        interval = None
        window_basis = 'snapshots' if self.mode == 'window' else None
        if self.mode == 'window':
            merged=projection(graphs)
            interval=None if any(g.graph.get('_cycle_snapshot_windows') for g in graphs) else observation_range(graphs)
            if interval is not None:
                window_basis='event_time'
                start,end=interval
                panels=[]
                while start < end and len(panels)<64:
                    panel=merged.__class__();panel.add_nodes_from(merged)
                    for u,v,d in merged.edges(data=True):
                        events=[e for e in d.get('events',[]) if start <= e[0] < start+self.window_seconds]
                        if events:panel.add_edge(u,v,events=events,weight=sum(e[1] for e in events))
                    panel.graph['time_range']=(start,start+self.window_seconds)
                    panels.append(panel)
                    start+=self.stride_seconds
                window_truncated=start<end
        rows = []
        for g in panels:
            cycles, truncated, visits = enumerate_cycles(g, self.max_length)
            witnesses = []
            if self.mode == 'sequential':
                for c in cycles:
                    witness = sequential_witness(g, c, self.max_span)
                    if witness:
                        witnesses.append(witness)
                cycles = [w['nodes'] for w in witnesses]
            rows.append(dict(time_range=g.graph.get('time_range'),count=len(cycles), normalized=len(cycles)/max(1,len(g)+g.number_of_edges()),
                             truncated=truncated, visits=visits, examples=cycles[:30], witnesses=witnesses[:30],
                             lengths={str(k):sum(len(c)==k for c in cycles) for k in range(2,self.max_length+1)}))
        return dict(method_version=2,value=sum(r['normalized'] for r in rows)/len(rows), panels=rows,
                    truncated=window_truncated or any(r['truncated'] for r in rows), mode=self.mode,
                    window_seconds=self.window_seconds,stride_seconds=self.stride_seconds,window_limit=64,
                    window_basis=window_basis,observation_range=interval,window_truncated=window_truncated,
                    value_is_lower_bound=not window_truncated and any(r['truncated'] for r in rows),
                    max_length=self.max_length, max_span=self.max_span,
                    semantics='Simple structural cycles / (nodes + unique edges); sequential counts require an observed strict-time witness. Search-truncated panel counts are lower bounds. A window-limit-truncated mean covers only reported windows and is not a global lower bound.')

    def propertyValue(self, x):
        return self.report(x)['value']

    def transformGraph(self, graph, delta):
        return self.transform([graph], delta)[0]

    def transform(self, graphs, delta):
        if self.protocol=='manuscript_v3':return self.paper_variant().transform(graphs,delta)
        out = [g.copy() for g in graphs]
        if not delta:
            return out
        rng = random.Random(self.seed)
        interval=observation_range(graphs)
        if self.mode == 'window':
            for g in out:
                if interval is not None:g.graph['_cycle_window_range']=interval
                else:g.graph['_cycle_snapshot_windows']=True
        baseline_report = self.report(out)
        if baseline_report['truncated']:
            return out
        before = baseline_report['value']
        current = before
        target = before*(1+delta) if before else abs(delta)
        # Bounded greedy intervention: retain only edits moving the measured
        # target in the requested direction; saturation is reported by the caller.
        for _ in range(12):
            if (delta > 0 and current >= target) or (delta < 0 and current <= target):
                break
            base = projection(out)
            cycles, _, _ = enumerate_cycles(base, self.max_length)
            candidates = []
            if delta < 0:
                if self.mode == 'sequential':
                    cycles = [c for c in cycles if sequential_witness(base,c,self.max_span)]
                candidates = list(dict.fromkeys((u,v) for c in cycles for u,v in zip(c,c[1:]+c[:1])))
                rng.shuffle(candidates)
            else:
                # Close short directed paths, including reciprocal pairs.
                for u in sorted(base,key=str):
                    for v in sorted(base[u],key=str):
                        if base.is_directed() and not base.has_edge(v,u): candidates.append((v,u))
                        for w in sorted(base[v],key=str):
                            if w != u and not base.has_edge(w,u): candidates.append((w,u))
                            if len(candidates)>=300: break
                        if len(candidates)>=300: break
                    if len(candidates)>=300: break
                nodes = list(base)
                rng.shuffle(nodes)
                if len(nodes)>=3: candidates.insert(0, tuple(zip(nodes[:3],nodes[1:3]+nodes[:1])))
            accepted = False
            for edge in candidates[:40]:
                trial = [g.copy() for g in out]
                if delta < 0:
                    for g in trial:
                        if g.has_edge(*edge): g.remove_edge(*edge)
                else:
                    index = rng.randrange(len(trial))
                    g = trial[index]
                    additions = list(edge) if len(edge)==3 else [edge]
                    observed = [e for h in trial for _,_,d in h.edges(data=True) for e in d.get('events',[])]
                    local = [e for h in trial for u,v,d in h.edges(data=True) if u in {n for a in additions for n in a} or v in {n for a in additions for n in a} for e in d.get('events',[])]
                    amounts = [e[1] for e in (local if self.amount_strategy=='neighbor_mean' and local else observed)]
                    weight = sum(amounts)/len(amounts) if amounts else 1
                    if self.amount_strategy=='existing_cycle' and cycles:
                        c=cycles[0]; events=base[c[0]][c[1]].get('events',[]); weight=events[0][1] if events else base[c[0]][c[1]].get('weight',weight)
                    # Respect the snapshot interval. Existing paths may fail the
                    # strict-time criterion; those proposals are simply rejected.
                    observed_times=[e[0] for _,_,d in g.edges(data=True) for e in d.get('events',[])]
                    default_range=(min(observed_times),math.nextafter(float(max(observed_times)),math.inf)) if observed_times else (index*86400,(index+1)*86400)
                    if self.mode == 'window' and interval is not None:default_range=interval
                    lo,hi=g.graph.get('time_range',default_range)
                    for j,(u,v) in enumerate(additions):
                        if not g.has_edge(u,v):
                            t=min(math.nextafter(float(hi),float(lo)),lo+(hi-lo)*(j+1)/(len(additions)+1))
                            g.add_edge(u,v,weight=weight,events=[[t,weight]],synthetic=True)
                proposal = self.report(trial)
                if proposal['truncated']:
                    continue
                value = proposal['value']
                if (value-current)*(1 if delta>0 else -1)>1e-12:
                    out,current,accepted=trial,value,True
                    break
            if not accepted: break
        return out


class ProjectionCycleTransformation(CycleTransformation):
    def __init__(self, communities=None, **kwargs): super().__init__(communities, mode='projection', **kwargs)

class SequentialCycleTransformation(CycleTransformation):
    def __init__(self, communities=None, **kwargs): super().__init__(communities, mode='sequential', **kwargs)

class WindowCycleTransformation(CycleTransformation):
    def __init__(self, communities=None, **kwargs): super().__init__(communities, mode='window', **kwargs)
