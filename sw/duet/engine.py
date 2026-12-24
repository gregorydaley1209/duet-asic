"""Cycle-exact reference model of one Duet engine, executing encoded words.
step(pins) is one rising clock edge; pins is the synchronised 4-bit logical pin value before that edge."""
A,B,M,R=0,1,2,3   # R: relay, between an A on side X (pins) and a B on side Y (pinsy)
class Engine:
    def __init__(s,words,role,od=0,match=0,mask=0,tmo=0,depth=8,lose=M,stuff=0,same=0,nrzi=0,inv=0,ones=0,poly0=0,poly1=0,res0=0,res1=0,stretch=0):
        s.stretch=stretch
        s.lose,s.stuff,s.same,s.nrzi,s.inv,s.ones,s.poly,s.res=lose,stuff,same,nrzi,inv,ones,(poly0,poly1),(res0,res1)
        s.mem=list(words)+[0]*(256-len(words)); s.role,s.od,s.mval,s.mmask,s.tmo,s.depth=role,od,match,mask,tmo,depth
        s.tx=[];s.rx=[];s.reset()
    def reset(s):
        s.pc=s.t=s.v=s.d=s.oe=s.sh=s.sel=s.r0=s.r1=s.cnt=s.fired=s.halt=s.lost=s.timeout=s.ovf=0
        s.snap=s.cy=s.crc=s.psel=s.run=s.stf=s.serr=s.eop=s.hold=0;s.lev=s.lb=s.trk=s.pl=1;s.lp=s.age=0;s.relay=s.role==R;s.live=M if s.relay else s.role;s.fx=s.fy=s.rm=s.rv=s.rep=s.rown=s.taint=s.hd=s.ry=0
    def drive(s,p,v):
        s.d=s.d&~(1<<p)|v<<p; e=not(v and s.od>>p&1); s.oe=s.oe&~(1<<p)|e<<p
    def state(s): return (s.pc,s.t,s.v,s.d,s.oe,s.live,s.sh,s.sel,s.r0,s.r1,s.cnt,s.fired,s.halt,s.lost,s.timeout,s.ovf,s.cy,s.crc,s.psel,s.run,s.stf,s.serr,s.eop,s.hold,s.lev,s.lb,s.trk,s.lp,s.pl,s.age,s.fx,s.fy,s.rm,s.rv,s.rep,s.rown,s.taint,s.hd,s.ry)
    def pending(s): return s.stuff!=0 and s.run==s.stuff
    def outputs(s,pins,pinsy):
        """(d, oe) for side X and side Y, from registered state and the synchronised pins"""
        if not s.relay: return (s.d,s.oe),(0,0)
        x=(pinsy&~s.rm|s.rv&s.rm)&15; h=s.stretch if s.hd else 0; y=((pins|(s.stretch if s.ry else 0))&~s.rm|s.rv&s.rm)&15
        return (x&~h,s.fy&~(s.od&x)|h),(y,s.fx&~(s.od&y))
    def direct(s,p,own):                             # the program says who owns pin p: forward from that side
        if s.relay: b=1<<p; s.fx=s.fx&~b|(own==A)<<p; s.fy=s.fy&~b|(own==B)<<p; s.rm&=~b
    def replace(s,p,bit): s.rm|=1<<p; s.rv=s.rv&~(1<<p)|bit<<p
    def step(s,pins,pinsy=15):
        pins&=15; pinsy&=15
        if s.halt: return
        if s.relay: pins=pins&~s.fy|pinsy&s.fy         # look at the side that is talking
        t=s.t; s.t=min(t+1,0xffff)
        cur=pins>>s.lp&1; ae=0 if cur!=s.pl else s.age; s.pl=cur; s.age=min(ae+1,255)   # clocks since the line last moved
        if not s.v: s.v=1; return
        x=s.mem[s.pc]; op=x>>28; own=x>>26&3; pa=x>>23&3; val=x>>22&1; at=x&0xffff
        mine=own==s.live and own<2; due=t>=at; done=False; nx=s.pc+1; bit=lambda p: pins>>p&1
        def push(tag,data):
            if len(s.rx)<s.depth: s.rx.append((tag,data))
            else: s.ovf=1
        def demote(to=M): s.live=to; s.oe=0
        if op in(1,2) and x>>18&1 and s.tmo and t>=s.tmo:
            s.timeout=1; s.oe=0; s.live=M if s.relay else s.role; s.fx=s.fy=s.rm=s.rep=s.taint=s.hd=s.ry=0; s.fired=0; s.pc=0; s.v=0; s.t=0; return
        if op==1 or op==13 and not (s.fx|s.fy)>>pa&1: s.direct(pa,own)   # DRV only gives an idle pin its direction
        if op==2: s.direct(pa,own); s.direct(x>>19&3,own)
        slow=s.relay and own==A and s.stretch>>pa&1  # a clock the target may stretch: hold side X low until side Y is really high
        if op==1:
            hit=bit(pa)==val and (s.fired or not mine or x>>17&1); rdy=bool(s.tx) or not x>>16&1
            if mine and not s.fired and due and rdy: s.drive(pa,val); s.fired=1
            if slow:
                if hit: s.hd=int(not val); s.ry=0
                elif val and s.hd and s.ry and pinsy>>pa&1: s.hd=0
                elif val and s.hd and due: s.ry=1
            if hit:
                done=True; s.t=0; s.fired=0
                if mine and not rdy: demote(s.lose)
        elif op==2:
            pb=x>>19&3; sa=s.snap>>pa&1; sb=s.snap>>pb&1
            ga=bit(pa)==val and sa!=val; gb=bit(pb)!=sb
            if mine and not s.fired and due:
                if s.sel==0: s.drive(pa,val)
                else: s.drive(pb,int(s.sel==1))
                s.fired=1
            if slow and ga and not val: s.hd=1
            if ga or gb: done=True; s.t=0; s.fired=0; nx=s.pc+(1 if ga else 2 if bit(pb) else 3)
        elif op in(3,4) and x>>16&1:                 # line-coded bit
            p2=(pa+1)&3; diff,raw,crcf,fold,eopf,arb=(x>>k&1 for k in(22,21,20,19,18,17)); stf=s.pending() and not raw
            if op==3:
                if due:
                    done=True
                    if s.relay:
                        s.direct(pa,own)
                        if diff: s.direct(p2,own)
                        if s.rep and s.rown==own and not crcf: s.replace(pa,s.sh>>7); s.sh=s.sh<<1&255; s.taint=1
                        elif crcf and s.taint: s.replace(pa,(s.crc>>15)^s.inv)
                    elif not mine:
                        s.oe&=~(1<<pa)
                        if diff: s.oe&=~(1<<p2)
                    elif eopf and s.sel==3:
                        s.drive(pa,0)
                        if diff: s.drive(p2,0)
                    else:
                        if stf: b=0 if not s.same else 1-s.lb
                        elif crcf: b=(s.crc>>15)^s.inv
                        else: b=s.sh>>7; s.sh=s.sh<<1&255
                        l=(s.lev if b else 1-s.lev) if s.nrzi else b
                        s.drive(pa,l)
                        if diff: s.drive(p2,1-l)
            elif due:
                done=True; l=bit(pa); s.snap=pins; s.trk=l
                if eopf and diff and not l and not bit(p2): s.eop=1
                else:
                    s.eop=0; lev0=s.lev; b=int(l==s.lev) if s.nrzi else l; s.lev=l; s.stf=int(stf); same=b==s.lb; pr=s.run; s.lb=b
                    if stf:
                        if b if not s.same else same: s.serr=1
                        s.run=int(bool(s.same))
                    else:
                        s.r0=(s.r0<<1|b)&255
                        if fold:
                            m=s.rv>>pa&1 if s.relay and s.rm>>pa&1 else (int((s.d>>pa&1)==lev0) if s.nrzi else s.d>>pa&1) if mine and not arb else b   # a sender folds what it meant to send
                            f=(s.crc>>15)^m^(s.inv&crcf); s.crc=(s.crc<<1&0xffff)^(s.poly[s.psel] if f else 0)
                        if not raw: s.run=((pr+1)&7 if same else 1) if s.same else ((pr+1)&7 if b else 0)
                if mine and (s.d>>pa&1)!=l:
                    s.lost=1
                    if arb: demote(s.lose); s.tx=[]
                    else: s.serr=1
            elif not mine and bit(pa)!=s.trk: s.t=ae; s.trk=bit(pa)
        elif op==14:
            mv=not mine and bit(pa)!=s.trk
            if due or mv: done=True; s.t=ae if mv else 0; s.trk=bit(pa); s.lp=pa
        elif op==15:
            done=True; k=x>>26&3
            if k==0: s.psel=x>>8&1; s.lp=pa; s.taint=0; p=s.poly[s.psel]; s.crc=0xffff&~((p&-p)-1) if s.ones and p else 0; s.run=s.stf=s.serr=s.eop=0; s.lev=pins>>pa&1; s.lb=1
            elif k==1:
                if s.serr or s.crc!=s.res[s.psel]: nx=x&255
            elif k==2 and s.eop: nx=x&255
        elif op in(3,4):
            pb=x>>20&3; ob=x>>18&3; mb=ob==s.live and ob<2
            if due:
                done=True
                if op==3 and s.relay:
                    s.direct(pa,own); two=pb or ob!=3
                    if two: s.direct(pb,ob)
                    if s.rep and s.rown==own: s.replace(pa,s.sh>>7); s.sh=s.sh<<1&255
                    elif two and s.rep and s.rown==ob: s.replace(pb,s.sh>>7); s.sh=s.sh<<1&255
                elif op==3:
                    q=s.sh
                    if mine: s.drive(pa,q>>7&1); q=q<<1&255
                    else: s.oe&=~(1<<pa)
                    if pb or ob!=3:
                        if mb: s.drive(pb,q>>7&1); q=q<<1&255
                        else: s.oe&=~(1<<pb)
                    s.sh=q
                else:
                    s.snap=pins; s.r0=(s.r0<<1|bit(pa))&255; s.r1=(s.r1<<1|bit(pb))&255
                    bad=(mine and (s.d>>pa&1)!=bit(pa)) or (mb and (s.d>>pb&1)!=bit(pb))
                    if bad:
                        s.lost=1
                        if x>>17&1: demote(); s.tx=[]
        elif op==5 and s.relay:                      # queued item per byte: select 1 replaces it, anything else lets it pass
            done=True; hit=0
            if x>>25&1 and s.tx:
                sel,v=s.tx.pop(0); hit=sel==1
                if hit: s.sh=int(f'{v:08b}'[::-1],2) if x>>23&1 else v; s.rep=1; s.rown=own
            if not hit and s.rown==own: s.rep=0
        elif op==5:
            if mine and x>>25&1:
                if s.tx:
                    ps=s.sel; s.sel,s.sh=s.tx.pop(0); done=True
                    if x>>9&1 and s.sel==2:
                        i=255 if s.inv else 0
                        if ps==2: s.sh=s.hold^i
                        else: s.sh=(s.crc>>8)^i; s.hold=s.crc&255
                elif not x>>24&1: s.sh=x&255; s.sel=3 if x>>8&3==3 else x>>8&1; done=True
                if done and x>>23&1 and not(x>>9&1 and s.sel>=2): s.sh=int(f'{s.sh:08b}'[::-1],2)
            else:
                if mine: s.sh=x&255; s.sel=x>>8&3
                done=True
        elif op==6:
            v=s.r0&x&255 if x>>26&1 else x&255; done=True
            if x>>27&1: s.cy=v
            else: s.cnt=v
        elif op==7:
            done=True; c=s.cy if x>>27&1 else s.cnt; w=x>>26&1
            if not(w and s.stf): c=(c-1)&255
            if c or (w and s.pending()): nx=x&255
            if x>>27&1: s.cy=c
            else: s.cnt=c
        elif op==8:
            r=s.cy if x>>26&1 else s.r1 if x>>27&1 else s.r0; done=True
            if r&(x>>16&255)==x>>8&255: nx=x&255
        elif op==9: nx=x&255; done=True
        elif op==10:
            r=x&255 if x>>26&1 else s.r1 if x>>27&1 else s.r0
            if x>>25&1: r=int(f'{r:08b}'[::-1],2)
            push(x>>16&7,r); done=True
        elif op==11:
            if mine and (s.r0^s.mval)&s.mmask: demote()
            done=True
        elif op==12:
            done=True
            if own in(3,s.role) and not s.relay: s.live=s.role
        elif op==13: 
            if mine: s.drive(pa,val)
            done=True
        else: s.halt=1; return
        if done: s.pc=nx&255; s.v=0
