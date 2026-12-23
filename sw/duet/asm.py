"""Duet assembler. Encoding is documented in docs/isa.md; this file is the only encoder."""
import re,sys
OP=dict(end=0,edge=1,choice=2,put=3,get=4,load=5,set=6,loop=7,jif=8,jmp=9,push=10,match=11,role=12,drv=13,tick=14,line=15)
OWN={'A':0,'B':1,'-':3}
class AsmError(Exception): pass
def assemble(text,params=None):
    P={};pins={};od=[];macros={};lines=[]
    ov=dict(params or {})
    def ev(e):
        try: return int(eval(e.strip(),{'__builtins__':{}},{**P,**{'max':max,'min':min}}))
        except Exception as x: raise AsmError(f'bad expression {e!r}: {x}')
    raw=[]
    for n,l in enumerate(text.splitlines(),1):
        l=l.split(';')[0].strip()
        if l: raw.append((n,l))
    i=0;uid=0
    def expand(items,depth=0):
        nonlocal uid
        if depth>8: raise AsmError('macro recursion')
        out=[];k=0
        while k<len(items):
            n,l=items[k];w=l.split()
            if w[0]=='.macro':
                body=[];k+=1
                while items[k][1]!='.endm': body.append(items[k]);k+=1
                macros[w[1]]=(w[2:],body)
            else:
                lab=None;m=re.match(r'(\w+):(?:\s+(.*))?$',l)
                if m and not re.match(r'[AB-]:',l): lab,l=m.group(1),m.group(2) or '';w=l.split()
                if lab: out.append((n,lab+':'))
                if w and w[0] in macros:
                    a,b=macros[w[0]]
                    if len(a)!=len(w)-1: raise AsmError(f'line {n}: {w[0]} wants {len(a)} args')
                    uid+=1
                    b=[(n,re.sub(r'\b('+'|'.join(a)+r')\b',lambda m:w[1+a.index(m.group(1))],x) if a else x) for _,x in b]
                    out+=expand(b,depth+1)
                elif w: out.append((n,l))
            k+=1
        return out
    prog=[];lab={}
    for n,l in expand(raw):
        w=l.split()
        if w[0]=='.param': 
            P[w[1]]=ov[w[1]] if w[1] in ov else ev(' '.join(w[2:]))
        elif w[0]=='.pins': pins={x:j for j,x in enumerate(w[1:])}
        elif w[0]=='.od': od=w[1:]
        elif l.endswith(':'): 
            if l[:-1] in lab: raise AsmError(f'line {n}: duplicate label {l}')
            lab[l[:-1]]=len(prog)
        else: prog.append((n,l))
    if len(prog)>256: raise AsmError('program longer than 256 words')
    if len(pins)>8: raise AsmError('more than 8 logical pins')
    words=[]
    for n,l in prog:
        try:
            m=re.search(r'@(.*)$',l);at=ev(m.group(1)) if m else 0
            if m: l=l[:m.start()]
            if not 0<=at<65536: raise AsmError(f'time {at} does not fit in 16 bits')
            w=l.split();o=w[0];a=w[1:]
            tmo='tmo' in a and o in('edge','choice')
            if tmo: a.remove('tmo')
            if o not in OP: raise AsmError(f'unknown instruction {o}')
            x=OP[o]<<28
            tgt=lambda s: lab[s] if s in lab else (_ for _ in ()).throw(AsmError(f'unknown label {s}'))
            anyf='any' in a and o=='edge'; rdy='ready' in a and o=='edge'; a=[z for z in a if not(o=='edge' and z in('any','ready'))]
            if o in('edge','drv'): x|=anyf<<17|rdy<<16|OWN[a[0]]<<26|pins[a[1]]<<23|(ev(a[2])&1)<<22|tmo<<18|at
            elif o=='choice': x|=OWN[a[0]]<<26|pins[a[1]]<<23|(ev(a[2])&1)<<22|pins[a[3]]<<19|tmo<<18|at
            elif o in('put','get') and 'line' in a:   # put O:p line [diff] [raw] [crc] [fold] [eop] [arb] @n
                own,p=a[0].split(':'); bad=set(a[1:])-{'line','diff','raw','crc','fold','eop','arb'}
                if bad: raise AsmError(f'unknown line option {bad}')
                x|=OWN[own]<<26|pins[p]<<23|1<<16|at
                for k,b in(('diff',22),('raw',21),('crc',20),('fold',19),('eop',18),('arb',17)): x|=(k in a)<<b
            elif o=='tick': x|=OWN[a[0]]<<26|pins[a[1]]<<23|at
            elif o=='line':                       # line init p [poly1] | line bad L | line eop L
                if a[0]=='init': x|=pins[a[1]]<<23|('poly1' in a)<<8
                elif a[0] in('bad','eop'): x|=(1 if a[0]=='bad' else 2)<<26|tgt(a[1])
                else: raise AsmError('line needs init, bad or eop')
            elif o in('put','get'):
                arb='arb' in a;a=[z for z in a if z!='arb'];q=[z.split(':') for z in a]
                if len(q)==1: q.append(('-',None))
                x|=OWN[q[0][0]]<<26|pins[q[0][1]]<<23|(pins[q[1][1]] if q[1][1] else 0)<<20|OWN[q[1][0]]<<18|(1<<17 if arb else 0)|at
            elif o=='load':                       # load OWNER fifo [wait] [rev] else=N | load OWNER imm=N
                x|=OWN[a[0]]<<26
                for z in a[1:]:
                    if z=='fifo': x|=1<<25
                    elif z=='wait': x|=1<<24
                    elif z=='rev': x|=1<<23
                    elif z=='check': x|=1<<9              # select 2 sends the next CRC byte instead
                    elif z=='final': x|=1<<8      # empty FIFO selects CHOICE alternative 1
                    elif z.startswith('sel='): x|=(ev(z[4:])&3)<<8
                    elif z.split('=')[0] in('else','imm'): x|=ev(z.split('=')[1])&255
                    else: raise AsmError(f'unknown load option {z}')
            elif o=='set':                        # set n | set r0 & mask ; option y = second counter
                y='y' in a; a=[z for z in a if z!='y']
                if a[0]=='r0': x|=1<<26|ev(' '.join(a[2:]))&255
                else: x|=ev(' '.join(a))&255
                x|=y<<27
            elif o=='loop': x|=tgt(a[0])|('y' in a[1:])<<27|('stuff' in a[1:])<<26
            elif o=='jmp': x|=tgt(a[0])
            elif o=='jif': x|=(1<<26 if a[0]=='y' else pins_reg(a[0])<<27)|ev(a[1])<<16|ev(a[2])<<8|tgt(a[3])
            elif o=='push':                       # push r0|r1|imm=N [rev] tag=N
                for z in a:
                    if z in('r0','r1'): x|=(z=='r1')<<27
                    elif z=='rev': x|=1<<25
                    elif z.startswith('imm='): x|=1<<26|ev(z[4:])&255
                    elif z.startswith('tag='): x|=(ev(z[4:])&7)<<16
                    else: raise AsmError(f'unknown push option {z}')
            elif o=='match': x|=OWN[a[0]]<<26
            elif o=='role': x|=OWN[a[0] if a else '-']<<26   # role = everyone, role B = only engines configured as B
            words.append(x)
        except (KeyError,IndexError) as e: raise AsmError(f'line {n}: cannot parse {l!r} ({e!r})')
        except AsmError as e: raise AsmError(f'line {n}: {e}')
    return dict(words=words,labels=lab,pins=pins,od=sum(1<<pins[p] for p in od),src=[l for _,l in prog],params=P)
def pins_reg(s):
    if s not in('r0','r1'): raise AsmError('jif needs r0 or r1')
    return int(s=='r1')
def load(name,**params):
    import pathlib
    return assemble((pathlib.Path(__file__).parent.parent/'programs'/f'{name}.duet').read_text(),params)
if __name__=='__main__':
    r=assemble(open(sys.argv[1]).read(),dict((k,int(v)) for k,v in(z.split('=') for z in sys.argv[2:])))
    for i,(x,s) in enumerate(zip(r['words'],r['src'])): print(f'{i:3d} {x:08x}  {s}')
