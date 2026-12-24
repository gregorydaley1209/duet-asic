"""Chip tests through the real pins: programs are loaded over the SPI host port."""
import random,cocotb
from cocotb.triggers import Timer,RisingEdge,FallingEdge
from cocotb.clock import Clock
from duet.asm import load
import decoders
A,B,M=0,1,2
class Host:
    def __init__(s,dut): s.d=dut; s.u=0xfc
    async def bit(s,b):
        s.u=s.u&~3|b<<1; s.d.ui_in.value=s.u; await Timer(100,'ns')
        s.u|=1; s.d.ui_in.value=s.u; r=int(s.d.uo_out.value)&1; await Timer(100,'ns'); s.u&=~1; s.d.ui_in.value=s.u; return r
    async def xfer(s,h,words,read=False):
        s.u&=~4; s.d.ui_in.value=s.u; await Timer(200,'ns')
        for i in range(15,-1,-1): await s.bit(h>>i&1)
        out=[]
        for w in words:
            v=0
            for i in range(31,-1,-1): v=v<<1|await s.bit(w>>i&1)
            out.append(v)
        await Timer(150,'ns'); s.u|=4; s.d.ui_in.value=s.u; await Timer(300,'ns'); return out
    async def wr(s,sp,ad,*w): await s.xfer(1<<15|sp<<12|ad,w)
    async def rd(s,sp,ad,n=1): return await s.xfer(sp<<12|ad,[0]*n)
    async def setup(s,e,prog,role,pins,match=None,tmo=0,line=(),y=None):
        await s.wr(0,e<<8,*prog['words'])
        m=0
        for i,p in enumerate(pins): m|=p<<4*i
        for r,v in((0,role|256),(1,m),(2,prog['od']),(3,0 if match is None else 0xfe00|match<<1),(4,tmo)): await s.wr(1,e<<4|r,v)
        if y: line=[*line,(7,sum(p<<4*i for i,p in enumerate(y)))]
        for r,v in line: await s.wr(1,e<<4|r,v)
    async def tx(s,e,*items): await s.wr(1,e<<4|5,*[(i[0]<<8|i[1]) if isinstance(i,tuple) else i for i in items])
    async def rx(s,e,n=9): return [(x>>8&7,x&255) for x in await s.rd(1,e<<4|6,n) if x>>31]
    async def run(s,m): await s.wr(2,0,m)
async def boot(dut):
    cocotb.start_soon(Clock(dut.clk,16.666,'ns').start())
    dut.ui_in.value=0xfc; dut.ext_low.value=0; dut.pull.value=0xff; dut.rst_n.value=0; await Timer(200,'ns'); dut.rst_n.value=1; await Timer(200,'ns'); return Host(dut)
def record(dut,f):
    tr=[]
    async def go():
        while True: await FallingEdge(dut.clk); tr.append(f(int(dut.uio_in.value)))
    return tr,cocotb.start_soon(go())
def spi_link(h,dut):
    """One SPI frame as a plain function, for code that is not written for cocotb."""
    from cocotb.task import resume
    @resume
    async def spi(data):
        h.u&=~4; dut.ui_in.value=h.u; await Timer(200,'ns'); out=[]
        for b in data:
            v=0
            for i in range(7,-1,-1): v=v<<1|await h.bit(b>>i&1)
            out.append(v)
        await Timer(150,'ns'); h.u|=4; dut.ui_in.value=h.u; await Timer(300,'ns'); return bytes(out)
    return spi
@cocotb.test()
async def host_port(dut):
    h=await boot(dut); assert (await h.rd(2,2))[0]==0x44554531
    R=random.Random(5); w=[[R.getrandbits(32) for _ in range(20)] for _ in range(4)]
    for e in range(4): await h.wr(0,e<<8|100,*w[e])
    for e in range(4): assert await h.rd(0,e<<8|100,20)==w[e]
@cocotb.test()
async def i2c_three_roles(dut):
    """One program image: engine 0 controller, 1 target, 2 monitor."""
    h=await boot(dut); p=load('i2c')
    for e,r in((0,A),(1,B),(2,M)): await h.setup(e,p,r,(0,1),match=0x52 if r==B else None)
    await h.tx(1,0xde,0xad); tr,task=record(dut,lambda v:(v>>1&1,v&1)); await h.run(6)
    # write 2 bytes, repeated start, read 2 bytes, stop
    await h.tx(0,0x52<<1,0x12,0x34,(2,255),0x52<<1|1,0,255); await h.run(7); await Timer(200,'us'); task.cancel()
    want=['S',(0xa4,0),(0x12,0),(0x34,0),'S',(0xa5,0),(0xde,0),(0xad,1),'P']
    assert decoders.i2c(tr)==want,decoders.i2c(tr)
    rx=[(5,0),(0,0xa4),(0,0x12),(0,0x34),(5,0),(0,0xa5),(0,0xde),(0,0xad)]
    for e in(0,1,2):
        g=await h.rx(e); st=(await h.rd(1,e<<4|7))[0]; assert g==rx,(e,g); dut._log.info(f'engine {e}: {[hex(b) for t,b in g if t==0]} status {st:08x}')
        assert st>>10&15==8    # the ninth record (STOP) does not fit an 8-deep queue, and that is reported
@cocotb.test()
async def i2c_wrong_address(dut):
    h=await boot(dut); p=load('i2c')
    for e,r in((0,A),(1,B)): await h.setup(e,p,r,(0,1),match=0x52 if r==B else None)
    tr,task=record(dut,lambda v:(v>>1&1,v&1)); await h.run(2); await h.tx(0,0x20<<1); await h.run(3); await Timer(60,'us'); task.cancel()
    assert decoders.i2c(tr)==['S',(0x40,1),'P']
@cocotb.test()
async def i2c_arbitration(dut):
    """Two controllers start on the same clock. The lower address must win undamaged."""
    h=await boot(dut); p=load('i2c')
    for e,r in((0,A),(3,A),(1,B)): await h.setup(e,p,r,(0,1))
    await h.tx(0,0x31<<1,0x77); await h.tx(3,0x30<<1,0x99)
    tr,task=record(dut,lambda v:(v>>1&1,v&1)); await h.run(11); await Timer(100,'us'); task.cancel()
    assert decoders.i2c(tr)==['S',(0x60,0),(0x99,0),'P'],decoders.i2c(tr)
    s=[(await h.rd(1,e<<4|7))[0]>>11&1 for e in(0,3)]; assert s==[1,0],s
    assert [b for t,b in await h.rx(0) if t==0]==[0x60,0x99]     # the loser became a monitor
@cocotb.test()
async def i2c_clock_stretch(dut):
    """Something outside holds SCL low mid-transfer; every role must wait."""
    h=await boot(dut); p=load('i2c')
    for e,r in((0,A),(1,B)): await h.setup(e,p,r,(0,1))
    async def hold():
        for n in(3,7,12):
            for _ in range(n): await FallingEdge(dut.clk)
            while int(dut.uio_in.value)>>1&1 or not int(dut.uio_oe.value)>>1&1: await RisingEdge(dut.clk)
            dut.ext_low.value=2; await Timer(9,'us'); dut.ext_low.value=0; await Timer(5,'us')
    tr,task=record(dut,lambda v:(v>>1&1,v&1)); await h.run(2); await h.tx(0,0x44,0xc3); await h.run(3); cocotb.start_soon(hold()); await Timer(120,'us'); task.cancel()
    assert decoders.i2c(tr)==['S',(0x44,0),(0xc3,0),'P'],decoders.i2c(tr)
@cocotb.test()
async def spi_three_roles(dut):
    h=await boot(dut); p=load('spi')
    for e,r in((0,A),(1,B),(2,M)): await h.setup(e,p,r,(2,3,4,5))
    await h.tx(0,0x9f,0x00,0x55); await h.tx(1,0xff,0xef,0x40)
    tr,task=record(dut,lambda v:tuple(v>>i&1 for i in(2,3,4,5))); await h.run(7); await Timer(30,'us'); task.cancel()
    assert decoders.spi(tr)==[(0x9f,0xff),(0,0xef),(0x55,0x40)],decoders.spi(tr)
    want=[(0,0x9f),(1,0xff),(0,0),(1,0xef),(0,0x55),(1,0x40),(6,0)]
    for e in(0,1,2): g=await h.rx(e); assert g==want,(e,g)
@cocotb.test()
async def uart_and_i2c_together(dut):
    h=await boot(dut); u=load('uart',T=60); p=load('i2c')
    await h.setup(0,u,A,(6,)); await h.setup(1,u,B,(6,)); await h.setup(2,p,A,(0,1)); await h.setup(3,p,B,(0,1))
    msg=list(b'Duet!'); await h.tx(0,*msg); await h.tx(2,0x64,0xab)
    tr,task=record(dut,lambda v:(v>>6&1,v>>1&1,v&1)); await h.run(15); await Timer(80,'us'); task.cancel()
    assert decoders.uart([1]*9+[x[0] for x in tr],60)==msg
    assert decoders.i2c([x[1:] for x in tr])==['S',(0x64,0),(0xab,0),'P']
    assert [b for t,b in await h.rx(1)]==msg
@cocotb.test()
async def can_arbitration(dut):
    """Two talkers, a listener and a monitor on one CAN bus, all from one image."""
    h=await boot(dut); p=load('can',T=60,S=42)
    for e,r in((0,A),(1,A),(2,B),(3,M)): await h.setup(e,p,r|4,(0,),line=((8,5|8),(9,0x4599<<1)))
    await h.tx(0,0x2a7>>3,(7<<5)|0,2<<6,0xde,0xad); await h.tx(1,0x2a5>>3,(5<<5)|0,3<<6,0,255,0x5a)
    tr,task=record(dut,lambda v:v&1); await h.run(15); await Timer(110,'us'); task.cancel()
    assert decoders.can(tr,60)==[(0x2a5,[0,255,0x5a],'ok','ack')],decoders.can(tr,60)
    for e in range(4): assert [b for t,b in await h.rx(e) if t==0]==[0,255,0x5a]
    assert [(await h.rd(1,e<<4|7))[0]>>11&1 for e in range(4)]==[1,0,0,0]
@cocotb.test()
async def overflow_is_reported(dut):
    h=await boot(dut); p=load('uart',T=20); await h.setup(0,p,A,(6,)); await h.setup(1,p,B,(6,)); await h.tx(0,*range(5)); await h.run(3)
    await Timer(25,'us'); await h.tx(0,*range(5,10)); await Timer(25,'us'); assert (await h.rd(1,1<<4|7))[0]>>13&1==1
    assert [b for t,b in await h.rx(1,16)]==list(range(8))
@cocotb.test()
async def on_chip_bus(dut):
    """Controller and target talk over the internal wires. No external parts, and no pin moves."""
    h=await boot(dut); p=load('i2c')
    for e,r in((0,A),(1,B)): await h.setup(e,p,r,(14,15))
    tr,task=record(dut,lambda v:v); await h.tx(1,0x3c); await h.tx(0,0x51,255); await h.run(3); await Timer(80,'us'); task.cancel()
    for e in(0,1): assert [b for t,b in await h.rx(e) if t==0]==[0x51,0x3c]
    assert set(tr)=={255} and int(dut.uio_oe.value)==0
@cocotb.test()
async def reload_does_not_disturb(dut):
    """Engine 3 is stopped, rewritten and restarted twice while engine 0 sends. Engine 0's edges must not move by one clock."""
    edges=[]
    for busy in(False,True):
        h=await boot(dut); u=load('uart',T=60); await h.setup(0,u,A,(6,)); await h.setup(3,load('uart',T=20),A,(7,)); await h.tx(0,*b'reload!!'); await h.tx(3,1,2,3)
        tr,task=record(dut,lambda v:v>>6&1); await h.run(1 if not busy else 9)
        if busy:
            for n in('spi','i2c'):
                await h.run(1); q=load(n)
                await h.setup(3,q,A,(2,3,4,5)); await h.run(9)
        await Timer(200,'us'); task.cancel(); e=[i for i in range(1,len(tr)) if tr[i]!=tr[i-1]]; edges.append([x-e[0] for x in e])
        assert decoders.uart([1]*9+tr,60)==list(b'reload!!')
    assert edges[0]==edges[1] and len(edges[0])>30
@cocotb.test()
async def host_speed(dut):
    """The host port at its rated limit, clk / 10."""
    h=await boot(dut); R=random.Random(8)
    async def bit(b):
        h.u=h.u&~3|b<<1; dut.ui_in.value=h.u; await Timer(83,'ns'); h.u|=1; dut.ui_in.value=h.u; r=int(dut.uo_out.value)&1; await Timer(83,'ns'); h.u&=~1; dut.ui_in.value=h.u; return r
    h.bit=bit; w=[R.getrandbits(32) for _ in range(64)]; await h.wr(0,0,*w); assert await h.rd(0,0,64)==w
@cocotb.test()
async def relay_on_the_chip(dut):
    """Three engines, one I2C image: controller on pins 0-1, target on pins 2-3, and a relay between them that changes a reading."""
    h=await boot(dut); p=load('i2c')
    await h.setup(0,p,A,(0,1)); await h.setup(1,p,B,(2,3),match=0x48); await h.setup(2,p,3,(0,1),y=(2,3))
    await h.tx(1,0x15); await h.tx(2,0,(1,0x5b)); tr,task=record(dut,lambda v:v); await h.run(6); await h.tx(0,0x91,255); await h.run(7); await Timer(110,'us'); task.cancel()
    two=lambda c,d: decoders.i2c([(v>>c&1,v>>d&1) for v in tr])
    assert two(3,2)==['S',(0x91,0),(0x15,1),'P'],two(3,2)
    assert two(1,0)==['S',(0x91,0),(0x5b,1),'P'],two(1,0)
@cocotb.test()
async def usb_low_speed(dut):
    """One image: host, device and monitor at 1.5 Mbit/s. IN with data, OUT with its queue refilled mid-packet, IN refused."""
    h=await boot(dut); dut.pull.value=0xfe; p=load('usb_ls'); r8=lambda x:int(f'{x:08b}'[::-1],2)
    L=((8,0x76),(9,5<<11),(10,0x8005),(11,0x800d<<16))
    for e,r in((0,A),(1,B),(2,M)): await h.setup(e,p,r,(0,1),match=r8(0x2b)>>1 if r==B else None,tmo=720,line=L)
    adr=(0x2b|(3&1)<<7,3>>1); end=((2,0),(2,0),(3,0)); tr,task=record(dut,lambda v:(v&1,v>>1&1))
    await h.tx(1,0x4b,0xff,0x7e,*end); await h.tx(0,0,0x69,*adr); await h.run(7); await Timer(150,'us')
    got=[await h.rx(e) for e in range(3)]
    for g in got: assert [b for t,b in g if t==2]==[0x69,0x4b,0xd2] and [b for t,b in g if t==0][:2]==[0xff,0x7e],got
    await h.run(6); await h.tx(0,0,0xe1,*adr,0xc3,1,2,3); await h.run(7); await h.tx(0,4,*end); await Timer(120,'us')
    got=[await h.rx(e) for e in range(3)]
    for g in got: assert [b for t,b in g if t==0][:4]==[1,2,3,4],got
    await h.run(6); await h.tx(0,0,0x69,*adr); await h.run(7); await Timer(90,'us'); task.cancel()
    for e in range(3): assert [b for t,b in await h.rx(e) if t==2]==[0x69,0x5a]
    d=decoders.usb(tr,40); assert all(x[2] for x in d),d
    assert [(x[0],x[1][:-2] if x[0]&3==3 else x[1]) for x in d]==[(0x69,list(adr[:1])+d[0][1][1:]),(0x4b,[0xff,0x7e]),(0xd2,[]),(0xe1,d[0][1]),(0xc3,[1,2,3,4]),(0xd2,[]),(0x69,d[0][1]),(0x5a,[])],d
    assert (await h.rd(2,1))[0]>>16&1==0
@cocotb.test()
async def relay_waits_for_a_slow_target(dut):
    """As above, but something on the target's side holds its clock low four times, for 4 to 25 us."""
    h=await boot(dut); p=load('i2c')
    await h.setup(0,p,A,(0,1)); await h.setup(1,p,B,(2,3),match=0x48); await h.setup(2,p,3,(0,1),y=(2,3)); await h.wr(1,2<<4|2,p['od']|2<<4)
    async def hold():
        for n,us in((2,4),(5,25),(4,12),(3,9)):
            for _ in range(n):
                while not int(dut.uio_in.value)>>3&1: await FallingEdge(dut.clk)
                while int(dut.uio_in.value)>>3&1: await FallingEdge(dut.clk)
            dut.ext_low.value=8; await Timer(us,'us'); dut.ext_low.value=0
    await h.tx(1,0x15); await h.tx(2,0,(1,0x5b)); tr,task=record(dut,lambda v:v); await h.run(6); await h.tx(0,0x91,255); await h.run(7); t2=cocotb.start_soon(hold()); await Timer(170,'us'); assert t2.done(); task.cancel()
    two=lambda c,d: decoders.i2c([(v>>c&1,v>>d&1) for v in tr])
    assert two(3,2)==['S',(0x91,0),(0x15,1),'P'],two(3,2)
    assert two(1,0)==['S',(0x91,0),(0x5b,1),'P'],two(1,0)
@cocotb.test()
async def two_new_protocols_at_once(dut):
    """Protocols from docs/new-protocols.md on the whole chip: MDIO on engines 0 and 1, WS2812 on engines 2 and 3."""
    h=await boot(dut); p,q=load('mdio'),load('ws2812')
    await h.setup(0,p,A,(0,1)); await h.setup(1,p,B,(0,1)); await h.wr(1,1<<4|3,31<<8|0x0b); await h.setup(2,q,A,(4,)); await h.setup(3,q,B,(4,))
    await h.tx(0,255,255,255,255,0x65,0x88); await h.tx(1,0xbe,0xef); await h.tx(2,0x12,0xff,0x5a); await h.run(15); await Timer(70,'us')
    for e in(0,1): assert await h.rx(e)==[(1,0x65),(2,0x62),(0,0xbe),(0,0xef)]
    for e in(2,3): assert await h.rx(e)==[(0,0x12),(0,0xff),(0,0x5a)]
    assert (await h.rd(2,1))[0]>>16&1==0
@cocotb.test()
async def host_driver(dut):
    """sw/duet/host.py, the driver a user would run, over the real SPI pins: I2C with a relay that changes the reading."""
    from cocotb.task import bridge,resume
    from duet.host import Duet
    h=await boot(dut)
    spi=spi_link(h,dut)
    @resume
    async def wait(us): await Timer(us,'us')
    @bridge
    def user():
        c=Duet(spi); c.check(); p=load('i2c')
        c.load(0,p,'A',(0,1)); c.load(1,p,'B',(2,3),match=0x48<<1,mask=0xfe); c.load(2,p,'relay',(0,1),other_side=(2,3),stretch=2); c.load(3,p,'monitor',(2,3))
        c.send(1,18); c.send(2,0,(1,64)); c.send(0,0x91,255); assert c.status(0)['to_send']==2
        c.run(1,2,3); c.run(0); wait(80)
        assert c.receive(0)==[(5,0),(0,0x91),(0,64),(6,0)] and c.receive(1)==c.receive(3)==[(5,0),(0,0x91),(0,18),(6,0)]
        s=c.status(3); assert s['received']==0 and not s['overflow'] and s['live']=='-' and not c.fight()
        c.stop(0,1,2,3); assert c.read(2,0)==[0]
    await user()
@cocotb.test()
async def polling_loses_nothing(dut):
    """The host reads the report queue all the time, also while it is empty. Every byte must arrive exactly once."""
    h=await boot(dut); p=load('uart',T=61); R=random.Random(9); msg=[R.randrange(256) for _ in range(40)]; todo=msg[:]; got=[]
    await h.setup(0,p,A,(0,)); await h.setup(1,p,B,(0,)); await h.run(2); await h.run(3)
    for k in range(400):
        if todo and k%3==0: await h.tx(0,todo.pop(0))
        got+=[b for t,b in await h.rx(1,1+k%4)]
        if len(got)>=40: break
    assert got==msg,(len(got),got[:8],msg[:8])
@cocotb.test()
async def corners(dut):
    """What a host relies on and the protocol tests do not touch: interrupt, bus-fight flag, write protection, full queues, flush."""
    from duet.asm import assemble
    h=await boot(dut); irq=lambda:int(dut.uo_out.value)>>1&1
    st=lambda w:dict(rx=w>>18&15,tx=w>>14&15,ovf=w>>13&1,halt=w>>10&1)
    async def status(e): return st((await h.rd(1,e<<4|7))[0])
    assert not irq()
    p=load('uart',T=61); await h.setup(0,p,A,(0,)); await h.tx(0,*range(10)); assert (await status(0))['tx']==8        # two too many: refused
    await h.setup(0,p,A,(0,)); assert (await status(0))['tx']==0                                                      # register 0 bit 8 flushes
    await h.setup(1,p,B,(0,)); await h.tx(0,*range(8)); await h.run(2); await h.run(3); await Timer(20,'us'); assert irq()
    before=(await h.rd(0,1)); await h.wr(0,3,0xdeadbeef); await Timer(90,'us')
    await h.rx(0,8); got=[b for t,b in await h.rx(1,12)]; assert got==list(range(8)) and not irq(),got                                   # reading past the end gives nothing
    await h.run(0); assert (await h.rd(0,3))[0]==p['words'][3]                                                          # memory of a running engine is protected
    q=assemble('.pins d\n.od\n drv A d 1\n push imm=7 tag=1\n l: jmp l'); r=assemble('.pins d\n.od\n drv A d 0\n end')
    await h.setup(2,q,A,(4,)); await h.setup(3,r,A,(4,)); await h.wr(2,1,0); await h.run(4); assert (await h.rd(2,1))[0]>>16&1==0
    await h.run(12); assert (await h.rd(2,1))[0]>>16&1==1 and (await status(3))['halt']==1 and await h.rx(2)==[(1,7)]    # one drives high, one low
    await h.run(0); await h.wr(2,1,0); assert (await h.rd(2,1))[0]>>16&1==0
    s=assemble('.pins d\n.od\n l: push imm=1 tag=0\n jmp l'); await h.setup(2,s,M,(4,)); await h.run(4); f=await status(2); assert f['rx']==8 and f['ovf']==1
@cocotb.test()
async def pin_to_pin_delay(dut):
    """An input edge passes two synchroniser flops, one instruction and the output register: always the same number of clocks."""
    from duet.asm import assemble
    h=await boot(dut); p=assemble('.pins a b\n.od\n drv A b 1\n edge B a 0\n drv A b 0\n end'); seen=[]
    for k in range(3):
        await h.setup(0,p,A,(0,4)); await h.run(1); await Timer(1,'us'); assert int(dut.uio_in.value)>>4&1
        for _ in range(k+1): await FallingEdge(dut.clk)
        dut.ext_low.value=1; n=0
        while int(dut.uio_in.value)>>4&1: await FallingEdge(dut.clk); n+=1
        seen.append(n); dut.ext_low.value=0; await h.run(0)
    assert seen==[6]*3,seen
@cocotb.test()
async def aborted_transfers(dut):
    """The host gives up in the middle of a frame, at any bit. The chip must do nothing, and the next frame must work."""
    h=await boot(dut); await h.wr(0,7,0x12345678)
    for bits in(1,5,15,16,17,30,47):
        f=1<<47|7<<32|0xffffffff                                     # would overwrite word 7
        h.u&=~4; dut.ui_in.value=h.u; await Timer(200,'ns')
        for i in range(bits): await h.bit(f>>47-i&1)
        await Timer(150,'ns'); h.u|=4; dut.ui_in.value=h.u; await Timer(300,'ns')
        assert await h.rd(0,7)==[0x12345678] and await h.rd(2,2)==[0x44554531],bits
