"""Simulated failures and recoveries only. No live probes."""
import asyncio
from pathlib import Path
import runpy
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, MagicMock,patch

base=Path(__file__).resolve().parents[1]/"custom_components/casa_network"
m=runpy.run_path(str(base/"health.py"))
Health=m["Health"]
for value in (None,"","127.0.0.1","169.254.169.254","1.1.1.1","example.org","192.168.1.2/24"):
    assert not m["private"](value)
assert not m["targets"]({"srm":{"host":"192.168.1.1"}})
cfg=dict(health=dict(enabled=True,alerts=True,nas="192.168.1.10",hue="192.168.1.11"),
         nvr=dict(doors=["192.168.1.7","192.168.1.8"]),srm=dict(host="192.168.1.1"))
targets=m["targets"](cfg)
assert len(targets)==6 and targets["Synology NAS"][1] is None and targets["Synology DSM"][1]==5001 and "Google" not in targets
cfg["health"]["public"]=True
assert len(m["targets"](cfg))==8
cfg["health"]["nas_port"]=29000
assert m["targets"](cfg)["Synology DSM"]==("192.168.1.10",29000)
alerts=[]
h=Health(cfg,MagicMock(),alerts.append)
devices=[dict(mac="m",name="A",online=True,link="wifi")]
runtime=dict(book=Obj(data={}),poller=Obj(last_update_success=True,failure=None,router=Obj(inventory=devices)))
def sample(t,one,two,**extra):
    rows=dict(Cloudflare=dict(ok=one),Google=dict(ok=two),Router=dict(ok=True,ms=1,jitter=.2,loss=0))
    h.observe(runtime,{**rows,**extra},t)
sample(3600,True,False)
assert h.current["rows"]["Internet"]["ok"]
runtime["deco"]=Obj(data=dict(mac="deco",members={"m":{"band":"Wi-Fi 5 GHz"}}))
sample(3660,False,False)
assert h.state["clients"]["m"]["moves"]==[3660]
runtime["deco"].data["members"]={}
devices[0]["online"]=False
sample(3720,False,False)
assert not h.current["active"] and h.state["clients"]["m"]["drops"]==[3720]
sample(3780,False,False)
assert len(alerts[-1])==1
sample(3840,True,False)
assert alerts[-1]==[] and h.state["outages"][0]==dict(start=3660,end=3840)
sample(3900,None,False)
assert h.state["hours"]["1"]["Internet"][:2]==[5,2]
sample(3960,False,False)
sample(4560,True,True)
assert h.state["outages"][0]["end"] is None
for i in range(3):
    sample(4620+i*60,True,True,**{"Kaputelefon 1":{"ok":False},"Kaputelefon 2":{"ok":False}})
assert len(alerts[-1])==1 and "PoE" in alerts[-1][0]
runtime["book"].data=dict(links={"10":"one"},branches={"10":["two"]})
sw=runtime["tplink"]=Obj(snapshot=dict(time=1,ports=[dict(port=10,speed=100)]))
sample(4800,True,True)
sw.snapshot.update(time=2,ports=[dict(port=10,speed=0)])
sample(4860,True,True)
assert h.blocked=={"one","two"}
sample(4920,True,True)
sw.snapshot.update(time=3,ports=[dict(port=10,speed=100)])
sample(4980,True,True)
assert h.state["ports"]["10"]["drops"]==1 and h.state["ports"]["10"]["connected"]==4980
assert not h.blocked
sample(1600*3600,True,True)
assert list(h.state["hours"])==["1600"]
async def exercise():
    store=MagicMock()
    store.async_load=AsyncMock(return_value=None)
    store.async_save=AsyncMock()
    health=Health(cfg,store,MagicMock())
    await health.load()
    mock=AsyncMock(return_value={"ok":True})
    with patch.dict(health.refresh.__globals__,check=mock):
        await health.refresh(runtime)
        assert mock.await_count==8
        assert health.view()["rows"]["Router"]["ok"]
        await health.close()
        await health.refresh(runtime)
        assert mock.await_count==8
    store.async_save.assert_awaited_once()
asyncio.run(exercise())
print("OK: opt-in, target scope, grouped outages, sample gaps, Wi-Fi, retention, port drops, unload")

for ping,tcp,problem in ((True,False,True),(False,False,True),(False,True,False),(True,True,False)):
    for i in range(3):
        sample(900*3600+60*i,True,True,**{"Synology NAS":{"ok":ping,"ip":"192.168.1.10"},
                                             "Synology DSM":{"ok":tcp,"tcp":29000,"ip":"192.168.1.10"}})
    assert len(h.current["active"])==int(problem)
    if problem:
        assert "29000" in h.current["active"][0]
