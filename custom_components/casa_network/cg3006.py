"""Local read-only telemetry for an explicitly configured KAON CG3006."""
import asyncio
import hashlib
import json
import re

from .cg_transport import TransportError, WebSocket, verify_ports

from .kaon import local_address
from .srm import Failure


def value(raw):
    token = re.fullmatch(r"\s*([+-]?\d{1,20}(?:[.,]\d{1,8})?)\s*(?:dBmV|dB|MHz|Hz|°C|degrees? of Celsius)?\s*", str(raw), re.I)
    if not token:
        return None
    n = token[1].replace(",", ".")
    return float(n) if "." in n else int(n)


def channels(data, upstream):
    rows = data.get("channels_data")
    if not isinstance(rows, list) or len(rows) > 256:
        raise Failure("cm_data")
    result = []
    for row in rows:
        if not isinstance(row, list) or len(row) < 9:
            raise Failure("cm_data")
        if str(row[4]).strip().lower() != "locked":
            continue
        freq = value(row[5])
        if not freq or freq < 0:
            continue
        item = {"id": value(row[1]), "mhz": round(freq/1e6 if freq > 10000 else freq, 3),
                "power": value(row[7 if upstream else 8])}
        if not upstream:
            item["snr"] = value(row[7])
            item["errors"] = value(row[12]) if len(row) > 12 else None
        result.append(item)
    return result


def metrics(down, up, status):
    ds, us = channels(down, False), channels(up, True)
    out = {"ds_count": len(ds), "us_count": len(us), "down_rows": ds, "up_rows": us,
           "cable": bool(ds and us)}
    for key, items, field, op in (("ds", ds, "power", min), ("ds_max", ds, "power", max),
                                  ("us", us, "power", max), ("us_min", us, "power", min),
                                  ("snr", ds, "snr", min)):
        numbers = [r[field] for r in items if r[field] is not None]
        if numbers:
            out[key] = op(numbers)
    counts = [r["errors"] for r in ds if type(r["errors"]) is int and r["errors"] >= 0]
    if counts:
        out["errors"] = sum(counts)
        out["error_channels"] = len(counts)
    match = re.fullmatch(r"\s*([+-]?\d{1,4}(?:[.,]\d{1,8})?)\s*(?:degrees?\s+(?:of\s+)?|°\s*)?(Celsius|Fahrenheit|C|F)?\s*", str(status.get("temp","")), re.I)
    if match:
        n = float(match[1].replace(",", "."))
        out["temp_raw"]=n
        out["temp_source"]=f"{n:g}"+(" °"+match[2][0].upper() if match[2] else " · egység nélkül")
        out["modem_temp"] = round((n-32)*5/9, 1) if (match[2] or "C")[0].upper()=="F" else n
    uptime = re.fullmatch(r"(\d+)d\s+(\d+)h:(\d+)m:(\d+)s", str(status.get("uptime")))
    if uptime:
        days, hours, minutes, seconds = map(int, uptime.groups())
        out["modem_uptime"] = days*86400 + hours*3600 + minutes*60 + seconds
    return out


class Modem:
    def __init__(self, cfg):
        host = local_address(cfg["host"].strip())
        pin = re.sub(r"[\s:]", "", cfg["fingerprint"])
        if not re.fullmatch("[0-9a-fA-F]{64}", pin):
            raise Failure("fingerprint")
        self.host = host
        self.pin = pin.lower()
        self.lock = asyncio.Lock()
        self.auth = None
        if cfg.get("password"):
            self.auth = "admin:" + hashlib.sha256(cfg["password"].encode()).hexdigest()
        self.stopped = None

    def read(self, ws):
        seq = 0

        def rpc(method, args):
            nonlocal seq
            seq += 1
            params = {"MINK_SERVICE_ID": 47, "MINK_DTYPE": "sysagentd", **args}
            # Match the compact wire format of the CG3006 client.
            request = {"jsonrpc": "2.0", "id": seq, "method": method, "params": params}
            try:
                packet = ws.request(request)
            except TimeoutError:
                raise Failure("cm_login_timeout" if seq == 1 else "cm_read_timeout") from None
            except TransportError:
                raise Failure("cm_login_reply" if seq == 1 else "cm_read_reply") from None
            if not isinstance(packet, dict) or packet.get("id") != seq or packet.get("error"):
                raise Failure("cm_auth" if seq == 1 else "cm_data")
            return packet.get("result")

        def fetch(group, name):
            answer = rpc("CMD_UBUS_CALL", {"PT_OWRT_UBUS_PATH":group,
                               "PT_OWRT_UBUS_METHOD":name, "MINK_TIMEOUT":30000})
            if isinstance(answer, list):
                for part in answer:
                    if isinstance(part, dict) and "PT_OWRT_UBUS_RESULT" in part:
                        body = json.loads(part["PT_OWRT_UBUS_RESULT"])
                        if isinstance(body, dict):
                            return body
            raise Failure("cm_data")

        if rpc("CMD_AUTH", {"MINK_CREDENTIALS": self.auth}) != [{"id":1}]:
            raise Failure("cm_auth")
        info = fetch("modem", "get_info")
        if info.get("class") != "CG3006":
            if info.get("class") not in (None, "", "Unknown"):
                raise Failure("cm_model")
            board = fetch("system", "board")
            if board.get("board_name") != "kaon,cg3000t" or not re.fullmatch(
                "CG3006-[0-9A-Fa-f]{6}", str(board.get("hostname"))):
                raise Failure("cm_model")
        down = fetch("modem", "get_downstream")
        up = fetch("modem", "get_upstream")
        try:
            status = fetch("modem", "get_status")
        except Failure:
            status = {}
        return metrics(down, up, status)

    def _sample(self, check_only):
        try:
            verify_ports(self.host, self.pin)
            ws = WebSocket(self.host, self.pin)
            try:
                return {} if check_only else self.read(ws)
            finally:
                ws.close()
        except TransportError as err:
            reason = str(err)
            if reason not in {"cm_tls", "cm_https_timeout", "cm_https_reply",
                              "cm_ws_timeout", "cm_ws_reply", "cm_handshake"}:
                reason = "cm_data"
            raise Failure(reason) from None
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
            raise Failure("cm_data") from None

    async def sample(self, *, check_only=False):
        async with self.lock:
            if self.stopped:
                raise Failure(self.stopped)
            if not check_only and not self.auth:
                raise Failure("cm_auth")
            try:
                return await asyncio.to_thread(self._sample, check_only)
            except Failure as err:
                if str(err) in ("cm_auth", "cm_model", "cm_tls"):
                    self.stopped = str(err)
                raise
