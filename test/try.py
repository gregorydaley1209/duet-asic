#!/usr/bin/env python3
"""Runs any Duet program in every role and shows what happened.

    python3 try.py ../examples/handshake.duet -a "3c 81" -b "a5 7e"            on the reference model, at once
    python3 try.py ../examples/handshake.duet -a "3c 81" -b "a5 7e" --relay    A and B on separate wires, a relay between
    python3 try.py ../examples/handshake.duet -a "3c 81" -b "a5 7e" --rtl      on the RTL: loaded over SPI, through the pins

Bytes are hexadecimal. `2:ff` queues ff with select 2. --change gives the relay's queue: `0:0` passes a byte, `1:42` replaces it.
Logical pin i is chip pin i, and pin 4+i on the far side of a relay. The waves go to try.vcd (GTKWave, or sigrok-cli -I vcd)."""
import argparse,json,os,pathlib,subprocess,sys
HERE=pathlib.Path(__file__).resolve().parent;sys.path[:0]=[str(HERE.parent/'sw'),str(HERE)]
from duet.asm import AsmError,assemble
from duet.host import SETTINGS
def items(s): return [(int(x.split(':')[0]),int(x.split(':')[1],16)) if ':' in x else (0,int(x,16)) for x in s.split()]
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('program');a.add_argument('-a',default='',help='bytes for role A');a.add_argument('-b',default='',help='bytes for role B')
    a.add_argument('--relay',action='store_true');a.add_argument('--change',default='',help="bytes for the relay's queue");a.add_argument('--rtl',action='store_true')
    a.add_argument('--us',type=float,default=200,help='simulated microseconds at 60 MHz');a.add_argument('--set',nargs='*',default=[],metavar='NAME=N',help='change .param values')
    a.add_argument('--match',type=lambda x:int(x,16),default=0);a.add_argument('--mask',type=lambda x:int(x,16),default=0);a.add_argument('--words',action='store_true',help='print the machine code')
    o=a.parse_args();src=pathlib.Path(o.program)
    try: p=assemble(src.read_text(),{k:int(v) for k,v in(x.split('=') for x in o.set)})
    except AsmError as e: sys.exit(f'{src}: {e}')
    if o.words:
        for i,(w,t) in enumerate(zip(p['words'],p['src'])): print(f'{i:3d} {w:08x}  {t}')
    names=['']*4
    for k,v in p['pins'].items(): names[v]=k
    job=dict(words=p['words'],od=p['od'],settings=SETTINGS.get(src.stem,{}),a=items(o.a),b=items(o.b),change=items(o.change),relay=o.relay,us=o.us,match=o.match,mask=o.mask,npins=len(p['pins']))
    rep,tr=(rtl if o.rtl else model)(job)
    print(f'{src.name}: {len(p["words"])} words, on the {"RTL" if o.rtl else "reference model"}')
    for n,r in rep: print(f'  {n:8s}'+(' '.join(f'{t}:{v:02x}' for t,v in r) or '(nothing)'))
    print('  (tag:byte)')
    end=max([i for i in range(1,len(tr)) if tr[i]!=tr[i-1]] or [len(tr)-1]);cut=tr[:end+end//40+2]                # the quiet end is not worth showing
    for side in range(1+o.relay):
        for i,n in enumerate(names):
            if n: print(f'  {n:>5s}{"" if not o.relay else " A" if side==0 else " B"} '+picture([v>>(i+4*side)&1 for v in cut]))
    vcd(tr,[(n+('' if not o.relay else '_a' if s==0 else '_b'),i+4*s) for s in range(1+o.relay) for i,n in enumerate(names) if n])
def picture(b,w=96):
    """A wave as text: - high, _ low, | moving."""
    e=[i for i in range(1,len(b)) if b[i]!=b[i-1]]
    if not e: return ('-' if b[0] else '_')*w
    out=''
    for k in range(w):
        c=b[len(b)*k//w:max(len(b)*k//w+1,len(b)*(k+1)//w)];out+='-' if min(c) else '_' if not max(c) else '|'
    return out
def vcd(tr,sig):
    f=['$timescale 1 ns $end','$scope module duet $end']+[f'$var wire 1 {chr(97+k)} {n} $end' for k,(n,_) in enumerate(sig)]+['$upscope $end','$enddefinitions $end'];last=None
    for i,v in enumerate(tr):
        s=[v>>p&1 for _,p in sig]
        if s!=last: f.append(f'#{round(i*16.667)}');f+=[f'{b}{chr(97+k)}' for k,b in enumerate(s)];last=s
    pathlib.Path('try.vcd').write_text('\n'.join(f+[f'#{round(len(tr)*16.667)}'])+'\n')
def model(j):
    from bench import Board,Node
    from duet.engine import Engine
    s=j['settings'];l=s.get('line',0);k=dict(od=j['od'],stuff=l&7,same=l>>3&1,nrzi=l>>4&1,inv=l>>5&1,ones=l>>6&1,poly0=s.get('poly0',0),poly1=s.get('poly1',0),res0=s.get('residue',0)&65535,res1=s.get('residue',0)>>16,tmo=s.get('timeout',0),lose=1 if s.get('loser_becomes_b') else 2)
    X,Y=[0,1,2,3],[4,5,6,7];mk=lambda r,x,q,**m:(lambda n:(setattr(n.e,'tx',list(map(tuple,q))),n)[1])(Node(Engine(j['words'],r,depth=999,**k,**m),16667,5,x,Y))
    far=Y if j['relay'] else X;n=[('A',mk(0,X,j['a'])),('B',mk(1,far,j['b'],match=j['match'],mask=j['mask'])),('monitor',mk(2,far,[]))]+([('relay',mk(3,X,j['change']))] if j['relay'] else [])
    tr=Board([x for _,x in n]).run(int(j['us']*1e6),16667);return [(a,x.e.rx) for a,x in n],tr
def rtl(j):
    env={**os.environ,'DUET_TRY':json.dumps(j),'COCOTB_TEST_MODULES':'try_rtl'}
    for f in('try_out.json','try.xml'): (HERE/f).unlink(missing_ok=True)
    r=subprocess.run(['make','-C',str(HERE),'COCOTB_TEST_MODULES=try_rtl','COCOTB_RESULTS_FILE=try.xml'],env=env,capture_output=True,text=True);f=HERE/'try_out.json'
    if not f.exists(): sys.exit(r.stdout[-3000:]+r.stderr[-1000:])
    d=json.loads(f.read_text());f.unlink();(HERE/'try.xml').unlink(missing_ok=True);return [(a,x) for a,x in d['reports']],d['trace']
if __name__=='__main__': main()
