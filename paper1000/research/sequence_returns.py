"""Offline sequence forecast, chronological purged development validation."""
import json,sys
from pathlib import Path
import numpy as np
import torch
from torch import nn
from research import v3
import simulator as sim

class Model(nn.Module):
    def __init__(self):
        super().__init__()
        self.proj=nn.Linear(2,32)
        self.pos=nn.Parameter(torch.zeros(1,48,32))
        self.enc=nn.TransformerEncoder(nn.TransformerEncoderLayer(32,4,64,.1,batch_first=True),2)
        self.head=nn.Linear(32,4)
    def forward(self,x):
        return self.head(self.enc(self.proj(x)+self.pos).mean(1))

def main():
    torch.manual_seed(42)
    torch.set_num_threads(2)
    horizons=(15,30,60,240)
    rows=[]
    for a in sim.ASSETS:
        s=v3.load(Path(sys.argv[1])/(a+".json"))
        for t in sorted(s):
            if t%900: continue
            if any(k not in s for k in range(t-14400,t+14401,60)): continue
            p=np.array([s[k] for k in range(t-14400,t+1,300)])
            x=np.column_stack([np.diff(np.log(p)),np.full(48,float(a=="BTC"))])
            y=[np.log(s[t+h*60]/s[t+60]) for h in horizons]
            rows.append((t,x,y))
    rows.sort(key=lambda r:r[0])
    start,end=rows[0][0],rows[-1][0]
    cut=start+.5*(end-start); dev=start+.7*(end-start)
    train=[r for r in rows if r[0]+14400<cut]
    val=[r for r in rows if cut<=r[0] and r[0]+14400<dev]
    X=np.array([r[1] for r in train]); Y=np.array([r[2] for r in train])
    V=np.array([r[1] for r in val]); A=np.array([r[2] for r in val])
    scale=max(X[:,:,0].std(),1e-8)
    X[:,:,0]/=scale; V[:,:,0]/=scale
    ys=np.maximum(Y.std(0),1e-8)
    X=torch.tensor(X,dtype=torch.float32); Y=torch.tensor(Y/ys,dtype=torch.float32)
    model=Model(); opt=torch.optim.AdamW(model.parameters(),lr=.001)
    for _ in range(12):
        model.train()
        for idx in torch.randperm(len(X)).split(128):
            loss=nn.functional.mse_loss(model(X[idx]),Y[idx])
            opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(model.parameters(),1); opt.step()
    model.eval()
    with torch.no_grad():
        P=torch.cat([model(x) for x in torch.tensor(V,dtype=torch.float32).split(256)]).numpy()*ys
    cost=np.log((1+sim.FEE)*(1+sim.SLIP)/((1-sim.FEE)*(1-sim.SLIP)))
    out={"train":len(train),"validation":len(val),"horizons":{}}
    for i,h in enumerate(horizons):
        d={"mae":float(abs(P[:,i]-A[:,i]).mean()),"zero_mae":float(abs(A[:,i]).mean())}
        for m in (1,2):
            net=A[P[:,i]>m*cost,i]-m*cost
            d[str(m)]={"signals":len(net),"mean_net_log_return":float(net.mean()) if len(net) else None,"positive_fraction":float((net>0).mean()) if len(net) else None}
        out["horizons"][str(h)]=d
    print(json.dumps(out,indent=2,allow_nan=False))
if __name__=="__main__": main()
