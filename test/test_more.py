"""SPI modes, SWD and USB low speed. All roles run one image; sigrok (not our code) reads the wires."""
import random,re,shutil,subprocess,tempfile,pytest,decoders
from bench import Board,Node
from duet.engine import Engine
from duet.asm import load
A,B,M=0,1,2;P0=16667
rev=lambda x,n=8:int(f'{x:0{n}b}'[::-1],2)
def node(R,p,role,ppm,**k): return Node(Engine(p['words'],role,od=p['od'],depth=64,**k),round(P0*(1+R.uniform(-ppm,ppm)/1e6)),R.randrange(P0))
def sigrok(tr,names,step_ps,args):
    """names: {pin: channel}. Writes a VCD with 1 ps units and returns sigrok's annotations."""
    if not shutil.which('sigrok-cli'): pytest.skip('sigrok-cli not installed')
    ids='abcdefgh';o=['$timescale 1 ps $end','$scope module t $end']+[f'$var wire 1 {ids[i]} {n} $end' for i,n in enumerate(names.values())]+['$upscope $end','$enddefinitions $end'];last=None
    for k,v in enumerate(tr):
        s=[v>>p&1 for p in names]
        if s!=last: o.append(f'#{k*step_ps}');o+=[f'{b}{ids[i]}' for i,b in enumerate(s)];last=s
    o.append(f'#{len(tr)*step_ps}')
    with tempfile.NamedTemporaryFile('w',suffix='.vcd') as f:
        f.write('\n'.join(o)+'\n');f.flush()
        r=subprocess.run(['sigrok-cli','-I','vcd:downsample=10000','-i',f.name,*args],capture_output=True,text=True,timeout=120)
    assert r.returncode==0,r.stderr
    return r.stdout
@pytest.mark.parametrize('mode',range(4))
def test_spi_modes(mode):
    for seed in range(8):
        R=random.Random(seed);p=load('spi_cpha1' if mode&1 else 'spi',CPOL=mode>>1);n=[node(R,p,r,20000) for r in(A,B,M)]
        k=R.randint(1,6);o=[R.randrange(256) for _ in range(k)];i=[R.randrange(256) for _ in range(k)]
        n[0].e.tx=[(0,x) for x in o];n[1].e.tx=[(0,x) for x in i];b=Board(n);tr=b.run(50*10**6,10000);assert not b.fight
        want=[y for z in zip(o,i) for y in z]
        for x in n: assert [y for t,y in x.e.rx if t<2]==want
        if seed<2:
            t=sigrok(tr,{0:'cs',1:'ck',2:'mo',3:'mi'},10000,['-P',f'spi:cs=cs:clk=ck:mosi=mo:miso=mi:cpol={mode>>1}:cpha={mode&1}','-A','spi=mosi-data:miso-data'])
            h=[int(z.split()[-1],16) for z in t.split('\n') if z]; assert sorted(h)==sorted(want),t
@pytest.mark.parametrize('seed',range(12))
def test_swd(seed):
    R=random.Random(seed);p=load('swd');n=[node(R,p,r,20000,poly0=1<<31) for r in(A,B,M)];rd=R.random()<.5;d=[R.randrange(256) for _ in range(4)];ap,ad=R.getrandbits(1),R.randrange(4)
    req=1|ap<<1|rd<<2|ad<<3|((ap+rd+(ad&1)+(ad>>1))&1)<<5|1<<7
    n[0].e.tx=[(0,req)]+([] if rd else [(0,x) for x in d]);n[1].e.tx=[(0,1)]+([(0,x) for x in d] if rd else [])
    b=Board(n);tr=b.run(60*10**6,20000);assert not b.fight
    for x in n: assert [y for t,y in x.e.rx if t==0]==d and (6,0) in x.e.rx,x.e.rx
    if seed<4:
        t=sigrok(tr,{0:'ck',1:'io'},20000,['-P','swd:swclk=ck:swdio=io','-A','swd']); w=sum(x<<8*i for i,x in enumerate(d))
        assert f'{w:08x}' in t.lower() and 'OK' in t,t
@pytest.mark.parametrize('ack',[2,4])
def test_swd_refused(ack):
    R=random.Random(ack);p=load('swd');n=[node(R,p,r,1000,poly0=1<<31) for r in(A,B,M)];n[0].e.tx=[(0,0xa5)];n[1].e.tx=[(0,ack)];Board(n).run(20*10**6)
    for x in n: assert [t for t,_ in x.e.rx]==[1,2] and x.e.rx[1][1]&7==rev(ack,3),x.e.rx
USB=dict(nrzi=1,stuff=6,ones=1,inv=1,poly0=5<<27,poly1=0x8005,res1=0x800d,tmo=18*40)
def pkt(pid,data): return [(0,pid)]+[(0,x) for x in data]+[(2,0),(2,0),(3,0)]
def usb(R,kind,ad,ep,data,right=True,ppm=5000,nak=False):
    p=load('usb_ls');dev=ad if right else ad^5
    n=[node(R,p,r,ppm,**USB,**(dict(match=rev(dev),mask=0xfe) if r==B else {})) for r in(A,B,M)]
    q=[(0,0),(0,{'IN':0x69,'OUT':0xe1,'SETUP':0x2d}[kind]),(0,ad|(ep&1)<<7),(0,ep>>1)]
    if kind!='IN': q+=pkt(0xc3,data)
    n[0].e.tx=q
    if kind=='IN' and not nak: n[1].e.tx=pkt(0x4b,data)
    return n
def bus(b,us,hook=None):
    b.level0=b.level                                     # low-speed idle: D+ pulled down, D- pulled up
    def level():
        lo=hi=0
        for x in b.n: d,oe=x.o; lo|=oe&~d; hi|=oe&d
        b.fight|=lo&hi; return (254|hi)&~lo&255
    b.level=level
    for x in b.n: x.s1=x.s2=254
    return b.run(us*10**6,10000,hook)
@pytest.mark.parametrize('kind',['IN','OUT','SETUP'])
@pytest.mark.parametrize('seed',range(8))
def test_usb(kind,seed):
    R=random.Random(seed);ad,ep=R.randrange(1,128),R.randrange(16);data=[R.choice([0xff,0,R.randrange(256)]) for _ in range(8 if kind=='SETUP' else R.randrange(9))]
    n=usb(R,kind,ad,ep,data);b=Board(n);tr=bus(b,170);assert not b.fight
    pid={'IN':[0x69,0x4b],'OUT':[0xe1,0xc3],'SETUP':[0x2d,0xc3]}[kind]+[0xd2]
    for x in n:
        assert [y for t,y in x.e.rx if t==2]==pid,x.e.rx
        assert [y for t,y in x.e.rx if t==0][:len(data)]==data and not any(t==7 for t,_ in x.e.rx)
    if seed<3:
        t=sigrok(tr,{0:'dp',1:'dm'},10000,['-P','usb_signalling:dp=dp:dm=dm:signalling=low-speed,usb_packet','-A','usb_packet'])
        assert f'{kind} ADDR {ad} EP {ep}' in t and 'ACK' in t and 'error' not in t.lower() and 'CRC5: 0x' in t,t
        got=re.search(r'DATA[01] \[(.*?)\]',t).group(1).split(); assert [int(x,16) for x in got]==data,t
def test_usb_nak_and_absent():
    R=random.Random(1);n=usb(R,'IN',9,1,[],nak=True);bus(Board(n),110)
    for x in n: assert [y for t,y in x.e.rx if t==2]==[0x69,0x5a]
    n=usb(R,'IN',9,1,[1,2],right=False);bus(Board(n),110)
    assert n[0].e.timeout and [y for t,y in n[0].e.rx if t==2]==[0x69]
def test_sigrok_i2c():
    R=random.Random(1);p=load('i2c');n=[node(R,p,r,20000,**(dict(match=0x52<<1,mask=254) if r==B else {})) for r in(A,B,M)]
    n[0].e.tx=[(0,0xa4),(0,0x12),(2,255),(0,0xa5),(0,0),(0,255)];n[1].e.tx=[(0,0xde),(0,0xad)]
    t=sigrok(Board(n).run(250*10**6,50000),{1:'scl',0:'sda'},50000,['-P','i2c:scl=scl:sda=sda','-A','i2c']).replace('i2c-1: ','').split('\n')
    t=[x for x in t if x and ' bit' not in x.lower() and x not in('0','1')]
    assert [x for x in t if ':' in x]==['Address write: 52','Data write: 12','Address read: 52','Data read: DE','Data read: AD'],t
    assert t[0]=='Start' and 'Start repeat' in t and t[-1]=='Stop' and t.count('NACK')==1,t
def test_sigrok_uart():
    R=random.Random(1);p=load('uart');n=[node(R,p,r,2000) for r in(A,B)];msg=b'Duet';n[0].e.tx=[(0,x) for x in msg]
    t=sigrok(Board(n).run(450*10**6,100000),{0:'d'},100000,['-P','uart:rx=d:baudrate=115200','-A','uart=rx-data']);assert bytes(int(x.split()[-1],16) for x in t.split('\n') if x)==msg
@pytest.mark.parametrize('T,rate',[(120,500000),(60,1000000)])
def test_sigrok_can(T,rate):
    R=random.Random(2);p=load('can',T=T,S=T*7//10);k=dict(lose=B,stuff=5,same=1,poly0=0x4599<<17);n=[node(R,p,r,1000,**k) for r in(A,B,M)]
    n[0].e.tx=[(0,0x2a5>>3),(0,5<<5),(0,3<<6),(0,0xff),(0,0),(0,0x5a)]
    t=sigrok(Board(n).run(300*10**6*T//120,P0//1000*1000),{0:'d'},16000,['-P',f'can:can_rx=d:nominal_bitrate={rate}','-A','can'])
    assert 'Identifier: 677 (0x2a5)' in t and 'CRC-15 sequence' in t and 'ACK slot: ACK' in t and 'rror' not in t and 'Data byte 2: 0x5a' in t,t
