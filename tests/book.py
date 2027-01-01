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
assert len(intervals)==4 and any("recorder.refresh" in v for v in intervals) and all("seconds=60" in value for value in intervals)
