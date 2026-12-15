"""Lightweight learned temporal link prediction, not a neural TGN.

A frozen logistic model scores the same held-out pairs after every intervention.
Features use only events strictly before the checkpoint's forecast origin.
Training lives in workbench/scripts/train_transaction_predictor.py, never in a
participant request. Amount features are log-scaled; source integers are untouched.
"""
import hashlib
import json
import math
from pathlib import Path
import numpy as np
from .TemporalGraphModel import TemporalGraphModel

FEATURES = ('pair frequency','reverse frequency','sender activity','receiver activity',
            'sender partners','receiver partners','pair recency','reverse recency',
            'sender raw volume','receiver raw volume','closing two-step paths',
            'closing three-step paths','ordered recent closing paths')
VERSION = 1


def events_from_graphs(graphs, nodes, cutoff):
    index={str(n):i for i,n in enumerate(nodes)};events=[]
    for graph in graphs:
        for u,v,attrs in graph.edges(data=True):
            if str(u) not in index or str(v) not in index or u==v:continue
            records=attrs.get('events',[])
            if not records:
                # Topology-only interventions have no event clock. This explicit
                # modelling assumption is exported; it is not an observed event.
                lo,hi=graph.graph.get('time_range',(cutoff-1,cutoff))
                records=[[(lo+min(hi,cutoff))/2,attrs.get('weight',1)]]
            for t,amount in records:
                if t < cutoff:events.append((index[str(u)],index[str(v)],float(t),float(amount)))
    return events


def features(events, pairs, n, cutoff, directed=True, span=86400):
    """One vector per ordered query. Undirected vectors are symmetric.

    Closing paths run destination -> source, so a candidate source ->
    destination would close them. Three-step paths exclude repeated endpoints.
    Ordered recent paths have two strictly ordered edges inside the last day.
    """
    count=np.zeros((n,n));volume=count.copy();last=np.full((n,n),-np.inf)
    early=np.full((n,n),np.inf);recent_last=last.copy()
    for u,v,t,a in events:
        if t>=cutoff:continue
        directions=((u,v),(v,u)) if not directed else ((u,v),)
        for i,j in directions:
            count[i,j]+=1;volume[i,j]+=a;last[i,j]=max(last[i,j],t)
            if cutoff-span<=t:
                early[i,j]=min(early[i,j],t);recent_last[i,j]=max(recent_last[i,j],t)
    adjacency=(count>0).astype(float)
    np.fill_diagonal(adjacency,0)
    outgoing=count.sum(1);incoming=count.sum(0)
    outpartners=adjacency.sum(1);inpartners=adjacency.sum(0)
    outvolume=volume.sum(1);involume=volume.sum(0)
    rows=[]
    def one(u,v):
        left=adjacency[v].copy();left[u]=0
        right=adjacency[:,u].copy();right[v]=0
        ordered=np.isfinite(early[v])&np.isfinite(recent_last[:,u])&(early[v]<recent_last[:,u])
        ordered[u]=False;ordered[v]=False
        return [math.log1p(count[u,v]),math.log1p(count[v,u]),math.log1p(outgoing[u]),math.log1p(incoming[v]),
                math.log1p(outpartners[u]),math.log1p(inpartners[v]),
                math.exp(-min(745,max(0,cutoff-last[u,v])/604800)) if np.isfinite(last[u,v]) else 0,
                math.exp(-min(745,max(0,cutoff-last[v,u])/604800)) if np.isfinite(last[v,u]) else 0,
                math.log1p(max(0,outvolume[u])),math.log1p(max(0,involume[v])),
                math.log1p(adjacency[v]@adjacency[:,u]),math.log1p(left@adjacency@right),math.log1p(ordered.sum())]
    for u,v in pairs:
        a=np.asarray(one(u,v))
        rows.append(a if directed else (a+np.asarray(one(v,u)))/2)
    return np.asarray(rows,dtype=float).reshape((-1,len(FEATURES)))


def probabilities(x, coef, intercept, mean, scale):
    z=np.clip(((x-mean)/scale)@coef+intercept,-40,40)
    return 1/(1+np.exp(-z))


def fit_logistic(x,y,regularization=1):
    """Deterministic damped Newton fit with L2 penalty; no new dependencies."""
    x=np.asarray(x);y=np.asarray(y,dtype=float);mean=x.mean(0);scale=x.std(0);scale[scale<1e-8]=1
    design=np.column_stack([np.ones(len(x)),(x-mean)/scale]);w=np.zeros(design.shape[1])
    penalty=np.full(len(w),regularization);penalty[0]=1e-8
    for _ in range(60):
        p=1/(1+np.exp(-np.clip(design@w,-40,40)))
        gradient=design.T@(p-y)+penalty*w
        hessian=(design.T*(p*(1-p)))@design+np.diag(penalty)
        step=np.linalg.solve(hessian,gradient)
        old=np.logaddexp(0,design@w).sum()-y@(design@w)+.5*np.sum(penalty*w*w)
        rate=1.
        while rate>1e-6:
            candidate=w-rate*step;z=design@candidate
            loss=np.logaddexp(0,z).sum()-y@z+.5*np.sum(penalty*candidate*candidate)
            if loss<=old:break
            rate*=.5
        w=candidate
        if np.max(np.abs(rate*step))<1e-7:break
    return dict(coefficients=w[1:].tolist(),intercept=float(w[0]),mean=mean.tolist(),scale=scale.tolist())


def metrics(y,score):
    """ROC AUC and threshold-grouped AP, with ties handled explicitly."""
    from scipy.stats import rankdata
    y=np.asarray(y,dtype=int);score=np.asarray(score);positive=y.sum();negative=len(y)-positive
    auc=(rankdata(score)[y==1].sum()-positive*(positive+1)/2)/(positive*negative) if positive and negative else None
    order=np.argsort(-score,kind='stable');ys=y[order];scores=score[order]
    ends=np.r_[np.flatnonzero(np.diff(scores)),len(scores)-1];tp=np.cumsum(ys)[ends];precision=tp/(ends+1);recall=tp/positive if positive else tp*0
    ap=float(np.sum(np.diff(np.r_[0,recall])*precision)) if positive else None
    return dict(roc_auc=float(auc) if auc is not None else None,average_precision=ap,n=len(y),positive=int(positive),negative=int(negative))


class TransactionPredictor(TemporalGraphModel):
    def __init__(self, path):
        path=Path(path);raw=path.read_bytes();self.checkpoint=json.loads(raw);self.sha256=hashlib.sha256(raw).hexdigest()
        c=self.checkpoint
        if c['version']!=VERSION or c['features']!=list(FEATURES):raise ValueError('Unsupported transaction predictor checkpoint.')
        self.nodes=c['nodes'];self.cutoff=c['forecast_origin'];self.directed=c['directed'];self.pairs=c['query_pairs']
        self.coef=np.asarray(c['coefficients']);self.mean=np.asarray(c['mean']);self.scale=np.asarray(c['scale']);self.intercept=c['intercept']

    def predict(self, graphs):
        if graphs and graphs[0].is_directed()!=self.directed:raise ValueError('Checkpoint graph mode does not match the input.')
        events=events_from_graphs(graphs,self.nodes,self.cutoff)
        x=features(events,self.pairs,len(self.nodes),self.cutoff,self.directed)
        return float(probabilities(x,self.coef,self.intercept,self.mean,self.scale).mean())

    def report(self):
        c=self.checkpoint
        return dict(name='Lightweight temporal transaction predictor',architecture='L2 logistic regression on temporal path/activity features; not TGN',
                    checkpoint_sha256=self.sha256,source_sha256=c['source_sha256'],directed=self.directed,
                    forecast_origin=self.cutoff,forecast_end=c['forecast_end'],queries=len(self.pairs),
                    query_pairs=[[self.nodes[u],self.nodes[v]] for u,v in self.pairs],
                    output='Mean score of a fixed set of observed transfers in the first held-out week; not a fraud probability.',
                    coefficients=[dict(feature=f,coefficient=float(w)) for f,w in zip(FEATURES,self.coef)],
                    evaluation=c['evaluation'],training=c['training'],
                    notes=[f"History contains {c['training']['observed_events_before_forecast']} of {c['training']['raw_events']} source events; {c['training']['withheld_events']} future events are withheld.",
                           'Training occurs offline; coefficients, scaling and query pairs are frozen during explanations.',
                           'All compared models use the same pre-forecast history. Future test transactions are excluded from transformations.',
                           'Topology-only added edges use the snapshot midpoint as an explicitly assumed event time.',
                           'Fixed cohort selected from the supplied file: transductive, not an inductive account-discovery benchmark.',
                           'Case-control sampled scores are not calibrated population probabilities or manipulation labels.'])
