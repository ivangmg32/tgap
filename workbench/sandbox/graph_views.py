"""Sparse community-flow views; retain sender/receiver order for directed input."""
from collections import Counter


def community_flow_counts(graph, communities):
    counts=Counter()
    for u,v in graph.edges():
        i,j=communities.communityOf(u),communities.communityOf(v)
        if i is None or j is None:continue
        counts[i,j]+=1
        if not graph.is_directed() and i!=j:counts[j,i]+=1
    return counts


def community_flow_comparison(before,after,communities):
    a,b=community_flow_counts(before,communities),community_flow_counts(after,communities)
    return [dict(source=i,target=j,before=a[i,j],after=b[i,j]) for i,j in sorted(a.keys()|b.keys())]
