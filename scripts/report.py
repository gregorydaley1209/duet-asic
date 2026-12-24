"""Prints the numbers that matter from a LibreLane run, so they can be read in the CI log."""
import json,pathlib,re,sys
run=pathlib.Path(sys.argv[1]); states=sorted(run.glob('*/state_out.json'),key=lambda p:int(p.parent.name.split('-')[0]) if p.parent.name.split('-')[0].isdigit() else -1)
if not states: sys.exit('no run found')
print('REPORT last step:',states[-1].parent.name); m=json.loads(states[-1].read_text()).get('metrics',{})
want=re.compile(r'setup__ws|hold__ws|setup_vio|hold_vio|max_slew|max_cap|max_fanout|drc|lvs|antenna|utilization|instance__count$|instance__area|power__total|wirelength$|disconnected|xor|illegal|latch|unmapped')
for k in sorted(m):
    if want.search(k) and '__iter:' not in k: print('REPORT',k,'=',m[k])
for f in sorted(run.glob('*stapostpnr/*/checks.rpt')):
    t=f.read_text(); print('REPORT file',f.parent.name)
    for name in('max slew','max fanout','max capacitance'):
        i=t.find(name)
        if i>=0: print('\n'.join('REPORT   '+l for l in t[i:].split('\n')[:14]))
for f in sorted(run.glob('*stapostpnr/*slow*/max.rpt')): print('\n'.join('REPORT path '+l for l in f.read_text().split('\n')[:75]))
for f in sorted(run.glob('*stapostpnr/*fast*/min.rpt')): print('\n'.join('REPORT hold path '+l for l in f.read_text().split('\n')[:75]))
