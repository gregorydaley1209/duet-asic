"""Static voltage drop on the finished layout.

LibreLane's own report stops at this SRAM: its outline (LEF) marks a gap between two power columns as blocked on Metal4.
The SRAM layout has no metal there, so our stripes may cross it. This script reads the finished layout with that one
layer of blockages removed, and runs OpenROAD's analysis three times: with the supplies along the whole stripes, as Tiny Tapeout's
pins are drawn, with current entering at the top end of each
stripe only, and like that with far more switching than real programs cause.

    python3 scripts/ir_drop.py runs/wokwi > ir.tcl && openroad -exit ir.tcl"""
import glob,json,pathlib,re,sys
run=pathlib.Path(sys.argv[1]).resolve();c=json.loads((run/'resolved.json').read_text());out=run/'ir';out.mkdir(exist_ok=True)
flat=lambda v:[y for x in(v if isinstance(v,list) else [v]) for y in(flat(x) if isinstance(x,list) else [x])] if v else []
pick=lambda d,key:flat([v for k,v in d.items() if key in k]) if isinstance(d,dict) else flat(d)
one=lambda pat:sorted(glob.glob(str(run/'final'/pat)))[0]
lefs=[];sram=next(iter(c['MACROS'].values()))
for f in flat(sram['lef']):
    keep=[];obs=drop=False;n=0
    for l in pathlib.Path(f).read_text().split('\n'):
        w=l.split()
        if w[:1]==['OBS']: obs=True
        if obs and w[:1]==['LAYER']: drop=w[1]=='Metal4'
        if w[:1]==['END']: obs=drop=False
        if drop: n+=1
        else: keep.append(l)
    p=out/pathlib.Path(f).name;p.write_text('\n'.join(keep));lefs.append(str(p));print(f'puts "removed {n} lines of Metal4 blockage"')
print('\n'.join(f'read_lef {f}' for f in (pick(c['TECH_LEFS'],'nom') or pick(c['TECH_LEFS'],''))[:1]+flat(c['CELL_LEFS'])+flat(c.get('EXTRA_LEFS') or [])+lefs))
print('\n'.join(f'read_liberty {f}' for f in pick(c['CELL_LIBS'],'typ')+pick(sram['lib'],'typ')))
de=one('def/*.def');print(f"read_def {de}\nread_sdc {one('sdc/*.sdc')}\nread_spef {one('spef/nom*/*.spef')}")
d=pathlib.Path(de).read_text();u=int(re.search(r'UNITS DISTANCE MICRONS (\d+)',d).group(1))
print('puts "REPORT power"\nreport_power')
for net,v in(('VPWR',1.2),('VGND',0)):
    pin=re.search(r'\n\s*- '+net+r' \+ NET.*?;',d,re.S).group(0);xs=set()
    for m in re.finditer(r'LAYER Metal4 \( (-?\d+) (-?\d+) \) \( (-?\d+) (-?\d+) \)',pin):
        x0,_,x1,y1=map(int,m.groups());q=re.search(r'(?:FIXED|PLACED|COVER) \( (-?\d+) (-?\d+) \)',pin[m.end():]) or re.search(r'(?:FIXED|PLACED|COVER) \( (-?\d+) (-?\d+) \)',pin)
        xs.add((int(q.group(1))+(x0+x1)//2,int(q.group(2))+y1))
    f=out/f'{net}.vsrc';f.write_text(''.join(f'{x/u:.3f},{y/u-1.5:.3f},1.0,{v}\n' for x,y in sorted(xs)))
    print(f'puts "REPORT {net}: {len(xs)} stripes, supplied along their length"\nset_pdnsim_net_voltage -net {net} -voltage {v}\ncheck_power_grid -net {net}\nanalyze_power_grid -net {net}')
    print(f'puts "REPORT {net}: supplied at the top end only"\nanalyze_power_grid -net {net} -vsrc {f}')
    print(f'puts "REPORT {net}: top end only, and every signal moves every second clock"\nset_power_activity -global -activity 0.5\nset_power_activity -input -activity 0.5\nanalyze_power_grid -net {net} -vsrc {f}\nunset_power_activity -global\nunset_power_activity -input')
