'use strict';
const form=document.querySelector('#config'),msg=document.querySelector('#msg'),result=document.querySelector('#results');
let engine,data;
const num=x=>x===null?'—':x.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
function table(head,rows){
 return '<div class="scroll"><table><thead><tr>'+head.map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+
 rows.map(r=>'<tr>'+r.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
}
function plot(values){
 const low=Math.min(-1,...values),high=Math.max(1,...values),y=v=>12+126*(high-v)/(high-low);
 return '<svg viewBox="0 0 900 150" role="img" aria-label="Cumulative net P and L in dollars, by session"><path stroke="#53708a" stroke-dasharray="5 5" d="M0 '+y(0)+'H900"/><polyline stroke="#52e2bf" stroke-width="3" fill="none" points="'+values.map((v,i)=>900*i/(values.length-1)+','+y(v)).join(' ')+'"/></svg>';
}
function run(){
 try{
 const c=Object.fromEntries([...new FormData(form)].map(([k,v])=>[k,k==='symbol'?v:Number(v)]));
 const r=study(data.bars[c.symbol],c,(sign,price,qty)=>Number(engine.ccall('submit_order','string',Array(5).fill('number'),[8,sign===1?1:0,c.ahead,price,qty])));
 const m=r.maker,dates=m[0].date+' – '+m.at(-1).date;
 msg.textContent=c.symbol+' · '+dates+' · '+c.days+' sessions · '+(c.side===1?'Buy ':'Sell ')+c.qty.toLocaleString()+' shares';
 result.innerHTML='<div class="box"><h2>Parent order comparison</h2><p>Arrival $'+num(r.arrival)+' · TWAP $'+num(r.mean)+' · VWAP $'+num(r.market)+' · Lower shortfall is better.</p>'+
 table(['Schedule','Filled','Unfilled','Net price $','Costs $','vs TWAP bp','vs VWAP bp','Shortfall bp'],r.orders.map(o=>[o.method,o.filled,c.qty-o.filled,num(o.average),num(o.expenses),num(o.vsTWAP),num(o.vsVWAP),num(o.shortfall)]))+'</div>'+
 '<div class="box"><h2>Market making · net P&amp;L</h2><div class="numbers">'+
 [['Final P&L','$'+num(m.at(-1).pnl)],['Max drawdown','$'+num(r.drawdown)],['Inventory',r.position+' shares'],['Costs','$'+num(r.fees)],['Filled sessions',m.filter(x=>x.n).length]].map(([l,v])=>'<p>'+l+'<b>'+v+'</b></p>').join('')+'</div>'+
 plot([0,...m.map(x=>x.pnl)])+'<p>'+dates+' · USD · dashed line marks zero</p></div>'+
 '<details class="box"><summary>Daily quotes, fills and inventory</summary>'+table(['Session','Bid $','Ask $','Maker fill ±','Inventory','Net P&L $','TWAP shares','VWAP shares'],m.map((x,i)=>[x.date,num(x.bid),num(x.ask),x.n,x.position,num(x.pnl),...r.orders.map(o=>o.rows[i].n)]))+'</details>'+
 '<details class="box"><summary>Latest automated native benchmarks</summary><p>'+data.built+' · '+data.platform+' · 100,000 timed operations per row · 50 µs P99 build budget</p>'+
 table(['Task','Threads','Operations/s','P50 ns','P99 ns'],data.bench.map(b=>[b.task,b.threads,Math.round(b.rate).toLocaleString(),b.ns[0],b.ns[2]]))+'</details>';
 }catch(e){result.replaceChildren();msg.textContent='Simulation unavailable. '+e.message;}
}
form.onsubmit=e=>{e.preventDefault();run()};
form.oninput=()=>{result.replaceChildren();msg.textContent='Settings changed. Run the simulation to update results.'};
(async()=>{
 try{
 [data,engine]=await Promise.all([fetch('feeds/desk.json').then(r=>r.json()),createMatcher()]);
 form.querySelector('button').disabled=false;run();
 }catch{msg.textContent='Could not load prices or the matching engine. Reload to retry.'}
})();
