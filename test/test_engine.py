"""Lockstep: RTL engine against the reference model, every register, every clock, random programs and pins."""
import os,random,cocotb
from cocotb.triggers import Timer
from cocotb.clock import Clock
from duet.engine import Engine
from duet.asm import load
N=int(os.environ.get('PROGS','300')); SEED=int(os.environ.get('SEED','1'))
def g(dut,n): return int(getattr(dut,n).value)
def rnd_word(R):
    op=R.choice([1,1,2,3,3,4,4,5,5,6,7,8,9,10,11,12,13,14,14,15,15,3,4]) if R.random()<.995 else 0
    x=op<<28|R.getrandbits(28)
    if op in(3,4): x=x&~(1<<16)|(R.random()<.6)<<16
    if op==15: x=x&~0xff|R.randrange(32)
    if op==1: k=R.choice([0,0,1,2,3])<<16
    if op in(1,2,3,4,14): x=x&~0x1ffff|R.choice([0,1,2,5,9,20])|(k if op==1 else x&1<<16 if op in(3,4) else 0)
    if op in(7,9): x=x&~0xff|R.randrange(32)
    if op==8: x=x&~0xff|R.randrange(32)
    if op==5 and R.random()<.7: x&=~(1<<24)
    return x
async def go(dut,words,R,clocks,role,od,mv,mm,tmo,cover,echo=False):
    od&=15
    kw=dict(lose=R.choice([1,2]),stuff=R.choice([0,0,2,3,5]),same=R.getrandbits(1),nrzi=R.getrandbits(1),inv=R.getrandbits(1),ones=R.getrandbits(1),poly0=R.getrandbits(16),poly1=R.getrandbits(16),res0=R.choice([0,R.getrandbits(16)]),res1=0,stretch=R.choice([0,15,R.getrandbits(4)]) if role==3 else 0)
    dut.stretch.value=kw['stretch']
    dut.lose_b.value=int(kw['lose']==1); dut.lcfg.value=kw['stuff']|kw['same']<<3|kw['nrzi']<<4|kw['inv']<<5|kw['ones']<<6
    for k in('poly0','poly1','res0','res1'): getattr(dut,k).value=kw[k]
    m=Engine(words,role,od,mv,mm,tmo,depth=8,**kw); mem=m.mem
    dut.run.value=0; dut.role.value=role; dut.od.value=od; dut.mval.value=mv; dut.mmask.value=mm; dut.tmo.value=tmo
    dut.tx_valid.value=0; dut.tx_data.value=0; dut.rx_full.value=0; dut.ir.value=0; dut.pinsx.value=15; dut.pinsy.value=15
    async def tick():
        dut.clk.value=1; await Timer(1,'ns'); dut.clk.value=0; await Timer(1,'ns')
    await tick(); dut.run.value=1; pins=15; py=15; ir=0; full=False
    for c in range(clocks):
        if echo:
            (a,b),(c2,d2)=m.outputs(pins,py); q1,q2=(a&b|~b)&15,(c2&d2|~d2)&15
            pins=pins^(R.random()<.1) if m.relay else q1^(R.random()<.02); py=py^(R.random()<.1) if m.relay else q2
        elif R.random()<.15: pins^=1<<R.randrange(4)
        if R.random()<.15: py^=1<<R.randrange(4)
        if R.random()<.1 and len(m.tx)<8: m.tx.append((R.randrange(4),R.getrandbits(8)))
        if R.random()<.05: full=not full
        if not full: m.rx=[]
        else: m.rx=[(0,0)]*8
        q=m.tx[0] if m.tx else (0,0)
        dut.pinsx.value=pins; dut.pinsy.value=py; dut.tx_valid.value=int(bool(m.tx)); dut.tx_data.value=q[0]<<8|q[1]; dut.rx_full.value=int(full); dut.ir.value=ir
        await Timer(1,'ns')
        pop,push,flush=int(dut.tx_pop.value),int(dut.rx_push.value),int(dut.tx_flush.value); rxd=int(dut.rx_data.value); nt=len(m.tx); nr=len(m.rx)
        nir=mem[int(dut.pc.value)]
        if m.v and not m.halt: cover.add((mem[m.pc]>>28,m.live==(mem[m.pc]>>26&3)))
        lost_before=m.lost
        ox=m.outputs(pins,py); assert ((g(dut,'dx'),g(dut,'ox')),(g(dut,'dy') if m.relay else 0,g(dut,'oy')))==ox
        m.step(pins,py); await tick(); ir=nir
        got=tuple(g(dut,n) for n in('pc','t','v','d','oe','live','sh','sel','r0','r1','cnt','fired','halted','lost','timeout','ovf','cy','crc','psel','cons','stf','serr','eop','hold','lev','lb','trk','lp','pl','age','fx','fy','rm','rv','rep','rown','taint','hd','ry'))
        assert got==m.state(),f'clock {c} word {mem[got[0]]:08x}: '+str([(n,a,b) for n,a,b in zip('pc t v d oe live sh sel r0 r1 cnt fired halted lost timeout ovf cy crc psel cons stf serr eop hold lev lb trk lp pl age fx fy rm rv rep rown taint hd ry'.split(),got,m.state()) if a!=b])
        if flush: assert not m.tx
        else: assert pop==nt-len(m.tx)
        assert push==(len(m.rx)-nr)
        if push: assert m.rx[-1]==(rxd>>8,rxd&255)
        if m.halt: return
@cocotb.test()
async def random_programs(dut):
    R=random.Random(SEED); cover=set(); dut.clk.value=0; dut.rst_n.value=0; dut.run.value=0; await Timer(5,'ns'); dut.rst_n.value=1
    for i in range(N):
        await go(dut,[rnd_word(R) for _ in range(256)],R,400,R.randrange(4),R.getrandbits(8),R.getrandbits(8),R.getrandbits(8),R.choice([0,0,15,40]),cover)
    miss=[(o,w) for o in range(1,16) for w in((0,1) if o in(1,2,3,4,5,11,13,14) else ()) if (o,bool(w)) not in cover]
    dut._log.info(f'{N} random programs, {len(cover)} op/owner pairs covered, missing {miss}'); assert not miss
@cocotb.test()
async def real_programs(dut):
    R=random.Random(SEED+1); dut.clk.value=0; dut.rst_n.value=0; dut.run.value=0; await Timer(5,'ns'); dut.rst_n.value=1
    for n,p in(('uart',dict(T=8)),('spi',dict(H=3)),('i2c',dict(Q=4))):
        for role in range(4):
            a=load(n,**p)
            for _ in range(5): await go(dut,a['words'],R,3000,role,a['od'],0,0,0,set())
@cocotb.test()
async def timer_saturates(dut):
    """Idle past 65,536 clocks: the timer must stick at its maximum, not wrap (a wrap would mistime the next edge)."""
    dut.clk.value=0; dut.rst_n.value=0; dut.run.value=0; await Timer(5,'ns'); dut.rst_n.value=1
    dut.role.value=2; dut.stretch.value=0; dut.tmo.value=0; dut.pinsx.value=15; dut.pinsy.value=15; dut.ir.value=1<<28; dut.lcfg.value=0; dut.tx_valid.value=0; dut.rx_full.value=0   # EDGE A pin0 0, as a monitor
    async def tick(n):
        for _ in range(n): dut.clk.value=1; await Timer(1,'ns'); dut.clk.value=0; await Timer(1,'ns')
    await tick(1); dut.run.value=1; await tick(65535); assert int(dut.t.value)==65535
    await tick(700); assert int(dut.t.value)==65535 and int(dut.pc.value)==0
def line_program(R):
    """runs of line-coded bits on one pin, as real protocols use them; plain random words rarely build these up"""
    w=[15<<28|R.randrange(2)<<8]
    while len(w)<250:
        o=R.choice([0,0,1]);w.append(5<<28|o<<26|R.choice([1<<25|R.randrange(4)<<8,R.randrange(4)<<8])|R.randrange(2)<<23|R.choice([0,255,R.getrandbits(8)]))
        n=R.randint(3,12);f=1<<16|R.randrange(2)<<22|(R.random()<.1)<<21|R.randrange(2)<<19|(R.random()<.1)<<18;c=(R.random()<.2)<<20
        for _ in range(n): w+=[3<<28|o<<26|f|c,4<<28|o<<26|f|c|(R.random()<.1)<<17|R.choice([1,3])]
        if R.random()<.3: w.append(14<<28|o<<26|3)
    return w[:256]
@cocotb.test()
async def line_programs(dut):
    """The bus answers with what the engine drives, plus noise."""
    R=random.Random(SEED+2); dut.clk.value=0; dut.rst_n.value=0; dut.run.value=0; await Timer(5,'ns'); dut.rst_n.value=1; seen=set()
    for i in range(N//4): await go(dut,line_program(R),R,900,R.choice([0,0,1,2,3,3]),R.choice([0,15]),0,0,0,seen,echo=True)
