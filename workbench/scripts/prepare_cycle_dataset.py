"""Prepare the supplied transaction file without discarding direction or events."""
import argparse
import hashlib
import json
from pathlib import Path
from datetime import datetime, timezone


def prepare(source, destination, windows=6):
    rows=[]
    for number,line in enumerate(source.read_text().splitlines(),1):
        if not line.strip(): continue
        fields=line.split()
        if len(fields)!=4: raise ValueError(f'Line {number}: expected four columns')
        u,v,t,a=fields
        rows.append((u,v,int(t),int(a)))
    rows.sort(key=lambda r:r[2])
    lo,hi=rows[0][2],rows[-1][2]+1
    width=(hi-lo)/windows
    snapshots=[{} for _ in range(windows)]
    loops=0
    for u,v,t,a in rows:
        if u==v:
            loops+=1
            continue
        index=min(windows-1,int((t-lo)/width))
        data=snapshots[index].setdefault((u,v),dict(weight=0,events=[]))
        data['weight']+=a
        data['events'].append([t,a])
    nodes=sorted({n for r in rows for n in r[:2]})
    # Freeze communities using only the first time window; isolates remain.
    import networkx as nx
    first=nx.Graph();first.add_nodes_from(nodes);first.add_edges_from(snapshots[0])
    groups=list(nx.community.greedy_modularity_communities(first)) if first.number_of_edges() else [{n} for n in nodes]
    result=dict(directed=True,nodes=nodes,communities=[sorted(g) for g in groups],community_labels=[f'Community {i+1}' for i in range(len(groups))],
                snapshots=[[[u,v,d] for (u,v),d in window.items()] for window in snapshots],
                labels=[datetime.fromtimestamp(lo+i*width,timezone.utc).isoformat() for i in range(windows)],
                time_ranges=[[lo+i*width,lo+(i+1)*width] for i in range(windows)],
                meta=dict(dataset='ethereum_bytom',description='Supplied Ethereum/Bytom transactions: sender → receiver, Unix seconds, raw amount.',
                          directed=True,analysis_mode='observational',ground_truth_available=False,source_file=source.name,
                          source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),raw_rows=len(rows),self_loops_excluded=loops,
                          amount_unit='raw supplied integer; decimal scaling unverified',time_unit='Unix seconds',
                          graph_edges_are='Directed transfers; repeated transfers retained as events; weight is summed raw amount.',
                          preprocessing='All accounts retained; six equal-duration windows; communities frozen from first window. No fraud labels.'))
    destination.parent.mkdir(parents=True,exist_ok=True)
    destination.write_text(json.dumps(result,separators=(',',':')))
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--source',type=Path,default=Path('realdata/datasets/ethereum_bytom.txt'));parser.add_argument('--output',type=Path,default=Path('workbench/fixtures/ethereum_bytom.json'))
    args=parser.parse_args();result=prepare(args.source,args.output)
    print(dict(nodes=len(result['nodes']),windows=len(result['snapshots']),**result['meta']))
