"""The RTL side of try.py: everything goes through the chip's pins with the host driver."""
import json,os,pathlib,cocotb
from cocotb.task import bridge,resume
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time
from duet.host import Duet
from test import boot,record,spi_link
@cocotb.test()
async def run(dut):
    j=json.loads(os.environ['DUET_TRY']);h=await boot(dut);spi=spi_link(h,dut);out={};n=j['npins'];near=list(range(n));far=[4+i for i in near] if j['relay'] else near
    @resume
    async def wait(us): await Timer(round(us*1000),'ns')
    @bridge
    def user():
        c=Duet(spi);c.check();p=dict(words=j['words'],od=j['od']);s=j['settings'];tup=lambda q:[tuple(x) for x in q];todo={}
        c.load(0,p,'A',near,**s);c.load(1,p,'B',far,match=j['match'],mask=j['mask'],**s);c.load(2,p,'monitor',far,**s);todo[0],todo[1]=tup(j['a']),tup(j['b']);name={0:'A',1:'B',2:'monitor'}
        if j['relay']: c.load(3,p,'relay',near,other_side=far,**s);todo[3]=tup(j['change']);name[3]='relay'
        for e in todo: c.send(e,*todo[e][:8]);todo[e]=todo[e][8:]
        for e in name: out[name[e]]=[]
        c.run(*[e for e in name if e]);out['start']=len(tr);c.run(0);end=get_sim_time('us')+j['us']
        while get_sim_time('us')<end:                      # serve the queues like a host would
            wait(2)
            for e in name: out[name[e]]+=c.receive(e)
            for e in todo:
                if todo[e]:
                    k=8-c.status(e)['to_send']
                    if k: c.send(e,*todo[e][:k]);todo[e]=todo[e][k:]
        for e in name: out[name[e]]+=c.receive(e)
    tr,task=record(dut,lambda v:v);await user();task.cancel()
    pathlib.Path('try_out.json').write_text(json.dumps(dict(reports=[(a,out[a]) for a in('A','B','monitor','relay') if a in out],trace=tr[out['start']:out['start']+round(j['us']*60)])))
