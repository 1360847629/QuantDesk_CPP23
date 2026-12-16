'use strict';
const el=id=>document.getElementById(id),fmt=(n,d=2)=>n.toFixed(d);
const stats=(id,items)=>el(id).innerHTML=items.map(([k,v])=>'<div>'+k+'<b>'+v+'</b></div>').join('');
function line(key,value,width=0,red=false){
 const c=red?'255,134,154':'82,226,191';
 return '<div class="line" style="background:linear-gradient(90deg,rgba('+c+',.19) '+width+'%,transparent '+width+'%)"><span>'+key+'</span><span>'+value+'</span></div>';
}
let product='BTC-USD',generation=0;
const asset=()=>product.split('-')[0];
let socket,timer,source,events,depth,trades,mids,sim,dirty,last,bookTime;
function pause(message){
 clearInterval(timer);
 const old=socket;socket=null;
 if(old)old.close();
 el('state').className='';
 el('state').textContent=message;dirty=true;
}
function reset(name){
 pause(name);source=name;events=[];depth=null;trades=[];mids=[];dirty=true;
 sim={pos:0,cash:0,volume:0,offered:0,cost:0,pending:[],q:null};
}
function setting(id){
 const input=el(id);
 return Math.min(+input.max,Math.max(0,+input.value||0));
}
function ingest(e){
 events.push(e);dirty=true;
 const [t,kind,a,b,size]=e;
 if(kind==='D'){
  depth=e;
  const off=setting('offset')/100;
  sim.pending.push({at:t+setting('delay'),buy:a[0][0]-off,sell:b[0][0]+off,bid:.001,ask:.001});
 }else{
  trades.unshift(e);trades.length=Math.min(10,trades.length);
 }
 while(sim.pending.length && sim.pending[0].at<=t){
  const q=sim.pending.shift();
  if(!sim.q||q.buy!==sim.q.buy||q.sell!==sim.q.sell||sim.q.bid<.001||sim.q.ask<.001){
   sim.q=q;sim.offered+=.002;
  }
 }
 const q=sim.q;
 if(kind==='T'&&q){
  const buy=a==='buy',side=buy?'bid':'ask',sign=buy?1:-1,px=buy?q.buy:q.sell;
  if(sign*(px-b)>=-1e-9){
   const amount=Math.max(0,Math.min(q[side],size,.005-sign*sim.pos));
   sim.pos+=sign*amount;q[side]-=amount;sim.volume+=amount;
   sim.cash-=sign*px*amount;sim.cost+=px*amount*(setting('fee')+setting('slip'))/10000;
  }
 }
 mids.push((depth[2][0][0]+depth[3][0][0])/2);
 if(mids.length>120)mids.shift();
 if(events.length>10000){
  // Keep replay bounded and start every export with a complete depth frame.
  const start=events.findIndex((row,i)=>i>=500 && row[1]==='D');
  if(start<0)events.splice(1,500);
  else events.splice(0,start);
 }
}
function replay(){
 const data=events;
 reset(source);data.forEach(ingest);pause('Replay complete · '+source);
}
el('replay').onclick=replay;
for(const id of ['offset','fee','slip','delay'])el(id).onchange=replay;
el('stop').onclick=()=>pause('Paused · '+source);
function demo(){
 reset('Synthetic demo');
 let i=0;
 function step(){
  const p=({BTC:95000,ETH:3000,SOL:150,LTC:80})[asset()]+Math.round(10*Math.sin(i/10))/100,t=1700000000000+i*200;
  const levels=s=>Array.from({length:5},(_,j)=>[+(p+s*(1+j)*.01).toFixed(2),.1+((i+j*3+s+12)%11)/10]);
  ingest([t,'D',levels(-1),levels(1)]);
  ingest([t+110,'T',i%3?'sell':'buy',+(p+(i%3?.01:-.01)).toFixed(2),.0008]);
  i++;
 }
 for(let j=0;j<20;j++)step();
 timer=setInterval(step,200);
}
el('demo').onclick=()=>{el('live').textContent='Connect Coinbase';demo()};
function valid(n){return Number.isFinite(n)&&n>0&&n<1e10}
function levels(x,dir){
 return Array.isArray(x)&&x.length>0&&x.length<=5&&x.every((r,i)=>Array.isArray(r)&&r.length===2&&r.every(valid)&&(!i||dir*(r[0]-x[i-1][0])>0));
}
function check(e){
 if(!Array.isArray(e)||!Number.isSafeInteger(e[0])||e[0]<0||e[0]>8e15)return false;
 const [,k,a,b,v]=e;
 return k==='D'?e.length===4&&levels(a,-1)&&levels(b,1)&&a[0][0]<b[0][0]:
 k==='T'&&e.length===5&&['buy','sell'].includes(a)&&valid(b)&&valid(v);
}
el('file').onchange=async function(){
 const f=this.files[0];if(!f)return;
 this.value='';
 try{
  if(f.size>8000000)throw Error();
  const version=generation, payload=JSON.parse(await f.text());
  if(version!==generation)return;
  const rows=Array.isArray(payload)&&product==='BTC-USD'?payload:payload.product===product?payload.events:null;
  if(!Array.isArray(rows)||rows.length>10000||rows[0][1]!=='D'||!rows.every((e,i)=>check(e)&&(!i||e[0]>=rows[i-1][0])))throw Error();
  reset('Imported ticks');rows.forEach(ingest);pause('Replay complete · imported data');
 }catch{alert('Select a matching instrument and valid QuantDesk tick export (up to 10,000 events).')}
};
el('save').onclick=()=>{
 if(!events.length)return;
 const a=document.createElement('a');
 a.href=URL.createObjectURL(new Blob([JSON.stringify({product,events})],{type:'application/json'}));
 a.download=source.split(' ')[0]+'-'+product+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
el('live').onclick=()=>{
 reset('Coinbase '+product);
 el('state').textContent='Connecting to Coinbase…';
 el('live').textContent='Reconnect Coinbase';
 const books=[new Map(),new Map()],seen=new Set();
 last=bookTime=Date.now();
 const fail=()=>pause('Feed unavailable · paused, reconnect to retry');
 try{socket=new WebSocket('wss://ws-feed.exchange.coinbase.com')}catch{return fail()}
 const ws=socket;
 ws.onopen=()=>{if(socket===ws)ws.send(JSON.stringify({type:'subscribe',product_ids:[product],channels:['level2_batch','matches']}))};
 ws.onclose=ws.onerror=()=>{if(socket===ws)fail()};
 ws.onmessage=msg=>{
  if(ws!==socket)return;
  try{
   const m=JSON.parse(msg.data);
   if(m.type==='error')return fail();
   if(m.product_id!==product)return;
   const t=Math.max(Date.now(),events.at(-1)?.[0]||0);
   let e;
   if(m.type==='match'&&depth){
    if(seen.has(m.trade_id))return;
    if(seen.size>=10000)seen.delete(seen.values().next().value);
    seen.add(m.trade_id);e=[t,'T',m.side,+m.price,+m.size];
   }else if(m.type==='snapshot'||(m.type==='l2update'&&depth)){
    if(m.type==='snapshot'){
     [m.bids,m.asks].forEach((rows,i)=>{
      books[i].clear();for(const [p,q] of rows)books[i].set(+p,+q);
     });
    }else for(const [s,p,q] of m.changes){
     const map=books[s==='buy'?0:1];
     if(+q)map.set(+p,+q);else map.delete(+p);
    }
    e=[t,'D',...books.map((map,i)=>{
     const top=[];
     for(const row of map){
      if(top.length===5&&(i?row[0]>=top[4][0]:row[0]<=top[4][0]))continue;
      top.push(row);top.sort((x,y)=>i?x[0]-y[0]:y[0]-x[0]);if(top.length>5)top.pop();
     }
     return top;
    })];
    bookTime=Date.now();
   }else return;
   if(!check(e))return fail();
   last=Date.now();el('state').className='active';el('state').textContent='Live · Coinbase';ingest(e);
  }catch{fail()}
 };
 timer=setInterval(()=>{if(Date.now()-bookTime>30000)fail()},500);
};
function render(){
 if(!dirty)return;dirty=false;
 el('info').textContent=source+' · '+events.length+' buffered events · '+(depth?'Last depth '+new Date(depth[0]).toISOString():socket?'Waiting for a depth snapshot':'No depth available');
 if(!depth){
  for(const id of ['book','prints','range','metrics','results'])el(id).textContent='';
  el('trace').setAttribute('points','');return;
 }
 const [,,b,a]=depth,mid=mids.at(-1),sum=r=>r.reduce((s,x)=>s+x[1],0),bid=sum(b),ask=sum(a);
 stats('metrics',[['Mid · USD',fmt(mid)],['Spread · USD',fmt(a[0][0]-b[0][0])],['Imbalance',fmt(100*(bid-ask)/(bid+ask),1)+'%'],['Bid depth',fmt(bid,4)],['Ask depth',fmt(ask,4)]]);
 const max=Math.max(...[...a,...b].map(x=>x[1]));
 el('book').innerHTML=[a.slice().reverse(),b].map((r,i)=>r.map(([p,q])=>line((i?'Bid ':'Ask ')+fmt(p),fmt(q,6),100*q/max,!i)).join('')).join('');
 el('prints').innerHTML=trades.map(([t,,s,p,q])=>line(new Date(t).toISOString().slice(11,19)+' '+s,fmt(p)+' · '+fmt(q,6),100,s==='sell')).join('')||'Awaiting trades';
 const low=Math.min(...mids),high=Math.max(...mids);
 el('trace').setAttribute('points',mids.map((p,i)=>[800*i/Math.max(1,mids.length-1),high===low?45:85-80*(p-low)/(high-low)].join(',')).join(' '));
 el('range').textContent='MIDPRICE · LAST '+mids.length+' EVENTS · $'+fmt(low)+' – $'+fmt(high);
 stats('results',[['Net P&L · USD',fmt(sim.cash+sim.pos*mid-sim.cost,4)],['Inventory · '+asset(),fmt(sim.pos,6)],['Filled · '+asset(),fmt(sim.volume,6)],['Fill rate',sim.offered?fmt(100*sim.volume/sim.offered,1)+'%':'—'],['Costs · USD',fmt(sim.cost,4)]]);
}
function switchMarket(){
 generation++;
 product=el('instrument').value;
 const crypto=product.endsWith('-USD');
 reset(crypto?'Connecting…':'Chart · may be delayed');
 el('marketName').textContent='MARKETS / '+product;
 el('cryptoPanel').hidden=!crypto;
 el('equity').hidden=crypto;
 el('widget').replaceChildren();
 el('mode').textContent=crypto?'Crypto · Level 2 + simulated fills':'US market · price chart';
 render();
 if(crypto){
  document.querySelectorAll('.base').forEach(n=>n.textContent=asset());
  el('live').click();return;
 }
 const name=product,version=generation;
 const venue=['SPY','IWM','DIA'].includes(name)?'AMEX':'NASDAQ';
 const symbol=venue+':'+name;
 el('ticker').textContent=name+' · '+venue+' · 1 minute';
 el('lookup').textContent=name;
 el('external').href='https://www.tradingview.com/chart/?symbol='+encodeURIComponent(symbol);
 el('daily').textContent='';
 fetch('feeds/desk.json').then(r=>r.json()).then(data=>{
  const bars=data.bars?.[name];
  if(version!==generation||!bars?.length)return;
  const [date,o,h,l,c]=bars.at(-1);
  stats('daily',[['Daily bar',date],['Open',fmt(o)],['High',fmt(h)],['Low',fmt(l)],['Close',fmt(c)]]);
 }).catch(()=>{});
 // A separate frame prevents a late widget response from replacing a new selection.
 const frame=document.createElement('iframe');
 frame.title=name+' TradingView chart';
 frame.referrerPolicy='no-referrer';
 const config={symbol,interval:'1',timezone:'America/New_York',theme:'dark',style:'1',locale:'en',autosize:true,allow_symbol_change:false,hide_side_toolbar:true,save_image:false};
 frame.srcdoc='<!doctype html><style>body,html{background:#101a28;height:100%;margin:0}a{color:#52e2bf}</style>'+
  '<div class="tradingview-widget-container" style="height:100%;width:100%"><div class="tradingview-widget-container__widget" style="height:calc(100% - 32px);width:100%"></div>'+
  '<div class="tradingview-widget-copyright"><a href="https://www.tradingview.com/" target="_blank" rel="noopener">Track all markets on TradingView</a></div>'+
  '<script src="https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js" async>'+JSON.stringify(config)+'</script></div>';
 el('widget').append(frame);
}
el('instrument').onchange=switchMarket;
setInterval(render,150);
const selected=new URLSearchParams(location.search).get('symbol');
if([...el('instrument').options].some(o=>o.value===selected))el('instrument').value=selected;
switchMarket();
function report(file,id,show){
 fetch(file).then(r=>r.json()).then(show).catch(()=>el(id).textContent='Measurements unavailable.');
}
report('feeds/desk.json','latency',d=>{
 const r=d.bench.find(x=>x.task==='Match pair'&&x.threads===1);
 el('latency').innerHTML=r.ns.map((v,i)=>line(['P50','P95','P99','P99.9'][i],v+' ns',100*v/Math.max(1,r.ns[3]))).join('')+
 '<p>'+Math.round(r.rate).toLocaleString()+' pairs/s · single worker · CPU only · '+d.built+'</p>';
});
report('feeds/handoff.json','ring',r=>{
 el('ring').textContent='Lock-free queue · 256 preallocated slots · '+r.events+' events · P99 handoff '+r.p99_ns+' ns including queue wait.';
});
report('comparison.json','compare',r=>{
 const max=Math.max(r.cpp_ms,r.python_ms);
 el('compare').innerHTML=line('C++23',fmt(r.cpp_ms,3)+' ms',100*r.cpp_ms/max)+line('Python',fmt(r.python_ms,3)+' ms',100*r.python_ms/max);
 el('compare').append(r.rows.toLocaleString()+' rows · '+r.machine+' · GCC '+r.gcc+' -O3 · Python '+r.python);
});
