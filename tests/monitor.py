import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
import runpy
from unittest.mock import AsyncMock
base=Path(__file__).resolve().parents[1]/"custom_components/casa_network"
Thermal=runpy.run_path(str(base/"gateway/thermal.py"))["Thermal"]
t=Thermal()
now=datetime.now(timezone.utc).replace(hour=12,minute=0)
assert t.sample(now,78) and not t.sample(now,78)
assert t.sample(now+timedelta(minutes=1),79)
assert not t.sample(now+timedelta(minutes=2),None)
assert t.snapshot(now.date())["days"][-1]["avg"]==78.5
t.limit=80
assert not t.evaluate(79) and t.evaluate(80) and not t.evaluate(81)
t=Thermal(t.dump())
assert not t.evaluate(80) and not t.evaluate(79) and t.evaluate(80)
for n in range(1,35):t.sample(now+timedelta(days=n),77)
assert len(t.days)==30
lib=runpy.run_path(str(base/"tplink.py"))
def sample(code,errors):
    return 'var max_port_num = 24; var all_info={state:'+str([1]*24+[0,0])+',link_status:'+str([code]+[5]*23+[0,0])+',pkts:'+str([10,0,20,errors]*24+[0,0])+'};'
parse=lib["parse_ports"]
a,b=parse(sample(6,0)),parse(sample(0,3))
assert len(a)==24 and a[0]["speed"]==1000 and a[-1]["speed"]==100 and a[-1]["rx"]==20
try:parse('var max_port_num = 24;')
except lib['SwitchError']:pass
else:raise AssertionError()
async def main():
    for s in ({'host':'10.0.0.2','local_http':False},{'host':'8.8.8.8','local_http':True}):
        try:await lib['read_ports'](s)
        except lib['SwitchError']:pass
        else:raise AssertionError()
    p=lib['Ports']({})
    p.refresh.__globals__['read_ports']=AsyncMock(side_effect=[a,b])
    await p.refresh();await p.refresh()
    assert p.snapshot['events'][0]['port']==1 and p.snapshot['ports'][0]['errors_delta']==3
asyncio.run(main())
print('OK: daily series, duplicates, repeat alert, retention, port layout, errors, link changes, LAN consent')
