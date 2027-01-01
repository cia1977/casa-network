"""Read-only TL-SG1024DE port counters. No JavaScript execution or redirects."""
import asyncio
from time import monotonic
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


async def read_ports(settings, measure=None):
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
        async with asyncio.timeout(32 if measure else 15), aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as session:
            login = await request("logon.cgi",dict(username=settings["username"],password=settings["password"],logon="Login"))
            code = re.search(r"logonInfo\s*=\s*(?:new\s+Array\s*\(|\[)\s*([0-9]+)",login)
            if code and code[1]!="0":
                raise SwitchError("tp_busy" if code[1] in ("3","4") else "tp_auth")
            info = await request("SystemInfoRpm.htm")
            if not re.search(r"\bTL-SG1024DE\b",info,re.I):
                raise SwitchError("tp_format")
            async def fetch():
                return parse_ports(await request("PortStatisticsRpm.htm"))
            return await measure(fetch) if measure else await fetch()
    except (TimeoutError,aiohttp.ClientError,OSError):
        raise SwitchError("tp_connection") from None


class Ports:
    def __init__(self, settings, clients=lambda: None, traffic=lambda: None):
        self.traffic = traffic
        self.match = TrafficMatch()
        self.clients = clients
        self.discovery = PortDiscovery()
        self.settings=settings
        self.snapshot={"ports":[],"events":[],"error":"waiting"}
        self.last_sample=None
        self.lock=asyncio.Lock()

    async def refresh(self, now=None):
        if self.lock.locked() or self.snapshot.get("error") in ("tp_auth","tp_format","tp_http","tp_host"):
            return
        async with self.lock:
            try:
                rows=await read_ports(self.settings)
            except SwitchError as err:
                self.match = TrafficMatch()
                self.discovery = PortDiscovery()
                self.last_sample=None
                self.snapshot={**self.snapshot,"error":str(err)}
                return
            clients = self.clients()
            self.discovery.observe(rows, clients, monotonic())
            self.match.observe(rows, self.traffic() if clients else None, monotonic())
            stamp=datetime.now(timezone.utc).isoformat()
            current=monotonic()
            elapsed=current-self.last_sample if self.last_sample is not None else 0
            self.last_sample=current
            events=list(self.snapshot["events"])
            for old,new in zip(self.snapshot["ports"],rows):
                if old["speed"] is not None and new["speed"] is not None and old["speed"]!=new["speed"]:
                    events.insert(0,dict(port=new["port"],speed=new["speed"],time=stamp))
                if (0 < elapsed <= 180 and old["enabled"] and new["enabled"]
                        and new["speed"] and old["speed"]==new["speed"]
                        and new["tx"]>=old["tx"] and new["rx"]>=old["rx"]):
                    new["pps"]=sum(new[k]-old[k] for k in ("tx","rx"))/elapsed
                if all(new[k]>=old[k] for k in ("tx_bad","rx_bad","tx","rx")):
                    new["errors_delta"]=sum(new[k]-old[k] for k in ("rx_bad","tx_bad"))
            self.snapshot={"time":stamp,"ports":rows,"events":events[:40],"error":None}


class PortDiscovery:
    """Compare successful samples only. A link event is never proof of identity."""

    def __init__(self):
        self.previous = None
        self.pending = {}
        self.matches = {}

    def observe(self, rows, clients, now):
        if clients is None or any(p["speed"] is None for p in rows):
            self.__init__()
            return
        ports = {p["port"]: p["rx"] for p in rows if p["enabled"] and p["speed"]}
        devices = {c["mac"] for c in clients}
        previous = self.previous
        if previous is None or now - previous[2] > 180:
            self.pending.clear()
            self.matches.clear()
            self.previous = ports, devices, now, {p["port"]: p["rx"] for p in rows}
            return
        old, before, _, counters = previous
        self.previous = ports, devices, now, {p["port"]: p["rx"] for p in rows}
        for port, (mac, start) in list(self.matches.items()):
            if (port not in ports or mac not in devices or now-start > 3600
                    or ports[port] < old[port]):
                del self.matches[port]
        # Multiple arrivals or departures in the same window cannot be resolved.
        if old.keys() - ports.keys() or before - devices or any(
                ports[p] < old[p] for p in ports.keys() & old.keys()):
            self.pending.clear()
            return
        for key, (_, start) in list(self.pending.items()):
            if now - start > 240:
                del self.pending[key]
        for key, new in (("port", ports.keys()-old.keys()), ("mac", devices-before)):
            if new:
                self.pending[key] = (next(iter(new)) if len(new)==1 and key not in self.pending else None, now)
        if not {"port","mac"} <= self.pending.keys():
            return
        port, _ = self.pending["port"]
        mac, _ = self.pending["mac"]
        if port and mac and ports[port] > counters.get(port, 0):
            self.matches[port] = (mac, now)
            self.pending.clear()

    def suggestions(self, clients, now):
        if clients is None or not self.previous or now-self.previous[2] > 180:
            return []
        active = {c["mac"] for c in clients}
        return [dict(port=p, mac=mac) for p,(mac,start) in self.matches.items()
                if mac in active and now-start <= 3600]


class TrafficMatch:
    """Compare directional packet-rate changes, never infer from a single spike."""
    minimum = 12
    window = 16

    def __init__(self):
        self.samples = []
        self.previous = None
        self.state = "starting"
        self.details = {}
        self.results = []

    def observe(self, rows, packets, now):
        self.results = []
        self.details = {}
        ports = {r["port"]: (r["tx"], r["rx"]) for r in rows if r["speed"] and r["enabled"]}
        previous = self.previous
        self.previous = (ports, now)
        self.state = "collecting" if packets else "missing"
        if not previous or not 40 <= now - previous[1] <= 180:
            self.samples.clear()
            return
        old, stamp = previous
        rates = {}
        for port in old.keys() & ports.keys():
            delta = [v-u for u,v in zip(old[port],ports[port])]
            if min(delta) >= 0:
                rates[port] = tuple(x/(now-stamp) for x in delta)
        self.samples = (self.samples + [(rates, packets or {})])[-self.window:]
        if not packets or len(self.samples) < self.minimum:
            return
        self.state = "ready"
        # Require a continuous link and valid deltas even across missing SRM rows.
        scores = {}
        for mac in set().union(*(d.keys() for _,d in self.samples)):
            indices = [i for i,(_,d) in enumerate(self.samples) if mac in d][-self.minimum:]
            detail = self.details[mac] = dict(count=len(indices), status="partial")
            if len(indices) < self.minimum or indices[-1] < len(self.samples)-2:
                if len(indices) == self.minimum:
                    detail["status"] = "stale"
                continue
            stable = set.intersection(*(set(p) for p,_ in self.samples[indices[0]:]))
            if not stable:
                detail["status"] = "ports"
                continue
            series = [[self.samples[i][1][mac][axis] for i in indices] for axis in (0,1)]
            if any(self.correlation(y,y) < .90 for y in series):
                detail["status"] = "quiet"
                continue
            detail["status"] = "weak"
            for port in stable:
                scores[port,mac] = min(self.correlation(
                    [self.samples[i][0][port][axis] for i in indices], y
                ) for axis,y in enumerate(series))
        for (port,mac), score in scores.items():
            if score < .90:
                continue
            if any(other > score-.12 for (p,m),other in scores.items()
                   if (p==port) != (m==mac)):
                self.details[mac]["status"] = "ambiguous"
                continue
            self.details[mac]["status"] = "match"
            self.results.append(dict(port=port, mac=mac, reason="traffic"))

    @staticmethod
    def correlation(a,b):
        if min(max(a),max(b)) < 3:
            return 0
        # The match must survive removal of any single interval.
        lowest = 1
        for skip in range(len(a)):
            x,y = a[:skip]+a[skip+1:], b[:skip]+b[skip+1:]
            u,v = sum(x)/len(x),sum(y)/len(y)
            xx,yy = sum((z-u)**2 for z in x),sum((z-v)**2 for z in y)
            if min(xx,yy) <= 0 or xx < len(x)*(.15*u)**2 or yy < len(y)*(.15*v)**2:
                return 0
            lowest = min(lowest,sum((r-u)*(s-v) for r,s in zip(x,y))/(xx*yy)**.5)
            if lowest < .75:
                return 0
        return lowest

    def combine(self, links, clients, now):
        if not clients or not self.previous or now-self.previous[1]>180:
            return links
        active = {c["mac"] for c in clients}
        return links + [r for r in self.results if r["mac"] in active and
                        not any(l["port"]==r["port"] or l["mac"]==r["mac"] for l in links)]
