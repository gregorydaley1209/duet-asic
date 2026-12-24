// Duet engine, ported from sw/duet/engine.py. Covers every instruction except the line-coded ones (CAN, USB, SWD) and relay clock stretching.
const A=0,B=1,MON=2,RELAY=3,rev8=v=>{let r=0;for(let i=0;i<8;i++)r|=(v>>i&1)<<7-i;return r};
class Engine{
  constructor(words,role,{od=0,match=0,mask=0}={}){Object.assign(this,{mem:words,role,od,mval:match,mmask:mask,tx:[],rx:[],pc:0,t:0,v:0,d:0,oe:0,sh:0,sel:0,r0:0,r1:0,cnt:0,cy:0,fired:0,halt:0,lost:0,snap:0,fx:0,fy:0,rm:0,rv:0,rep:0,rown:0,relay:role===RELAY,live:role===RELAY?MON:role})}
  drive(p,v){this.d=this.d&~(1<<p)|v<<p;this.oe=this.oe&~(1<<p)|(v&&this.od>>p&1?0:1)<<p}
  outputs(x,y){if(!this.relay)return[[this.d,this.oe],[0,0]];const a=(y&~this.rm|this.rv&this.rm)&15,b=(x&~this.rm|this.rv&this.rm)&15;return[[a,this.fy&~(this.od&a)],[b,this.fx&~(this.od&b)]]}
  direct(p,o){if(this.relay){const b=1<<p;this.fx=this.fx&~b|(o===A)<<p;this.fy=this.fy&~b|(o===B)<<p;this.rm&=~b}}
  replace(p,b){this.rm|=1<<p;this.rv=this.rv&~(1<<p)|b<<p}
  step(px,py){
    const s=this;px&=15;py&=15;if(s.halt)return;const pins=s.relay?px&~s.fy|py&s.fy:px,t=s.t;s.t=Math.min(t+1,65535);if(!s.v){s.v=1;return}
    const x=s.mem[s.pc]>>>0,op=x>>>28,own=x>>>26&3,pa=x>>>23&3,val=x>>>22&1,at=x&65535,mine=own===s.live&&own<2,due=t>=at,bit=p=>pins>>p&1;let done=false,nx=s.pc+1;
    const demote=()=>{s.live=MON;s.oe=0};
    if(op===1||op===13&&!((s.fx|s.fy)>>pa&1))s.direct(pa,own);
    if(op===2){s.direct(pa,own);s.direct(x>>>19&3,own)}
    if(op===1){const hit=bit(pa)===val&&(s.fired||!mine||x>>>17&1),rdy=s.tx.length>0||!(x>>>16&1);if(mine&&!s.fired&&due&&rdy){s.drive(pa,val);s.fired=1}if(hit){done=true;s.t=0;s.fired=0;if(mine&&!rdy)demote()}}
    else if(op===2){const pb=x>>>19&3,ga=bit(pa)===val&&(s.snap>>pa&1)!==val,gb=bit(pb)!==(s.snap>>pb&1);if(mine&&!s.fired&&due){s.sel===0?s.drive(pa,val):s.drive(pb,+(s.sel===1));s.fired=1}if(ga||gb){done=true;s.t=0;s.fired=0;nx=s.pc+(ga?1:bit(pb)?2:3)}}
    else if(op===3||op===4){const pb=x>>>20&3,ob=x>>>18&3,mb=ob===s.live&&ob<2;if(due){done=true;
      if(op===4){s.snap=pins;s.r0=(s.r0<<1|bit(pa))&255;s.r1=(s.r1<<1|bit(pb))&255;if(mine&&(s.d>>pa&1)!==bit(pa)||mb&&(s.d>>pb&1)!==bit(pb)){s.lost=1;if(x>>>17&1){demote();s.tx=[]}}}
      else{const two=pb||ob!==3,take=()=>{const b=s.sh>>7;s.sh=s.sh<<1&255;return b};
        if(s.relay){s.direct(pa,own);if(two)s.direct(pb,ob);if(s.rep&&s.rown===own)s.replace(pa,take());else if(two&&s.rep&&s.rown===ob)s.replace(pb,take())}
        else{mine?s.drive(pa,take()):s.oe&=~(1<<pa);if(two)mb?s.drive(pb,take()):s.oe&=~(1<<pb)}}}}
    else if(op===5&&s.relay){done=true;let hit=false;if(x>>>25&1&&s.tx.length){const[k,v]=s.tx.shift();hit=k===1;if(hit){s.sh=x>>>23&1?rev8(v):v;s.rep=1;s.rown=own}}if(!hit&&s.rown===own)s.rep=0}
    else if(op===5){if(mine&&x>>>25&1){if(s.tx.length){[s.sel,s.sh]=s.tx.shift();done=true}else if(!(x>>>24&1)){s.sh=x&255;s.sel=(x>>>8&3)===3?3:x>>>8&1;done=true}if(done&&x>>>23&1)s.sh=rev8(s.sh)}else{if(mine){s.sh=x&255;s.sel=x>>>8&3}done=true}}
    else if(op===6){const v=x>>>26&1?s.r0&x&255:x&255;done=true;x>>>27&1?s.cy=v:s.cnt=v}
    else if(op===7){done=true;const y=x>>>27&1,c=(y?s.cy:s.cnt)-1&255;if(c)nx=x&255;y?s.cy=c:s.cnt=c}
    else if(op===8){const r=x>>>26&1?s.cy:x>>>27&1?s.r1:s.r0;done=true;if((r&x>>>16&255)===(x>>>8&255))nx=x&255}
    else if(op===9){nx=x&255;done=true}
    else if(op===10){let r=x>>>26&1?x&255:x>>>27&1?s.r1:s.r0;if(x>>>25&1)r=rev8(r);if(s.rx.length<8)s.rx.push([x>>>16&7,r]);done=true}
    else if(op===11){if(mine&&(s.r0^s.mval)&s.mmask)demote();done=true}
    else if(op===12){done=true;if((own===3||own===s.role)&&!s.relay)s.live=s.role}
    else if(op===13){if(mine)s.drive(pa,val);done=true}
    else{s.halt=1;return}
    if(done){s.pc=nx&255;s.v=0}
  }
}
// Three chips, three clocks. Wires 0 and 1 are SDA and SCL on the controller's side, 2 and 3 on the sensor's side.
function simulate(P,sensor,change,us=130){
  const N=(role,x,y,period,next,o)=>({e:new Engine(P.words,role,{od:P.od,...o}),x,y,period,next,o:[0,0],a:255,b:255});
  const n=[N(A,[0,1],[0,1],16667,0),N(B,[2,3],[2,3],16850,5000,{match:0x90,mask:0xfe}),N(RELAY,[0,1],[2,3],16500,9000)],[c,s,r]=n;
  c.e.tx=[[0,0x91],[0,255]];s.e.tx=[[0,sensor]];r.e.tx=change===null?[]:[[0,0],[1,change]];
  const tr=[],pick=(v,m)=>m.reduce((a,q,i)=>a|(v>>q&1)<<i,12);
  for(let now=0;now<us*1e6;){
    const x=n.reduce((a,b)=>b.next<a.next?b:a);now=x.next;let low=0;for(const k of n)low|=k.o[1]&~k.o[0];const v=255&~low,p=x.b;
    if(x===r)tr.push([now/1e6,v&15,r.e.fx&1?A:r.e.fy&1?B:-1,r.e.rm&1,r.e.pc]);
    x.b=x.a;x.a=v;const X=pick(p,x.x),Y=pick(p,x.y),out=[0,0];
    x.e.outputs(X,Y).forEach(([d,oe],k)=>(k?x.y:x.x).forEach((q,i)=>{if(oe>>i&1){out[1]|=1<<q;out[0]|=(d>>i&1)<<q}}));
    x.e.step(X,Y);x.o=out;x.next+=x.period}
  return{tr,got:c.e.rx.filter(q=>q[0]===0).map(q=>q[1]),sent:s.e.rx.filter(q=>q[0]===0).map(q=>q[1])}
}
if(typeof module!=='undefined')module.exports={Engine,simulate};
