"""Plant one bug at a time in the engine RTL; the lockstep test must fail for each."""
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
    for a,b in M:
        assert o.count(a)==1,(a,o.count(a)); f.write_text(o.replace(a,b))
        r=subprocess.run('make -f Makefile.engine PROGS=300 2>&1',shell=True,capture_output=True,text=True,cwd=f.parent.parent/'test').stdout
        k='FAIL=0' not in r; print('caught' if k else 'MISSED',':',a,'->',b or '(removed)'); miss+=[a]*(not k)
finally: f.write_text(o)
print(len(M)-len(miss),'of',len(M),'caught'); sys.exit(bool(miss))
