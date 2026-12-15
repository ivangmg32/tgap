"""Reproducibly train the lightweight transaction model outside web requests."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from core.TransactionPredictor import features,fit_logistic,probabilities,metrics,FEATURES,VERSION


def prepare(source,directed):
    raw=source.read_bytes();rows=[line.split() for line in raw.decode().splitlines() if line.strip()]
    nodes=sorted({n for row in rows for n in row[:2]});ids={n:i for i,n in enumerate(nodes)}
    events=sorted([(ids[u],ids[v],int(t),int(a)) for u,v,t,a in rows if u!=v],key=lambda r:r[2])
    step=7*86400;lo=events[0][2];hi=events[-1][2]+1
    # Complete, non-overlapping forecast weeks; discard partial final targets.
    starts=list(range(lo+step,hi-step+1,step));a=int(len(starts)*.7);b=int(len(starts)*.85)
    rng=np.random.default_rng(42);n=len(nodes);universe=[(u,v) for u in range(n) for v in range(n) if u!=v and (directed or u<v)]
    windows=[]
    for start in starts:
        past=[e for e in events if e[2]<start]
        key=lambda u,v:(u,v) if directed else tuple(sorted((u,v)))
        positive=sorted({key(u,v) for u,v,t,_ in events if start<=t<start+step})
        if not positive:continue
        old={key(u,v) for u,v,_,_ in past};eligible=set(universe)-set(positive)
        historical=sorted(old&eligible);nh=min(len(positive)//2,len(historical))
        negatives=[historical[i] for i in rng.choice(len(historical),nh,replace=False)] if nh else []
        rest=sorted(eligible-set(negatives));nr=min(len(positive)-nh,len(rest))
        negatives += [rest[i] for i in rng.choice(len(rest),nr,replace=False)]
        pairs=positive+negatives;y=np.r_[np.ones(len(positive)),np.zeros(len(negatives))]
        x=features(past,pairs,n,start,directed)
        windows.append(dict(start=start,pairs=pairs,positive=positive,x=x,y=y))
    # Split by forecast origin, never by shuffled event rows.
    train_windows=[w for w in windows if w['start']<starts[a]]
    val=[w for w in windows if starts[a]<=w['start']<starts[b]]
    test=[w for w in windows if w['start']>=starts[b]]
    return raw,nodes,events,starts,a,b,train_windows,val,test


def train(source,directed):
    raw,nodes,events,starts,a,b,train_windows,val,test=prepare(source,directed)
    step=7*86400
    stack=lambda ws:(np.concatenate([w['x'] for w in ws]),np.concatenate([w['y'] for w in ws]))
    tx,ty=stack(train_windows);vx,vy=stack(val);sx,sy=stack(test)
    candidates=[]
    for strength in (.1,1.,10.,100.):
        fit=fit_logistic(tx,ty,strength);pred=probabilities(vx,np.asarray(fit['coefficients']),fit['intercept'],np.asarray(fit['mean']),np.asarray(fit['scale']))
        candidates.append((metrics(vy,pred)['average_precision'],strength))
    _,strength=max(candidates)
    fx,fy=stack(train_windows+val);fit=fit_logistic(fx,fy,strength)
    score=lambda x:probabilities(x,np.asarray(fit['coefficients']),fit['intercept'],np.asarray(fit['mean']),np.asarray(fit['scale']))
    result=metrics(sy,score(sx))
    baselines={name:metrics(sy,sx[:,index]) for name,index in [('pair_frequency',0),('pair_recency',6),('closing_paths',10)]}
    ablation=fit_logistic(fx[:,:10],fy,strength)
    without=probabilities(sx[:,:10],np.asarray(ablation['coefficients']),ablation['intercept'],np.asarray(ablation['mean']),np.asarray(ablation['scale']))
    origin=test[0]['start'];query=test[0]['positive'][:64]
    return dict(version=VERSION,directed=directed,nodes=nodes,features=list(FEATURES),source_sha256=hashlib.sha256(raw).hexdigest(),
                forecast_origin=origin,forecast_end=origin+step,query_pairs=query,**fit,
                training=dict(seed=42,regularization=strength,raw_events=len(events),observed_events_before_forecast=sum(e[2]<origin for e in events),withheld_events=sum(e[2]>=origin for e in events),train_windows=len(train_windows),validation_windows=len(val),test_windows=len(test),
                              training_end=starts[a],refit_end=origin,forecast_week_seconds=step,negative_sampling='Half historical inactive pairs when available; remaining uniformly sampled inactive pairs. One negative per positive.',
                              selection='Regularization selected using validation AP, then refit on train+validation. Test remains held out.',
                              train_examples=len(ty),validation_examples=len(vy),test_examples=len(sy)),
                evaluation=dict(test=result,baselines=baselines,without_path_features=metrics(sy,without),
                                per_window=[dict(start=w['start'],**metrics(w['y'],score(w['x']))) for w in test]))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--source',type=Path,default=ROOT/'realdata/datasets/ethereum_bytom.txt');parser.add_argument('--output',type=Path,default=ROOT/'workbench/fixtures/models');args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    for mode in ('directed','undirected'):
        started=time.perf_counter();result=train(args.source,mode=='directed');(args.output/f'transaction_predictor_{mode}.json').write_text(json.dumps(result,indent=2,allow_nan=False));print(mode,'training seconds',round(time.perf_counter()-started,4),json.dumps(result['evaluation']),flush=True)
