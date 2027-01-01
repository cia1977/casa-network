import asyncio
from pathlib import Path
import runpy
from types import SimpleNamespace as NS

mod = runpy.run_path(str(Path(__file__).resolve().parents[1]/"custom_components/casa_network/media_discovery.py"))
cast, air, raop = mod["TYPES"]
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
