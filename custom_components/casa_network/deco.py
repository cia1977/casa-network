"""One local Deco, read-only. SDK calls run on the HA executor."""
import asyncio
from contextlib import suppress
from hashlib import sha256
from hmac import compare_digest
from http.client import HTTPSConnection
from http.cookies import SimpleCookie
from ipaddress import IPv4Address, IPv4Network
import json
import re
import ssl
from time import monotonic
from urllib.parse import urlsplit


class DecoFailure(Exception):
    pass


def address(host):
    try:
        ip = IPv4Address(host)
    except ValueError:
        raise DecoFailure("tp_host") from None
    if not any(ip in IPv4Network(n) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")):
        raise DecoFailure("tp_host")
    return str(ip)


def connect(host):
    # The leaf certificate is verified by its separately confirmed fingerprint before HTTP.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    conn = HTTPSConnection(address(host),443,timeout=6,context=context)
    try:
        conn.connect()
        conn.auto_open = False
        return conn, sha256(conn.sock.getpeercert(binary_form=True)).hexdigest()
    except Exception:
        conn.close()
        raise DecoFailure("deco_connect") from None


def fingerprint(host):
    conn, pin = connect(host)
    conn.close()
    return pin


class PinnedTransport:
    """Replace SDK default HTTP transport. Never follow redirects or log session URLs."""
    def __init__(self, host, pin):
        self.host, self.pin, self.cookie = address(host), pin, ""

    def post_json(self, url, body):
        return self.post_form(url, json.dumps(body))

    def post_form(self, url, body):
        dest = urlsplit(url)
        if dest.scheme!="https" or dest.netloc!=self.host or not dest.path.startswith("/cgi-bin/luci/"):
            raise DecoFailure("deco_connect")
        conn, actual = connect(self.host)
        try:
            if not compare_digest(self.pin, actual):
                raise DecoFailure("deco_pin")
            headers = {"Content-Type":"application/json"}
            if self.cookie:
                headers["Cookie"] = self.cookie
            conn.request("POST",dest.path+"?"+dest.query,body.encode(),headers)
            res = conn.getresponse()
            if res.status in (401,403):
                raise DecoFailure("deco_auth")
            if res.status != 200:
                raise DecoFailure("deco_connect")
            for value in res.headers.get_all("Set-Cookie",[]):
                cookie = SimpleCookie(value)
                if "sysauth" in cookie:
                    self.cookie = cookie["sysauth"].OutputString(attrs=[])
            raw = res.read(2097153)
            if len(raw)>2097152:
                raise DecoFailure("deco_format")
            return json.loads(raw)
        finally:
            conn.close()


def mac(value):
    clean = str(value).upper().replace("-",":")
    if re.fullmatch(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}",clean) and clean!="00:00:00:00:00:00":
        return clean
    return None


def snapshot(host, nodes, rows):
    if len(nodes)!=1 or not mac(nodes[0].mac):
        raise DecoFailure("deco_model")
    unit = nodes[0]
    members = {}
    for c in rows:
        key = mac(c.mac)
        if not c.online or not key or key==mac(unit.mac):
            continue
        band = {"band2_4":"Wi-Fi 2,4 GHz","band5":"Wi-Fi 5 GHz","band6":"Wi-Fi 6 GHz",
                "wired":"LAN"}.get(c.connection_type)
        if not band:
            continue
        try:
            ip = str(IPv4Address(c.ip))
        except ValueError:
            ip = ""
        item = members[key] = dict(ip=ip, name=c.name[:64], band=band)
        for attribute in ("down_speed","up_speed"):
            rate = getattr(c,attribute,None)
            if type(rate) in (int,float) and 0 <= rate < 1e9:
                item[attribute] = rate
        interface = getattr(c,"interface","")
        if interface in ("main","guest","iot"):
            item["interface"] = interface
    result=dict(mac=mac(unit.mac), ip=host, model=unit.device_model[:40], members=members)
    signal=getattr(unit,"signal_level",None)
    for attr,label in (("band2_4","2,4 GHz"),("band5","5 GHz")):
        level=str(getattr(signal,attr,""))
        if level in ("1","2","3","4","5"):
            result.setdefault("signals",{})[label]=int(level)
    return result


def wireless_flags(raw):
    # The SDK defaults missing booleans to False. Only trust explicit flags.
    flags={}
    if not isinstance(raw,dict):
        return flags
    for band,label in (("band2_4","2,4 GHz"),("band5_1","5 GHz"),("band5_2","5 GHz II")):
        data=raw.get(band)
        if not isinstance(data,dict):
            continue
        for key,name in (("host","Fő"),("guest","Vendég")):
            item=data.get(key)
            if isinstance(item,dict) and str(item.get("enable")).lower() in ("true","false","1","0","on","off"):
                flags[name+" · "+label]=str(item["enable"]).lower() in ("1","true","on")
    return flags


class Deco:
    def __init__(self, settings):
        self.settings = settings
        self.client = None
        self.lock = asyncio.Lock()
        self.data = {"error":"waiting"}
        self.stopped = False
        self.last = 0
        self.next_wifi = 0
        self.flags = {}

    def read(self):
        try:
            from tplink_deco_api import DecoClient
            from tplink_deco_api.exceptions import AuthenticationError, ApiError
        except ImportError:
            raise DecoFailure("deco_sdk") from None
        host = address(self.settings["host"])
        try:
            if self.client is None:
                sdk = DecoClient(host,"admin",self.settings["password"],timeout=6)
                sdk._transport = PinnedTransport(host,self.settings["pin"])
                sdk.login()
                self.client = sdk
            nodes = self.client.get_device_list()
            if len(nodes)!=1:
                raise DecoFailure("deco_model")
            result=snapshot(host,nodes,self.client.get_client_list())
            if monotonic()>=self.next_wifi:
                self.next_wifi=monotonic()+300
                try:
                    self.flags=wireless_flags(self.client.request("admin/wireless","wlan",{"operation":"read"}))
                except DecoFailure as err:
                    if str(err)=="deco_pin":
                        raise
                    self.flags={}
                except Exception:
                    self.flags={}
            if self.flags:
                result["wifi"]=self.flags
            return result
        except DecoFailure:
            raise
        except AuthenticationError:
            raise DecoFailure("deco_auth") from None
        except ApiError:
            raise DecoFailure("deco_api") from None
        except OSError:
            raise DecoFailure("deco_connect") from None
        except Exception:
            raise DecoFailure("deco_format") from None

    async def refresh(self,hass):
        if self.stopped or self.lock.locked():
            return
        async with self.lock:
            try:
                self.data = await hass.async_add_executor_job(self.read)
                self.last = monotonic()
            except DecoFailure as err:
                self.data = {"error":str(err)}
                # A session lost to the mobile app must not cause repeated logins.
                self.stopped = str(err)!="deco_connect" or self.client is None

    async def close(self,hass):
        self.stopped = True
        async with self.lock:
            if self.client:
                with suppress(Exception):
                    await hass.async_add_executor_job(self.client.logout)
                self.client = None
