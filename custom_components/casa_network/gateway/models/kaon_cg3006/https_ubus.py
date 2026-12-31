"""Opt-in CG3006 HTTPS JSON-RPC telemetry. Explicit primary Wi-Fi toggles only."""
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
import gzip
import io
import json
import zlib
import re
import time

from .api import MutationUncertain, KaonClient, KaonError, AuthenticationError, FormUnavailable, _safe_failure
from .transport import MAX_BODY, TransportError, tls_socket

_READS = {
    ("system","board"), ("system","info"), ("modem","get_info"),
    ("modem","get_status"), ("modem","get_startup"),
    ("modem","get_downstream"), ("modem","get_upstream"),
    ("network.interface.wan","status"), ("network.interface","dump"),
    ("network.device","status"), ("webdevice.dhcp","get_devices"),
}
_ANON = "0"*32
_READY = ("kaonsessionhelper", "ready")
_LOGIN = ("kaonsessionhelper", "login")


def failure(detail, kind=KaonError):
    err = kind("CG3006 HTTPS request failed")
    err.cg_detail = detail
    return err


def _decode(raw, identifier, stage):
    """Report only a fixed stage and cause. Never retain response text in errors."""
    def invalid(reason):
        return failure(f"cg_{stage}_{reason}")

    if len(raw) > MAX_BODY:
        raise invalid("large")
    if raw.startswith(b"\x1f\x8b"):
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                raw = stream.read(MAX_BODY + 1)
        except (OSError, EOFError, zlib.error):
            raise invalid("gzip") from None
        if len(raw) > MAX_BODY:
            raise invalid("large")
    raw = raw.strip().removeprefix(b"\xef\xbb\xbf").strip()
    if not raw:
        raise invalid("empty")
    if raw.startswith(b"<"):
        raise invalid("html")
    try:
        reply = json.loads(raw)
    except (ValueError, RecursionError):
        raise invalid("syntax") from None
    if isinstance(reply, list) and len(reply) == 1:
        reply = reply[0]
    if not isinstance(reply, dict) or not ("result" in reply or "error" in reply):
        raise invalid("shape")
    # One request at a time. Accept a decimal string echo but never a different ID.
    echo = reply.get("id")
    if type(echo) not in (int, str) or str(echo) != str(identifier):
        raise invalid("id")
    if reply.get("jsonrpc", "2.0") != "2.0":
        raise invalid("version")
    return reply


class PinnedConnection(HTTPConnection):
    """Use HTTP framing only over the already verified local TLS socket."""
    def __init__(self, host, pin):
        super().__init__(host, 443, timeout=10)
        self.pin = pin

    def connect(self):
        self.sock, _ = tls_socket(self.host, 443, self.pin)
        self.sock.settimeout(12)


class HTTPSModem(KaonClient):
    _sid = None
    _conn = None

    def _call(self, group, method, args):
        if time.monotonic() > self._deadline:
            raise failure("cg_timeout_443")
        login = (group, method) == _LOGIN
        helper = login or (group, method) == _READY
        stage = "login" if login else "ready" if helper else "board" if group == "system" else "data"
        if helper:
            self._id = 1
        else:
            self._seq += 1
            self._id = int(f"{self._base}{self._seq}")
        message = {"jsonrpc":"2.0","id":self._id,"method":"call",
                   "params":[_ANON if helper else self._sid,group,method,args]}
        if self._conn is None:
            self._conn = PinnedConnection(self.host,self.fingerprint)
        try:
            self._conn.request("POST","/ubus",json.dumps(message,separators=(",",":")).encode(),
                               {"Content-Type":"application/json","Accept":"application/json, text/plain, */*",
                                "Referer":"https://"+self.host+"/",
                                "Origin":"https://"+self.host})
            response = self._conn.getresponse()
            if response.status in (401,403) and login:
                raise AuthenticationError("Login rejected")
            if response.status != 200 and method == "get_downstream":
                raise failure(f"http_{response.status}")
            if response.status != 200:
                raise failure("cg_http_status")
            raw = response.read(MAX_BODY+1)
            reply = _decode(raw, self._id, stage)
        except TransportError as err:
            self._drop()
            raise _safe_failure(err) from None
        except TimeoutError:
            self._drop()
            raise failure("cg_timeout_443") from None
        except (HTTPException,OSError):
            self._drop()
            raise failure("cg_connection_443") from None
        finally:
            if self._conn is not None and 'response' in locals() and not response.isclosed():
                response.close()
                self._drop()
        result = reply.get("result")
        if helper:
            reason = "cg_session" if login else "cg_not_ready"
            if reply.get("error"):
                raise failure(reason)
            if isinstance(result, list):
                if result and type(result[0]) is int and result[0] != 0:
                    if login and result[0] == 6:
                        raise AuthenticationError("Login rejected")
                    raise failure(reason)
                result = next((v for v in result if isinstance(v, dict)), None)
            if isinstance(result, dict):
                result = result.get("result", result)
            if not isinstance(result, dict):
                raise failure(reason)
            return result
        if group == "modem" and method in ("get_downstream", "get_upstream"):
            error = reply.get("error")
            if error is not None:
                code = error.get("code") if isinstance(error, dict) else None
                raise failure(f"rpc_{code}" if type(code) is int and abs(code)<=99999 else "rpc_error")
            if not isinstance(result, list) or not result:
                raise failure("channel_shape")
            # The web UI locates the first data object. Respect explicit failure codes.
            if type(result[0]) is int and result[0] != 0:
                code = result[0]
                raise failure(f"ubus_{code}" if 0 < code <= 255 else "channel_shape")
            if not isinstance(result[0], dict) and type(result[0]) is not int:
                raise failure("channel_shape")
            for part in result:
                if not isinstance(part, dict):
                    continue
                for body in (part, part.get("result"), part.get("out-body")):
                    if isinstance(body, dict) and isinstance(body.get("channels_data"), list):
                        return body
            return {}
        if reply.get("error") or not isinstance(result,list) or not result or type(result[0]) is not int or result[0]!=0:
            raise failure("cg_read")
        return result[1] if len(result)>1 else {}

    def _drop(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def _login(self):
        self.close()
        self._base = str(int(time.time() * 1000))[-5:]
        self._seq = 0
        self._deadline = time.monotonic()+45
        try:
            # The GUI hashes one byte per character and rejects code points >255.
            try:
                digest = sha256(self._password.encode("latin-1")).hexdigest()
            except UnicodeEncodeError:
                raise failure("cg_encoding") from None
            if self._call(*_READY, {}).get("status") != "good":
                raise failure("cg_not_ready")
            data = self._call(*_LOGIN, {"username": self.user, "password": digest})
            status = data.get("status")
            if status == "block":
                raise failure("cg_blocked")
            if status != "success":
                if isinstance(status, str) and status:
                    raise AuthenticationError("Login rejected")
                raise failure("cg_session")
            sid = data.get("session")
            if not isinstance(sid,str) or not re.fullmatch("[0-9a-fA-F]{32}",sid) or sid==_ANON:
                raise failure("cg_session")
            self._sid = sid
            self._authenticated = True
        except Exception:
            self._drop()
            raise

    def close(self):
        try:
            if self._sid and self._conn is not None:
                self._call("session","destroy",{})
        except KaonError:
            pass
        finally:
            self._sid = None
            self._authenticated = False
            self._id = 0
            self._drop()

    def _ubus(self,path,method,args=None,*,auth_stage=False,write=False):
        if write or auth_stage or not self._authenticated or not self._sid:
            raise FormUnavailable("Read-only session required")
        if (path,method) not in _READS or args not in (None,{}):
            raise FormUnavailable("Unsupported operation")
        if (path, method) == ("modem", "get_downstream"):
            # Isolate the large channel response from previously reused HTTP sockets.
            # The session stays unchanged and every new socket checks the same pin.
            self._drop()
            try:
                data = self._call(path, method, {})
            except KaonError as err:
                if getattr(err, "cg_detail", None) not in {
                    "cg_timeout_443", "cg_connection_443", "cg_data_empty",
                    "cg_data_syntax", "cg_data_gzip", "ubus_7",
                    "http_502", "http_503", "http_504",
                } or self._deadline - time.monotonic() < 15:
                    raise
            else:
                if (not isinstance(data, dict) or data.get("channels_data") != []
                        or self._deadline - time.monotonic() < 15):
                    return data
            self._drop()
            time.sleep(0.5)
        return self._call(path,method,{})

    def _identity(self,require_ready=False):
        try:
            return super()._identity(require_ready)
        except KaonError as err:
            if getattr(err,"cg_detail",None):
                raise
            raise failure("cg_identity") from None

    def _wireless(self):
        interfaces = {}
        for band in (0,1):
            section = "default_radio"+str(band)
            try:
                reply = self._call("uci","get",{"config":"wireless","section":section,"type":"wifi-iface"})
            except KaonError:
                continue
            values = reply.get("values") if isinstance(reply,dict) else None
            if isinstance(values,dict):
                row = values.get(section,values)
                if isinstance(row,dict):
                    interfaces[section]={k:row[k] for k in ("device","ifname","ssid","disabled","encryption","hidden") if k in row}
        return {"values":interfaces},[None,None],None

    def _wifi_controls(self,*args):
        return {}

    def change_wifi(self,*args,**kwargs):
        raise FormUnavailable("Read only")

    def _primary(self, band):
        section = f"default_radio{band}"
        reply = self._call("uci", "get", {"config":"wireless", "type":"wifi-iface", "section":section})
        values = reply.get("values") if isinstance(reply, dict) else None
        row = values.get(section, values) if isinstance(values, dict) else None
        if (not isinstance(row, dict) or row.get("device") != f"radio{band}"
                or row.get("ifname") != f"wl{band}" or row.get(".name", section) != section
                or row.get("mode", "ap") != "ap" or not row.get("ssid")
                or row.get("encryption") not in ("psk2", "sae", "sae-mixed")
                or str(row.get("disabled")) not in ("0", "1")):
            raise FormUnavailable("Unverified Wi-Fi profile")
        return str(row["disabled"]) == "0", row.get("ssid"), row.get("encryption")

    def set_primary(self, band, wanted):
        """One confirmed admin request. Never resend an uncertain write."""
        if type(band) is not int or band not in (0, 1) or type(wanted) is not bool:
            raise FormUnavailable("Invalid primary network")
        with self._lock:
            self._login()
            try:
                self._identity(True)
                previous = self._primary(band)
                if previous[0] == wanted:
                    return True
                steps = (
                    ("uci", "set", {"config":"wireless", "type":"wifi-iface",
                     "section":f"default_radio{band}", "values":{"disabled":"0" if wanted else "1"}}),
                    ("uci", "commit", {"config":"wireless"}),
                    ("bcmwifi", "wifi", {}),
                )
                try:
                    for group, method, args in steps:
                        reply = self._call(group, method, args)
                        if not isinstance(reply, dict) or (reply and reply.get("status", reply.get("result")) != "ok"):
                            raise MutationUncertain("Unverified Wi-Fi response")
                    time.sleep(0.5)
                    if self._primary(band) != (wanted, *previous[1:]):
                        raise MutationUncertain("Wi-Fi readback failed")
                    return True
                except KaonError:
                    raise MutationUncertain("Verify Wi-Fi state before retrying") from None
            finally:
                self.close()

    def system_action(self,*args,**kwargs):
        raise FormUnavailable("Read only")
