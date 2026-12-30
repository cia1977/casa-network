"""One-shot, unauthenticated model hints from a local modem's welcome page."""
from html import unescape
from ipaddress import IPv4Address
import re
import aiohttp

from .srm import LOCAL, Failure


def identify(text):
    text = unescape(text)
    models = set(re.findall(r"(?<![A-Z0-9])CG[ _-]?(3000|3006)(?![A-Z0-9])", text.upper()))
    if len(models) == 1:
        return "KAON CG" + models.pop()
    return None


def local_address(host):
    try:
        ip = IPv4Address(host)
        if not any(ip in net for net in LOCAL):
            raise ValueError
        return str(ip)
    except ValueError:
        raise Failure("address") from None


MODELS = ("KAON QuantumWide", "KAON CG3000", "KAON CG3006", "KAON")


def manual_choice(host, model):
    if model not in MODELS:
        raise Failure("no_model")
    return {"host": local_address(host), "model": model, "manual": True}


async def detect(host, fingerprint=""):
    ip = local_address(host)
    try:
        pin = re.sub(r"[:\s]", "", fingerprint)
        if fingerprint and not re.fullmatch("[0-9a-fA-F]{64}", pin):
            raise Failure("fingerprint")
        verify = aiohttp.Fingerprint(bytes.fromhex(pin)) if pin else True
    except ValueError:
        raise Failure("address") from None
    seen = False
    tls_error = False
    async with aiohttp.ClientSession(cookie_jar=aiohttp.DummyCookieJar(), auto_decompress=False) as session:
        for scheme in (("https",) if pin else ("https", "http")):
            try:
                async with session.get(f"{scheme}://{ip}/", ssl=verify, allow_redirects=False,
                                       headers={"Accept-Encoding": "identity"},
                                       timeout=aiohttp.ClientTimeout(total=5)) as res:
                    seen = True
                    page = bytearray()
                    async for chunk in res.content.iter_chunked(8192):
                        page.extend(chunk)
                        if len(page) >= 262144:
                            break
                    if 200 <= res.status < 400 or res.status == 401:
                        model = identify(page.decode("utf-8", "ignore") + " " +
                                         res.headers.get("WWW-Authenticate", ""))
                        if model:
                            return model
            except (aiohttp.ClientSSLError, aiohttp.ServerFingerprintMismatch):
                tls_error = True
            except (aiohttp.ClientError, TimeoutError, OSError):
                continue
    raise Failure("modem_tls" if tls_error else "no_model" if seen else "modem_offline")
