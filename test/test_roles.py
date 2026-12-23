"""One image, every role, every chip on its own clock. Judged by decoders that share no code with Duet."""
import random,pytest,decoders
from bench import Board,Node
from duet.engine import Engine
from duet.asm import load
A,B,M=0,1,2;P0=16667
def node(R,p,role,ppm,**k): return Node(Engine(p['words'],role,od=p['od'],depth=64,**k),round(P0*(1+R.uniform(-ppm,ppm)/1e6)),R.randrange(P0))
bit=lambda tr,*b:[tuple(v>>i&1 for i in b) for v in tr]
@pytest.mark.parametrize('seed',range(40))
def test_i2c(seed):
    R=random.Random(seed);p=load('i2c');ad=R.randrange(8,120);n=[node(R,p,r,20000,**(dict(match=ad<<1,mask=254) if r==B else {})) for r in(A,B,M)]
    exp=[];tx=n[0].e.tx;segs=R.randint(1,3)
    for s in range(segs):
        t=ad if R.random()<.8 else ad^R.randrange(1,8);rd=R.random()<.5;by=[R.randrange(256) for _ in range(R.randint(1,3))]
        if s: tx.append((2,255))
        tx.append((0,t<<1|rd));exp+=['S',(t<<1|rd,int(t!=ad))]
        if t==ad and rd: n[1].e.tx+=[(0,x) for x in by];tx+=[(0,0)]*(len(by)-1)+[(0,255)];exp+=[(x,int(j==len(by)-1)) for j,x in enumerate(by)]
        elif t==ad: tx+=[(0,x) for x in by];exp+=[(x,0) for x in by]
    exp.append('P');tr=Board(n).run(420*10**6,40000)
    assert decoders.i2c(bit(tr,1,0))==exp
    want=[x[0] for x in exp if isinstance(x,tuple)]
    for x in n: assert [b for t,b in x.e.rx if t==0]==want
@pytest.mark.parametrize('h',[3,5,8,20])
def test_spi(h):
    for seed in range(8):
        R=random.Random(seed);p=load('spi',H=h);n=[node(R,p,r,20000) for r in(A,B,M)];k=R.randint(1,6);o=[R.randrange(256) for _ in range(k)];i=[R.randrange(256) for _ in range(k)]
        n[0].e.tx=[(0,x) for x in o];n[1].e.tx=[(0,x) for x in i];b=Board(n);tr=b.run(60*10**6,10000)
        assert decoders.spi(bit(tr,0,1,2,3))==list(zip(o,i)); assert not b.fight
        for x in n: assert [y for t,y in x.e.rx if t<2]==[y for z in zip(o,i) for y in z]
@pytest.mark.parametrize('pct',[-4,-2,0,2,4])
def test_uart(pct):
    p=load('uart',T=100);msg=[0x55,0,0xff,0xa5,0x31];a=Node(Engine(p['words'],A,od=0),P0,5);b=Node(Engine(p['words'],B,od=0),round(P0*(1+pct/100)),900)
    a.e.tx=[(0,x) for x in msg];Board([a,b]).run(120*10**6); assert [y for t,y in b.e.rx if t==0]==msg
CAN=dict(lose=B,stuff=5,same=1,poly0=0x4599<<17,mask=0)
def frame(i,data): return [(0,i>>3),(0,(i&7)<<5|len(data)>>2),(0,(len(data)&3)<<6)]+[(0,x) for x in data]
@pytest.mark.parametrize('T',[60,120])
@pytest.mark.parametrize('seed',range(25))
def test_can(seed,T):
    """Two talkers start together; the lower identifier wins undamaged and the loser receives it and acknowledges."""
    R=random.Random(seed);p=load('can',T=T,S=T*7//10);n=[node(R,p,r,2000,**CAN) for r in(A,A,B,M)]
    f=[(R.randrange(2032),[R.choice([0,255,R.randrange(256)]) for _ in range(R.randrange(9))]) for _ in range(2)]
    if R.random()<.5: f[1]=(f[0][0]^1<<R.randrange(4),f[1][1])
    if f[0][0]==f[1][0]: f[1]=(f[0][0]^1,f[1][1])
    for x,g in zip(n,f): x.e.tx=frame(*g)
    b=Board(n);tr=b.run(330*10**6*T//120,P0);w=min(f)
    assert decoders.can([v&1 for v in tr],T)[:1]==[(w[0],w[1],'ok','ack')]
    k=[0]+[1,2,3]
    for x in n: assert [y for t,y in x.e.rx if t==0]==w[1] and (3,0) in [(t,y&1) for t,y in x.e.rx]
@pytest.mark.parametrize('seed',range(15))
def test_can_damaged(seed):
    """A dominant glitch on the bus: no listener may acknowledge, and every listener must report it."""
    R=random.Random(seed);p=load('can');n=[node(R,p,r,1000,**CAN) for r in(A,B,M)];n[0].e.tx=frame(0x2a5,[0xff,0xf0,0x3c]);b=Board(n)
    at=(3+20+R.randrange(20))*120*P0
    def hook(now): b.force=int(at<=now<at+2*120*P0)
    before=[];tr=b.run(200*10**6,P0,hook); r=decoders.can([v&1 for v in tr],120)
    if r and r[0][:3]==(0x2a5,[0xff,0xf0,0x3c],'ok'): return       # landed on bits that were already dominant
    assert all((7,1) in x.e.rx for x in n[1:]) and not any(t==3 for x in n[1:] for t,_ in x.e.rx),(r,[x.e.rx for x in n])
def one(p,R,tx,force,us,nodes=(A,B,M),**k):
    n=[node(R,p,r,1000,**k) for r in nodes];n[0].e.tx=tx;b=Board(n);tr=b.run(us*10**6,P0,lambda now:setattr(b,'force',int(force(now))) if force else None);return n,tr
def raw_can(bits_t,idle=20):
    """a frame from somebody else's CAN controller, as a function of time; bits are already stuffed"""
    t0=idle*120*P0
    return lambda now: 0<=(k:=(now-t0)//(120*P0))<len(bits_t) and bits_t[k]==0
def stuffed(b):
    o=[];run=0;last=None
    for x in b:
        o.append(x);run=run+1 if x==last else 1;last=x
        if run==5: last=1-x;o.append(last);run=1
    return o
def with_crc(b):
    c=0
    for x in b: c=((c<<1)^(0x4599 if (c>>14&1)^x else 0))&0x7fff
    return b+[c>>i&1 for i in range(14,-1,-1)]
def test_can_remote_and_long_dlc():
    p=load('can');R=random.Random(3);f=lambda i,rtr,dlc,d: stuffed(with_crc([0]+[i>>k&1 for k in range(10,-1,-1)]+[rtr,0,0]+[dlc>>k&1 for k in(3,2,1,0)]+[x>>k&1 for x in d for k in range(7,-1,-1)]))+[1]
    n,_=one(p,R,[],raw_can(f(0x123,1,4,[])),160,(B,M),**CAN)
    for x in n: assert [t for t,_ in x.e.rx]==[1,2,3] and x.e.rx[-1][1]&1==0,x.e.rx
    d=[1,2,3,4,5,6,7,8]; n,_=one(p,R,[],raw_can(f(0x123,0,12,d)),330,(B,M),**CAN)
    for x in n: assert [y for t,y in x.e.rx if t==0]==d and x.e.rx[-1][0]==3
def test_can_extended_then_normal():
    """a 29-bit frame is skipped whole; the next 11-bit frame is still received"""
    p=load('can');R=random.Random(4);hd=[0]+[1,0,1,0,1,0,1,0,1,0,1]+[1,1]+[0]*18+[0,0,0]+[0,0,0,1]+[0]*8
    n0=[0]+[0,0,1,0,0,1,0,0,0,1,1]+[0,0,0]+[0,0,0,1]+[1,0,1,0,0,1,0,1]
    seq=stuffed(with_crc(hd))+[1]*12+stuffed(with_crc(n0))+[1]
    n,_=one(p,R,[],raw_can(seq),420,(B,M),**CAN)
    for x in n: assert [y for t,y in x.e.rx if t==0]==[0xa5] and (7,1) in x.e.rx,x.e.rx
def test_i2c_late_controller_waits():
    """a second controller gets work in the middle of somebody else's transfer: it must not barge in"""
    for seed in range(10):
        R=random.Random(seed);p=load('i2c');n=[node(R,p,r,20000) for r in(A,A,B)];n[0].e.tx=[(0,0x40),(0,0x11),(0,0x22),(0,0x33)]
        at=R.randrange(20,90)*10**6;sent=[0]
        def hook(now):
            if now>=at and not sent[0]: sent[0]=1;n[1].e.tx+=[(0,0x62),(0,0x77)]
        tr=Board(n).run(260*10**6,40000,hook)
        assert decoders.i2c(bit(tr,1,0))==['S',(0x40,0),(0x11,0),(0x22,0),(0x33,0),'P','S',(0x62,0),(0x77,0),'P']
def test_i2c_target_waits_for_its_host():
    R=random.Random(9);p=load('i2c');n=[node(R,p,r,20000) for r in(A,B,M)];n[0].e.tx=[(0,0x41),(0,255)];s=[0]
    def hook(now):
        if now>150*10**6 and not s[0]: s[0]=1;n[1].e.tx.append((0,0x5e))
    tr=Board(n).run(260*10**6,40000,hook);assert decoders.i2c(bit(tr,1,0))==['S',(0x41,0),(0x5e,1),'P']
def test_uart_noise_and_break():
    p=load('uart',T=100);R=random.Random(2);g=lambda now: 5*10**6<now<5.4*10**6 or 40*10**6<now<90*10**6
    n=[node(R,p,r,1000) for r in(A,B)];b=Board(n);s=[0]
    def hook(now):
        b.force=int(g(now))
        if now>120*10**6 and not s[0]: s[0]=1;n[0].e.tx.append((0,0x42))
    b.run(170*10**6,None,hook);assert n[1].e.rx==[(0,0),(7,0),(0,0x42)],n[1].e.rx
