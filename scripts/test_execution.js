const simulate=require('../web/execution.js'),assert=require('node:assert/strict')
for(const q of [1,17,250,2000,5500,100000])for(const side of ['Buy','Sell'])for(const m of ['TWAP','VWAP','Iceberg']){
 const a=simulate(q,m,side,'Best net'),b=simulate(q,m,side,'Venue A')
 assert(a.filled<=q && a.filled>=b.filled && Number.isFinite(a.cost))
 assert.equal(a.filled,a.rows.reduce((n,r)=>n+r[2],0))
 assert.equal(a.rows.at(-1)[5],q-a.filled)
 if(m==='Iceberg')assert(a.filled<=2000)
 if(m==='VWAP'&&q===2000)assert.equal(a.filled,q)
}
assert.throws(()=>simulate(-1,'TWAP','Buy','Venue A'))
console.log('36 execution cases passed')
const study=require('../web/replay.js')
const bars=Array.from({length:80},(_,i)=>[new Date(Date.UTC(2025,0,i+1)).toISOString().slice(0,10),100,100.1,98,100,10000+i*10])
const cfg={days:60,qty:600,cap:20,half:50,fee:1,slip:2,impact:50,participation:1,side:1}
const fill=(sign,p,n)=>n
for(const side of [1,-1]){
 const r=study(bars,{...cfg,side},fill)
 assert.equal(r.position,20)
 assert(r.maker.every(x=>Math.abs(x.position)<=cfg.cap))
 for(const o of r.orders){
  assert.equal(o.filled,600)
  assert(o.shortfall>3 && o.vsVWAP>3)
  assert(o.rows.every(x=>x.n<=1000))
 }
 const free=study(bars,{...cfg,side,fee:0,slip:0,impact:0},fill)
 assert(free.orders.every(x=>x.shortfall===0))
 const limited=study(bars,{...cfg,side,qty:100000},fill)
 assert(limited.orders.every(x=>x.filled<100000 && x.rows.every((v,i)=>v.n<=bars[i+20][5]*.01)))
 const changed=structuredClone(bars)
 changed.at(-1)[5]*=100
 assert.equal(study(changed,cfg,fill).orders[1].rows[0].request,r.orders[1].rows[0].request)
}
assert.equal(study(bars,cfg,()=>0).position,0)
assert.equal(study(bars.map(([d,o,h,l,p,v])=>[d,o,102,l,p,v]),cfg,fill).position,0)
assert.throws(()=>study(bars,{...cfg,cap:-1},fill))
console.log('Passed cost, inventory, volume and execution checks')
