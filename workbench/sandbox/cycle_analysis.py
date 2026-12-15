"""Measured diagnostics for cyclic transaction experiments; no fraud labels inferred."""
import networkx as nx
from core.Cycles import projection, enumerate_cycles
from collections import Counter


def cycle_analysis(core, graphs, comm, transforms, captured, rows, spec):
    concepts=[cls(comm,protocol=spec.get('cycle_protocol','legacy_v2'),paper_budget=spec.get('cycle_budget',12),window_kind=spec.get('cycle_window_kind','projection'),max_length=spec.get('cycle_max_length',4),max_span=spec.get('cycle_max_span',86400),window_seconds=spec.get('cycle_window_days',60)*86400,stride_seconds=spec.get('cycle_stride_days',30)*86400)
              for cls in (core.ProjectionCycleTransformation,core.SequentialCycleTransformation,core.WindowCycleTransformation)]
    reports={t.name:t.report(graphs) for t in concepts}
    financial_events=spec.get('dataset')=='ethereum_bytom'
    timeline=[]
    for i,g in enumerate(graphs):
        events=[e for _,_,d in g.edges(data=True) for e in d.get('events',[])]
        cyclic=core.ProjectionCycleTransformation(protocol=spec.get('cycle_protocol','legacy_v2'),max_length=spec.get('cycle_max_length',4)).report([g])
        timeline.append(dict(index=i,nodes=len(g),edges=g.number_of_edges(),transactions=len(events) if financial_events else None,
            amount=sum(e[1] for e in events) if financial_events else None,amount_exact=str(sum(e[1] for e in events)) if financial_events else None,density=nx.density(g),cycles=cyclic['value'],
            truncated=cyclic['truncated'],reciprocity=(nx.reciprocity(g) or 0) if g.is_directed() and g.number_of_edges() else None,
            components=nx.number_strongly_connected_components(g) if g.is_directed() else nx.number_connected_components(g)))
    base=projection(graphs)
    all_cycles,region_truncated,_=enumerate_cycles(base,spec.get('cycle_max_length',4))
    node_regions=Counter(n for c in all_cycles for n in c)
    edge_regions=Counter((u,v) if base.is_directed() else tuple(sorted((u,v),key=str)) for c in all_cycles for u,v in zip(c,c[1:]+c[:1]))
    regions=dict(kind='Projection simple-cycle participation; descriptive structural ranking, not model attribution.',
                 truncated=region_truncated,max_length=spec.get('cycle_max_length',4),cycles=len(all_cycles),
                 nodes=[dict(node=n,count=node_regions[n]) for n in base],
                 edges=[dict(u=u,v=v,count=edge_regions[(u,v) if base.is_directed() else tuple(sorted((u,v),key=str))]) for u,v in base.edges()])
    accounts=[]
    participants={n:0 for n in base}
    for c in reports['Projection Cycles']['panels'][0]['examples']:
        for n in c:participants[n]+=1
    for n in base:
        accounts.append(dict(node=n,in_degree=base.in_degree(n) if base.is_directed() else base.degree(n),
            out_degree=base.out_degree(n) if base.is_directed() else base.degree(n),
            incoming_amount=str(base.in_degree(n,weight='weight')) if base.is_directed() and financial_events else None,
            outgoing_amount=str(base.out_degree(n,weight='weight')) if base.is_directed() and financial_events else None,
            example_cycle_participation=participants[n]))
    effects=[]
    for row in rows:
        changed=captured[(row['concept'],row['requested_delta'])]
        diffs=[core.graphDifference(a,b) for a,b in zip(graphs,changed)]
        edited=sum(len(d['added'])+len(d['removed']) for d in diffs)
        total=sum(g.number_of_edges() for g in graphs)
        def event_bag(sequence):
            return Counter((i,u,v,e[0],e[1]) for i,g in enumerate(sequence) for u,v,d in g.edges(data=True) for e in d.get('events',[]))
        event_before,event_after=event_bag(graphs),event_bag(changed)
        event_edits=sum((event_before-event_after).values())+sum((event_after-event_before).values())
        cycle_metrics={}
        for t in concepts:
            after_report=t.report(changed)
            cycle_metrics[t.name]=dict(before=reports[t.name]['value'],after=after_report['value'],
                before_truncated=reports[t.name]['truncated'],after_truncated=after_report['truncated'],
                after_panels=[{k:p[k] for k in ('time_range','count','normalized','truncated')} for p in after_report['panels']])
        effects.append(dict(concept=row['concept'],direction=row['direction'],valid=row['valid_for_analysis'],
            intervention=changed[0].graph.get('paper_intervention'),edited_events=event_edits,event_edit_ratio=event_edits/max(1,sum(event_before.values())),edited_edges=edited,edge_edit_ratio=edited/max(1,total),
            prediction_change=row['prediction_change'],
            cycle_metrics=cycle_metrics,
            density_change=sum(nx.density(b)-nx.density(a) for a,b in zip(graphs,changed))/len(graphs)))
    return dict(method_version=3 if spec.get('cycle_protocol')=='manuscript_v3' else 2,reports=reports,cycle_regions=regions,timeline=timeline,accounts=accounts,effects=effects,
        directed=base.is_directed(),financial_events_available=financial_events,ground_truth_available=False,
        notes=['Cycles are structural indicators, not proof of manipulation.',
               'Amounts retain the supplied raw unit; conversion to ETH has not been verified.' if financial_events else 'Financial transaction counts and amounts are unavailable for this representation; financial panels are omitted.',
               reports['Sequential Cycles']['semantics'],
               'Cycle samples and account participation use at most 30 examples; they are not exhaustive account rankings.',
               'Edge-edit ratio counts insertions plus deletions divided by original edges; it may exceed one.',
               'Changes to density and other cycle concepts are reported as intervention side effects.'])
