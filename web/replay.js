'use strict';
// Session-level experiments. Every decision uses only completed prior bars.
function study(bars,c,passive){
 const {days,qty,cap,half,fee,slip,impact,participation,side}=c;
 if(![5,10,20,60].includes(days)||bars.length<days+20||![1,-1].includes(side)||
    ![qty,cap].every(x=>Number.isSafeInteger(x)&&x>0&&x<=1e8)||
    ![half,fee,slip,impact,participation].every(x=>Number.isFinite(x)&&x>=0&&x<=1000)||
    !half||!participation||participation>100)throw Error('Check the input ranges.');
 const a=bars.slice(-days-20);
 a.forEach(([d,o,h,l,p,v],i)=>{
  if(![o,h,l,p,v].every(Number.isFinite)||l<=0||h<Math.max(p,o)||l>Math.min(p,o)||v<0||
     (i&&a[i-1][0]>=d))throw Error('Invalid price history.');
 });
 const sessions=a.slice(20),sum=x=>x.reduce((n,v)=>n+v,0);
 const arrival=a[19][4],volume=sum(sessions.map(r=>r[5]));
 if(!volume)throw Error('No volume.');
 const market=sum(sessions.map(r=>r[4]*r[5]))/volume;
 const mean=sum(sessions.map(r=>r[4]))/days;
 const cost=(n,v)=>fee+slip+impact*Math.sqrt(n/v);
 const schedule=(method)=>{
  let filled=0,gross=0,expenses=0;
  const rows=sessions.map(([date,o,h,l,p,v],i)=>{
   // Forecast relative volume from the preceding 20 sessions, grouped by weekday.
   const history=a.slice(i,i+20);
   const weights=sessions.slice(i).map(([d])=>{
    if(method==='TWAP')return 1;
    const past=history.filter(r=>new Date(r[0]).getUTCDay()===new Date(d).getUTCDay());
    return past.length?sum(past.map(r=>r[5]))/past.length:0;
   });
   const left=qty-filled;
   const request=i===days-1?left:Math.round(left*(sum(weights)?weights[0]/sum(weights):1/(days-i)));
   const n=Math.min(request,Math.floor(v*participation/100));
   const charge=n?n*p*cost(n,v)/10000:0;
   expenses+=charge;gross+=p*n;filled+=n;
   return {date,request,n,p,charge};
  });
  const average=filled?(gross+side*expenses)/filled:null;
  const bps=ref=>filled?side*(average/ref-1)*10000:null;
  const shortfall=(side*(gross+(qty-filled)*sessions.at(-1)[4]-qty*arrival)+expenses)/(qty*arrival)*10000;
  return {method,rows,filled,expenses,average,shortfall,vsVWAP:bps(market),vsTWAP:bps(mean)};
 };
 let position=0,cash=0,fees=0,peak=0,drawdown=0;
 const maker=sessions.map(([date,o,h,l,p,v],i)=>{
  const last=a[i+19][4],center=last*(1-.75*half*position/cap/10000);
  const bid=Math.floor((center-last*half/10000)*100)/100;
  const ask=Math.ceil((center+last*half/10000)*100)/100;
  const size=Math.min(Math.max(1,Math.floor(cap/4)),Math.floor(v*participation/100));
  // One possible fill per bar. Skip ambiguous double touches and opening gaps.
  const buy=l<bid, sell=h>ask;
  let n=0,charge=0;
  if(o>bid && o<ask && buy!==sell && size){
   const sign=buy?1:-1,price=buy?bid:ask;
   const offered=Math.min(size,cap-sign*position);
   if(offered){
    const amount=passive(sign,Math.round(price*100),offered);
    if(!Number.isInteger(amount)||amount<0||amount>offered)throw Error('Invalid simulated fill');
    n=sign*amount;
    charge=amount*price*cost(amount,v)/10000;
    cash-=n*price+charge;fees+=charge;position+=n;
   }
  }
  const pnl=cash+position*p;
  peak=Math.max(peak,pnl);drawdown=Math.max(drawdown,peak-pnl);
  return {date,bid,ask,n,position,pnl,charge};
 });
 return {maker,fees,position,drawdown,arrival,market,mean,orders:['TWAP','VWAP'].map(schedule)};
}
if(typeof module!=='undefined')module.exports=study;
