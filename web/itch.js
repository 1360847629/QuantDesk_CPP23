'use strict';
// Nasdaq TotalView-ITCH 5.0, unsigned big-endian, two-byte length prefix.
class Tape {
  constructor(symbol,limit=10000){
    this.symbol=symbol; this.limit=limit; this.orders=new Map(); this.events=[];
    this.tail=new Uint8Array(); this.count=0;
  }
  feed(bytes){
    let a=bytes;
    if(this.tail.length){
      a=new Uint8Array(this.tail.length+bytes.length);
      a.set(this.tail); a.set(bytes,this.tail.length);
    }
    let v=new DataView(a.buffer,a.byteOffset,a.byteLength),i=0;
    while(i+2<=a.length){
      const n=v.getUint16(i);
      if(n<11||n>128) throw Error('Invalid ITCH frame length');
      if(i+2+n>a.length) break;
      i+=2;this.count++;
      const t=String.fromCharCode(a[i]),loc=v.getUint16(i+1);
      if(t==='R'||t==='F'||t==='A'){
        const j=i+(t==='R'?11:24);
        if(j+8>i+n) throw Error('Short stock field');
        if(String.fromCharCode(...a.subarray(j,j+8)).trim()===this.symbol){
          if(this.loc!==undefined&&this.loc!==loc)throw Error('Multiple sessions or locate mismatch');
          this.loc=loc;
        }else if(loc===this.loc)throw Error('Stock mismatch');
      }
      if(loc===this.loc&&'AFECXDU'.includes(t)){
        if(n!==({A:36,F:40,E:31,C:36,X:23,D:19,U:35})[t])throw Error('Invalid '+t+' message');
        const ns=v.getUint16(i+5)*4294967296+v.getUint32(i+7);
        let id=v.getBigUint64(i+11),old=this.orders.get(id),next=null;
        if(t==='A'||t==='F'){
          if(old)throw Error('Duplicate order');
          next=[String.fromCharCode(a[i+19]),v.getUint32(i+32),v.getUint32(i+20)];
        }else{
          if(!old)throw Error('Order missing. Use a file starting at the session open.');
          this.orders.delete(id);
          if(t==='U'){
            id=v.getBigUint64(i+19);
            if(this.orders.has(id))throw Error('Duplicate replacement');
            next=[old[0],v.getUint32(i+31),v.getUint32(i+27)];
          }else if(t!=='D'){
            const q=v.getUint32(i+19);
            if(!q||q>old[2])throw Error('Invalid size reduction');
            if(q<old[2])next=[old[0],old[1],old[2]-q];
          }
        }
        if(next){
          if(!['B','S'].includes(next[0])||!next[2]||!next[1])throw Error('Invalid order');
          this.orders.set(id,next);
        }
        this.events.push({t,ns,old,next});
        if(this.events.length===this.limit)return true;
      }
      i+=n;
    }
    this.tail=a.slice(i);return false;
  }
  finish(){
    if(this.tail.length)throw Error('Truncated ITCH frame');
    if(!this.events.length)throw Error('No visible orders for '+this.symbol);
  }
}
class Ladder {
  constructor(){this.B=new Map();this.S=new Map()}
  change(order,sign){
    if(!order)return;
    let [s,p,q]=order,m=this[s],size=(m.get(p)||0)+sign*q;
    if(size<0)throw Error('Inconsistent depth');
    if(size)m.set(p,size);else m.delete(p);
  }
  apply(e,sign=1){
    if(sign===1){this.change(e.old,-1);this.change(e.next,1)}
    else{this.change(e.next,-1);this.change(e.old,1)}
  }
  rows(s){return [...this[s]].sort((a,b)=>(s==='B'?-1:1)*(a[0]-b[0]))}
}
if(typeof module!=='undefined')module.exports={Tape,Ladder};
if(typeof WorkerGlobalScope!=='undefined'&&self instanceof WorkerGlobalScope){
  self.onmessage=async({data:{file,symbol}})=>{
    try{
      const tape=new Tape(symbol),gzip=new Uint8Array(await file.slice(0,2).arrayBuffer());
      let stream=file.stream();
      if(gzip[0]===31&&gzip[1]===139)stream=stream.pipeThrough(new DecompressionStream('gzip'));
      const reader=stream.getReader();let last=0,limited=false;
      while(true){
        const {value,done}=await reader.read();
        if(done){tape.finish();break}
        if(tape.feed(value)){limited=true;reader.cancel().catch(()=>{});break}
        if(performance.now()-last>350){postMessage({count:tape.count,found:tape.events.length});last=performance.now()}
      }
      postMessage({events:tape.events,limited,count:tape.count});
    }catch(e){postMessage({error:e.message})}
  }
}
