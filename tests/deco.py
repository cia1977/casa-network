"""Offline SDK boundary, pin, state and allowlist tests."""
import asyncio
import runpy
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch
from types import SimpleNamespace as Obj
api=runpy.run_path(str(Path(__file__).resolve().parents[1]/"custom_components/casa_network/deco.py"))
Failure=api["DecoFailure"]
for host in ["example.org","127.0.0.1","8.8.8.8","192.168.1.2/"]:
    try: api["address"](host)
    except Failure: pass
    else: raise AssertionError(host)
host="192.168.1.2"
transport=api["PinnedTransport"](host,"1"*64)
conn=MagicMock()
with patch.dict(transport.post_form.__globals__,connect=lambda h:(conn,"2"*64)):
    try: transport.post_json("https://"+host+"/cgi-bin/luci/login",{})
    except Failure as err: assert str(err)=="deco_pin"
    else: raise AssertionError()
    conn.request.assert_not_called()
nodes=[Obj(mac="02-00-00-00-00-01",device_model="M4R")]
client=Obj(online=True,mac="02-00-00-00-00-02",connection_type="band5",name="Phone",ip="192.168.1.8",password="private")
rows=[client,Obj(online=False,mac="02:00:00:00:00:03"),Obj(online=True,mac="bad")]
snap=api["snapshot"](host,nodes,rows)
assert len(snap["members"])==1 and "private" not in str(snap)
if sys.version_info >= (3,14):
    from tplink_deco_api import DecoClient
    from tplink_deco_api.exceptions import AuthenticationError
    sdk=DecoClient(host,"admin","sample",timeout=6)
    assert hasattr(sdk,"_transport")
    async def execute(fn):return fn()
    async def test():
        hass=Obj(async_add_executor_job=execute)
        monitor=api["Deco"](dict(host=host,password="sample",pin="1"*64))
        with patch.object(DecoClient,"request",return_value={}), patch.object(DecoClient,"login") as login, patch.object(DecoClient,"get_device_list",return_value=nodes), patch.object(DecoClient,"get_client_list",return_value=rows) as get:
            await monitor.refresh(hass)
            await monitor.refresh(hass)
            assert monitor.data==snap
            assert isinstance(monitor.client._transport,api["PinnedTransport"])
            get.side_effect=AuthenticationError("rejected")
            await monitor.refresh(hass)
            await monitor.refresh(hass)
            assert monitor.stopped and monitor.data=={"error":"deco_auth"}
            assert login.call_count==1 and get.call_count==3
            await monitor.close(hass)
    asyncio.run(test())
print("OK: local Deco endpoint, certificate mismatch, active clients, no password in map")

client.up_speed=8
client.down_speed=0
client.interface="guest"
data=api["snapshot"](host,nodes,rows)
item=next(iter(data["members"].values()))
assert item["up_speed"]==8 and item["down_speed"]==0 and item["interface"]=="guest"
assert "private" not in str(data)
flags=api["wireless_flags"]({"band2_4":{"host":{"enable":True,"password":"secret"},"guest":{"enable":False}},"band5_1":{"host":{}}})
assert flags=={"Fő · 2,4 GHz":True,"Vendég · 2,4 GHz":False}
