// Coinbase level2_batch sends absolute size by price. Do not mix connections.
class Depth {
  constructor(){this.ready=false;this.bids=new Map();this.asks=new Map()}
  set(side,p,s){
    const price=Number(p),size=Number(s)
    if(!Number.isFinite(price)||price<=0||!Number.isFinite(size)||size<0)throw Error('Bad quote')
    if(size===0)side.delete(price)
    else side.set(price,size)
  }
  apply(msg){
    if(msg.type==='snapshot'){
      this.bids.clear();this.asks.clear()
      for(const [p,s] of msg.bids)this.set(this.bids,p,s)
      for(const [p,s] of msg.asks)this.set(this.asks,p,s)
      this.ready=true
    }else if(msg.type==='l2update'){
      if(!this.ready)throw Error('Missing snapshot')
      for(const [side,p,s] of msg.changes){
        if(!['buy','sell'].includes(side))throw Error('Bad side')
        this.set(side==='buy'?this.bids:this.asks,p,s)
      }
    }
  }
  top(n=20){
    if(!this.ready)throw Error('Waiting for snapshot')
    const bids=Array.from(this.bids.keys()).sort((a,b)=>b-a).slice(0,n)
    const asks=Array.from(this.asks.keys()).sort((a,b)=>a-b).slice(0,n)
    if(!bids.length||!asks.length||bids[0]>=asks[0])throw Error('Invalid spread')
    return bids.slice(0,asks.length).map((p,i)=>[p,this.bids.get(p),asks[i],this.asks.get(asks[i])])
  }
}
if(typeof module!=='undefined')module.exports=Depth
