"""The browser demo's JavaScript engine must match the reference model on every relay clock."""
import json,pathlib,shutil,subprocess,pytest
from bench import Board,Node
from duet.engine import Engine
from duet.asm import load
D=pathlib.Path(__file__).parent.parent/'demo'
@pytest.mark.skipif(not shutil.which('node'),reason='node not installed')
@pytest.mark.parametrize('sensor,change',[(21,91),(0,255),(170,None),(255,0)])
def test_js_matches_model(sensor,change):
    p=load('i2c');js=f"const m=require({json.dumps(str(D/'engine.js'))});const r=m.simulate({json.dumps(dict(words=p['words'],od=p['od']))},{sensor},{json.dumps(change)});console.log(JSON.stringify(r))"
    r=json.loads(subprocess.run(['node','-e',js],capture_output=True,text=True,check=True).stdout)
    mk=lambda role,x,y,per,ph,**k: Node(Engine(p['words'],role,od=p['od'],**k),per,ph,x+[7]*6,y+[7]*6)
    n=[mk(0,[0,1],[0,1],16667,0),mk(1,[2,3],[2,3],16850,5000,match=0x90,mask=0xfe),mk(3,[0,1],[2,3],16500,9000)]
    n[0].e.tx=[(0,0x91),(0,255)];n[1].e.tx=[(0,sensor)];n[2].e.tx=[] if change is None else [(0,0),(1,change)]
    b=Board(n);tr=[];lv=b.level
    st=n[2].e.step
    def step(px,py=255): tr.append([cur[0],0 if n[2].e.fx&1 else 1 if n[2].e.fy&1 else -1,n[2].e.rm&1,n[2].e.pc]);st(px,py)
    cur=[0]
    def level(): v=lv();cur[0]=v&15;return v
    b.level=level;n[2].e.step=step;b.run(130*10**6)
    assert [x[1:] for x in r['tr']]==tr
    assert r['got']==[0x91,sensor if change is None else change] and r['sent']==[0x91,sensor]
def test_page_is_current():
    """the page embeds this engine and the assembled I2C program"""
    p=load('i2c');h=(D/'index.html').read_text();assert (D/'engine.js').read_text().strip() in h and json.dumps(p['words']) in h
