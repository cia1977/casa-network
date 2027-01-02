import asyncio
import runpy
from pathlib import Path
from unittest.mock import AsyncMock

Book = runpy.run_path(str(Path(__file__).resolve().parents[1]/"custom_components/casa_network/network_book.py"))["Book"]


async def run():
    store = AsyncMock()
    b = Book(store)
    a, c = "02:00:00:00:00:01", "02:00:00:00:00:02"
    cfg = dict(links={"12":a}, labels={"12":"AP"}, profiles={a:dict(name="Teló",icon="cellphone")})
    await b.edit(0, cfg)
    for rev, value in [(0,cfg), (1,dict(cfg,links={"12":a,"2":a})),(1,dict(cfg,links={"25":c})),
                       (1,dict(cfg,profiles={a:dict(name="x",icon="bad")}))]:
        try:
            await b.edit(rev,value)
        except ValueError:
            pass
        else:
            raise AssertionError
    rows = [dict(mac=a,online=True,link="wifi")]
    await b.observe(rows,None)
    assert not b.view()["events"]
    rows.append(dict(mac=c,online=True,link="ethernet"))
    deco = {"mac":"02:00:00:00:00:03","members":{a:{"band":"Wi-Fi 5 GHz"}}}
    await b.observe(rows,deco)
    await b.observe(rows,deco)
    assert sorted(e["kind"] for e in b.view()["events"])==["move","new"]
    await b.observe(rows,{"error":"deco_auth"})
    await b.observe(rows,None)
    assert len(b.view()["events"])==2 and "known" not in b.view()
    store.async_load.return_value=store.async_save.call_args.args[0]
    restored=Book(store)
    await restored.load()
    assert restored.view()==b.view() and restored.view()["links"]=={"12":a}
    print("OK: map persistence, validation, conflicts, first sample, new MAC, Wi-Fi move, outage")


asyncio.run(run())

import ast
root=Path(__file__).resolve().parents[1]/"custom_components/casa_network"
module=ast.parse((root/"__init__.py").read_text())
intervals=[ast.unparse(c) for c in ast.walk(module) if isinstance(c,ast.Call) and ast.unparse(c.func)=="async_track_time_interval"]
assert len(intervals)==5 and any("observe_health" in v for v in intervals) and any("recorder.refresh" in v for v in intervals) and all("seconds=60" in value for value in intervals)

async def uplink():
    store=AsyncMock()
    b=Book(store)
    other="02:00:00:00:00:01"
    b.data.update(links={"12":other},labels={"24":"Synology Router"})
    b.adopt_router_label()
    assert b.view()["links"]=={"12":other,"24":"router"}
    try:
        await b.edit(0,dict(b.view(),links={"1":"router","2":"router"}))
    except ValueError:
        pass
    else:
        raise AssertionError
    await b.edit(0,dict(b.view(),links={"12":other,"10":"router"},router_model="RT6600ax"))
    assert b.view()["links"]["10"]=="router"
    await b.edit(1,dict(b.view(),links={"12":other}))
    b.adopt_router_label()
    assert b.view()["links"]=={"12":other}
    b.data.update(links={"24":other},router_checked=False)
    b.adopt_router_label()
    assert b.view()["links"]["24"]==other
asyncio.run(uplink())

async def watch_test():
    Watch=runpy.run_path(str(Path(__file__).resolve().parents[1]/"custom_components/casa_network/network_book.py"))["LinkWatch"]
    events=[]
    watch=Watch(lambda m,n:events.append((m,n)))
    mac="02:00:00:00:00:0A"
    book=Book(AsyncMock())
    state=await book.edit(0,dict(links={},labels={},profiles={mac:dict(name="Teszt",icon="shield-home",watch=True)}))
    profiles=state["profiles"]
    offline=[dict(mac=mac,online=False)]
    for missing in (None,[],[dict(mac="unknown",online=True)]):
        for rows in (offline,offline,missing):
            watch.observe(profiles,rows,None)
        assert not events and watch.states[mac]["online"] is None
    for _ in range(4):
        watch.observe(profiles,offline,{"error":"deco_connect"})
    assert not events
    for _ in range(5):
        watch.observe(profiles,offline,None)
    assert events==[(mac,"Teszt")]
    watch.observe(profiles,None,None)
    assert len(events)==1
    watch.observe(profiles,offline,dict(mac="unit",members={mac:{}}))
    assert events[-1]==(mac,None)
    for _ in range(3):
        watch.observe(profiles,offline,None)
    watch.sync({})
    assert events==[(mac,"Teszt"),(mac,None)]*2 and not watch.states
asyncio.run(watch_test())

import sys,types,importlib,json
pkg=types.ModuleType("offline_casa")
pkg.__path__=[str(root)]
sys.modules["offline_casa"]=pkg
backup=importlib.import_module("offline_casa.settings_backup")
book=dict(links={},profiles={},labels={},layout=[5,2],events=["private"])
data=dict(srm=dict(password="private"),health=dict(nas_port=29000,enabled=True,password="private"))
out=backup.bundle(book,data)
assert "private" not in json.dumps(out) and backup.validate(out)==out
for bad in [dict(out,book=dict(out["book"],layout=[5,5])),dict(out,health={"custom":"x=1.1.1.1"}),dict(out,health={"enabled":"no"}),dict(out,insights=dict(secret="x"))]:
    try:backup.validate(bad)
    except ValueError:pass
    else:raise AssertionError(bad)
print("OK: settings backup, excluded keys, malformed layout, LAN validation")
