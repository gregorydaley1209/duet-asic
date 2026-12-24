"""Protocols the chip was not designed for (docs/new-protocols.md): A, B and monitor on one bus, then a relay in between.
Slow protocols run on a slower chip clock with the same program: only the US constant (clocks per microsecond) differs."""
import os,random,re,shutil,subprocess,tempfile,pytest
from bench import Board,Node
from duet.engine import Engine
from duet.asm import load
A,B,M,Z=0,1,2,3
rev=lambda x,n=8:int(f'{x:0{n}b}'[::-1],2)
got=lambda n,*t:[y for s,y in n.e.rx if s in t]
def decoders(name,rate):
    # sigrok's SWIM decoder asks for the sample rate before sigrok has told it. Give a temporary copy a starting value.
    d=tempfile.mkdtemp();src='/usr/share/libsigrokdecode/decoders/'+name
    if not os.path.isdir(src): pytest.skip(name+' decoder not found')
    shutil.copytree(src,f'{d}/{name}');f=f'{d}/{name}/pd.py';t=open(f).read();open(f,'w').write(t.replace('    api_version = 3\n',f'    api_version = 3\n    samplerate = {rate}\n'));return d
def sigrok(tr,names,step,ds,args,env=None):
    """step: ps per sample. sigrok sees one sample every ds ps."""
    if not shutil.which('sigrok-cli'): pytest.skip('sigrok-cli not installed')
    ids='abcdefgh';o=['$timescale 1 ps $end','$scope module t $end']+[f'$var wire 1 {ids[i]} {n} $end' for i,n in enumerate(names)]+['$upscope $end','$enddefinitions $end'];last=None
    for k,v in enumerate(tr):
        s=[v>>p&1 for p in names.values()]
        if s!=last: o.append(f'#{k*step}');o+=[f'{b}{ids[i]}' for i,b in enumerate(s)];last=s
    o.append(f'#{len(tr)*step}')
    with tempfile.NamedTemporaryFile('w',suffix='.vcd') as f:
        f.write('\n'.join(o)+'\n');f.flush()
        r=subprocess.run(['sigrok-cli','-I',f'vcd:downsample={ds}','-i',f.name,*args],capture_output=True,text=True,timeout=300,env={**os.environ,**(env or {})})
    assert r.returncode==0,r.stderr
    return r.stdout
def play(name,relay,seed,us,ta=(),tb=(),stagger=0,kb={},wires=None,mhz=60,ppm=5000,step=None,change=None,later=None,**kw):
    """Runs one bus (A, B, monitor) or two (A - relay - B, monitor beside B). Returns nodes, samples, step."""
    R=random.Random(seed);par={k[2:]:v for k,v in kw.items() if k.startswith('p_')};cfg={k:v for k,v in kw.items() if not k.startswith('p_')}
    if mhz!=60: par['US']=mhz
    p=load(name,**par);P=round(1e6/mhz);w=wires or [0,1,2,3];X=w;Y=[4+q for q in w] if relay else w
    mk=lambda role,x,y=range(4),**k: Node(Engine(p['words'],role,od=p['od'],depth=99,**cfg,**k),round(P*(1+R.uniform(-ppm,ppm)/1e6)),R.randrange(P),x,y)
    n=[mk(A,X),mk(B,Y,**kb),mk(M,Y)]+([mk(Z,X,Y)] if relay else [])
    it=lambda l:[x if isinstance(x,tuple) else (0,x) for x in l]
    n[0].e.tx,n[1].e.tx=it(ta),it(tb)
    if change: n[3].e.tx=it(change)
    if stagger:                                      # listeners switched on in random order, the sender last
        for x in n[1:]: x.start=R.randrange(round(stagger*1e6))
        n[0].start=round(stagger*1e6)
    b=Board(n);step=step or P;
    def hook(now):                                   # a host that queues more for A at a given time
        nonlocal later
        if later and now>later[0]*10**6: n[0].e.tx+=it(later[1]);later=None
    tr=b.run(us*10**6,step,hook);return n,tr,step,b
def everyone(n,want,*t):
    for x in n: assert got(x,*t)==want,[y.e.rx for y in n]
def sides(relay): return (0,4) if relay else (0,)
def judge(n,tr,step,relay,pins,ds,args,env=None):
    """sigrok's reading of every bus"""
    return [[z.split(': ',1)[-1] for z in sigrok(tr,{k:v+o for k,v in pins.items()},step,ds,args,env).split('\n') if z] for o in sides(relay)]
both=pytest.mark.parametrize('relay',[0,1],ids=['bus','relay']); seeds=pytest.mark.parametrize('seed',range(6))
@both
@seeds
def test_jtag(relay,seed):
    """Reset, one instruction, then a 32-bit IDCODE read."""
    R=random.Random(seed);ir=R.randrange(16);idc=R.getrandbits(32)|1;tms=[1]*5+[0]+[1,1,0,0]+[0,0,0,1]+[1,0]+[1,0,0]+[0]*31+[1]+[1,0,0];tms+=[0]*(-len(tms)%4)
    tdi=[0]*len(tms);tdo=[1]*len(tms)
    for i in range(4): tdi[10+i]=ir>>i&1
    for i in range(32): tdo[19+i]=idc>>i&1
    a=[sum(tms[k+j]<<7-2*j|tdi[k+j]<<6-2*j for j in range(4)) for k in range(0,len(tms),4)];b=[sum(tdo[k+j]<<7-j for j in range(4)) for k in range(0,len(tms),4)]
    n,tr,step,bd=play('jtag',relay,seed,60,a,b,p_H=24 if relay else 12);assert not bd.fight;everyone(n,a,0);everyone(n,[sum((2|x)<<6-2*j for j,x in enumerate(tdo[k:k+4])) for k in range(0,len(tms),4)],1)
    for t in judge(n,tr,step,relay,dict(tck=0,tms=1,tdi=2,tdo=3),10000,['-P','jtag:tdi=tdi:tdo=tdo:tck=tck:tms=tms','-A','jtag']):
        t='\n'.join(t); assert f'IR TDI: {ir:04b} ' in t and f'DR TDO: {idc:032b} ' in t,t
@both
@seeds
@pytest.mark.parametrize('kind',['read','write','absent'])
def test_mdio(relay,seed,kind):
    R=random.Random(seed);phy,reg,v=R.randrange(32),R.randrange(32),R.randrange(65535);d=[v>>8,v&255];rd=kind!='write'
    h=1<<14|(2 if rd else 1)<<12|phy<<7|reg<<2|(0 if rd else 2);n,tr,step,b=play('mdio',relay,seed,40,[255]*4+[h>>8,h&255]+([] if rd else d),d if rd else [],kb=dict(match=phy^(kind=='absent'),mask=31))
    if kind=='absent': v=65535;d=[255,255]
    assert not b.fight;everyone(n,d,0)
    for t in judge(n,tr,step,relay,dict(mdc=0,mdio=1),10000,['-P','mdio:mdc=mdc:mdio=mdio','-A','mdio']):
        t='\n'.join(t); assert f'PHYAD: {phy:02d} REGAD: {reg:02d}' in t and ('READ: ' if rd else 'WRITE:')+f' {v:04X}' in t and ('ERROR' in t)==(kind=='absent'),t
@both
@seeds
def test_microwire(relay,seed):
    R=random.Random(seed);rd=seed%2;op=(128 if rd else 64)|R.randrange(64);d=[R.randrange(256) for _ in range(2)];n,tr,step,b=play('microwire',relay,seed,40,[op]+([] if rd else d),d if rd else [])
    assert not b.fight;everyone(n,[op],1);everyone(n,d,0)
    for t in judge(n,tr,step,relay,dict(cs=0,sk=1,di=2,do=3),10000,['-P','microwire:cs=cs:sk=sk:si=di:so=do','-A',f'microwire={"so" if rd else "si"}-bit']):
        b=[int(x[-1]) for x in t]; w=op<<16|d[0]<<8|d[1]; assert b[-16:]==[w>>i&1 for i in range(15,-1,-1)] and (rd or b[-24:-16]==[op>>i&1 for i in range(7,-1,-1)]),t
@both
@seeds
def test_i2s(relay,seed):
    R=random.Random(seed);v=[R.randrange(65536) for _ in range(6)];n,tr,step,b=play('i2s',relay,seed,85,[x for y in v for x in(y>>8,y&255)])
    assert not b.fight
    for x in n: r=got(x,0,1); assert [r[i]<<8|r[i+1] for i in range(0,12,2)]==v
    for t in judge(n,tr,step,relay,dict(sck=0,ws=1,sd=2),10000,['-P','i2s:sck=sck:ws=ws:sd=sd','-A','i2s=left:right']): assert [x[-8:] for x in t[:6]]==[f'{x:08x}' for x in v],t
@both
@seeds
def test_ws2812(relay,seed):
    R=random.Random(seed);d=[R.randrange(256) for _ in range(9)];n,tr,step,b=play('ws2812',relay,seed,170,d);everyone(n,d,0)
    for t in judge(n,tr,step,relay,dict(d=0),20000,['-P','rgb_led_ws281x:din=d','-A','rgb_led_ws281x=rgb']): assert t==[f'#{d[i+1]:02x}{d[i]:02x}{d[i+2]:02x}' for i in(0,3,6)],t
@both
@pytest.mark.parametrize('seed',range(2))
def test_wiegand(relay,seed):
    R=random.Random(seed);d=[R.getrandbits(1) for _ in range(26)];n,tr,step,b=play('wiegand',relay,seed,30000,[(2*x,0) for x in d],mhz=1);everyone(n,d,0)
    for t in judge(n,tr,step,relay,dict(d0=0,d1=1),5000000,['-P','wiegand:d0=d0:d1=d1:bitwidth_ms=2','-A','wiegand']): assert '26 bits '+''.join(map(str,d)) in t,t
@both
@seeds
def test_dmx512(relay,seed):
    R=random.Random(seed);d=[0]+[R.choice([0,255,R.randrange(256)]) for _ in range(6)];n,tr,step,b=play('dmx512',relay,seed,560,[0,0]+[y for x in d for y in(x,255)])
    for x in n: assert x.e.rx==[(0,0),(5,0)]+[(0,y) for y in d]
    for t in judge(n,tr,step,relay,dict(d=0),100000,['-P','dmx512:dmx=d','-A','dmx512']): assert 'Break' in t and [int(x.split(' / ')[0]) for x in t if ' / 0x' in x]==d and not any('nvalid' in x for x in t),t
@both
@seeds
def test_lin(relay,seed):
    """Two frames: one answered, one for a responder that is not there."""
    R=random.Random(seed);k=R.randrange(60);p=lambda i:i|((i^i>>1^i>>2^i>>4)&1)<<6|((~(i>>1^i>>3^i>>4^i>>5))&1)<<7;pid,other=p(k),p(k^1);d=[R.randrange(256) for _ in range(R.randint(1,8))];c=pid+sum(d)
    while c>255: c=(c&255)+(c>>8)
    n,tr,step,b=play('lin',relay,seed,460,[0,rev(rev(other)),0,pid],d+[c^255],kb=dict(match=rev(pid),mask=255),p_T=100,tmo=1500);everyone(n,[0x55,other,0x55,pid]+d+[c^255],0)
    for t in judge(n,tr,step,relay,dict(d=0),20000,['-P','uart:rx=d:baudrate=600000,lin','-A','lin']):
        t='\n'.join(t); assert t.count('Break condition')==2 and f'ID: {k:02X} Parity: {pid>>6} (ok)' in t and f'Checksum: 0x{c^255:02X}' in t and 'nvalid' not in t and re.findall(r'Data: 0x(..)',t)==[f'{x:02X}' for x in d],t
@both
@pytest.mark.parametrize('seed',range(2))
def test_nec(relay,seed):
    R=random.Random(seed);a,c=R.randrange(256),R.randrange(256);d=[a,a^255,c,c^255];n,tr,step,b=play('nec',relay,seed,70000,d,mhz=1);everyone(n,d,0)
    for t in judge(n,tr,step,relay,dict(ir=0),1000000,['-P','ir_nec:ir=ir','-A','ir_nec']): assert f'Address: 0x{a:02X}' in t and f'Command: 0x{c:02X}' in t and 'rror' not in ' '.join(t),t
pairs=lambda v,n,one: [sum((one if v>>(n-1-i-j)&1 else one^3)<<6-2*j for j in range(4) if i+j<n) for i in range(0,n,4)]   # a bit as two levels
@both
@pytest.mark.parametrize('seed',range(4))
def test_rc5(relay,seed):
    R=random.Random(seed);tog,a,c=R.getrandbits(1),R.randrange(32),R.randrange(64);v=1<<12|tog<<11|a<<6|c;n,tr,step,b=play('rc5',relay,seed,27000,pairs(v,13,2),mhz=1)
    for x in n: assert got(x,0)[-1]==v&255
    for t in judge(n,tr,step,relay,dict(ir=0),1000000,['-P','ir_rc5:ir=ir','-A','ir_rc5']): t='\n'.join(t); assert f'{a} (' in t and f'{c} (' in t and f'{tog}' in t,t
@both
@pytest.mark.parametrize('seed',range(4))
@pytest.mark.parametrize('answer',[0,1])
def test_dali(relay,seed,answer):
    """A command, answered or not, then another command."""
    R=random.Random(seed);v,w=(R.randrange(127)<<9|R.randrange(512) for _ in range(2));r=R.randrange(256);n,tr,step,b=play('dali',relay,seed,56000,pairs(v,16,1),[254]+pairs(r,8,1) if answer else [],mhz=1,later=(36000,pairs(w,16,1)))
    for x in n:
        q=got(x,0); assert len(q)==8 and [q[i]&255^255 for i in(1,3,5,7)]==[v>>8,v&255,w>>8,w&255] and [y^255 for y in got(x,2)][1:]==([r] if answer else []),x.e.rx
    for t in judge(n,tr,step,relay,dict(d=0),1000000,['-P','dali:dali=d','-A','dali']):
        t='\n'.join(t); assert re.findall('Raw data: (..)',t)==[f'{z:02X}' for z in(v>>8,v&255,w>>8,w&255)] and re.findall('Reply: (..)$',t,re.M)[:1]==([f'{r:02X}'] if answer else []),t
@both
@pytest.mark.parametrize('seed',range(3))
@pytest.mark.parametrize('here',[0,1])
def test_cec(relay,seed,here):
    R=random.Random(seed);s,d=R.sample(range(15),2);m=[s<<4|d]+[R.randrange(256) for _ in range(2)]
    n,tr,step,b=play('cec',relay,seed,95000 if here else 35000,[y for i,x in enumerate(m) for y in(x,128*(i==2))] if here else [m[0],128],kb=dict(match=d if here else d^1,mask=15),mhz=4,wires=[0,0,2,3]);everyone(n,m if here else m[:1],0)
    for x in n: assert [y&3 for y in got(x,1)]==([0,0,2] if here else [3])
    for t in judge(n,tr,step,relay,dict(c=0),1000000,['-P','cec:cec=c','-A','cec']): assert (':'.join(f'{x:02x}' for x in m) if here else f'{m[0]:02x}') in t and t.count('ACK' if here else 'NACK')==(3 if here else 1) and not any('Invalid pulse' in x or 'below' in x for x in t),t
@both
@pytest.mark.parametrize('seed',range(4))
@pytest.mark.parametrize('host',[0,1])
def test_ps2(relay,seed,host):
    R=random.Random(seed);d=[R.randrange(256) for _ in range(2)];q=[0,d[0],0,d[1]];n,tr,step,b=play('ps2',relay,seed,4000,[] if host else q,q if host else [],mhz=4,poly0=1<<15,inv=1);everyone(n,d,host);everyone(n,[],7)
    if host:
        for x in n: assert [y&1 for y in got(x,2)]==[0,0]
    for t in judge(n,tr,step,relay,dict(c=0,d=1),1000000,['-P','ps2:clk=c:data=d','-A','ps2']): assert f'Data: {d[0]:02x}' in t and 'Parity OK' in t and 'Parity error' not in t,t
@both
@seeds
def test_swim(relay,seed):
    R=random.Random(seed);rd=seed%2;ad=R.randrange(1<<24);d=[R.randrange(256) for _ in range(3)];cmd=[(1 if rd else 2)<<5,3,ad>>16,ad>>8&255,ad&255]
    n,tr,step,b=play('swim',relay,seed,420,cmd+([] if rd else d),d if rd else [],poly0=1<<15);everyone(n,d,0)
    for t in judge(n,tr,step,relay,dict(d=0),20000,['-P','swim:swim=d','-A','swim'],dict(SIGROKDECODE_DIR=decoders('swim',50000000))):
        t='\n'.join(t); assert f'0x{ad:06x}' in t and 'nack' not in t and re.findall(r'^0x..$',t.split('address')[1],re.M)[::2]==[f'0x{z:02x}' for z in d],t
@both
@seeds
def test_start_order(relay,seed):
    """Listeners and relay are switched on first, in any order. An idle wire that nobody drives yet floats high, also when it should idle low."""
    for name,k,ta,tb,t in(('jtag',dict(p_H=24),[0xa5,0x5a],[0xf0,0xf0],0),('mdio',{},[255]*4+[0x51,0x8a,0x12,0x34],[],0),('microwire',{},[0x45,0x12,0x34],[],0),('ws2812',{},[0x12,0x34],[],0),
        ('i2s',{},[1,2,3,4],[],0),('swd',dict(poly0=1<<15,p_H=80),[0xa5],[1,1,2,3,4],0),('spi',dict(p_H=20),[1,2],[3,4],0),('spi_cpha1',dict(p_H=20),[1,2],[3,4],0),('i2c',{},[0xa4,0x12],[],0),('dmx512',{},[1,255,2,255],[],0),('uart',dict(p_T=100),[1,2],[],0)):
        n,*_=play(name,relay,seed,150,ta,tb,stagger=6,**k); w=got(n[0],t)
        for x in n[1:]: assert len(w)>1 and got(x,t)[:len(w)]==w[:len(got(x,t))] and abs(len(got(x,t))-len(w))<=(name=='i2s'),(name,[y.e.rx for y in n])
@pytest.mark.parametrize('seed',range(4))
@pytest.mark.parametrize('name,k,ta,tb,skip,at',[
 ('mdio',dict(us=80,kb=dict(match=3,mask=31)),[255]*4+[0x61,0x88],'dd',6,'B'),('mdio',dict(us=80),[255]*4+[0x51,0x8a,'d','d'],'',6,'A'),
 ('microwire',dict(us=50),[0x85],'dd',1,'B'),('microwire',dict(us=50),[0x45,'d','d'],'',1,'A'),('i2s',dict(us=60),'dddd','',0,'A'),('dmx512',dict(us=420),[0,0]+['d',255]*4,'',2,'A'),
 ('lin',dict(us=260,p_T=100,tmo=1500,kb=dict(match=rev(0xf0),mask=255)),[0,0xf0],'ddd',2,'B')])
def test_change_a_byte(name,k,ta,tb,skip,at,seed):
    """The relay replaces the first data byte. The talker keeps its own, the listener gets the new one."""
    R=random.Random(seed);new=R.randrange(256);d=[];f=lambda l:[d.append(R.randrange(256)) or d[-1] if x=='d' else x for x in l]
    ta,tb=f(ta),f(tb);n,tr,step,b=play(name,1,seed,ta=ta,tb=tb,change=[0]*skip+[(1,new)],**k);talk,listen=(n[0],n[1]) if at=='A' else (n[1],n[0]);t=(0,1)
    has=lambda x,w: any(got(x,*t)[i:i+len(w)]==w for i in range(9)); assert has(talk,d) and has(listen,[new]+d[1:]) and not got(listen,7) and not got(talk,7),(d,new,[x.e.rx for x in n])
def test_change_tdo():
    n,*_=play('jtag',1,1,30,[0]*4,[0xf0,0xf0,0x30,0xf0],p_H=24,change=[0,0,0,(1,0x50),0,(1,0xc0)]);assert got(n[0],1)==[0xff,0xbb,0xfa,0xff] and got(n[1],1)==[0xff,0xff,0xaf,0xff]
ow=lambda b: [rev(b)&128|64,rev(b)<<1&255]
def rom(n): return [y&~t for t,y in n.e.rx if t<2]
@seeds
def test_onewire(seed):
    """Reset, presence, Read ROM. Both sides hold the wire at once, so a relay cannot tell who is talking: see below."""
    R=random.Random(seed);d=[R.randrange(256) for _ in range(7)];c=0
    for x in d:
        for i in range(8): f=(c^x>>i)&1;c=c>>1^(0x8c if f else 0)
    d.append(c);n,tr,step,b=play('onewire',0,seed,6700,[0]+ow(0x33)+ow(255)*8,[255,255]+d,mhz=4,wires=[0,0,2,3])
    for x in n: assert rom(x)==[0x33]+d and [y&1 for y in got(x,5)]==[0]
    t='\n'.join(judge(n,tr,step,0,dict(q=0),1000000,['-P','onewire_link:owr=q,onewire_network','-A','onewire_network'])[0]); assert "0x33 'Read ROM'" in t and f"0x{int.from_bytes(bytes(d),'little'):016x}" in t,t
@pytest.mark.xfail(strict=True,reason='both sides hold the wire at once; a relay latches it low')
def test_onewire_relay():
    n,*_=play('onewire',1,1,2000,[0]+ow(0x33),[255,255],mhz=4,wires=[0,0,2,3]); assert rom(n[1])==[0x33]
def test_fit_at_60_MHz():
    """The slow protocols are simulated on a slower clock. Their constants must also fit the 16-bit timer at 60 MHz."""
    for f in 'wiegand dmx512 nec rc5 dali cec ps2 onewire'.split(): assert load(f)['params']['US']==60
