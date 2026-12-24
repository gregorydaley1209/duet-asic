"""Several Duet chips on one board, each with its own clock (integer ps), using the cycle-exact engine model.
Each chip has the real chip's pin path: registered outputs and two-flop input synchronisers."""
from duet.engine import Engine
class Node:
    def __init__(s,eng,period,phase,x=range(4),y=range(4),start=0): s.start=start;s.x,s.y=list(x),list(y);s.e=eng;s.period=period;s.next=phase;s.o=(0,0);s.s1=s.s2=255
class Board:
    def __init__(s,nodes): s.n=nodes;s.force=0;s.fight=0
    def level(s):
        lo=hi=0
        for x in s.n: d,oe=x.o; lo|=oe&~d; hi|=oe&d
        s.fight|=lo&hi; return 255&~(lo|s.force)
    def drivers(s,p): return [i for i,x in enumerate(s.n) if x.o[1]>>p&1 and not x.o[0]>>p&1]
    def run(s,ps,sample=None,hook=None):
        """returns the bus level sampled every `sample` ps"""
        tr=[];now=0;ns=0
        while now<ps:
            x=min(s.n,key=lambda x:x.next); now=x.next; v=s.level()
            while sample and ns<=now: tr.append(v);ns+=sample
            if hook: hook(now)
            p=x.s2; x.s2=x.s1; x.s1=v; g=lambda m: sum((p>>q&1)<<i for i,q in enumerate(m)); px,py=g(x.x),g(x.y); o=[0,0]
            for m,(d,oe) in zip((x.x,x.y),x.e.outputs(px,py)):
                for i,q in enumerate(m):
                    if oe>>i&1: o[1]|=1<<q; o[0]|=(d>>i&1)<<q
            if now>=x.start: x.e.step(px,py); x.o=tuple(o)          # not switched on yet: drives nothing
            x.next+=x.period
        return tr
