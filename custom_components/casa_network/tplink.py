"""Read-only TL-SG1024DE port counters. No JavaScript execution or redirects."""
import asyncio
from datetime import datetime, timezone
from ipaddress import IPv4Address, IPv4Network
import re
import aiohttp

LAN = tuple(map(IPv4Network, ("192.168.0.0/16","10.0.0.0/8","172.16.0.0/12")))
SPEED = {0:0,2:10,3:10,4:100,5:100,6:1000}

class SwitchError(Exception):
    pass


def parse_ports(page):
    if not re.search(r"\bmax_port_num\s*=\s*24\s*;",page):
        raise SwitchError("tp_format")
    def numbers(name, size):
        match = re.search(rf'''\b{name}["']?\s*:\s*\[([0-9,\s]+)\]''',page)
        if not match:
            raise SwitchError("tp_format")
        tokens = match[1].strip().rstrip(",").split(",")
        if len(tokens) not in (size,size+2) or any(not re.fullmatch(r"[0-9]{1,20}",v.strip()) for v in tokens):
            raise SwitchError("tp_format")
        return list(map(int,tokens[:size]))
    flags, links, packets = numbers("state",24),numbers("link_status",24),numbers("pkts",96)
    if any(v not in (0,1) for v in flags):
        raise SwitchError("tp_format")
    return [dict(port=i+1, enabled=bool(flags[i]), speed=SPEED.get(code),
                 duplex="full" if code in (3,5,6) else "half" if code in (2,4) else "",
                 tx=packets[i*4],tx_bad=packets[i*4+1],rx=packets[i*4+2],rx_bad=packets[i*4+3])
            for i,code in enumerate(links)]


async def read_ports(settings):
    try:
        addr = IPv4Address(settings["host"])
    except (ValueError,KeyError):
        raise SwitchError("tp_host") from None
    if not any(addr in net and addr not in (net.network_address,net.broadcast_address) for net in LAN):
        raise SwitchError("tp_host")
    if settings.get("local_http") is not True:
        raise SwitchError("tp_http")
    base = f"http://{addr}/"
    async def request(path, data=None):
        async with session.request("POST" if data else "GET", base+path, data=data,
                                   allow_redirects=False,headers={"Referer":base}) as response:
            if response.status in (401,403):
                raise SwitchError("tp_auth")
            if response.status!=200:
                raise SwitchError("tp_connection")
            body=bytearray()
            async for chunk in response.content.iter_chunked(16384):
                body.extend(chunk)
                if len(body)>524288:
                    raise SwitchError("tp_format")
            return body.decode("latin-1")
    try:
        async with asyncio.timeout(15), aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as session:
            login = await request("logon.cgi",dict(username=settings["username"],password=settings["password"],logon="Login"))
            code = re.search(r"logonInfo\s*=\s*(?:new\s+Array\s*\(|\[)\s*([0-9]+)",login)
            if code and code[1]!="0":
                raise SwitchError("tp_busy" if code[1] in ("3","4") else "tp_auth")
            info = await request("SystemInfoRpm.htm")
            if not re.search(r"\bTL-SG1024DE\b",info,re.I):
                raise SwitchError("tp_format")
            return parse_ports(await request("PortStatisticsRpm.htm"))
    except (TimeoutError,aiohttp.ClientError,OSError):
        raise SwitchError("tp_connection") from None


class Ports:
    def __init__(self, settings):
        self.settings=settings
        self.snapshot={"ports":[],"events":[],"error":"waiting"}
        self.lock=asyncio.Lock()

    async def refresh(self, now=None):
        if self.lock.locked() or self.snapshot.get("error") in ("tp_auth","tp_format","tp_http","tp_host"):
            return
        async with self.lock:
            try:
                rows=await read_ports(self.settings)
            except SwitchError as err:
                self.snapshot={**self.snapshot,"error":str(err)}
                return
            stamp=datetime.now(timezone.utc).isoformat()
            events=list(self.snapshot["events"])
            for old,new in zip(self.snapshot["ports"],rows):
                if old["speed"] is not None and new["speed"] is not None and old["speed"]!=new["speed"]:
                    events.insert(0,dict(port=new["port"],speed=new["speed"],time=stamp))
                if all(new[k]>=old[k] for k in ("tx_bad","rx_bad","tx","rx")):
                    new["errors_delta"]=sum(new[k]-old[k] for k in ("rx_bad","tx_bad"))
            self.snapshot={"time":stamp,"ports":rows,"events":events[:40],"error":None}
