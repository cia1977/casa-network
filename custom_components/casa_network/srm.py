"""Small SRM 1.3 HTTPS client. Only login, read-only get calls and logout."""
import asyncio
from time import monotonic, time
from collections import deque
import ipaddress
import math
import re
from contextlib import suppress
from secrets import token_hex

import aiohttp

READS = {
    "wan": ("SYNO.Core.Network.Router.ConnectionStatus", 1),
    "stats": ("SYNO.Core.System.Utilization", 1),
    "devices": ("SYNO.Core.Network.NSM.Device", 5),
    "ports": ("SYNO.Mesh.Network.EthPortInfo", 1),
    "external": ("SYNO.Core.Security.Firewall.AllowSrmFromWan", 1),
}
PORTS = {"wp1": "wanport", **{f"lp{i}": f"lan{i}" for i in range(1, 5)}}
LOCAL = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
CGNAT = ipaddress.ip_network("100.64.0.0/10")


class Failure(Exception):
    """Only stable error keys, never response bodies or credentials."""


def number(v):
    return type(v) in (float, int) and math.isfinite(v) and v >= 0


def wired_clients(payload, *, inventory=False, seen=None):
    """Only expose the fields needed for manual switch assignments."""
    rows = (payload.get("devices") or {}).get("devices")
    if not isinstance(rows, list):
        return None
    clients = {}
    for row in rows:
        if not isinstance(row, dict) or type(row.get("is_online")) is not bool:
            continue
        if not inventory and (row.get("connection") != "ethernet" or not row["is_online"]):
            continue
        mac = str(row.get("mac") or row.get("mac_address") or "").upper().replace("-", ":")
        if not re.fullmatch(r"(?:[A-F0-9]{2}:){5}[A-F0-9]{2}", mac) or mac == "00:00:00:00:00:00":
            continue
        name = row.get("name") or row.get("hostname") or row.get("host_name")
        addr = row.get("ip") or row.get("ip_addr") or row.get("ip_address") or row.get("ipv4")
        try:
            ip = ipaddress.IPv4Address(str(addr))
        except ValueError:
            ip = None
        clients[mac] = dict(mac=mac, name=name[:64] if isinstance(name, str) else "",
                            ip=str(ip) if ip and not ip.is_unspecified else "")
        if inventory:
            def label(value):
                return value.strip()[:64] if isinstance(value, str) else ""
            link = row.get("connection")
            link = link if link in ("ethernet","wifi") else "other"
            vendor = label(row.get("vendor") or row.get("manufacturer") or row.get("brand"))
            last = row.get("last_seen") or row.get("last_online")
            if type(last) not in (int,float) or not 946684800 <= last <= time():
                last = None
            if row["is_online"] and seen is not None:
                seen[mac] = int(time())
            clients[mac].update(online=row["is_online"], link=link, vendor=vendor,
                                band=label(row.get("band")) if link=="wifi" else "",
                                seen=max((seen or {}).get(mac,0),last or 0) or None)
    return sorted(clients.values(), key=lambda c: (c["name"].casefold(), c["mac"]))


def parse(payload):
    result = {}
    wan = payload.get("wan", {}).get("ipv4") or {}
    if wan.get("conn_status") in ("normal", "disconnected", "disconnect", "connecting", "down", "error"):
        result["online"] = wan["conn_status"] == "normal"
    with suppress(ValueError):
        ip = ipaddress.IPv4Address(wan.get("ip"))
        if ip.is_global or any(ip in net for net in LOCAL + (CGNAT,)):
            result["nat"] = not ip.is_global
    stats = payload.get("stats", {})
    cpu = stats.get("cpu") or {}
    parts = [cpu.get(k + "_load") for k in ("user", "system", "other")]
    if all(map(number, parts)):
        result["rcpu"] = sum(parts)
    ram = (stats.get("memory") or {}).get("real_usage")
    if number(ram):
        result["rram"] = ram
    for interface in stats.get("network") or []:
        if interface.get("device") == "total":
            for key in ("rx", "tx"):
                if number(interface.get(key)):
                    result[key] = round(interface[key] / 125000, 6)
    devices = payload.get("devices", {}).get("devices")
    if isinstance(devices, list) and all(isinstance(d.get("is_online"), bool) for d in devices):
        active = [d for d in devices if d["is_online"] and d.get("mesh_node_id", 0) in (0, "0", None)]
        result["clients"] = len(active)
        result["wired"] = sum(d.get("connection") == "ethernet" for d in active)
        wifi = [str(d.get("band", "")).upper() for d in active if d.get("connection") == "wifi"]
        result["wifi24"] = sum(b.startswith("2.4G") for b in wifi)
        result["wifi5"] = sum(b.startswith("5G") for b in wifi)
    for node in payload.get("ports", {}).get("nodes") or []:
        if node.get("node_id") not in (0, "0"):
            continue
        for port in node.get("eth_port_info") or []:
            key = PORTS.get(port.get("port"))
            if key and isinstance(port.get("has_link"), bool):
                result[key] = port["has_link"]
                if result[key] and number(port.get("link_speed")):
                    result[key + "_speed"] = port["link_speed"]
    exposed = payload.get("external", {}).get("enable")
    if isinstance(exposed, bool):
        result["external"] = exposed
    return result


class Router:
    def __init__(self, cfg):
        try:
            ip = ipaddress.IPv4Address(cfg["host"])
        except ValueError:
            raise Failure("address") from None
        name = cfg["certificate"].strip().lower()
        if not any(ip in n for n in LOCAL) or not re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,251}[a-z0-9]", name):
            raise Failure("address")
        if type(cfg["port"]) is not int or not 1 <= cfg["port"] <= 65535:
            raise Failure("address")
        self.identity = {"ip":str(ip), "model":""}
        self.base = f"https://{ip}:{cfg['port']}/webapi/"
        self.name = name
        self.user = cfg["username"]
        self.password = cfg["password"]
        self.auth = dict(api="SYNO.API.Auth", version="3", session="CasaNetwork"+token_hex(4))
        self.sid = None
        self.blocked = None
        self.inventory = None
        self.seen = {}
        self.track_packets = False
        self.packet_status = "starting"
        self.packet_samples = deque(maxlen=6)

    async def post(self, http, path, **fields):
        async with http.post(self.base + path, data=fields, ssl=True,
                                server_hostname=self.name, allow_redirects=False,
                                timeout=aiohttp.ClientTimeout(total=7)) as response:
            if response.status != 200:
                raise Failure("cannot_connect")
            body = await response.json(content_type=None)
            if not isinstance(body, dict) or type(body.get("success")) is not bool:
                raise Failure("response")
            return body

    async def read_packets(self, session):
        # Optional SRM live counters. Retain no application/protocol details.
        async with asyncio.timeout(3):
            msg = await self.post(session, "entry.cgi", api="SYNO.Core.NGFW.Traffic",
                                  version="1", method="get", mode="net_l7",
                                  interval="live", _sid=self.sid)
        if not msg["success"]:
            self.packet_status = "rejected"
            return
        rows = msg.get("data")
        if isinstance(rows, dict):
            rows = rows.get("devices")
        if not isinstance(rows, list):
            self.packet_status = "format"
            return
        allowed = {c["mac"] for c in self.wired}
        values = {}
        self.packet_status = "empty" if not rows else "unmatched"
        for row in rows:
            if not isinstance(row, dict):
                continue
            mac = str(row.get("deviceID") or row.get("mac") or "").upper().replace("-",":")
            if re.fullmatch("[0-9A-F]{12}",mac):
                mac = ":".join(mac[i:i+2] for i in range(0,12,2))
            if mac not in allowed:
                continue
            self.packet_status = "fields"
            pair = row.get("download_packets"), row.get("upload_packets")
            pair = tuple(int(n) if isinstance(n,str) and re.fullmatch("[0-9]{1,16}",n) else n for n in pair)
            if all(type(n) in (float,int) and 0 <= n < 2**53 for n in pair):
                values[mac] = pair
        if values:
            self.packet_status = "ok"
            self.packet_samples.append((monotonic(),values))

    def take_packets(self):
        recent = [v for t,v in self.packet_samples if monotonic()-t <= 150]
        self.packet_samples.clear()
        if not recent:
            return {}
        # A quiet client may be absent from an individual live sample.
        result = {}
        for mac in set().union(*recent):
            pairs = [sample[mac] for sample in recent if mac in sample]
            result[mac] = tuple(sum(axis)/len(pairs) for axis in zip(*pairs))
        return result

    async def sample(self):
        if self.blocked:
            raise Failure(self.blocked)
        try:
            start = monotonic()
            async with asyncio.timeout(25), aiohttp.ClientSession(cookie_jar=aiohttp.DummyCookieJar()) as session:
                for attempt in range(2):
                    if not self.sid:
                        reply = await self.post(session, "auth.cgi", **self.auth, method="login",
                                                account=self.user, passwd=self.password, format="sid")
                        if not reply["success"]:
                            code = (reply.get("error") or {}).get("code")
                            self.blocked = "otp" if code in (403, 404, 406) else "invalid_auth"
                            raise Failure(self.blocked)
                        sid = reply["data"]["sid"]
                        if not isinstance(sid, str) or not sid:
                            raise Failure("response")
                        self.sid = sid
                    parts = {}
                    for key, (api, version) in READS.items():
                        msg = await self.post(session, "entry.cgi", api=api, version=str(version),
                                              method="get", _sid=self.sid)
                        if not msg["success"] and (msg.get("error") or {}).get("code") in (106, 107, 119):
                            self.sid = None
                            break
                        if msg["success"] and isinstance(msg.get("data"), dict):
                            parts[key] = msg["data"]
                    else:
                        data = parse(parts)
                        if not data:
                            raise Failure("no_data")
                        for node in parts.get("ports",{}).get("nodes") or []:
                            if node.get("node_id") not in (0,"0"):
                                continue
                            model = node.get("model") or node.get("model_name")
                            if isinstance(model,str) and re.fullmatch(r"[A-Za-z0-9 ._+-]{1,32}",model):
                                self.identity["model"] = model.strip()
                        self.wired = wired_clients(parts)
                        self.inventory = wired_clients(parts, inventory=True, seen=self.seen)
                        if len(self.seen) > 2048:
                            self.seen = dict(sorted(self.seen.items(),key=lambda x:x[1])[-1024:])
                        self.packet_status = "no_clients" if not self.wired else "timeout"
                        if self.track_packets and self.wired and monotonic()-start < 21:
                            self.packet_status = "connection"
                            try:
                                await self.read_packets(session)
                            except TimeoutError:
                                self.packet_status = "timeout"
                            except (Failure, aiohttp.ClientError, ValueError, TypeError):
                                self.packet_status = "connection"
                        return data
                raise Failure("session")
        except aiohttp.ClientSSLError:
            raise Failure("certificate") from None
        except (aiohttp.ClientError, TimeoutError, OSError):
            raise Failure("cannot_connect") from None
        except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
            raise Failure("response") from None

    async def close(self):
        if self.sid:
            sid, self.sid = self.sid, None
            with suppress(Exception):
                async with aiohttp.ClientSession(cookie_jar=aiohttp.DummyCookieJar()) as session:
                    await self.post(session, "auth.cgi", **self.auth, method="logout", _sid=sid)
