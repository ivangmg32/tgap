"""Versioned manuscript cycle protocol, separate from legacy structural counts.

Projection counts simple node cycles; sequential counts timestamped interaction
combinations modulo cyclic rotation. Windows are closed and use active nodes.
All searches are bounded and incomplete results are marked explicitly.
"""
from collections import Counter
from bisect import bisect_right
import math
import random

from .Cycles import CycleTransformation, enumerate_cycles, observation_range, projection


def sequential_count(graph, cycle, operation_limit=200000):
    """Count event instances with non-decreasing times, without Cartesian products.

    Every nonconstant admissible assignment has one chronological rotation.
    Constant assignments have L such rotations and are corrected once below.
    Undirected cycles use one canonical traversal, explicitly documented.
    """
    times = [Counter(e[0] for e in graph[u][v].get('events', []))
             for u,v in zip(cycle,cycle[1:]+cycle[:1])]
    if any(not t for t in times):return 0, False
    cost = sum(len(t) for t in times)*len(times)
    if cost > operation_limit:return 0, True
    total = 0
    for offset in range(len(times)):
        ordered=times[offset:]+times[:offset]
        previous=sorted(ordered[0].items())
        for counts in ordered[1:]:
            previous_times=[t for t,_ in previous]
            prefix=[];acc=0
            for _,n in previous:acc+=n;prefix.append(acc)
            previous=[(t,n*(prefix[bisect_right(previous_times,t)-1] if bisect_right(previous_times,t) else 0))
                      for t,n in sorted(counts.items())]
        total+=sum(n for _,n in previous)
    common=set(times[0]).intersection(*times[1:])
    total-=(len(times)-1)*sum(math.prod(t[s] for t in times) for s in common)
    return total,False


class PaperCycleTransformation(CycleTransformation):
    def __init__(self, communities=None, mode='projection', budget=12, window_kind='projection', **kwargs):
        super().__init__(communities,mode=mode,**kwargs)
        if not 1<=budget<=50:raise ValueError('Paper cycle budget must be between 1 and 50.')
        if window_kind not in ('projection','sequential'):raise ValueError('Unknown window cycle kind.')
        self.budget,self.window_kind=budget,window_kind

    def _panels(self,graphs):
        base=projection(graphs)
        if any(not d.get('events') for _,_,d in base.edges(data=True)):
            raise ValueError('Manuscript cycle protocol requires timestamped interactions on every tie. Use legacy v2 for untimed observations.')
        interval=observation_range(graphs)
        if self.mode!='window':return [base],False,interval
        if interval is None:raise ValueError('Manuscript windows require timestamped interactions.')
        panels=[];start,end=interval
        while start<end and len(panels)<64:
            g=base.__class__()
            for u,v,d in base.edges(data=True):
                events=[e for e in d.get('events',[]) if start<=e[0]<=start+self.window_seconds]
                if events:g.add_edge(u,v,events=events,weight=sum(e[1] for e in events))
            g.graph['time_range']=(start,start+self.window_seconds)
            panels.append(g);start+=self.stride_seconds
        return panels,start<end,interval

    def report(self,x):
        graphs=x if isinstance(x,list) else [x]
        if not graphs:raise ValueError('At least one snapshot is required.')
        panels,window_truncated,interval=self._panels(graphs)
        rows=[]
        sequential=self.mode=='sequential' or self.mode=='window' and self.window_kind=='sequential'
        for g in panels:
            cycles,truncated,visits=enumerate_cycles(g,self.max_length)
            counts=[]
            for c in cycles:
                count,partial=sequential_count(g,c) if sequential else (1,False)
                truncated|=partial;counts.append(count)
            kept=[c for c,n in zip(cycles,counts) if n]
            count=sum(counts)
            events=sum(len(d.get('events',[])) for _,_,d in g.edges(data=True))
            denominator=len(g)+events
            rows.append(dict(time_range=g.graph.get('time_range'),count=count,
                normalized=count/denominator if denominator else 0, nodes=len(g),events=events,unique_edges=g.number_of_edges(),
                truncated=truncated,visits=visits,examples=kept[:30],witnesses=[],
                lengths={str(k):sum(n for c,n in zip(cycles,counts) if len(c)==k) for k in range(2,self.max_length+1)}))
        return dict(method_version=3,protocol='manuscript_v3',value=sum(r['normalized'] for r in rows)/len(rows),panels=rows,
            truncated=window_truncated or any(r['truncated'] for r in rows),mode=self.mode,max_length=self.max_length,
            max_span=None,window_seconds=self.window_seconds,stride_seconds=self.stride_seconds,window_limit=64,
            window_basis='event_time' if self.mode=='window' else None,observation_range=interval,window_truncated=window_truncated,
            value_is_lower_bound=not window_truncated and any(r['truncated'] for r in rows),window_kind=self.window_kind,
            budget=self.budget,semantics='Manuscript v3: projection counts simple node cycles; sequential counts event-instance cycles with non-decreasing times and no duration bound. Denominator is nodes + temporal interactions. Closed windows use active nodes. Undirected sequential extension uses the canonical traversal only; directed semantics are the manuscript target. Search truncation excludes analysis; truncated window means are partial, not global lower bounds.')

    def transform(self,graphs,delta):
        out=[g.copy() for g in graphs]
        if not delta:return out
        interval=observation_range(graphs)
        if interval is not None:
            for g in out:g.graph['_cycle_window_range']=interval
        baseline=self.report(out)
        if not delta or baseline['truncated']:return out
        count=sum(p['count'] for p in baseline['panels'])
        requested=math.ceil(delta*self.budget) if delta>0 else math.ceil(abs(delta)*count)
        rng=random.Random(self.seed)
        applied=0
        for _ in range(min(requested,self.budget)*40):
            if applied>=min(requested,self.budget):break
            prior=[g.copy() for g in out]
            previous_value=self.report(out)['value']
            base=projection(out)
            panels,_,_=self._panels(out)
            candidates=[p for p in panels if p.number_of_edges()] if self.mode=='window' else [base]
            if not candidates:break
            if delta<0:
                candidates=[p for p in candidates if enumerate_cycles(p,self.max_length)[0]]
                if not candidates:break
            panel=rng.choice(candidates)
            bounds=panel.graph.get('time_range',interval)
            if bounds is None:raise ValueError('Manuscript interventions require event timestamps.')
            lo,hi=bounds
            if interval is not None:lo,hi=max(lo,interval[0]),min(hi,interval[1])
            if hi<=lo:break
            if delta<0:
                cycles,_,_=enumerate_cycles(panel,self.max_length)
                if self.mode=='sequential' or self.mode=='window' and self.window_kind=='sequential':
                    cycles=[c for c in cycles if sequential_count(panel,c)[0]]
                if not cycles:break
                c=rng.choice(cycles);u,v=rng.choice(list(zip(c,c[1:]+c[:1])))
                for g in out:
                    if not g.has_edge(u,v):continue
                    remaining=[e for e in g[u][v].get('events',[]) if self.mode=='window' and not lo<=e[0]<=hi]
                    if remaining:g[u][v].update(events=remaining,weight=sum(e[1] for e in remaining))
                    else:g.remove_edge(u,v)
            else:
                nodes=list(base)
                minimum=2 if base.is_directed() else 3
                if len(nodes)<minimum or self.max_length<minimum:break
                length=rng.randint(minimum,min(self.max_length,len(nodes)))
                cycle=rng.sample(nodes,length)
                if self.mode=='sequential' or self.mode=='window' and self.window_kind=='sequential':
                    empirical,_,_=enumerate_cycles(panel,self.max_length)
                    if empirical:cycle=list(rng.choice(empirical));length=len(cycle)
                edges=list(zip(cycle,cycle[1:]+cycle[:1]))
                observed=[e[1] for _,_,d in base.edges(data=True) for e in d.get('events',[])]
                local=[e[1] for u,v,d in base.edges(data=True) if u in cycle or v in cycle for e in d.get('events',[])]
                amounts=local if self.amount_strategy=='neighbor_mean' and local else observed
                amount=sum(amounts)/len(amounts) if amounts else 1
                weights=[amount]*length
                existing,_,_=enumerate_cycles(panel,self.max_length)
                if self.amount_strategy=='existing_cycle' and existing:
                    template=rng.choice(existing)
                    sequence=[panel[u][v]['events'][0][1] for u,v in zip(template,template[1:]+template[:1])]
                    weights=[sequence[i%len(sequence)] for i in range(length)]
                times=[rng.uniform(math.nextafter(float(lo),float(hi)),math.nextafter(float(hi),float(lo))) for _ in edges]
                if self.mode=='sequential' or self.mode=='window' and self.window_kind=='sequential':times.sort()
                for (u,v),t,w in zip(edges,times,weights):
                    index=next((i for i,g in enumerate(out) if g.graph.get('time_range',(-math.inf,math.inf))[0]<=t<g.graph.get('time_range',(-math.inf,math.inf))[1]),None)
                    if index is None:index=min(range(len(out)),key=lambda i:abs(out[i].graph.get('time_range',(t,t))[0]-t))
                    g=out[index]
                    events=list(g[u][v].get('events',[])) if g.has_edge(u,v) else []
                    events.append([t,w]);g.add_edge(u,v,events=events,weight=sum(e[1] for e in events),synthetic=True)
            proposal=self.report(out)
            if proposal['truncated'] or (proposal['value']-previous_value)*(1 if delta>0 else -1)<=1e-12:
                out=prior;continue
            applied+=1
        for g in out:g.graph['paper_intervention']=dict(requested=requested,applied=applied,resource_cap=self.budget,capped=requested>self.budget,
            operator='insert timestamped cycles' if delta>0 else 'remove cycle pairs (window-local instances for window mode)')
        return out
