"""Transient LAN media names from Home Assistant's shared mDNS browser."""
import asyncio
from ipaddress import IPv4Address, IPv4Network
import logging
import re
from time import time

_LOGGER = logging.getLogger(__name__)
TYPES = {"_googlecast._tcp.local.": "Google Cast", "_airplay._tcp.local.": "AirPlay",
         "_raop._tcp.local.": "RAOP", "_ipps._tcp.local.": "IPPS",
         "_ipp._tcp.local.": "IPP", "_hap._tcp.local.": "HomeKit",
         "_esphomelib._tcp.local.": "ESPHome"}
LOCAL = tuple(map(IPv4Network, ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")))


def clean(value):
    if isinstance(value, bytes):
        value = value.decode("utf-8", "replace")
    return " ".join("".join(c for c in value or "" if c.isprintable()).split())[:80]


def extract(kind, instance, info):
    props = info.properties
    cast = kind == "_googlecast._tcp.local."
    model = clean(props.get(b"md" if cast else b"model") or props.get(b"am"))
    title = clean(props.get(b"fn"))
    icon = "cast"
    if TYPES[kind] in ("IPP", "IPPS"):
        model = clean(props.get(b"ty"))
        icon = "printer"
    elif TYPES[kind] == "HomeKit":
        model = clean(props.get(b"md"))
        icon = "home-automation"
    elif TYPES[kind] == "ESPHome":
        title = clean(props.get(b"friendly_name"))
        icon = "chip"
    if not title:
        title = model if cast else clean(re.sub(r"^[A-Fa-f0-9]{12}@", "", instance.removesuffix("."+kind)))
    if not title:
        return None
    ips = set()
    for addr in info.parsed_addresses():
        try:
            ip = IPv4Address(addr)
        except ValueError:
            continue
        if any(ip in net for net in LOCAL):
            ips.add(str(ip))
    if len(ips) != 1:
        return None
    return dict(ip=ips.pop(), name=title, model=model, icon=icon, source=TYPES[kind], seen=int(time()))


class Media:
    def __init__(self):
        self.items = {}
        self.tasks = {}
        self.closed = False
        self.limit = asyncio.Semaphore(6)

    async def start(self, hass):
        from homeassistant.components.zeroconf import async_get_instance
        from zeroconf.asyncio import AsyncServiceBrowser, AsyncServiceInfo
        self.zc = await async_get_instance(hass)
        self.factory = AsyncServiceInfo
        self.browser = AsyncServiceBrowser(self.zc, list(TYPES), handlers=[self.change])

    def change(self, zeroconf, service_type, name, state_change):
        if self.closed or service_type not in TYPES:
            return
        key = (service_type, name)
        if task := self.tasks.pop(key, None):
            task.cancel()
        self.items.pop(key, None)
        if state_change.name != "Removed" and len(self.tasks)+len(self.items) < 256:
            self.tasks[key] = asyncio.create_task(self.resolve(key))

    async def resolve(self, key):
        try:
            async with self.limit:
                info = self.factory(*key)
                if await info.async_request(self.zc, 3500):
                    result = extract(*key, info)
                    if result and self.tasks.get(key) is asyncio.current_task() and not self.closed:
                        self.items[key] = result
        except Exception:
            _LOGGER.debug("Could not resolve a local media announcement")
        finally:
            if self.tasks.get(key) is asyncio.current_task():
                self.tasks.pop(key)

    def view(self):
        # Prefer the friendly Cast name. Do not select among competing services.
        grouped = {}
        for (kind, _), row in self.items.items():
            grouped.setdefault(row["ip"], {}).setdefault(kind, []).append(row)
        result = {}
        for ip, group in grouped.items():
            choices = next(group[k] for k in TYPES if k in group)
            if len(choices) == 1:
                result[ip] = choices[0]
        return result

    async def close(self):
        self.closed = True
        tasks = list(self.tasks.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self.items.clear()
        if hasattr(self, "browser"):
            await self.browser.async_cancel()
