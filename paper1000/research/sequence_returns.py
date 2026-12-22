"""Offline sequence forecast, chronological purged development validation."""
import json,sys
from pathlib import Path
import numpy as np
import torch
from torch import nn
from research import v3
import simulator as sim

class Model(nn.Module):
    def __init__(self,features=2):
        super().__init__()
        self.proj=nn.Linear(features,32)
        self.pos=nn.Parameter(torch.zeros(1,48,32))
        self.enc=nn.TransformerEncoder(nn.TransformerEncoderLayer(32,4,64,.1,batch_first=True),2)
        self.head=nn.Linear(32,4)
    def forward(self,x):
        return self.head(self.enc(self.proj(x)+self.pos).mean(1))

def main():
    enriched='--ohlcv' in sys.argv
    torch.manual_seed(42)
    torch.set_num_threads(2)
    horizons=(15,30,60,240)
    rows=[]
    for a in sim.ASSETS:
        path=Path(sys.argv[1])/(a+".json")
        s=v3.load(path)
        candles={int(row[0]):row for row in json.loads(path.read_text())}
        for t in sorted(s):
            if t%900: continue
            if any(k not in s for k in range(t-14400,t+14401,60)): continue
            p=np.array([s[k] for k in range(t-14400,t+1,300)])
            x=np.column_stack([np.diff(np.log(p)),np.full(48,float(a=="BTC"))])
            if enriched:
                blocks=[np.array([candles[k] for k in range(e-240,e+1,60)]) for e in range(t-14100,t+1,300)]
                extra=[]
                for b in blocks:
                    volume=b[:,5]; close=b[:,4]; total=volume.sum()
                    extra.append([np.log1p(total),np.log(b[:,2].max()/b[:,1].min()),np.log(close[-1]/b[0,3]),close[-1]/(np.dot(volume,close)/total)-1 if total>0 else 0.])
                x=np.column_stack([x,np.array(extra)])
            y=[np.log(s[t+h*60]/s[t+60]) for h in horizons]
            rows.append((t,x,y))
    rows.sort(key=lambda r:r[0])
    start,end=rows[0][0],rows[-1][0]
    cut=start+.5*(end-start); dev=start+.7*(end-start)
    train=[r for r in rows if r[0]+14400<cut]
    val=[r for r in rows if cut<=r[0] and r[0]+14400<dev]
    X=np.array([r[1] for r in train]); Y=np.array([r[2] for r in train])
    V=np.array([r[1] for r in val]); A=np.array([r[2] for r in val])
    cols=[0]+list(range(2,X.shape[2]))
    mu=X[:,:,cols].mean(axis=(0,1)); scale=np.maximum(X[:,:,cols].std(axis=(0,1)),1e-8)
    X[:,:,cols]=(X[:,:,cols]-mu)/scale; V[:,:,cols]=(V[:,:,cols]-mu)/scale
    ys=np.maximum(Y.std(0),1e-8)
    X=torch.tensor(X,dtype=torch.float32); Y=torch.tensor(Y/ys,dtype=torch.float32)
    model=Model(X.shape[2]); opt=torch.optim.AdamW(model.parameters(),lr=.001)
    for _ in range(12):
        model.train()
        for idx in torch.randperm(len(X)).split(128):
            loss=nn.functional.mse_loss(model(X[idx]),Y[idx])
            opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(model.parameters(),1); opt.step()
    model.eval()
    with torch.no_grad():
        P=torch.cat([model(x) for x in torch.tensor(V,dtype=torch.float32).split(256)]).numpy()*ys
    cost=np.log((1+sim.FEE)*(1+sim.SLIP)/((1-sim.FEE)*(1-sim.SLIP)))
    out={"ohlcv":enriched,"train":len(train),"validation":len(val),"horizons":{}}
    for i,h in enumerate(horizons):
        d={"mae":float(abs(P[:,i]-A[:,i]).mean()),"zero_mae":float(abs(A[:,i]).mean())}
        for m in (1,2):
            net=A[P[:,i]>m*cost,i]-m*cost
            d[str(m)]={"signals":len(net),"mean_net_log_return":float(net.mean()) if len(net) else None,"positive_fraction":float((net>0).mean()) if len(net) else None}
        out["horizons"][str(h)]=d
    print(json.dumps(out,indent=2,allow_nan=False))
if __name__=="__main__": main()
