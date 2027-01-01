"""One local Hikvision recorder. Only read fixed ISAPI resources."""
import asyncio
from ipaddress import IPv4Address
import re
from xml.etree import ElementTree as ET
import aiohttp


class Failure(Exception):
    pass


def parse(raw):
    text = raw.decode("utf-8-sig")
    if "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper() or "\x00" in text:
        raise ValueError
    root = ET.fromstring(text)
    for node in root.iter():
        node.tag = node.tag.split("}")[-1]
    return root


def field(node, key):
    return (node.findtext(key) or "").strip()[:80] if node is not None else ""


def integer(value):
    return int(value) if re.fullmatch(r"[0-9]{1,14}",value) else None


def flag(value):
    return {"true":True,"false":False,"1":True,"0":False}.get(value.lower())


def snapshot(info, names, states, storage, status):
    model = field(info,"model")
    if not model.upper().replace(" ","").startswith("DS-7108NI-Q1"):
        raise Failure("nvr_model")
    channels = {i:dict(id=i, online=None, recording=None) for i in range(1,9)}
    for root, tag in [(names,"InputProxyChannel"), (states,"InputProxyChannelStatus")]:
        for node in root.iter(tag) if root is not None else ():
            idx = integer(field(node,"id"))
            if idx not in channels:
                continue
            ch = channels[idx]
            if field(node,"name"):
                ch["name"] = field(node,"name")
            ip = field(node,".//ipAddress")
            try:
                if int(IPv4Address(ip)):
                    ch["ip"] = ip
            except ValueError:
                pass
            if tag=="InputProxyChannelStatus":
                ch["online"] = flag(field(node,"online"))
                ch["recording"] = flag(field(node,"isRecording"))
    disk = next(storage.iter("hdd"),None) if storage is not None else None
    return dict(model=model, firmware=field(info,"firmwareVersion"),
                uptime=integer(field(status,"deviceUpTime")),
                disk=field(disk,"status"), free=integer(field(disk,"freeSpace")),
                capacity=integer(field(disk,"capacity")),channels=list(channels.values()))


async def read(cfg):
    tls = bool(cfg["pin"])
    base = ("https://" if tls else "http://")+str(IPv4Address(cfg["host"]))+"/ISAPI/"
    pin = aiohttp.Fingerprint(bytes.fromhex(cfg["pin"])) if tls else True
    auth = aiohttp.DigestAuthMiddleware(cfg["username"],cfg["password"])
    async with aiohttp.ClientSession(middlewares=(auth,),cookie_jar=aiohttp.DummyCookieJar(),
            auto_decompress=False,headers={"Accept-Encoding":"identity"},
            timeout=aiohttp.ClientTimeout(total=5)) as session:
        async def get(path, required=False):
            try:
                async with session.get(base+path,ssl=pin,allow_redirects=False) as res:
                    if res.status==401 or (required and res.status==403):
                        raise Failure("nvr_auth")
                    if res.status!=200:
                        if required:
                            raise Failure("nvr_api")
                        return None
                    raw=bytearray()
                    async for chunk in res.content.iter_chunked(8192):
                        raw.extend(chunk)
                        if len(raw)>262144:
                            raise ValueError
                    return parse(raw)
            except aiohttp.ServerFingerprintMismatch:
                raise Failure("nvr_pin") from None
            except (ET.ParseError,ValueError):
                if required:
                    raise Failure("nvr_api") from None
            except (aiohttp.ClientError,TimeoutError):
                if required:
                    raise Failure("nvr_connect") from None
            return None

        info=await get("System/deviceInfo", True)
        snapshot(info,None,None,None,None)
        storage = await get("ContentMgmt/Storage/hdd")
        if storage is None or next(storage.iter("hdd"),None) is None:
            storage = await get("ContentMgmt/Storage")
        return snapshot(info,await get("ContentMgmt/InputProxy/channels"),
                        await get("ContentMgmt/InputProxy/channels/status"),
                        storage,await get("System/status"))


class Recorder:
    def __init__(self,cfg):
        self.cfg=cfg
        self.data={"error":"waiting"}
        self.busy=False
        self.stopped=False

    async def refresh(self,now=None):
        if self.busy or self.stopped:
            return
        self.busy=True
        try:
            self.data=await read(self.cfg)
        except Failure as err:
            self.data={"error":str(err)}
            self.stopped=str(err)!="nvr_connect"
        except (aiohttp.ClientError,TimeoutError,OSError,ValueError):
            self.data={"error":"nvr_connect"}
        finally:
            self.data["host"]=self.cfg["host"]
            self.busy=False
