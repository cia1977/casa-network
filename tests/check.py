from pathlib import Path
import ast, json,runpy
root=Path(__file__).resolve().parents[1]
c=root/'custom_components/casa_network'
for p in c.glob('*.py'):
    ast.parse(p.read_text())
const=runpy.run_path(str(c/'const.py'))
for p in root.rglob('*.json'):
    json.loads(p.read_text())
for lang in ['hu','en']:
    flow=json.loads((c/'translations'/f'{lang}.json').read_text())
    assert flow["config"]["abort"]["cm_ready"]
    assert flow["config"]["error"]["cm_login_timeout"]
    for name,keys in const['GROUPS'].items():
        assert set(flow['options']['step'][name]['data'])==set(keys)
assert json.loads((c/'manifest.json').read_text())['version']==const['VERSION']
m=runpy.run_path(str(c/'metrics.py'))
assert [m['connectivity'](s) for s in ('on','off','unknown','unavailable',None)]==[True,False,None,None,None]
assert m['missing'](['0','normal','on','off','unknown',None,'unavailable'])==3
print('OK: sources, metadata, translations, WAN and missing states')
from types import SimpleNamespace
d=runpy.run_path(str(c/'discovery.py'))
discover=d['discover']
def router(name):
    return [SimpleNamespace(platform='synology_srm_router',device_id=name,disabled_by=None,
            translation_key='port_link' if k.startswith('port_') else k,unique_id=name+'_'+k,
            domain='binary_sensor' if v in d['BINARY'] else 'sensor',
            entity_id=('binary_sensor.' if v in d['BINARY'] else 'sensor.')+name+'_'+v)
            for k,v in d['KEYS'].items()]
a,b=router('a'),router('b')
assert len(discover(a,{}))==15
assert discover(a,{'rx':'sensor.manual'})['rx']=='sensor.manual'
assert discover(a+b,{})=={}
assert discover(a+b,{'online':'binary_sensor.b_online'})['lan4']=='binary_sensor.b_lan4'
assert discover(a,{'auto_srm':False,'cpu':'sensor.cpu'})=={'cpu':'sensor.cpu'}
a[-1].disabled_by='user'
assert 'wired' not in discover(a,{})
print('OK: 15 SRM bindings, manual choices, multiple routers, disabled sensors')

clients=runpy.run_path(str(c/'srm.py'))['wired_clients']
wired=dict(mac='02-00-00-00-00-01',connection='ethernet',is_online=True,name='NAS',ip_addr='192.168.1.20',private='ignore')
assert clients({'devices':{'devices':[wired,dict(wired,is_online=False,mac='02-00-00-00-00-02'),dict(wired,connection='wifi',mac='02-00-00-00-00-03')]}})==[dict(mac='02:00:00:00:00:01',name='NAS',ip='192.168.1.20')]
assert clients({}) is None

import asyncio
from unittest.mock import AsyncMock
router=runpy.run_path(str(c/'srm.py'))['Router']
async def test_packets():
    r=object.__new__(router)
    r.sid=None
    r.wired=[dict(mac='02:00:00:00:00:01')]
    r.packet_samples=[]
    row=dict(deviceID='020000000001',download_packets='3',upload_packets='7')
    for data,status in [({},'format'),([], 'empty'),([{}],'unmatched'),([dict(row,upload_packets=None)],'fields'),(dict(devices=[row]),'ok')]:
        r.post=AsyncMock(return_value=dict(success=True,data=data))
        await r.read_packets(None)
        assert r.packet_status==status
    assert r.take_packets()=={'02:00:00:00:00:01':(3,7)}
    r.post=AsyncMock(return_value=dict(success=False))
    await r.read_packets(None)
    assert r.packet_status=='rejected'
asyncio.run(test_packets())
print('OK: SRM traffic response varieties and status')

seen={}
rows=[dict(wired,vendor="Example"),dict(wired,mac="02:00:00:00:00:02",connection="wifi",band="5 GHz"),dict(wired,mac="02:00:00:00:00:03",is_online=False)]
inv=clients({"devices":{"devices":rows}},inventory=True,seen=seen)
assert len(inv)==3 and inv[0]["vendor"]=="Example" and inv[1]["band"]=="5 GHz"
assert inv[0]["seen"] and not inv[2]["online"] and inv[2]["seen"] is None
assert all("private" not in d for d in inv)
assert len(clients({"devices":{"devices":rows}}))==1
print("OK: inventory, online and offline, privacy, wired-only assignments")
