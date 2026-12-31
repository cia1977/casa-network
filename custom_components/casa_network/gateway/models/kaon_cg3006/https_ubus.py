"""Opt-in CG3006 HTTPS JSON-RPC telemetry. No WebSocket or write fallback."""
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
import json
import re
import time

from .api import KaonClient, KaonError, AuthenticationError, FormUnavailable, _safe_failure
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
        self._id = 1 if helper else self._id + 1
        message = {"id":self._id,"jsonrpc":"2.0","method":"call",
                   "params":[_ANON if helper else self._sid,group,method,args]}
        if self._conn is None:
            self._conn = PinnedConnection(self.host,self.fingerprint)
        try:
            self._conn.request("POST","/ubus",json.dumps(message,separators=(",",":")).encode(),
                               {"Content-Type":"application/json","Accept":"application/json",
                                "Origin":"https://"+self.host})
            response = self._conn.getresponse()
            if response.status in (401,403) and login:
                raise AuthenticationError("Login rejected")
            if response.status != 200:
                raise failure("cg_http_status")
            raw = response.read(MAX_BODY+1)
            if len(raw)>MAX_BODY:
                raise failure("cg_json")
            reply = json.loads(raw)
        except TransportError as err:
            self._drop()
            raise _safe_failure(err) from None
        except TimeoutError:
            self._drop()
            raise failure("cg_timeout_443") from None
        except (HTTPException,OSError):
            self._drop()
            raise failure("cg_connection_443") from None
        except (ValueError,RecursionError):
            self._drop()
            raise failure("cg_json") from None
        finally:
            if self._conn is not None and 'response' in locals() and not response.isclosed():
                response.close()
                self._drop()
        if not isinstance(reply,dict) or reply.get("id")!=self._id or reply.get("jsonrpc")!="2.0":
            raise failure("cg_json")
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
        if reply.get("error") or not isinstance(result,list) or not result or type(result[0]) is not int:
            raise failure("cg_read")
        if result[0]!=0:
            raise failure("cg_read")
        return result[1] if len(result)>1 else {}

    def _drop(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def _login(self):
        self.close()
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

    def system_action(self,*args,**kwargs):
        raise FormUnavailable("Read only")
