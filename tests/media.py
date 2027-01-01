import asyncio
from pathlib import Path
import runpy
from types import SimpleNamespace as NS

mod = runpy.run_path(str(Path(__file__).resolve().parents[1]/"custom_components/casa_network/media_discovery.py"))
cast, air, raop = list(mod["TYPES"])[:3]
ip = "192.168.10.31"

class Info:
    def __init__(self, kind, name):
        self.properties = {b"fn": b"JBL Bar 5.1", b"md": b"JBL Bar 5.1 Surround", b"id": b"private"} if kind == cast else {}
    def parsed_addresses(self):
        return [ip, "fe80::1"]
    async def async_request(self, zc, timeout):
        return True

async def test():
    media = mod["Media"]()
    media.factory = Info
    media.zc = None
    def event(kind, name, state="Added"):
        media.change(zeroconf=None, service_type=kind, name=name+"."+kind, state_change=NS(name=state))
    event(air,"Room")
    event(cast,"Bar")
    event(raop,"001122334455@Room")
    await asyncio.gather(*media.tasks.values())
    result=media.view()
    assert len(result)==1 and result[ip]["name"]=="JBL Bar 5.1"
    assert result[ip]["model"]=="JBL Bar 5.1 Surround" and "private" not in str(result)
    event(cast,"Other")
    await asyncio.gather(*media.tasks.values())
    assert not media.view()
    event(cast,"Other","Removed")
    event(cast,"Bar","Removed")
    assert media.view()[ip]["source"]=="AirPlay"
    event(air,"Room","Removed")
    assert media.view()[ip]["name"]=="Room"
    event(cast,"Bar","Updated")
    await media.close()
    assert not media.view()
    ambiguous=Info(cast,"Bar")
    ambiguous.parsed_addresses=lambda:[ip,"10.0.0.9"]
    assert mod["extract"](cast,"Bar",ambiguous) is None

asyncio.run(test())
print("OK: media names, duplicate services, collisions, removal and shutdown")

for kind, prop, value in [("_ipp._tcp.local.",b"ty","Printer"),("_hap._tcp.local.",b"md","Light")]:
    info=Info(kind,"Demo")
    info.properties={prop:value.encode()}
    item=mod["extract"](kind,"Demo."+kind,info)
    assert item["name"]=="Demo" and item["model"]==value

identify=runpy.run_path(str(Path(__file__).resolve().parents[1]/"custom_components/casa_network/identity.py"))["identities"]
rows=[dict(mac=f"02:AA:BB:CC:DD:0{i}",ip=f"192.168.10.{i}",online=True) for i in range(1,6)]
cfg={"tplink":{"host":rows[0]["ip"],"password":"secret"}}
runtime=dict(tplink=NS(snapshot=dict(ports=[1])), nvr=NS(cfg=dict(host=rows[1]["ip"],doors=[rows[2]["ip"]]),data=dict(model="DS-Test")),deco=NS(data=dict(mac=rows[3]["mac"],ip=rows[3]["ip"],model="M4R")))
registry={rows[-1]["mac"].lower():NS(disabled_by=None,name_by_user="Olvasó",name="Generic",model="X")}
out=identify(cfg,runtime,rows,registry.get)
assert "secret" not in str(out)
assert [out["known"][r["mac"]]["name"] for r in rows]==["TP-Link TL-SG1024DE","Hikvision NVR","Kaputelefon 1","Deco M4R","Olvasó"]
assert not out["extra"]
assert len(identify(cfg,runtime,[],registry.get)["extra"])==2
assert not identify(cfg,runtime,rows+[dict(rows[0],mac="02:AA:BB:CC:DD:09")],registry.get)["known"].get(rows[0]["mac"])
runtime["tplink"].snapshot["error"]="tp_busy"
assert not identify(cfg,runtime,rows,registry.get)["known"].get(rows[0]["mac"])
print("OK: switch, NVR, intercom, Deco, MAC lookup and conflict handling")
