import asyncio
from pathlib import Path
import runpy
from unittest.mock import patch
from aiohttp import web
import aiohttp

lib=runpy.run_path(str(Path(__file__).resolve().parents[1]/"custom_components/casa_network/nvr.py"))
parse=lib["parse"]
info=b'<DeviceInfo xmlns="urn:hik"><model>DS-7108NI-Q1/8P</model><serialNumber>secret</serialNumber></DeviceInfo>'
names=b'<InputProxyChannelList><InputProxyChannel><id>2</id><name>Test</name><sourceInputPortDescriptor><ipAddress>192.168.254.2</ipAddress><password>secret</password></sourceInputPortDescriptor></InputProxyChannel></InputProxyChannelList>'
states=b'<InputProxyChannelStatusList><InputProxyChannelStatus><id>2</id><online>true</online></InputProxyChannelStatus><InputProxyChannelStatus><id>1</id><online>false</online></InputProxyChannelStatus></InputProxyChannelStatusList>'
disk=b'<hddList><hdd><freeSpace>1234</freeSpace><status>ok</status></hdd></hddList>'
data=lib["snapshot"](parse(info),parse(names),parse(states),parse(disk),None)
assert len(data["channels"])==8 and data["channels"][1]==dict(id=2,name="Test",online=True,ip="192.168.254.2",recording=None)
assert data["channels"][0]["online"] is False and data["channels"][2]["online"] is None
assert data["free"]==1234 and "secret" not in str(data)
try:parse(b'<!DOCTYPE test><test/>')
except ValueError:pass
else:raise AssertionError()

async def check():
    calls=[]
    async def api(req):
        calls.append(req.path)
        if not req.headers.get("Authorization","").startswith("Digest "):
            return web.Response(status=401,headers={"WWW-Authenticate":'Digest realm="local", nonce="test", qop="auth"'})
        result={"System/deviceInfo":info,"ContentMgmt/InputProxy/channels":names,
                "ContentMgmt/InputProxy/channels/status":states,"ContentMgmt/Storage/hdd":disk}.get(req.match_info["path"])
        return web.Response(body=result) if result else web.Response(status=404)
    app=web.Application()
    app.router.add_get("/ISAPI/{path:.*}",api)
    runner=web.AppRunner(app)
    await runner.setup()
    site=web.TCPSite(runner,"127.0.0.1",0)
    await site.start()
    port=runner.addresses[0][1]
    real=aiohttp.ClientSession.get
    cfg=dict(host="192.168.1.2",username="test",password="secret",pin="")
    try:
        def local(session,url,**kwargs):
            assert not kwargs["allow_redirects"]
            return real(session,url.replace("192.168.1.2",f"127.0.0.1:{port}"),**kwargs)
        with patch.object(aiohttp.ClientSession,"get",local):
            recorder=lib["Recorder"](cfg)
            await recorder.refresh()
            assert recorder.data==dict(data,host=cfg["host"]),recorder.data
        with patch.dict(lib["Recorder"].refresh.__globals__,read=fail):
            await recorder.refresh()
            await recorder.refresh()
            assert recorder.stopped and recorder.data["error"]=="nvr_auth"
    finally:
        await runner.cleanup()

async def fail(cfg):
    raise lib["Failure"]("nvr_auth")

asyncio.run(check())
print("OK: NVR Digest loopback, camera mapping, unknown state, HDD, redaction, auth stop")

sample=dict(data,watched=[2],disk="full",free=0)
alerts=lib["Alerts"]()
for _ in range(3):
    assert alerts.update(sample,False)=={}
ch=sample["channels"][1]
ch["online"]=False
assert alerts.update(sample,False)=={}
assert alerts.update({"error":"nvr_connect"},False)=={}
assert alerts.update(sample,False)=={}
assert alerts.update(sample,False)=={"camera2":True}
assert alerts.update(sample,False)=={}
ch.update(online=True,recent=False,fresh=True)
assert alerts.update(sample,True)=={"camera2":False}
ch["fresh"]=False
assert alerts.update(sample,True)=={}
ch["fresh"]=True
assert alerts.update(sample,True)=={"record2":True}
ch["recent"]=True
assert alerts.update(sample,True)=={"record2":False}
async def metadata():
    hit=parse(b'<CMSearchResult><matchList><searchMatchItem><trackID>101</trackID><timeSpan><startTime>2025-01-01T00:00:00Z</startTime><endTime>2025-01-01T00:01:00Z</endTime></timeSpan><playbackURI>secret</playbackURI></searchMatchItem></matchList></CMSearchResult>')
    empty=parse(b'<CMSearchResult><responseStatusStrg>NO MATCHES</responseStatusStrg></CMSearchResult>')
    answers=iter([hit,hit,empty,None,empty])
    async def get(path,body):
        assert path=="ContentMgmt/search" and parse(body).findtext("trackList/trackID")=="101"
        return next(answers)
    now=1735689700
    result=await lib["history"](get,1,now,True)
    assert result["recent"] and result["oldest"]==now-100 and "secret" not in str(result)
    assert (await lib["history"](get,1,now,False))["recent"] is None
    assert (await lib["history"](get,1,now,False))["recent"] is False
asyncio.run(metadata())
from types import SimpleNamespace as NS
mapping=runpy.run_path(str(Path(__file__).resolve().parents[1]/"custom_components/casa_network/nvr_map.py"))
rows=[dict(ip=f"192.168.10.{i}",name="Hikvision",online=True) for i in range(1,4)]
assert mapping["doors"](rows,rows[0]["ip"])==[r["ip"] for r in rows[1:]]
hass=NS(states=NS(async_all=lambda domain:[NS(entity_id="camera.nvr_channel_1"),NS(entity_id="camera.network_video_recorder_2_csatorna")]))
assert set(mapping["cameras"](hass))=={"1","2"}
print("OK: archive metadata, watched channels, notification transitions, door suggestions")

ip="192.168.10.8"
entity="camera.192_168_10_8"
hass.states.get=lambda key:key in (entity,"camera.entry")
rec=NS(cfg={"host":"192.168.10.42"},data={})
rows=[dict(ip=ip,mac="door",online=True,name="Hikvision")]
def render_doors():
    return mapping["decorate"](hass,rec,rows,{"door":{"name":"DS-KV8113-WME1(B)"}})["doors"]
assert render_doors()[0]["camera"]==entity
assert render_doors()[0]["role"]=="Kültéri egység"
rows.append(dict(rows[0],mac="unknown"))
assert render_doors()==[]
rec.cfg.update(doors=[ip],door_cameras={ip:"camera.entry"})
assert render_doors()[0]["camera"]=="camera.entry"
