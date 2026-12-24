"""The relay role: the same program, unmodified, spliced between a controller and a target.
Side X is pins 0-3, side Y is pins 4-7. The two sides are separate wires; only the relay connects them."""
import random,pytest,decoders
from bench import Board,Node
from duet.engine import Engine
from duet.asm import load
from test_more import sigrok
A,B,M,Z=0,1,2,3;P0=16667
def rig(R,p,k,ppm=20000,od=None,**bk):
    mk=lambda role,x,y=range(4),**kk: Node(Engine(p['words'],role,od=p['od'],depth=64,**k,**kk),round(P0*(1+R.uniform(-ppm,ppm)/1e6)),R.randrange(P0),x,y)
    X=[0,1,2,3];Y=[4,5,6,7]; return [mk(A,X),mk(B,Y,**bk),mk(Z,X,Y)]
got=lambda n,t=0:[y for s,y in n.e.rx if s==t]
bit=lambda tr,*b:[tuple(v>>i&1 for i in b) for v in tr]
@pytest.mark.parametrize('seed',range(20))
def test_i2c_relay(seed):
    R=random.Random(seed);p=load('i2c');n=rig(R,p,{},match=0x52<<1,mask=254);w=[R.randrange(256) for _ in range(2)];r=[R.randrange(256) for _ in range(2)]
    n[0].e.tx=[(0,0xa4)]+[(0,x) for x in w]+[(2,255),(0,0xa5),(0,0),(0,255)];n[1].e.tx=[(0,x) for x in r];tr=Board(n).run(330*10**6,40000)
    want=['S',(0xa4,0),(w[0],0),(w[1],0),'S',(0xa5,0),(r[0],0),(r[1],1),'P']
    assert decoders.i2c(bit(tr,1,0))==want and decoders.i2c(bit(tr,5,4))==want
    assert got(n[0])==got(n[1])==got(n[2])
@pytest.mark.parametrize('seed',range(10))
def test_i2c_change_a_reading(seed):
    """The target answers one value; the controller receives another, properly acknowledged."""
    R=random.Random(seed);p=load('i2c');n=rig(R,p,{},match=0x48<<1,mask=254);old,new=R.sample(range(256),2)
    n[0].e.tx=[(0,0x91),(0,255)];n[1].e.tx=[(0,old)];n[2].e.tx=[(0,0),(1,new)];tr=Board(n).run(180*10**6,40000)
    assert decoders.i2c(bit(tr,5,4))==['S',(0x91,0),(old,1),'P'] and decoders.i2c(bit(tr,1,0))==['S',(0x91,0),(new,1),'P']
    assert got(n[0])==[0x91,new] and got(n[1])==[0x91,old]
@pytest.mark.parametrize('mode',range(4))
def test_spi_relay(mode):
    for seed in range(6):
        R=random.Random(seed);p=load('spi_cpha1' if mode&1 else 'spi',CPOL=mode>>1,H=20);n=rig(R,p,{});k=3;o=[R.randrange(256) for _ in range(k)];i=[R.randrange(256) for _ in range(k)]
        n[0].e.tx=[(0,x) for x in o];n[1].e.tx=[(0,x) for x in i]
        # items in program order: controller byte, target byte, ... ; change the target's second byte
        n[2].e.tx=[(0,0)]*3+[(1,0x5a)] ; b=Board(n);b.run(80*10**6);j=i[:];j[1]=0x5a
        assert not b.fight and got(n[0],0)==got(n[1],0)==o and got(n[1],1)==i and got(n[0],1)==j,(o,i,got(n[0],1))
@pytest.mark.parametrize('seed',range(12))
def test_swd_change_data_and_fix_parity(seed):
    """Change one byte of a 32-bit read. The parity bit must be right on both sides, though it differs.
    A tool that samples on the falling clock edge needs the slower clock when a relay is in line."""
    R=random.Random(seed);p=load('swd',H=80 if seed<2 else 40);n=rig(R,p,dict(poly0=1<<15));d=[R.randrange(256) for _ in range(4)];new=d[2]^1<<R.randrange(8)
    n[0].e.tx=[(0,0xa5)];n[1].e.tx=[(0,1)]+[(0,x) for x in d]
    n[2].e.tx=[(0,0),(0,0),(0,0),(0,0),(1,new)];b=Board(n);tr=b.run(240*10**6,20000);e=d[:];e[2]=new
    assert not b.fight and got(n[1])==d and got(n[0])==e and (6,0) in n[0].e.rx and (6,0) in n[1].e.rx,(d,e,n[0].e.rx,n[1].e.rx)
    if seed<2:
        for c,io,v in((0,1,e),(4,5,d)):
            t=sigrok(tr,{c:'ck',io:'io'},20000,['-P','swd:swclk=ck:swdio=io','-A','swd']).lower(); assert f"{sum(x<<8*i for i,x in enumerate(v)):08x}" in t and 'parity' not in t.replace('parity ok',''),t
def test_uart_relay():
    R=random.Random(1);p=load('uart',T=100);n=rig(R,p,{},ppm=2000);n[0].e.tx=[(0,x) for x in b'21 C'];n[2].e.tx=[(1,ord('9')),(1,ord('9'))];Board(n).run(120*10**6)
    assert bytes(got(n[0]))==b'21 C' and bytes(got(n[1]))==b'99 C'
@pytest.mark.parametrize('T',[60,120])
@pytest.mark.parametrize('seed',range(8))
def test_can_relay(seed,T):
    """Passed, not altered: the talker is on side X, the listener on side Y acknowledges back through the relay."""
    R=random.Random(seed);p=load('can',T=T,S=T*7//10);n=rig(R,p,dict(stuff=5,same=1,poly0=0x4599<<1),ppm=2000);i=R.randrange(2032);d=[R.choice([0,255,R.randrange(256)]) for _ in range(R.randrange(9))]
    n[0].e.tx=[(0,i>>3),(0,(i&7)<<5|len(d)>>2),(0,(len(d)&3)<<6)]+[(0,x) for x in d];tr=Board(n).run(330*10**6*T//120,P0)
    for pin in(0,4): assert decoders.can([v>>pin&1 for v in tr],T)[:1]==[(i,d,'ok','ack')],pin
    for x in n: assert got(x)==d and got(x,3)[0]&1==0
@pytest.mark.parametrize('kind',['IN','OUT','SETUP'])
@pytest.mark.parametrize('seed',range(6))
def test_usb_relay(kind,seed):
    from test_more import USB,pkt,rev
    R=random.Random(seed);p=load('usb_ls');ad,ep=R.randrange(1,128),R.randrange(16);d=[R.choice([255,0,R.randrange(256)]) for _ in range(8 if kind=='SETUP' else R.randrange(9))]
    n=rig(R,p,USB,ppm=5000,match=rev(ad),mask=0xfe);n[0].e.tx=[(0,0),(0,{'IN':0x69,'OUT':0xe1,'SETUP':0x2d}[kind]),(0,ad|(ep&1)<<7),(0,ep>>1)]+(pkt(0xc3,d) if kind!='IN' else [])
    if kind=='IN': n[1].e.tx=pkt(0x4b,d)
    b=Board(n);idle=0b11101110                                  # D+ low, D- high on both sides
    def level():
        lo=hi=0
        for x in b.n: v,oe=x.o; lo|=oe&~v; hi|=oe&v
        b.fight|=lo&hi; return (idle|hi)&~lo&255
    b.level=level
    for x in n: x.s1=x.s2=idle
    tr=b.run(180*10**6,10000); assert not b.fight
    for x in n: assert got(x,2)[-1]==0xd2 and got(x)[:len(d)]==d and not got(x,7),[y.e.rx for y in n]
    if seed<2:
        for dp,dm in((0,1),(4,5)):
            t=sigrok(tr,{dp:'dp',dm:'dm'},10000,['-P','usb_signalling:dp=dp:dm=dm:signalling=low-speed,usb_packet','-A','usb_packet']); assert f'{kind} ADDR {ad} EP {ep}' in t and 'ACK' in t and 'rror' not in t,t
class Slow(Engine):
    """A real I2C target: it pulls SCL low by itself, after any falling edge and for a random time. The program knows nothing about it."""
    def __init__(s,*a,R,longest,**k): super().__init__(*a,**k);s.R,s.longest,s.left,s.p,s.held=R,longest,0,1,0
    def outputs(s,x,y):
        o=super().outputs(x,y); return ((o[0][0]&~2,o[0][1]|2),o[1]) if s.left else o
    def step(s,x,y=15):
        c=x>>1&1
        if s.p and not c and s.R.random()<.4: s.left=s.R.randrange(20,s.longest);s.held+=1
        elif s.left: s.left-=1
        s.p=c;super().step(x,y)
@pytest.mark.parametrize('seed',range(20))
def test_i2c_relay_clock_stretching(seed):
    """The target holds the clock for up to ten bit times, and the relay still replaces one byte."""
    R=random.Random(seed);p=load('i2c');n=rig(R,p,{},match=0x52<<1,mask=254);w=R.randrange(256);r=[R.randrange(256) for _ in range(2)];new=R.randrange(256)
    n[1].e=Slow(p['words'],B,od=p['od'],depth=64,match=0xa4,mask=254,R=R,longest=1500);n[2].e=Engine(p['words'],Z,od=p['od'],depth=64,stretch=2)
    n[0].e.tx=[(0,0xa4),(0,w),(2,255),(0,0xa5),(0,0),(0,255)];n[1].e.tx=[(0,x) for x in r];n[2].e.tx=[(0,0)]*4+[(1,new)]
    b=Board(n);tr=b.run(900*10**6,40000);y=['S',(0xa4,0),(w,0),'S',(0xa5,0),(r[0],0),(r[1],1),'P'];x=y[:]
    x[5]=(new,0); assert n[1].e.held>5 and decoders.i2c(bit(tr,5,4))==y,decoders.i2c(bit(tr,5,4))
    assert decoders.i2c(bit(tr,1,0))==x and got(n[0])==[0xa4,w,0xa5,new,r[1]] and got(n[1])==[0xa4,w,0xa5,*r]
