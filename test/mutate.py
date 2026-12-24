"""Plant one bug at a time in the RTL. Bugs in the engine must fail the lockstep test, bugs in the rest of the chip the chip tests."""
import subprocess,pathlib,sys
import shutil,tempfile
root=pathlib.Path(tempfile.mkdtemp())/'duet'                      # never touch the real source
shutil.copytree(pathlib.Path(__file__).parent.parent,root,ignore=shutil.ignore_patterns('.git','sim_build','build'))
f=root/'src/duet_engine.sv'; o=f.read_text()
M=[("mine = own == live && !own[1]","mine = own == role && !own[1]"),("due  = t >= at","due  = t > at"),("(fired || !mine || ir[17])","1'b1"),
("snap[pa] != val","1'b1"),("hit_a ? 8'd1 : bb ? 8'd2 : 8'd3","hit_a ? 8'd1 : bb ? 8'd3 : 8'd2"),("mineb && d[pb] != bb","1'b0"),
("if (ir[17]) begin live<=MON; oe<=0; end","if (ir[17]) live<=MON;"),("if (mine && |((r0 ^ mval) & mmask))","if (|((r0 ^ mval) & mmask))"),
("ROLE: if (!relay && (own == NOBODY || own == role)) live <= role","ROLE: if (own == NOBODY || own == role) live <= role"),("oe[pa] <= mine && !(sh[7] && od[pa])","oe[pa] <= mine"),("(csn != 0 ||","(cs != 0 ||"),
("              t<=0; fired<=1'b0;\n              if (mine","              fired<=1'b0;\n              if (mine"),("snap<=pins; r0","snap<=snap; r0"),("else serr<=1'b1;",""),("(mine && !ir[17]) ? meant :",""),("same_m & ~lb","same_m & lb"),("end else if (moved) begin t<={8'd0,ae}; trk<=ba; end","end"),("(pins[lp] != pl) ? 8'd0 : age","8'd0"),("(inv & crcf);","1'b0;"),("(ir[26] && stf) ? cs :",""),("if (mine && !edge_rdy)","if (0)"),("tmo != 0 && ",""),("(op == DRV && !fx[pa] && !fy[pa])","op == DRV"),("(relay && rm[pa]) ? rv[pa] : rxb","rxb"),("rown == own && !(ln && crcf)","!(ln && crcf)"),("else if (rown == own) rep<=1'b0;","else rep<=1'b0;"),("ln && crcf && taint","1'b0"),("fx & ~(od & vy)","fx"),("lcfg[6] ? ones","lcfg[6] ? 32'hffffffff"),("&& !norev",""),("if (t != 16'hffff) ",""),
("hd && ry && pinsy[pa]","hd && ry"),("else if (val && hd && due) ry","else if (val && hd) ry"),("&& hit_a && !val) hd","&& hit_a) hd"),("| hy) & ~rm",") & ~rm"),("hd<=!val; ry<=1'b0;","hd<=!val;")]
miss=[]
try:
    for a,b in M if 'chip' not in sys.argv else []:
        assert o.count(a)==1,(a,o.count(a)); f.write_text(o.replace(a,b))
        r=subprocess.run('make -f Makefile.engine PROGS=300 2>&1',shell=True,capture_output=True,text=True,cwd=f.parent.parent/'test').stdout
        k='FAIL=0' not in r; print('caught' if k else 'MISSED',':',a,'->',b or '(removed)'); miss+=[a]*(not k)
finally: f.write_text(o)
C={'project.sv':[("rd_done && seen && space","rd_done && space"),("low[e][p] = |lo[p]","low[e][p] = |lo[p][3:0]"),("p1 <= raw; p2 <= p1;","p1 <= raw; p2 <= raw;"),("assign mem_we[e] = !run[e] && wr;","assign mem_we[e] = wr;"),("wire flush = sel && addr[3:0] == 4'd0 && wdata[8];","wire flush = 1'b0;"),
  ("if (|(any_low & any_high)) fight <= 1'b1;","if (0) fight <= 1'b1;"),("4'd2: {stretch, od} <= wdata[7:0];","4'd2: od <= wdata[3:0];"),("4'd7: mapy <= wdata[15:0];",""),("assign irq = |want;","assign irq = 1'b0;"),(".flush(flush | tx_flush)",".flush(flush)")],
 'duet_host.sv':[("&& space != 3'd1) addr","&& 1) addr"),("addr <= addr + 12'd1","addr <= addr"),("fall && !hdr","fall"),("else begin rd_done<=1'b1; bump<=1'b1; end","else rd_done<=1'b1;"),("if (cs[1]) begin n<=0; hdr<=1'b1;","if (cs[1]) begin hdr<=1'b1;")],
 'duet_fifo.sv':[("pu = push & ~full","pu = push"),("valid = level != 0","valid = level > 1"),("{{L{1'b0}},pu} - {{L{1'b0}},po}","{{L{1'b0}},pu}"),("else if (flush) begin rp<=0; wp<=0; level<=0; end","else if (flush) begin rp<=0; wp<=0; end")]}
if 'chip' in sys.argv: M,miss=[],[]                                # python3 mutate.py chip: only the second set
def chip(name=None,a=None,b=None):
    """Runs the chip tests on a copy with one bug. True if every test passed. A chip that hangs is a chip that failed."""
    with tempfile.TemporaryDirectory() as t:
        d=pathlib.Path(t)/'duet'; shutil.copytree(root,d,ignore=shutil.ignore_patterns('sim_build'))
        if name: f=d/'src'/name; o=f.read_text(); assert o.count(a)==1,(a,o.count(a)); f.write_text(o.replace(a,b))
        try: r=subprocess.run(['timeout','-k','5','600','make'],capture_output=True,text=True,cwd=d/'test').stdout
        except UnicodeDecodeError: r=''
        return ' FAIL=0' in r
assert chip(),'the chip tests must pass before a bug is planted'
from concurrent.futures import ThreadPoolExecutor
L=[(n,a,b) for n in C for a,b in C[n]]
with ThreadPoolExecutor(max_workers=2) as x:
    for (n,a,b),ok in zip(L,x.map(lambda q:chip(*q),L)):
        print('MISSED' if ok else 'caught',':',n,a,'->',b or '(removed)',flush=True); M.append((a,b)); miss+=[a]*ok
print(len(M)-len(miss),'of',len(M),'caught'); sys.exit(bool(miss))
