"""Loopback HTTPS test. No external device or live credentials needed."""
import asyncio
import os
import ssl
import subprocess
import sys
import tempfile
import types
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True
pkg = types.ModuleType("test_casa")
pkg.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components/casa_network")]
sys.modules["test_casa"] = pkg

with tempfile.TemporaryDirectory() as tmp:
    cert, key = tmp+"/cert", tmp+"/key"
    subprocess.run(["openssl", "req", "-x509", "-nodes", "-newkey", "rsa:2048",
                    "-subj", "/CN=router.test", "-addext", "subjectAltName=DNS:router.test",
                    "-keyout", key, "-out", cert, "-days", "1"], check=True, stderr=subprocess.PIPE)
    os.environ["SSL_CERT_FILE"] = cert
    from aiohttp import web
    from test_casa.srm import Router, Failure, READS, parse
    from test_casa.kaon import identify, detect, manual_choice, MODELS
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    import hashlib
    pin=hashlib.sha256(ssl.PEM_cert_to_DER_cert(Path(cert).read_text())).hexdigest()

assert identify("Kaon CG-3006") == "KAON CG3006"
assert identify("CG3000 REV1") == "KAON CG3000"
for text in ["CG3000/CG3006", "CG30001", "1.01.41", "DOCSIS"]:
    assert identify(text) is None
assert identify("QUANTUMWIDE KAON BROADBAND") is None
for model in MODELS:
    assert manual_choice("10.0.0.1",model)==dict(host="10.0.0.1",model=model,manual=True)
for host,model in [("127.0.0.1","KAON"),("example.com","KAON"),("10.0.0.1","invalid")]:
    try:
        manual_choice(host,model)
    except Failure:
        pass
    else:
        raise AssertionError("Invalid manual choice accepted")
assert parse({}) == {}
payload = {
    "stats": {"cpu":{"user_load":2,"system_load":4,"other_load":1},
              "memory":{"real_usage":56},"network":[{"device":"total","rx":125000,"tx":250000}]},
    "ports":{"nodes":[{"node_id":0,"model":"RT6600ax","eth_port_info":[{"port":"wp1","has_link":True,"link_speed":1000},
                                                    {"port":"lp2","has_link":False}]}]},
    "wan":{"ipv4":{"ip":"10.0.0.3","conn_status":"normal"}},
    "devices":{"devices":[{"is_online":True,"connection":"wifi","band":"5G"},
                         {"is_online":True,"connection":"ethernet"},{"is_online":False}]},
    "external":{"enable":False},
}
assert parse(payload)==dict(rcpu=7,rram=56,rx=1,tx=2,online=True,nat=True,clients=2,
                            wifi24=0,wifi5=1,wired=1,wanport=True,wanport_speed=1000,
                            lan2=False,external=False)
async def expect(coro, code):
    try:
        await coro
    except Failure as err:
        assert str(err)==code, str(err)
    else:
        raise AssertionError(code)

async def main():
    await expect(detect("127.0.0.1"), "address")
    await expect(detect("10.0.0.1","bad"), "fingerprint")
    log=[]
    mode={"expire":False}
    async def api(req):
        body=await req.post()
        assert not req.query
        log.append(body["method"])
        if body["method"]=="login":
            if body["passwd"]=="bad":
                return web.json_response({"success":False,"error":{"code":400}})
            return web.json_response({"success":True,"data":{"sid":"temporary"}})
        assert body["_sid"]=="temporary" and "passwd" not in body
        if body["method"]=="logout":
            return web.json_response({"success":True})
        if mode["expire"]:
            mode["expire"]=False
            return web.json_response({"success":False,"error":{"code":106}})
        if body["api"]=="SYNO.Core.NGFW.Traffic":
            assert body["interval"]=="live" and body["mode"]=="net_l7"
            return web.json_response({"success":True,"data":[dict(deviceID="02:aa:00:00:00:01",download_packets=15,upload_packets=7)]})
        k=next(k for k,(api,_) in READS.items() if api==body["api"])
        return web.json_response({"success":True,"data":payload[k]})
    async def landing(req):
        assert not req.query and "Authorization" not in req.headers and "Cookie" not in req.headers
        if req.headers.get("Upgrade")=="websocket" and not mode.get("reject_ws"):
            assert req.headers["Origin"]=="https://10.0.0.1"
            assert req.headers["Host"]=="10.0.0.1:8000"
            assert "User-Agent" not in req.headers
            return await websocket(req)
        return web.Response(text=mode.get("page","<title>KAON CG3006</title>"))
    import json
    from test_casa.cg3006 import Modem, metrics
    incoming={"channels_data":[[0,1,"QAM","","Locked",420000000,8000000,"37.5 dB","-1,2 dBmV","",0,3,0],
                              [1,2,"QAM","","Locked",428000000,8000000,35,3,"",0,1,7],
                              [2,3,"","","Unlocked",0,0,0,0,"",0,0,200]]}
    outgoing={"channels_data":[[0,4,"","","Locked",40000000,6400000,43,"QAM"]]}
    empty={"channels_data":[]}
    assert "errors" not in metrics(empty,empty,{})
    assert metrics(empty,empty,{})["cable"] is False
    accesses=[]
    async def websocket(req):
        ws=web.WebSocketResponse()
        await ws.prepare(req)
        async for message in ws:
            assert message.data.startswith('{"jsonrpc":"2.0","id":')
            obj=message.json()
            assert message.data == json.dumps(obj, separators=(",", ":"))
            assert list(obj) == ["jsonrpc", "id", "method", "params"]
            params=obj["params"]
            if obj["method"]=="CMD_AUTH":
                accesses.append("login")
                resp=[] if mode.get("deny") else [{"id":1}]
            else:
                assert obj["method"]=="CMD_UBUS_CALL"
                assert params["PT_OWRT_UBUS_PATH"]=="modem"
                body={"get_info":{"class":mode.get("model","CG3006")},
                      "get_downstream":incoming,"get_upstream":outgoing,
                      "get_status":{"uptime":"1d 2h:3m:4s","temp":"41 degrees of Celsius"}}[params["PT_OWRT_UBUS_METHOD"]]
                resp=[{}, {}, {"PT_OWRT_UBUS_RESULT":json.dumps(body)}]
            await ws.ping(b"cg3006")
            await ws.send_json({"id":obj["id"],"result":resp,"jsonrpc":"2.0"})
        return ws
    calls=[]
    wifi_flags=["0","0"]
    async def ubus(req):
        q=await req.json()
        assert q["method"]=="call" and q["jsonrpc"]=="2.0"
        sid,obj,method,args=q["params"]
        calls.append((obj,method))
        assert sid==("0"*32 if method in ("ready","login") else "c"*32)
        if method=="ready":
            assert obj=="kaonsessionhelper" and not args and q["id"]==1
            return web.json_response({"jsonrpc":"2.0","id":1,"result":{"status":"busy" if mode.get("busy") else "good"}})
        if method=="login":
            assert q["id"]==1
            assert obj=="kaonsessionhelper"
            assert args=={"username":"admin","password":"2a97516c354b68848cdbd8f54a226a0a55b21ed138e207ad6c5cbb9c00aa5aea"}
            if mode.get("reject"):
                return web.json_response({"id":q["id"],"result":[6],"jsonrpc":"2.0"})
            if mode.get("redirect"):
                raise web.HTTPFound("/")
            answer={"result":{"status":"block" if mode.get("blocked") else "success",
                              "session":"0"*32 if mode.get("invalid") else "c"*32}}
        elif obj=="uci" and method=="set":
            index=int(args["section"][-1])
            flag=args["values"]["disabled"]
            assert flag in ("0","1") and index in (0,1)
            assert args=={"config":"wireless","type":"wifi-iface","section":f"default_radio{index}","values":{"disabled":flag}}
            if not mode.get("ignore"):wifi_flags[index]=flag
            answer={}
        elif obj=="uci" and method=="commit":
            assert args=={"config":"wireless"}
            answer={"status":"ok"}
        elif obj=="bcmwifi":
            assert method=="wifi" and args=={}
            answer={"result":"ok"}
        elif obj=="uci":
            section=args["section"]
            assert args=={"config":"wireless","section":section,"type":"wifi-iface"}
            answer={"values":{"device":"radio"+section[-1],"ifname":"wl"+section[-1],"ssid":"testwifi","key":"DO_NOT_EXPORT","encryption":"sae-mixed","disabled":wifi_flags[int(section[-1])]}}
        else:
            answer={"board":{"hostname":"CG3006-001122","board_name":"kaon,cg3000t","model":"Kaonmedia CG3000T"},
                    "get_info":{"class":"CG3006","serial":"TESTDATA","mac":"02:00:00:00:11:22"},
                    "get_downstream":incoming,"get_upstream":outgoing}.get(method,{})
        if method=="get_downstream":
            if mode.get("ds_case"):
                case=mode.pop("ds_case")
                if case=="http":return web.Response(status=503)
                if case=="rpc":return web.json_response({"jsonrpc":"2.0","id":q["id"],"error":{"code":-32001,"message":"DO_NOT_EXPORT"}})
                value={"bare":[answer],"deny":[6,answer],"timeout":[7]}[case]
                return web.json_response({"jsonrpc":"2.0","id":q["id"],"result":value})
            if mode.get("ds_failures"):
                mode["ds_failures"]-=1
                return web.Response(body=b"")
            return web.json_response({"jsonrpc":"2.0","id":q["id"],"result":[0,None,{"result":answer}]})
        return web.json_response({"jsonrpc":"2.0","id":q["id"],"result":[0,answer]})
    app=web.Application()
    app.router.add_post("/ubus",ubus)
    app.router.add_get("/socket",websocket)
    app.router.add_get("/",landing)
    app.router.add_post("/webapi/{path}",api)
    runner=web.AppRunner(app)
    await runner.setup()
    site=web.TCPSite(runner,"127.0.0.1",0,ssl_context=context)
    await site.start()
    try:
        import aiohttp
        from test_casa import kaon
        with patch.object(kaon, "LOCAL", (__import__("ipaddress").ip_network("127.0.0.0/8"),)):
            real_get=aiohttp.ClientSession.get
            def local_get(session,url,**kwargs):
                assert url=="https://127.0.0.1/" and kwargs["allow_redirects"] is False
                return real_get(session, f"https://127.0.0.1:{runner.addresses[0][1]}/",**kwargs)
            with patch.object(aiohttp.ClientSession,"get",local_get):
                assert await detect("127.0.0.1",pin)=="KAON CG3006"
                mode["page"]="<title>QUANTUMWIDE</title>KAON BROADBAND"
                await expect(detect("127.0.0.1",pin),"no_model")
                await expect(detect("127.0.0.1","00"*32),"modem_tls")
        import socket
        from test_casa import cg_transport
        def cm():
            return Modem({"host":"10.0.0.1","password":"demo","fingerprint":pin})
        ports=[]
        connect=socket.create_connection
        def loopback(address,timeout):
            assert address[0]=="10.0.0.1"
            ports.append(address[1])
            return connect(("127.0.0.1",runner.addresses[0][1]),timeout)
        with patch.object(socket,"create_connection",loopback):
            from importlib import import_module
            module=types.ModuleType("gateway_kaon")
            module.__path__=[str(Path(__file__).resolve().parents[1]/"custom_components/casa_network/gateway/models/kaon_cg3006")]
            sys.modules["gateway_kaon"]=module
            api=import_module("gateway_kaon.api")
            empty={"channels_data":[]}
            for raw,expected in [("78 degrees of Fahrenheit",25.6),("77°F",25),("78 degrees of Celsius",78),("25,5 °C",25.5),("78 dB",None)]:
                parsed=api.parse_modem_status({"temp":raw})
                assert parsed.get("temperature")==expected
                assert metrics(empty,empty,{"temp":raw}).get("modem_temp")==expected
            assert api.parse_modem_status({"temp":"78 °F"})["temp_source"]=="78 °F"
            driver=import_module("gateway_kaon.transport")
            https=import_module("gateway_kaon.https_ubus")
            import gzip
            wrapped = b'[{"id":"1","result":[0,{}]}]'
            for raw in (wrapped, gzip.compress(wrapped), b" \xef\xbb\xbf" + wrapped):
                assert https._decode(raw, 1, "ready")["result"] == [0,{}]
            for stage in ("ready","login","board","data"):
                for body,reason in [(b"", "empty"),(b"<html>", "html"),(b"{","syntax"),
                                    (b"[]","shape"),(b'{"id":2,"result":[]}',"id"),
                                    (b'{"id":true,"result":[]}',"id"),
                                    (b'{"id":1,"jsonrpc":"1.0","result":[]}',"version"),
                                    (b"\x1f\x8b","gzip"),(b"x"*(https.MAX_BODY+1),"large")]:
                    try:
                        https._decode(body, 1, stage)
                    except api.KaonError as exc:
                        assert exc.cg_detail == f"cg_{stage}_{reason}"
                    else:
                        raise AssertionError(reason)
            def modem_https(fp=pin):
                return https.HTTPSModem("10.0.0.1","admin","demo",fp)
            try:
                await asyncio.to_thread(modem_https("00"*32).poll)
            except api.CertificateError:
                assert not calls
            else:
                raise AssertionError("Certificate mismatch ignored")
            for flag,err in (("reject",api.AuthenticationError),("redirect",api.KaonError),("busy",api.KaonError),("blocked",api.KaonError),("invalid",api.KaonError)):
                mode[flag]=True
                calls.clear()
                try:
                    await asyncio.to_thread(modem_https().poll)
                except err as exc:
                    expected=[("kaonsessionhelper","ready")]
                    if flag!="busy":
                        expected.append(("kaonsessionhelper","login"))
                    assert calls==expected
                    if flag in ("busy","blocked","invalid"):
                        assert exc.cg_detail=={"busy":"cg_not_ready","blocked":"cg_blocked","invalid":"cg_session"}[flag]
                else:
                    raise AssertionError(flag)
                del mode[flag]
            calls.clear()
            instance=modem_https()
            sample_https=await asyncio.to_thread(instance.poll)
            assert sample_https["snr_min"]==35 and sample_https["snr_max"]==37.5 and "ds_status" not in sample_https
            assert sample_https["wifi_24_ssid"]=="testwifi"
            assert sample_https["model"]=="CG3006" and sample_https["identity_ready"]
            assert ("modem","get_downstream") in calls and ("modem","get_upstream") in calls
            assert calls[-1]==("session","destroy") and not instance._sid
            assert "DO_NOT_EXPORT" not in repr(sample_https) and "c"*32 not in repr(sample_https)
            assert set(ports)=={443} and not accesses
            for failures in (1, 2):
                calls.clear()
                mode["ds_failures"]=failures
                sample=await asyncio.to_thread(instance.poll)
                assert calls.count(("modem","get_downstream"))==2
                assert calls.count(("kaonsessionhelper","login"))==1
                assert sample["upstream_channels"]==1
                if failures==1:
                    assert sample["snr_min"]==35
                else:
                    assert sample["ds_status"]=="request" and "snr_min" not in sample
                    assert sample["ds_reason"]=="cg_data_empty"
            for case, count, reason in (("http",2,None),("timeout",2,None),("bare",1,None),("deny",1,"ubus_6"),("rpc",1,"rpc_-32001")):
                calls.clear()
                mode["ds_case"]=case
                sample=await asyncio.to_thread(instance.poll)
                assert calls.count(("modem","get_downstream"))==count
                assert calls.count(("kaonsessionhelper","login"))==1
                assert sample.get("ds_reason")==reason and "DO_NOT_EXPORT" not in repr(sample)
                assert ("snr_min" in sample)==(reason is None)
            for band in (0,1):
                for wanted in (False,True):
                    calls.clear()
                    assert await asyncio.to_thread(instance.set_primary,band,wanted)
                    assert wifi_flags[band]==("0" if wanted else "1") and wifi_flags[1-band]=="0"
                    assert [x for x in calls if x[1] in ("set","commit","wifi")]==[("uci","set"),("uci","commit"),("bcmwifi","wifi")]
            calls.clear()
            await asyncio.to_thread(instance.set_primary,0,True)
            assert ("uci","set") not in calls
            mode["ignore"]=True
            try:
                await asyncio.to_thread(instance.set_primary,0,False)
            except api.MutationUncertain:
                assert calls.count(("uci","set"))==1
            else:
                raise AssertionError("unverified write")
            del mode["ignore"]
            print("OK: CG3006 primary Wi-Fi on/off, independent bands, no-op, readback mismatch")
            ports.clear()
            print("OK: HTTPS ubus, session lifecycle, Wi-Fi, DOCSIS, TLS pin, rejection, no redirect or WSS")
            real_tls=driver.tls_socket
            for port_to_fail in (443,8000):
                def alternate(host,port,expected=None):
                    sock,fingerprint=real_tls(host,port,"ab"*32 if port==port_to_fail and port==8000 else expected)
                    return sock,("ab"*32 if port==port_to_fail else fingerprint)
                with patch.object(driver,"tls_socket",alternate):
                    try:
                        await asyncio.to_thread(api.KaonClient("10.0.0.1","admin","demo",pin)._login)
                    except api.CertificateError as err:
                        assert err.cg_detail==f"cg_pin_{port_to_fail}"
                    else:
                        raise AssertionError("Certificate mismatch ignored")
                assert not accesses
                ports.clear()
            mode["deny"]=True
            try:
                await asyncio.to_thread(api.KaonClient("10.0.0.1","admin","demo",pin)._login)
            except api.AuthenticationError:
                assert ports==[443,8000] and accesses==["login"]
            else:
                raise AssertionError("Login rejection ignored")
            del mode["deny"]
            ports.clear()
            accesses.clear()
            mismatch=cm()
            mismatch.pin="00"*32
            await expect(mismatch.sample(),"cm_tls")
            assert ports==[443]
            original_tls=cg_transport.tls_socket
            for fail_at in (2,3):
                ports.clear()
                def changed(host,port,pin):
                    return original_tls(host,port,"00"*32 if len(ports)+1==fail_at else pin)
                with patch.object(cg_transport,"tls_socket",changed):
                    await expect(cm().sample(),"cm_tls")
                assert len(ports)==fail_at and not accesses
            ports.clear()
            probe=cm()
            probe.auth=None
            assert await probe.sample(check_only=True)=={}
            assert ports==[443,8000,8000]
            await expect(probe.sample(),"cm_auth")
            mode["reject_ws"]=True
            await expect(probe.sample(check_only=True),"cm_handshake")
            del mode["reject_ws"]
            with patch.object(socket,"create_connection",side_effect=OSError):
                await expect(cm().sample(),"cm_https_reply")
            with patch.object(cg_transport.WebSocket,"request",side_effect=TimeoutError):
                await expect(cm().sample(),"cm_login_timeout")
            assert not accesses
            sample=await cm().sample()
            assert sample["ds"]==-1.2 and sample["ds_max"]==3 and sample["snr"]==35
            assert sample["errors"]==7 and sample["us"]==43 and sample["ds_count"]==2
            assert sample["modem_uptime"]==93784 and sample["modem_temp"]==41
            assert "demo" not in str(sample)
            mode["model"]="CG3000"
            await expect(cm().sample(),"cm_model")
            mode["deny"]=True
            rejected=cm()
            for _ in range(2):
                await expect(rejected.sample(),"cm_auth")
            assert len(accesses)==3
            print("OK: CG3006 WSS, certificate, model, authentication, DS/US, SNR, counts")
        def client(name="router.test",pwd="demo"):
            obj=Router(dict(host="10.0.0.1",port=8001,certificate=name,username="test",password=pwd))
            obj.base=f"https://127.0.0.1:{runner.addresses[0][1]}/webapi/"
            return obj
        await expect(client("wrong.test").sample(),"certificate")
        assert not log
        c=client()
        assert await c.sample()==parse(payload)
        assert c.identity=={"ip":"10.0.0.1","model":"RT6600ax"}
        assert await c.sample()==parse(payload)
        assert c.take_packets()=={}
        c.track_packets=True
        payload["devices"]["devices"][1]["mac"]="02:AA:00:00:00:01"
        assert await c.sample()==parse(payload)
        assert c.take_packets()=={"02:AA:00:00:00:01":(15,7)}
        assert c.take_packets()=={}
        assert log.count("login")==1
        mode["expire"]=True
        assert await c.sample()==parse(payload)
        assert log.count("login")==2
        await c.close()
        assert log[-1]=="logout"
        bad=client(pwd="bad")
        for _ in range(2):
            await expect(bad.sample(),"invalid_auth")
        assert log.count("login")==3
    finally:
        await runner.cleanup()

asyncio.run(main())
print("OK: loopback HTTPS, certificate mismatch, session renewal, login rejection, SRM, KAON")
