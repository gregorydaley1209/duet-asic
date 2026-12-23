"""Break role agreement on purpose; the proof must fail for every one of these."""
import subprocess,pathlib,sys
import shutil,tempfile
root=pathlib.Path(tempfile.mkdtemp())/'duet'                      # never touch the real source
shutil.copytree(pathlib.Path(__file__).parent.parent,root,ignore=shutil.ignore_patterns('.git','sim_build','build'))
f=root/'src/duet_engine.sv'; o=f.read_text()
M=[("branch on private data","if (((ir[26] ? cy : ir[27] ? r1 : r0) & ir[23:16])","if (((ir[26] ? cy : ir[27] ? sh : r0) & ir[23:16])"),
("choice leaks the private select","nx = pc + (hit_a","nx = pc + (sel == 2 ? 8'd3 : hit_a"),
("only the owner records a bit","r0<={r0[6:0],ba}; r1","if (mine) r0<={r0[6:0],ba}; r1"),
("role changes the path","JMP:    nx = ir[7:0];","JMP:    nx = live == 0 ? ir[7:0] : pc;"),
("sender skips stuff counting","if (!raw) cons <=","if (!raw && !mine) cons <="),
("only listeners fold the CRC","if (fold) crc <=","if (fold && !mine) crc <="),
("sender uses its own CRC inversion","(mine && !ir[17]) ? meant :","(mine && !ir[17]) ? ~meant :"),
("a monitor can own a pin","mine = own == live && !own[1]","mine = own == live")]
bad=[]
try:
    for n,a,b in M:
        assert o.count(a)==1,n; f.write_text(o.replace(a,b))
        r=subprocess.run(['./formal/run.sh'],cwd=root,capture_output=True,text=True); k='Status: FAILED' in r.stdout+r.stderr
        print('caught' if k else 'MISSED',':',n); bad+=[n]*(not k)
finally: f.write_text(o)
sys.exit(bool(bad))
