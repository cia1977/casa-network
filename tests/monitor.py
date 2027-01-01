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
    b[1]['tx']+=60
    b[2]['rx']=0
    p.refresh.__globals__['read_ports']=AsyncMock(side_effect=[a,b])
    await p.refresh()
    assert 'pps' not in p.snapshot['ports'][1]
    p.last_sample-=60
    await p.refresh()
    assert 'pps' not in b[0] and 0.9<b[1]['pps']<=1 and 'pps' not in b[2] and b[3]['pps']==0
    assert p.snapshot['events'][0]['port']==1 and p.snapshot['ports'][0]['errors_delta']==3
asyncio.run(main())
print('OK: daily series, duplicates, repeat alert, retention, port layout, errors, link changes, LAN consent')

Discovery=lib['PortDiscovery']
devices=[dict(mac='a')]
up=[dict(port=1,rx=10,speed=1000,enabled=True)]
down=[dict(up[0],speed=0,rx=0)]
d=Discovery()
d.observe(up,devices,0)
assert not d.suggestions(devices,0)
d.observe(down,[],120)
d.observe(up,[],240)
d.observe(up,devices,360)
assert not d.suggestions(devices,360)
d.observe([dict(up[0],rx=11)],devices,480)
assert d.suggestions(devices,480)==[dict(port=1,mac='a')]
assert not d.suggestions([],480)
d.observe(down,devices,600)
assert not d.suggestions(devices,600)
for rows, clients in [(up,devices+[dict(mac='b')]),(up+[dict(up[0],port=2)],devices),([dict(up[0],rx=0)],devices)]:
    d=Discovery()
    d.observe(down,[],0)
    d.observe(rows,clients,120)
    assert not d.suggestions(clients,120)
d=Discovery()
d.observe(down,[],0)
d.observe(down,devices,120)
d.observe(up,devices,240)
assert d.suggestions(devices,240)
d.observe(up,None,360)
assert not d.suggestions(devices,360)
print('OK: discovery, ordering, ambiguity, activity, errors and disconnects')

def simulate(duplicate=False, flat=False):
    m=lib["TrafficMatch"]()
    tx=rx=0
    for i in range(13):
        a,b=(5,5) if flat else (4+i*i%17, 7+i*5%13)
        tx+=a*120
        rx+=b*120
        rows=[dict(port=1,enabled=True,speed=1000,tx=tx,rx=rx)]
        if duplicate:
            rows.append(dict(rows[0],port=2))
        m.observe(rows,{'a':(a,b)},i*120)
        if i<12:assert not m.results
    return m
m=simulate()
assert m.combine([],devices,1440)==[dict(port=1,mac="a",reason="traffic")]
assert m.combine([],[],1440)==[]
assert m.combine([dict(port=2,mac="a")],devices,1440)==[dict(port=2,mac="a")]
assert not simulate(True).results and not simulate(flat=True).results
m.observe([],None,1560)
assert not m.results and m.state=="missing"
print("OK: existing connections, no duplicates, stale data and flat traffic")

# One-minute intervals with timer jitter should not restart collection.
m = lib["TrafficMatch"]()
for i in range(13):
    m.observe([dict(port=1,tx=i*50,rx=i*25,enabled=True,speed=100)],{"a":(1,2)},i*60+(i%2)*2)
assert m.state=="ready"

def intermittent(gap=False):
    m=lib["TrafficMatch"]()
    tx=rx=0
    for i in range(17):
        a,b=4+i*i%17,7+i*5%13
        tx+=a*60
        rx+=b*60
        rows=[dict(port=1,enabled=True,speed=0 if gap and i==7 else 1000,tx=tx,rx=rx)]
        packet={} if i in (3,7,10,14) else {"a":(a,b)}
        if i!=7: packet["quiet"]=(0,0)
        m.observe(rows,packet,i*60)
        if i<16: assert not m.results
    return m
m=intermittent()
assert m.results==[dict(port=1,mac="a",reason="traffic")]
assert m.details["quiet"]["status"]=="quiet"
assert not intermittent(True).results
assert simulate(duplicate=True).details["a"]["status"]=="ambiguous"
print("OK: 12 aligned samples out of 16, missing rows, silent client, interruption, ambiguity")
