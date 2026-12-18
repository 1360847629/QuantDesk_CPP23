const {Tape,Ladder}=require('../web/itch.js'),assert=require('node:assert/strict');
function msg(t,id,q,p=10000){
 const n={A:36,F:40,X:23,E:31,C:36,U:35,D:19}[t],a=Buffer.alloc(n+2);
 a.writeUInt16BE(n);a.write(t,2);a.writeUInt16BE(1,3);a.writeBigUInt64BE(BigInt(id),13);
 if(t==='A'||t==='F'){
   a.write(t==='A'?'B':'S',21);a.writeUInt32BE(q,22);a.write('AAPL    ',26);a.writeUInt32BE(p,34);
 }else if(t==='U'){
   a.writeBigUInt64BE(4n,21);a.writeUInt32BE(q,29);a.writeUInt32BE(p,33);
 }else if(t!=='D')a.writeUInt32BE(q,21);
 return a;
}
const sample=Buffer.concat([msg('A',1,10),msg('A',2,20),msg('F',3,30,10200),msg('X',1,5),msg('E',2,10),msg('U',2,8,9900),msg('C',3,30),msg('D',1)]);
const tape=new Tape('AAPL'),b=new Ladder();
for(const byte of sample)tape.feed(Uint8Array.of(byte));
tape.finish();
for(const e of tape.events)b.apply(e);
assert.deepEqual(b.rows('B'),[[9900,8]]);assert.equal(b.S.size,0);
for(let i=7;i>=3;i--)b.apply(tape.events[i],-1);
assert.deepEqual(b.rows('B'),[[10000,30]]);assert.deepEqual(b.rows('S'),[[10200,30]]);
assert.throws(()=>new Tape('AAPL').feed(Buffer.concat([msg('A',1,1),msg('X',1,2)])));
assert.throws(()=>{const x=new Tape('AAPL');x.feed(sample.slice(0,-1));x.finish()});
if(process.argv[2])require('fs').writeFileSync(process.argv[2],require('zlib').gzipSync(sample));
if(process.argv[3]){
 const live=new Tape('AAPL'),depth=new Ladder();
 live.feed(require('fs').readFileSync(process.argv[3]));
 for(const e of live.events)depth.apply(e);
 console.log('Nasdaq historical prefix',live.count,live.events.length,depth.B.size,depth.S.size);
 assert(live.events.length&&depth.B.size&&depth.S.size);
}
