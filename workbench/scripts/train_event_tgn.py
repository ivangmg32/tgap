"""Offline real-event TGN fitting with chronological train/validation/test splits."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(Path(__file__).parent))
import torch
from core.EventTgnModel import EventNetwork
from core.TransactionPredictor import metrics
from train_transaction_predictor import prepare,train as train_light


def fit(events,windows,n,directed,seed,epochs):
    torch.manual_seed(seed);net=EventNetwork(n,directed);optimizer=torch.optim.Adam(net.parameters(),lr=.003)
    origin=events[0][2]
    for _ in range(epochs):
        net.train();net.reset();cursor=0
        for w in windows:
            end=cursor
            while end<len(events) and events[end][2]<w['start']:end+=1
            net.replay(events[cursor:end],origin);cursor=end
            optimizer.zero_grad()
            loss=torch.nn.functional.binary_cross_entropy_with_logits(net.score(w['pairs']),torch.tensor(w['y'],dtype=torch.float32))
            loss.backward();torch.nn.utils.clip_grad_norm_(net.parameters(),1.);optimizer.step();net.memory.detach()
    return net.frozen_state()


def score(state,events,windows,n,directed):
    net=EventNetwork(n,directed);net.load_frozen(state);net.reset();cursor=0;pred=[]
    with torch.no_grad():
        for w in windows:
            end=cursor
            while end<len(events) and events[end][2]<w['start']:end+=1
            net.replay(events[cursor:end],events[0][2]);cursor=end
            pred.append(net.score(w['pairs']).sigmoid().numpy())
    return np.concatenate(pred)


def train(source,directed):
    torch.set_num_threads(1);torch.use_deterministic_algorithms(True)
    raw,nodes,events,starts,a,b,training,val,test=prepare(source,directed)
    if not directed:events=[(min(u,v),max(u,v),t,w) for u,v,t,w in events]
    events=sorted(events,key=lambda e:(e[2],e[0],e[1],e[3]))
    vy=np.concatenate([w['y'] for w in val]);sy=np.concatenate([w['y'] for w in test]);runs=[]
    for seed in (42,43,44):
        choices=[]
        for epochs in (2,4,8):
            state=fit(events,training,len(nodes),directed,seed,epochs)
            validation=metrics(vy,score(state,events,val,len(nodes),directed))
            choices.append((validation['average_precision'],epochs,validation))
        _,epochs,validation=max(choices,key=lambda r:(r[0],-r[1]))
        state=fit(events,training+val,len(nodes),directed,seed,epochs)
        performance=metrics(sy,score(state,events,test,len(nodes),directed))
        runs.append(dict(seed=seed,epochs=epochs,validation=validation,test=performance,state=state))
        print('seed complete',directed,seed,epochs,performance,flush=True)
    chosen=max(runs,key=lambda r:(r['validation']['average_precision'],-r['seed']))
    light=train_light(source,directed);metadata=light['training'];metadata.update(seed=chosen['seed'],epochs=chosen['epochs'],regularization=None,
        torch_version=torch.__version__,replay_batch_size=128,selection='Epoch count (2/4/8) and seed selected using chronological validation AP only; refit train+validation, frozen held-out test.')
    return dict(version=1,model='event_tgn',directed=directed,nodes=nodes,source_sha256=hashlib.sha256(raw).hexdigest(),
        forecast_origin=light['forecast_origin'],forecast_end=light['forecast_end'],query_pairs=light['query_pairs'],time_origin=events[0][2],
        state=chosen['state'],training=metadata,training_seeds=[{k:v for k,v in r.items() if k!='state'} for r in runs],
        evaluation=dict(test=chosen['test'],baselines=dict(lightweight_logistic=light['evaluation']['test'],**light['evaluation']['baselines'])))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,default=ROOT/'realdata/datasets/ethereum_bytom.txt');p.add_argument('--output',type=Path,default=ROOT/'workbench/fixtures/models');args=p.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    for mode in ('directed','undirected'):
        started=time.monotonic();result=train(args.source,mode=='directed');(args.output/f'event_tgn_{mode}.json').write_text(json.dumps(result,indent=2,allow_nan=False));print(mode,'seconds',round(time.monotonic()-started,2),flush=True)
