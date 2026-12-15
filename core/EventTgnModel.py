"""Frozen, real-event TGN adapter. Offline fitting; reset and replay per query.

Uses PyG TGNMemory (GRU updates, ordered endpoint messages), temporal graph
attention, and an ordered link decoder. Directed attention propagates only along
observed directions. Undirected scores average both endpoint orders.
"""
import hashlib
import json
from pathlib import Path
import numpy as np
import torch
from torch import nn
from torch_geometric.nn import TransformerConv
from torch_geometric.nn.models.tgn import TGNMemory, IdentityMessage, LastAggregator, LastNeighborLoader, TimeEncoder
from .TemporalGraphModel import TemporalGraphModel
from .TransactionPredictor import events_from_graphs


class DayTimeEncoder(TimeEncoder):
    def forward(self,t):return super().forward(t/86400000.)


class EventNetwork(nn.Module):
    def __init__(self,nodes,directed=True):
        super().__init__();self.directed=directed;self.n=nodes
        self.memory=TGNMemory(nodes,2,16,8,IdentityMessage(2,16,8),LastAggregator())
        self.memory.time_enc=DayTimeEncoder(8)
        self.attention=TransformerConv(16,8,heads=2,dropout=0,edge_dim=10)
        self.decoder=nn.Sequential(nn.Linear(32,16),nn.ReLU(),nn.Linear(16,1))
        self.loader=LastNeighborLoader(nodes,size=10)
        self.reset()

    def reset(self):
        self.memory.reset_state();self.loader.reset_state();self.seen=[]

    def ingest(self,events,origin):
        if not events:return
        src=torch.tensor([e[0] for e in events],dtype=torch.long)
        dst=torch.tensor([e[1] for e in events],dtype=torch.long)
        t=torch.tensor([round((e[2]-origin)*1000) for e in events],dtype=torch.long)
        # Raw units are unverified; log scaling avoids huge-integer overflow.
        msg=torch.tensor([[np.log1p(max(0,float(e[3])))/60,1.] for e in events],dtype=torch.float32)
        self.memory.update_state(src,dst,t,msg);self.loader.insert(src,dst)
        self.seen.extend(zip(src.tolist(),dst.tolist(),t.tolist(),msg.tolist()))

    def replay(self,events,origin):
        events=sorted(events,key=lambda e:(e[2],e[0],e[1],e[3]))
        for start in range(0,len(events),128):self.ingest(events[start:start+128],origin)

    def score(self,pairs):
        nodes=torch.arange(self.n)
        n_id,edge_index,e_id=self.loader(nodes)
        z,last=self.memory(n_id)
        if len(e_id):
            rows=[self.seen[i] for i in e_id.tolist()]
            times=torch.tensor([r[2] for r in rows])
            messages=torch.tensor([r[3] for r in rows])
            if self.directed:
                src=torch.tensor([r[0] for r in rows]);dst=torch.tensor([r[1] for r in rows])
                mask=(n_id[edge_index[0]]==src)&(n_id[edge_index[1]]==dst)
                edge_index=edge_index[:,mask];times=times[mask];messages=messages[mask]
            relative=last[edge_index[0]]-times
            attributes=torch.cat((self.memory.time_enc(relative.to(z.dtype)),messages),dim=-1)
            z=self.attention(z,edge_index,attributes)
        else:z=self.attention(z,torch.empty((2,0),dtype=torch.long),torch.empty((0,10)))
        assoc=torch.empty(self.n,dtype=torch.long);assoc[n_id]=torch.arange(len(n_id))
        u=torch.tensor([p[0] for p in pairs]);v=torch.tensor([p[1] for p in pairs])
        a,b=z[assoc[u]],z[assoc[v]]
        logits=self.decoder(torch.cat((a,b),dim=-1)).view(-1)
        if not self.directed:logits=(logits+self.decoder(torch.cat((b,a),dim=-1)).view(-1))/2
        return logits

    def frozen_state(self):
        # Recurrent buffers are runtime state, never checkpointed training history.
        return {k:v.detach().tolist() for k,v in self.state_dict().items() if k not in ('memory.memory','memory.last_update','memory._assoc')}

    def load_frozen(self,state):
        current=self.state_dict()
        for k,v in state.items():current[k]=torch.tensor(v,dtype=current[k].dtype)
        self.load_state_dict(current);self.eval();self.reset()


class EventTgnModel(TemporalGraphModel):
    def __init__(self,path):
        raw=Path(path).read_bytes();self.checkpoint=json.loads(raw);self.sha=hashlib.sha256(raw).hexdigest()
        c=self.checkpoint;self.cutoff=c['forecast_origin'];self.net=EventNetwork(len(c['nodes']),c['directed']);self.net.load_frozen(c['state'])
        torch.set_num_threads(1)

    def predict(self,graphs):
        c=self.checkpoint
        events=events_from_graphs(graphs,c['nodes'],self.cutoff)
        if not c['directed']:events=[(min(u,v),max(u,v),t,w) for u,v,t,w in events]
        self.net.eval();self.net.reset()
        with torch.no_grad():
            self.net.replay(events,c['time_origin'])
            return float(self.net.score(c['query_pairs']).sigmoid().mean())

    def report(self):
        c=self.checkpoint
        return dict(name='Event TGN — temporal transaction links',architecture='PyG TGNMemory + directional TransformerConv + ordered link decoder; 16-dimensional memory',
            directed=c['directed'],source_sha256=c['source_sha256'],checkpoint_sha256=self.sha,
            output='Mean sampled link score on fixed held-out next-week positive pairs',forecast_origin=c['forecast_origin'],forecast_end=c['forecast_end'],
            queries=len(c['query_pairs']),training=c['training'],evaluation=c['evaluation'],coefficients=[],
            training_seeds=c['training_seeds'],notes=[
                'This is a trained temporal graph neural model, distinct from the lightweight logistic predictor.',
                'Memory is reset and real timestamped history is replayed for every prediction. No online fitting occurs.',
                'Event times are represented as milliseconds relative to the source origin; time encodings use days. Equal-time interactions use a deterministic endpoint order within replay batches.',
                'Directed messages preserve ordered endpoints; graph attention follows observed directions. Undirected readout is symmetric.',
                'Checkpoint and epoch selection use validation AP only. The test period is held out. The account cohort is transductive (selected from the complete source).',
                'Scores use sampled negatives and are not calibrated population probabilities or fraud labels.',
                'Topology-only inserted ties are represented by a synthetic midpoint event; this is a modelling assumption.',
                'Model-seed variation is offline link-prediction variation; it is not multi-seed explanation stability.'])
