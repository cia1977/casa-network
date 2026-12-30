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
    "ports":{"nodes":[{"node_id":0,"eth_port_info":[{"port":"wp1","has_link":True,"link_speed":1000},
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
        k=next(k for k,(api,_) in READS.items() if api==body["api"])
        return web.json_response({"success":True,"data":payload[k]})
    async def landing(req):
        assert not req.query and "Authorization" not in req.headers and "Cookie" not in req.headers
        return web.Response(text=mode.get("page","<title>KAON CG3006</title>"))
    app=web.Application()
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
        def client(name="router.test",pwd="demo"):
            obj=Router(dict(host="10.0.0.1",port=8001,certificate=name,username="test",password=pwd))
            obj.base=f"https://127.0.0.1:{runner.addresses[0][1]}/webapi/"
            return obj
        await expect(client("wrong.test").sample(),"certificate")
        assert not log
        c=client()
        assert await c.sample()==parse(payload)
        assert await c.sample()==parse(payload)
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
