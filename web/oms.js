'use strict'
// Prices and cash in cents, quantities in millionths. All execution is local.
class Paper {
 constructor(account, saved){
  this.s=saved||{account,cash:10000000,opening:10000000,events:[],orders:[],positions:{},marks:{},halt:false}
  this.books={}
 }
 log(kind,detail={}){
  this.s.events.push({...detail,kind,seq:this.s.events.length,at:Date.now(),cash:this.s.cash})
 }
 position(symbol){return this.s.positions[symbol]??={qty:0,basis:0,realized:0}}
 active(){return this.s.orders.filter(o=>o.left>0)}
 cost(q,p){return Math.ceil(q*p/1e6*1.001)}
 available(){
  return this.s.cash-this.active().reduce((n,o)=>n+(o.buy?this.cost(o.left,o.limit):0),0)
 }
 equity(){
  return this.s.cash+Object.entries(this.s.positions).reduce((n,[k,p])=>n+Math.round(p.qty*this.s.marks[k]/1e6),0)
 }
 guard(){
  const day=new Date().toISOString().slice(0,10),s=this.s
  if(day!==s.day){s.day=day;s.opening=this.equity();s.loss=false;this.log('opening',{equity:s.opening})}
  if(!s.loss && this.equity()<=s.opening-200000){s.loss=true;this.pause(true)}
 }
 pause(flag){
  if(!flag&&this.s.loss)return
  this.s.halt=flag
  this.log(flag?'halt':'resume',{loss:!!this.s.loss})
  if(flag)for(const o of this.active())this.cancel(o.id)
 }
 cancel(id,reason='cancelled'){
  const o=this.active().find(x=>x.id===id)
  if(!o)return false
  this.log(reason,{id,remaining:o.left})
  o.left=0;o.status=reason
  return true
 }
 quote(symbol,rows,source){
  if(!rows.length||rows.some(r=>r.length!==4||!r.every(v=>Number.isFinite(v)&&v>0)||r[0]>=r[2]))throw Error('Invalid depth')
  const previous=this.books[symbol]
  this.books[symbol]={rows:rows.map(([b,q,a,u])=>[Math.round(b*100),Math.floor(q*1e6),Math.round(a*100),Math.floor(u*1e6)]),source}
  const book=this.books[symbol]
  book.reported=book.rows.map(r=>r.slice())
  // Only newly displayed size replenishes a consumed price within a connection.
  if(previous&&source.startsWith('Live ')){
   for(const row of book.rows)for(const i of [0,2]){
    const j=previous.rows.findIndex(x=>x[i]===row[i])
    if(j>=0)row[i+1]=Math.max(0,row[i+1]-previous.reported[j][i+1]+previous.rows[j][i+1])
   }
  }
  this.s.marks[symbol]=Math.round((rows[0][0]+rows[0][2])*50)
  this.guard()
  for(const o of this.active().filter(x=>x.symbol===symbol).sort((a,b)=>a.buy!==b.buy?Number(b.buy)-Number(a.buy):a.buy?b.limit-a.limit:a.limit-b.limit))this.match(o)
 }
 submit(id,symbol,buy,qty,limit=0,replace=null){
  this.guard()
  const s=this.s,b=this.books[symbol],o={id,symbol,buy,qty,limit,replace}
  const reject=why=>{this.log('reject',{...o,why});return why}
  if(s.halt||!b)return reject('Suspended or no quote')
  if(!Number.isSafeInteger(qty)||qty<1||qty>100e6||!Number.isSafeInteger(limit)||limit<0||limit>1e8)return reject('Invalid quantity or price')
  if(s.orders.some(x=>x.id===id))return reject('Duplicate ID')
  const rest=this.active().filter(x=>x.id!==replace)
  if(rest.some(x=>x.symbol===symbol&&x.buy===buy&&x.qty===qty&&x.limit===limit))return reject('Duplicate open order')
  const p=this.position(symbol),same=rest.filter(x=>x.symbol===symbol&&x.buy===buy)
  const total=qty+same.reduce((n,x)=>n+x.left,0)
  if(!buy&&total>p.qty)return reject('Insufficient free position')
  const worst=limit||Math.max(...b.rows.map(r=>r[2]))
  if(buy&&(total+p.qty)*Math.max(worst,s.marks[symbol])/1e6>5000000)return reject('Position cap $50,000')
  if(buy&&this.cost(qty,worst)+rest.reduce((n,x)=>n+(x.buy?this.cost(x.left,x.limit):0),0)>s.cash)return reject('Insufficient buying power')
  if(replace&&!this.cancel(replace,'replaced'))return reject('Order no longer open')
  Object.assign(o,{left:qty,status:'open'})
  s.orders.push(o);this.log('accepted',{...o,source:b.source})
  this.match(o)
  return o.status
 }
 match(o){
  const {id,buy,symbol,limit}=o,s=this.s,b=this.books[symbol],p=this.position(symbol)
  for(const row of b.rows){
   const i=buy?2:0,price=row[i],q=Math.min(o.left,row[i+1])
   if(!o.left||limit&&(buy?price>limit:price<limit))break
   if(!q)continue
   const amount=buy?this.cost(q,price):Math.floor(q*price/1e6*.999)
   if(buy&&(amount+this.cost(o.left-q,limit)>this.available()+this.cost(o.left,limit)||
     (p.qty+q)*s.marks[symbol]/1e6>5000000)){this.cancel(id,'risk cancelled');break}
   if(buy){p.qty+=q;p.basis+=amount;s.cash-=amount}
   else{
    const basis=Math.round(p.basis*q/p.qty)
    p.qty-=q;p.basis-=basis;p.realized+=amount-basis;s.cash+=amount
   }
   row[i+1]-=q;o.left-=q;o.status=o.left?'partial':'filled'
   this.log('fill',{id,symbol,buy,q,price,amount,remaining:o.left,source:b.source,mark:s.marks[symbol]})
   this.guard()
  }
  if(!limit&&o.left)this.cancel(id,'IOC expired')
 }
}
if(typeof module!=='undefined')module.exports=Paper
