"""TL-SG1024DE monitoring and opt-in restart. No JavaScript execution or redirects."""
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


def system_info(page):
    values = {}
    for key, source in (("hardware","hardwareStr"), ("firmware","firmwareStr"), ("mac","macStr")):
        match = re.search(r"""\b""" + source + r"""\b["']?\s*[:=]\s*["']([^"'<>\r\n]{1,96})["']""", page)
        if match:
            values[key] = match[1].strip()
    return values


class PortHistory:
    """UTC hour -> port -> [received packets, sent packets, measured seconds]."""
    def __init__(self, host, store=None):
        self.host = host
        self.store = store
        self.hours = {}
        self.saved_block = None
        self.mac = None

    async def load(self):
        data = await self.store.async_load() or {}
        if data.get("host") == self.host:
            self.hours = data.get("hours", {})
            self.mac = data.get("mac")

    def dump(self):
        return dict(host=self.host, hours=self.hours, mac=self.mac)

    def update(self, rows, timestamp, mac=None):
        if mac and self.mac and mac != self.mac:
            self.hours.clear()
        self.mac = mac or self.mac
        hour = int(timestamp//3600)
        self.hours = {k:v for k,v in self.hours.items() if hour-720 < int(k) <= hour}
        for row in rows:
            if "sample" not in row:
                continue
            rx,tx,seconds = row["sample"]
            # Split the interval at UTC hour boundaries, retaining exact totals.
            current = min(seconds, max(0, timestamp-hour*3600))
            parts = [round(rx*current/seconds),round(tx*current/seconds),current]
            for bucket,delta in ((hour,parts),(hour-1,[rx-parts[0],tx-parts[1],seconds-current])):
                if delta[2] <= 0:
                    continue
                values = self.hours.setdefault(str(bucket),{}).setdefault(str(row["port"]),[0,0,0])
                for i,n in enumerate(delta):
                    values[i] += n
        if self.store and self.saved_block != int(timestamp//300):
            self.saved_block = int(timestamp//300)
            self.store.async_delay_save(self.dump, 10)

    def report(self, timestamp):
        hour = int(timestamp//3600)
        result = {}
        for span,step in ((24,1),(168,24),(720,24)):
            series = {}
            for key,rows in self.hours.items():
                age = hour-int(key)
                if not 0 <= age < span:
                    continue
                for port,values in rows.items():
                    if port not in series:
                        series[port] = [[0,0,0] for _ in range(span//step)]
                    point = series[port][-1-age//step]
                    for i,value in enumerate(values):
                        point[i] += value
            result[str(span)] = series
        return dict(hour=hour, series=result)


class SwitchSession:
    """Share only this entry's cookies. Yield to a browser after session loss."""
    def __init__(self):
        self.jar = None
        self.active = False
        self.resume = 0
        self.info = {}
        self.reason = None

    def pause(self, seconds=300):
        self.jar = None
        self.active = False
        self.resume = monotonic()+seconds

    async def read(self, settings, measure=None, *, reboot=False):
        if monotonic() < self.resume:
            raise SwitchError("tp_busy")
        try:
            result = await read_ports(settings, measure, state=self, reboot=reboot)
            self.reason = None
            return result
        except SwitchError as exc:
            reason = str(exc)
            if reason in ("tp_busy","tp_redirect","tp_login_page","tp_unexpected") or (self.active and reason == "tp_auth"):
                # Retry only on the next scheduled read. Never replay a command.
                short = self.active and not self.reason and reason != "tp_busy" and not reboot
                self.reason = reason
                self.pause(45 if short else 300)
                raise SwitchError("tp_busy") from None
            raise


async def read_ports(settings, measure=None, *, state=None, reboot=False):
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
            if state and state.active and 300 <= response.status < 400:
                raise SwitchError("tp_redirect")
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
        jar = state.jar if state is not None else None
        if jar is None:
            jar = aiohttp.CookieJar(unsafe=True)
            if state is not None:
                state.jar = jar
        async with asyncio.timeout(32 if measure else 15), aiohttp.ClientSession(cookie_jar=jar) as session:
            if not state or not state.active:
                login = await request("logon.cgi",dict(username=settings["username"],password=settings["password"],logon="Login"))
                code = re.search(r"logonInfo\s*=\s*(?:new\s+Array\s*\(|\[)\s*([0-9]+)",login)
                if code and code[1]!="0":
                    raise SwitchError("tp_busy" if code[1] in ("3","4") else "tp_auth")
            info = await request("SystemInfoRpm.htm")
            if not re.search(r"\bTL-SG1024DE\b",info,re.I):
                if state and state.active:
                    raise SwitchError("tp_login_page" if re.search(r"logonInfo|logon\.cgi",info,re.I) else "tp_unexpected")
                raise SwitchError("tp_format")
            details = system_info(info)
            if reboot:
                if (not state or settings.get("allow_reboot") is not True
                        or not details.get("mac") or details["mac"] != state.info.get("mac")):
                    raise SwitchError("tp_identity")
                state.pause(90)
                response = await request("reboot.cgi", {"reboot_op":"reboot","save_op":"false"})
                if re.search(r"logonInfo|logon\.cgi",response,re.I):
                    raise SwitchError("tp_busy")
                return None
            if state:
                state.active = True
                state.info = details
            async def fetch():
                page = await request("PortStatisticsRpm.htm")
                if re.search(r"logonInfo|logon\.cgi",page,re.I) and "pkts" not in page:
                    raise SwitchError("tp_login_page")
                return parse_ports(page)
            return await measure(fetch) if measure else await fetch()
    except (TimeoutError,aiohttp.ClientError,OSError):
        raise SwitchError("tp_connection") from None


class Ports:
    def __init__(self, settings, clients=lambda: None, traffic=lambda: None):
        self.session = SwitchSession()
        self.history = PortHistory(settings.get("host"))
        self.notify = lambda port,message: None
        self.listeners = set()
        self.speeds = {}
        self.stopped = False
        self.traffic = traffic
        self.match = TrafficMatch()
        self.clients = clients
        self.discovery = PortDiscovery()
        self.settings=settings
        self.snapshot={"ports":[],"events":[],"error":"waiting"}
        self.last_sample=None
        self.lock=asyncio.Lock()

    def publish(self):
        for callback in tuple(self.listeners):
            callback()

    async def restart(self):
        if (self.lock.locked() or self.stopped or self.snapshot.get("error")
                or self.settings.get("allow_reboot") is not True):
            raise SwitchError("tp_busy")
        async with self.lock:
            await self.session.read(self.settings,reboot=True)
            self.snapshot = {**self.snapshot, "error":"tp_restart"}
            self.last_sample = None
            self.publish()

    async def refresh(self, now=None):
        if self.stopped or self.lock.locked() or self.snapshot.get("error") in ("tp_auth","tp_format","tp_http","tp_host"):
            return
        async with self.lock:
            try:
                rows=await self.session.read(self.settings)
                if self.stopped:
                    return
            except SwitchError as err:
                self.match = TrafficMatch()
                self.discovery = PortDiscovery()
                self.last_sample=None
                busy = str(err) == "tp_busy"
                wait = max(0, self.session.resume - monotonic()) if busy else 0
                self.snapshot={**self.snapshot,"error":str(err),
                               "pause_reason":self.session.reason if busy else None,
                               "retry_after":datetime.now(timezone.utc).timestamp()+wait if wait else None}
                self.publish()
                return
            if (self.history.mac and self.session.info.get("mac")
                    and self.session.info["mac"] != self.history.mac):
                self.last_sample = None
                self.speeds.clear()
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
                    rx,tx = new["rx"]-old["rx"],new["tx"]-old["tx"]
                    if max(rx,tx) <= elapsed*new["speed"]*1e6/(64*8):
                        new.update(rx_pps=rx/elapsed,tx_pps=tx/elapsed,pps=(rx+tx)/elapsed,
                                   sample=[rx,tx,elapsed])
                if all(new[k]>=old[k] for k in ("tx_bad","rx_bad","tx","rx")):
                    new["errors_delta"]=sum(new[k]-old[k] for k in ("rx_bad","tx_bad"))
            info = self.session.info
            for row in rows:
                number, speed = row["port"], row["speed"]
                previous = self.speeds.get(number)
                issues = []
                if speed:
                    if previous and speed < previous:
                        issues.append(f"A kapcsolat {previous} Mbit/s-ról {speed} Mbit/s-ra lassult.")
                    self.speeds[number] = speed
                if elapsed and elapsed <= 180 and row.get("errors_delta"):
                    issues.append(f'Új hibás csomagok száma {row["errors_delta"]}.')
                if issues and self.settings.get("port_alerts", True):
                    self.notify(number, " ".join(issues))
            instant = datetime.fromisoformat(stamp).timestamp()
            self.history.update(rows,instant,info.get("mac"))
            self.snapshot=dict(time=stamp, ports=rows, events=events[:40], error=None,
                               system=info, average_bytes=self.settings.get("average_bytes",750),
                               can_restart=bool(self.settings.get("allow_reboot") and info.get("mac")),
                               alerts=self.settings.get("port_alerts",True))
            self.publish()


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
