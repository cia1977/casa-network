"""Offline port history, session and restart checks."""
import asyncio
from pathlib import Path
import runpy
from unittest.mock import AsyncMock, MagicMock, patch
lib=runpy.run_path(str(Path(__file__).resolve().parents[1]/"custom_components/casa_network/tplink.py"))
Error=lib["SwitchError"]
config=dict(host="192.168.10.2",username="test",password="test",local_http=True)
async def check():
    store=MagicMock()
    h=lib["PortHistory"](config["host"],store)
    h.update([dict(port=1,sample=[100,20,60])],36030,"A")
    assert h.report(36030)["series"]["24"]["1"][-2:]==[[50,10,30],[50,10,30]]
    store.async_load=AsyncMock(return_value=h.dump())
    other=lib["PortHistory"](config["host"],store)
    await other.load()
    assert other.report(36030)["series"]["168"]["1"][-1]==[100,20,60]
    other.update([],730*3600,"A")
    assert not other.hours
    h.update([],36060,"B")
    assert not h.hours
    p=lib["Ports"](config)
    p.notify=MagicMock()
    p.session.read=AsyncMock()
    def row(speed,n,bad):
        return [dict(port=1,enabled=True,speed=speed,rx=n,tx=n*2,rx_bad=bad,tx_bad=0)]
    p.session.read.side_effect=[row(1000,1,0),row(1000,61,1),row(100,62,1),row(100,0,0)]
    for i in range(4):
        with patch.dict(p.refresh.__globals__,monotonic=lambda:100+i*60):
            await p.refresh()
        r=p.snapshot["ports"][0]
        if i==1:
            assert r["rx_pps"]==1 and r["tx_pps"]==2
        else:
            assert "sample" not in r
    assert p.notify.call_count==2
    try: await p.restart()
    except Error: pass
    else: raise AssertionError("disabled restart")
    assert p.session.read.call_count==4
    info='TL-SG1024DE hardwareStr="V4";firmwareStr="build";macStr="02:00:00:00:00:01"'
    assert lib["system_info"](info)["hardware"]=="V4"
    switch=lib["SwitchSession"]()
    calls=[]
    class Response:
        status=200
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
    class Session(Response):
        def request(self,method,url,**kwargs):
            calls.append(url.split("/")[-1])
            r=Response()
            r.content=self
            if len(calls)==5:r.status=302
            return r
        async def iter_chunked(self,n):
            yield info.encode()
    with patch.object(lib["aiohttp"],"ClientSession",return_value=Session()),patch.dict(lib["read_ports"].__globals__,parse_ports=lambda body:[]):
        await switch.read(config)
        try:await switch.read(config)
        except Error as e:assert str(e)=="tp_busy"
        else:raise AssertionError()
        assert calls.count("logon.cgi")==1 and switch.resume>0 and not switch.active
        clock=lib["monotonic"]
        assert switch.reason=="tp_redirect" and 0<switch.resume-clock()<=45
        try:await switch.read(config)
        except Error as e:assert str(e)=="tp_busy"
        assert len(calls)==5
        switch.resume=0
        with patch.dict(lib["SwitchSession"].read.__globals__,read_ports=AsyncMock(side_effect=Error("tp_login_page"))):
            try:await switch.read(config)
            except Error as e:assert str(e)=="tp_busy"
        assert switch.reason=="tp_login_page" and 295<switch.resume-clock()<=300
        switch.resume=0
        await switch.read(config)
        assert switch.active and switch.reason is None
        switch.resume=0
        try:await switch.read(config,reboot=True)
        except Error as e:assert str(e)=="tp_identity"
        else:raise AssertionError()
        assert "reboot.cgi" not in calls
        await switch.read(dict(config,allow_reboot=True),reboot=True)
        assert calls.count("reboot.cgi")==1
asyncio.run(check())
print("OK: switch history, alerts, session and opt-in restart")
