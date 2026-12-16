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
