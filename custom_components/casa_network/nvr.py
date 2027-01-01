"""One local Hikvision recorder. Only read fixed ISAPI resources."""
import asyncio
from datetime import datetime, timezone
from time import time
from uuid import uuid4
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


def search_body(track,start,end):
    def stamp(t):
        return datetime.fromtimestamp(t,timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return (f'<CMSearchDescription><searchID>{uuid4()}</searchID>'
            f'<trackList><trackID>{track}</trackID></trackList>'
            f'<timeSpanList><timeSpan><startTime>{stamp(start)}</startTime>'
            f'<endTime>{stamp(end)}</endTime></timeSpan></timeSpanList>'
            '<maxResults>8</maxResults><searchResultPostion>0</searchResultPostion>'
            '<metadataList><metadataDescriptor>//recordType.meta.std-cgi.com</metadataDescriptor>'
            '</metadataList></CMSearchDescription>').encode()


def matches(root,track,start,end):
    if root is None or root.tag!="CMSearchResult":
        return None
    if field(root,"responseStatusStrg").upper()=="NO MATCHES":
        return []
    found=[]
    for item in root.iter("searchMatchItem"):
        if field(item,"trackID")!=str(track):
            continue
        try:
            def timestamp(key):
                dt=datetime.fromisoformat(field(item,"timeSpan/"+key).replace("Z","+00:00"))
                if dt.tzinfo is None:
                    raise ValueError
                return int(dt.timestamp())
            a,b=timestamp("startTime"),timestamp("endTime")
            if a<=b and b>=start and a<=end:
                found.append(a)
        except (ValueError,OverflowError,OSError):
            continue
    return found or None


async def history(get,channel,now,archive):
    # Only metadata. Never pass playback URIs or raw search results to HA.
    track=channel*100+1
    async def lookup(a,b):
        doc=await get("ContentMgmt/search",body=search_body(track,a,b))
        return matches(doc,track,a,b)
    recent=await lookup(now-900,now)
    result={"recent":None if recent is None else bool(recent),"checked":now}
    if not archive or recent is None:
        return result
    floor=now-365*86400
    hits=await lookup(floor,now)
    if not hits:
        return result
    first=min(hits)
    # Verify ordering instead of assuming that the first result is the oldest.
    for _ in range(3):
        if first<=floor:
            result["at_least"]=True
            break
        earlier=await lookup(floor,first-1)
        if earlier is None:
            return result
        if not earlier:
            break
        first=min(earlier)
    else:
        return result
    result.update(oldest=first,archive_checked=now)
    return result


class Alerts:
    def __init__(self):
        self.count={}
        self.sent=set()

    def update(self,data,continuous):
        states={}
        pending=set()
        disk=data.get("disk","").lower()
        if disk in ("error","abnormal","fault","failed","failure","unformatted","offline","ok","normal","full"):
            states["disk"]=disk not in ("ok","normal","full")
        for ch in data.get("channels",[]):
            i=ch["id"]
            if i not in data.get("watched",[]):
                continue
            if ch["online"] is not None:
                states[f"camera{i}"]=not ch["online"]
            if continuous and ch["online"] is True:
                if ch["recording"] is not None:
                    states[f"record{i}"]=not ch["recording"]
                elif ch.get("recent") is not None and ch.get("fresh"):
                    states[f"record{i}"]=not ch["recent"]
                elif not ch.get("fresh"):
                    pending.add(f"record{i}")
        changed={}
        for key in list(self.count):
            if key not in states and key not in pending:
                self.count[key]=0
        for key,bad in states.items():
            self.count[key]=self.count.get(key,0)+1 if bad else 0
            if self.count[key]>=2 and key not in self.sent:
                self.sent.add(key)
                changed[key]=True
            elif not bad and key in self.sent:
                self.sent.remove(key)
                changed[key]=False
        return changed


async def read(cfg, monitor=None):
    tls = bool(cfg["pin"])
    base = ("https://" if tls else "http://")+str(IPv4Address(cfg["host"]))+"/ISAPI/"
    pin = aiohttp.Fingerprint(bytes.fromhex(cfg["pin"])) if tls else True
    auth = aiohttp.DigestAuthMiddleware(cfg["username"],cfg["password"])
    async with aiohttp.ClientSession(middlewares=(auth,),cookie_jar=aiohttp.DummyCookieJar(),
            auto_decompress=False,headers={"Accept-Encoding":"identity"},
            timeout=aiohttp.ClientTimeout(total=5)) as session:
        async def get(path, required=False, body=None):
            try:
                request = (session.get(base+path,ssl=pin,allow_redirects=False) if body is None else
                           session.post(base+path,ssl=pin,allow_redirects=False,data=body,
                                        headers={"Content-Type":"application/xml"}))
                async with request as res:
                    if body is not None and res.status in (401,403,405):
                        monitor.search_blocked=True
                        return None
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
        disk=next(storage.iter("hdd"),None) if storage is not None else None
        if not integer(field(disk,"capacity")):
            extra=await get("ContentMgmt/Storage")
            candidate=next(extra.iter("hdd"),None) if extra is not None else None
            if disk is None:
                storage=extra
            elif integer(field(candidate,"capacity")) and field(candidate,"id")==field(disk,"id"):
                if disk.find("capacity") is None:
                    ET.SubElement(disk,"capacity")
                disk.find("capacity").text=field(candidate,"capacity")
        result=snapshot(info,await get("ContentMgmt/InputProxy/channels"),
                        await get("ContentMgmt/InputProxy/channels/status"),
                        storage,await get("System/status"))

        if monitor is not None:
            await monitor.enrich(result,get)
        return result



class Recorder:
    def __init__(self,cfg,notify=None):
        self.notify=notify
        self.alerts=Alerts()
        self.seen=set()
        self.cache={}
        self.search_blocked=False
        self.cfg=cfg
        self.data={"error":"waiting"}
        self.busy=False
        self.stopped=False

    async def enrich(self,result,get):
        now=int(time())
        self.seen.update(ch["id"] for ch in result["channels"] if ch["online"] is True)
        result["overwrite"]=self.cfg.get("overwrite",False)
        result["watched"]=sorted(self.seen | set(self.cfg.get("watch",[])))
        for ch in result["channels"]:
            i=ch["id"]
            if i not in result["watched"]:
                continue
            cached=self.cache.setdefault(i,{})
            if ch["online"] and not self.search_blocked and now-cached.get("checked",0)>=300:
                extended=now-cached.get("attempt",0)>=21600
                if extended:
                    cached["attempt"]=now
                try:
                    async with asyncio.timeout(9):
                        values=await history(get,i,now,extended)
                except TimeoutError:
                    values={"recent":None,"checked":now}
                if extended:
                    for key in ("oldest","at_least","archive_checked"):
                        cached.pop(key,None)
                cached.update(values)
                ch["fresh"]=True
            if now-cached.get("checked",0)<360 and ch["online"]:
                ch.update(cached)

    async def refresh(self,now=None):
        if self.busy or self.stopped:
            return
        self.busy=True
        try:
            self.data=await read(self.cfg,self) if self.notify else await read(self.cfg)
        except Failure as err:
            self.data={"error":str(err)}
            self.stopped=str(err)!="nvr_connect"
        except (aiohttp.ClientError,TimeoutError,OSError,ValueError):
            self.data={"error":"nvr_connect"}
        finally:
            self.data["host"]=self.cfg["host"]
            self.busy=False
        if self.notify:
            for key,bad in self.alerts.update(self.data,self.cfg.get("continuous",False)).items():
                self.notify(key,bad)
