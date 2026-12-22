import numpy as np
import torch
from torch import nn

class TransformerRegressor:
    def fit(self,X,y):
        torch.manual_seed(42)
        torch.set_num_threads(2)
        self.mu=X[:,1:].mean(0)
        self.sd=np.maximum(X[:,1:].std(0),1e-8)
        self.scale=max(y.std(),1e-8)
        self.net=Encoder()
        opt=torch.optim.AdamW(self.net.parameters(),lr=.001)
        features=self.features(X)
        target=torch.tensor(y/self.scale,dtype=torch.float32)
        self.net.train()
        for epoch in range(12):
            for idx in torch.randperm(len(X)).split(256):
                loss=nn.functional.mse_loss(self.net(features[idx]),target[idx])
                opt.zero_grad()
                loss.backward()
                nn.utils.clip_grad_norm_(self.net.parameters(),1.)
                opt.step()
        return self
    def features(self,X):
        return torch.tensor(np.column_stack([X[:,0],(X[:,1:]-self.mu)/self.sd]),dtype=torch.float32)
    def predict(self,X):
        self.net.eval()
        with torch.no_grad():
            return torch.cat([self.net(x) for x in self.features(X).split(512)]).numpy()*self.scale

class Encoder(nn.Module):
    def __init__(self):
        super().__init__()
        self.proj=nn.Linear(4,32)
        self.pos=nn.Parameter(torch.zeros(1,6,32))
        self.encoder=nn.TransformerEncoder(nn.TransformerEncoderLayer(32,4,64,.1,batch_first=True),2)
        self.head=nn.Linear(32,1)
    def forward(self,x):
        tokens=torch.cat([x[:,1:].reshape(-1,6,3),x[:,:1,None].expand(-1,6,1)],dim=-1)
        return self.head(self.encoder(self.proj(tokens)+self.pos).mean(1)).squeeze(-1)
