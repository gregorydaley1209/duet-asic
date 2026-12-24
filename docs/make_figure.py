"""Draws docs/relay.svg from a simulation: one I2C read through a relay that changes the byte.  python3 docs/make_figure.py"""
import pathlib,random,sys
root=pathlib.Path(__file__).resolve().parent.parent;sys.path[:0]=[str(root/'sw'),str(root/'test')]
import decoders
from bench import Board,Node
from duet.engine import Engine
from duet.asm import load
p=load('i2c');P=16667;STEP=100000
mk=lambda role,x,y,**k:Node(Engine(p['words'],role,od=p['od'],depth=99,**k),P,5,x,y)
X,Y=[0,1,2,3],[4,5,6,7];n=[mk(0,X,Y),mk(1,Y,Y,match=0x90,mask=0xfe),mk(3,X,Y,stretch=2)]
n[0].e.tx=[(0,0x91),(0,255)];n[1].e.tx=[(0,18)];n[2].e.tx=[(0,0),(1,64)]
tr=Board(n).run(62*10**6,STEP);side=lambda c,d:[(v>>c&1,v>>d&1) for v in tr]
assert decoders.i2c(side(1,0))==['S',(0x91,0),(64,1),'P'] and decoders.i2c(side(5,4))==['S',(0x91,0),(18,1),'P']
W,H,L=1000,330,150;t0=0;t1=max(i for i in range(1,len(tr)) if tr[i]!=tr[i-1])+25;xp=lambda i:L+(i-t0)*(W-L-14)/(t1-t0)
def wave(b,y):
    pts=[f'M{xp(0):.1f} {y-(tr[0]>>b&1)*24}']
    for i in range(1,t1):
        if (tr[i]^tr[i-1])>>b&1: pts.append(f'H{xp(i):.1f}V{y-(tr[i]>>b&1)*24}')
    return ''.join(pts)+f'H{xp(t1):.1f}'
rises=lambda b:[i for i in range(1,t1) if tr[i]>>b&1 and not tr[i-1]>>b&1]
def boxes(c,y,names):
    r=rises(c)[:18];o='';half=(r[1]-r[0])/2
    for (a,b,text,cls) in ((0,7,names[0],'a'),(8,8,'ACK','b'),(9,16,names[1],names[2]),(17,17,'NACK','a')):
        x,z=xp(r[a]-half*.9),xp(r[b]+half*.9);o+=f'<rect class="{cls}" x="{x:.1f}" y="{y}" width="{z-x:.1f}" height="22" rx="3"/><text class="t" x="{(x+z)/2:.1f}" y="{y+15.5}" text-anchor="middle">{text}</text>'
    return o
svg=f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="system-ui,sans-serif" font-size="13">
<style>path{{fill:none;stroke:#0b3c5d;stroke-width:1.6}}.a{{fill:#cfe3f2}}.b{{fill:#d9ecd0}}.c{{fill:#ffd1c2}}text{{fill:#16202a}}.t{{font-size:12px}}.h{{font-weight:600}}</style>
<rect width="{W}" height="{H}" fill="#fff"/>
<text class="h" x="12" y="24">Controller's side: it reads 64</text><text x="12" y="62">SCL</text><text x="12" y="102">SDA</text><path d="{wave(1,66)}"/><path d="{wave(0,106)}"/>{boxes(1,114,('address 0x48, read','64','c'))}
<text class="h" x="12" y="176">Sensor's side: it answers 18</text><text x="12" y="214">SCL</text><text x="12" y="254">SDA</text><path d="{wave(5,218)}"/><path d="{wave(4,258)}"/>{boxes(5,266,('address 0x48, read','18','b'))}
<rect class="a" x="150" y="304" width="12" height="12"/><text class="t" x="167" y="314">sent by the controller</text><rect class="b" x="330" y="304" width="12" height="12"/><text class="t" x="347" y="314">sent by the sensor</text><rect class="c" x="490" y="304" width="12" height="12"/><text class="t" x="507" y="314">replaced by the relay. All three run the same program.</text>
</svg>'''
(root/'docs/relay.svg').write_text(svg)
