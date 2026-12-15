'use strict';
const $=id=>document.getElementById(id);
if(location.pathname==='/terminal/' || location.pathname==='/terminal/index.html'){
 const lab=document.createElement('a');
 lab.href='/';
 lab.textContent='Analytics lab';
 lab.style.color='#66e8b5';
 document.querySelector('header nav').append(lab);
}
let csv=null,result=null,view='equity',fileVersion=0;
const fmt=(n,d=2)=>Number(n).toLocaleString('en-US',{maximumFractionDigits:d,minimumFractionDigits:d});
function dirty(){if(result)$('status').textContent='Setup changed — run again to update results';}
for(const id of ['fast','slow','capital','fee','slippage','periods'])$(id).addEventListener('input',dirty);
$('file').addEventListener('change',async e=>{const version=++fileVersion,file=e.target.files[0];if(!file)return;if(file.size>24*1024*1024){$('error').textContent='Browser upload limit: 24 MiB. Use the C++ CLI for larger files.';e.target.value='';return;}try{const content=await file.text();if(version!==fileVersion)return;csv=content;$('dataset').textContent=file.name;$('source-note').textContent='Uploaded dataset · verify frequency and price adjustments.';$('error').textContent='';dirty();}catch{$('error').textContent='Could not read this file.';}});
$('reset').onclick=()=>{++fileVersion;csv=null;$('file').value='';$('dataset').textContent='Synthetic demo';$('source-note').textContent='2,500 generated minute observations. Not market history.';dirty();};
for(const b of document.querySelectorAll('[data-tab]'))b.onclick=()=>{for(const x of document.querySelectorAll('[data-tab]'))x.classList.toggle('active',x===b);$('research').hidden=b.dataset.tab!=='research';$('method').hidden=b.dataset.tab!=='method';$('options').hidden=b.dataset.tab!=='options';draw();};
for(const b of document.querySelectorAll('[data-view]'))b.onclick=()=>{view=b.dataset.view;for(const x of document.querySelectorAll('[data-view]'))x.classList.toggle('active',x===b);draw();};
$('run').onclick=async()=>{
 $('error').textContent='';const args={asset:$('asset').value,strategy:$('strategy').value};for(const key of ['fast','slow','capital','fee','slippage','periods']){args[key]=Number($(key).value);if(!$(key).value||!Number.isFinite(args[key])){$('error').textContent='Enter finite values for all parameters.';return;}}
 if(!Number.isInteger(args.fast)||!Number.isInteger(args.slow)||args.fast<1||args.slow<=args.fast||args.slow>100000||args.capital<=0||args.periods<=0||args.fee<0||args.fee>1000||args.slippage<0||args.slippage>1000){$('error').textContent='Use integer windows: 1 ≤ fast < slow ≤ 100,000; positive capital and frequency; costs 0–1,000 bps.';return;}
 const setup={...args,dataset:$('dataset').textContent};if(csv!==null)args.csv=csv;
 $('run').disabled=true;$('run').textContent='Analyzing…';$('status').textContent='C++ engine is processing observations';
 try{const response=await (location.hostname.endsWith('github.io') ? wasmFetch : fetch)('/api/backtest',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(args)});const data=await response.json();if(!response.ok)throw Error(data.error||'Analysis failed');result={...data,setup};render();$('status').textContent='Analysis complete · '+new Date().toLocaleTimeString();}catch(e){$('error').textContent=e.message;$('status').textContent='Analysis failed; previous results retained';}finally{$('run').disabled=false;$('run').textContent='Run backtest';}
};
function render(){const r=result;
 document.querySelector('.engine').textContent = r.cpp_standard
   ? 'C++' + r.cpp_standard + ' ENGINE / LOCAL' : 'C++ ENGINE / LOCAL';
$('ret').textContent=fmt(r.return_pct)+'%';$('ret').style.color=r.return_pct>=0?'var(--green)':'var(--red)';$('bench').textContent='Benchmark '+fmt(r.benchmark_return_pct)+'%';$('dd').textContent=fmt(r.max_drawdown_pct)+'%';$('sharpe').textContent=fmt(r.sharpe);$('equity').textContent='$'+fmt(r.final_equity);$('fees').textContent='Fees $'+fmt(r.fees);$('trade-count').textContent=r.trades+' fills';$('exposure').textContent=fmt(r.exposure_pct,1)+'% exposure';$('throughput').textContent=fmt(r.rows_per_second,0)+' rows / sec';$('rows').textContent=fmt(r.rows,0)+' rows';$('range').textContent=r.samples[0].date+' — '+r.samples.at(-1).date;$('trades').replaceChildren();for(const t of [...r.recent_trades].reverse()){const tr=document.createElement('tr');for(const [value,cls] of [[t.date,''],[t.side,t.side.toLowerCase()],[fmt(t.price,4),''],[fmt(t.units,4),''],['$'+fmt(t.fee),'']]){const td=document.createElement('td');td.textContent=value;td.className=cls;tr.append(td);}$('trades').append(tr);}if(!r.recent_trades.length){const tr=document.createElement('tr'),td=document.createElement('td');td.colSpan=5;td.textContent='No signals filled for this experiment.';tr.append(td);$('trades').append(tr);}$('export').disabled=false;draw();}
$('export').onclick=()=>{if(!result)return;const url=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:'application/json'})),a=document.createElement('a');a.href=url;a.download='quantdesk-results.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
function draw(){const c=$('chart'),width=c.clientWidth,height=c.clientHeight;if(!width)return;const dpr=window.devicePixelRatio||1;c.width=width*dpr;c.height=height*dpr;const ctx=c.getContext('2d');ctx.scale(dpr,dpr);const left=66,right=12,top=20,bottom=30,w=width-left-right,h=height-top-bottom;ctx.font='11px monospace';if(!result){ctx.fillStyle='#98a6b9';ctx.fillText('Run a backtest to view the equity curve',left,80);return;}const series=result.samples,key=view==='equity'?'equity':view==='price'?'price':'drawdown';let vals=series.map(x=>x[key]);if(view==='equity')vals=vals.concat(series.map(x=>x.benchmark));let low=Math.min(...vals),high=Math.max(...vals),pad=(high-low)*.1||1;low-=pad;high+=pad;const y=v=>top+h-(v-low)/(high-low)*h,x=i=>left+i/(series.length-1)*w;for(let i=0;i<=4;i++){const value=low+(high-low)*i/4,yy=y(value);ctx.strokeStyle='#27313e';ctx.beginPath();ctx.moveTo(left,yy);ctx.lineTo(width-right,yy);ctx.stroke();ctx.fillStyle='#98a6b9';ctx.fillText(fmt(value,view==='drawdown'?1:0),2,yy+4);}const line=(field,color)=>{ctx.beginPath();series.forEach((s,i)=>i?ctx.lineTo(x(i),y(s[field])):ctx.moveTo(x(i),y(s[field])));ctx.strokeStyle=color;ctx.lineWidth=2;ctx.stroke();};if(view==='equity')line('benchmark','#798ba4');line(key,view==='drawdown'?'#ff8c96':'#66e8b5');ctx.fillStyle='#98a6b9';ctx.fillText(series[0].date.slice(0,10),left,height-5);ctx.textAlign='right';ctx.fillText(series.at(-1).date.slice(0,10),width-right,height-5);ctx.textAlign='left';document.querySelector('.legend').hidden=view!=='equity';c.setAttribute('aria-label',view+' chart for '+fmt(result.rows,0)+' observations. Return '+fmt(result.return_pct)+' percent.');}
const rules = {
 crossover: 'Hold while the fast moving average exceeds the slow moving average.',
 reversion: 'Buy more than 2% below the slow average. Exit when price recovers to that average.',
 momentum: 'Hold while the latest close exceeds the oldest close in the slow window.'
};
function updateRule() {
 const selected = $('strategy').value;
 $('rule').textContent = rules[selected];
 $('fast').disabled = selected !== 'crossover';
 if ($('fast').disabled) $('fast').value = 1;
 dirty();
}
$('strategy').onchange = updateRule;
$('asset').onchange = () => {
 $('reset').click();
 $('periods').value = $('asset').value === 'crypto' ? 525600 : 98280;
 dirty();
};
updateRule();
window.addEventListener('resize',draw);$('run').click();

