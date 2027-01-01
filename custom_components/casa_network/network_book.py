"""Private per-entry map settings and bounded observation history."""
import asyncio
import re
from time import time

MAC = re.compile(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}")
ICONS = {"lan", "cellphone", "laptop", "server", "camera", "television", "printer",
         "robot-vacuum", "speaker", "access-point", "home-assistant", "lightbulb"}


def valid_mac(value):
    return isinstance(value, str) and MAC.fullmatch(value) and value != "00:00:00:00:00:00"


def clean(payload):
    result = {}
    for kind in ("links", "labels", "profiles"):
        values = payload.get(kind)
        if not isinstance(values, dict) or len(values) > (512 if kind == "profiles" else 24):
            raise ValueError
        out = result[kind] = {}
        for key, value in values.items():
            if kind == "profiles":
                if not valid_mac(key) or not isinstance(value, dict):
                    raise ValueError
                name, icon = value.get("name"), value.get("icon")
                if not isinstance(name, str) or len(name)>48 or not isinstance(icon,str) or icon not in ICONS:
                    raise ValueError
                out[key] = {"name": name.strip(), "icon": icon}
                continue
            if key not in {str(n) for n in range(1,25)}:
                raise ValueError
            if kind == "links":
                if (value != "router" and not valid_mac(value)) or value in out.values():
                    raise ValueError
                out[key] = value
            elif isinstance(value,str) and len(value)<=40:
                if value.strip():
                    out[key] = value.strip()
            else:
                raise ValueError
    if "router_model" in payload:
        model = payload["router_model"]
        if not isinstance(model, str) or not re.fullmatch(r"[a-zA-Z0-9 ._+-]{0,32}",model):
            raise ValueError
        result["router_model"] = model.strip()
    return result


class Book:
    def __init__(self, store):
        self.store = store
        self.lock = asyncio.Lock()
        self.data = {"revision":0, "links":{}, "labels":{}, "profiles":{},
                     "known":[], "events":[], "ready":False}
        self.previous = {}

    async def load(self):
        self.data.update(await self.store.async_load() or {})

    def adopt_router_label(self):
        # Interpret one explicit legacy label until the first edit. Never replace a MAC.
        links = self.data["links"]
        if self.data.get("router_checked") or "router" in links.values():
            return
        ports = [p for p,label in self.data["labels"].items()
                 if label.strip().casefold() == "synology router"]
        if len(ports)==1 and ports[0] not in links:
            self.data["links"] = {**links, ports[0]:"router"}

    def view(self):
        return {k:v for k,v in self.data.items() if k not in ("known","ready","router_checked")}

    async def edit(self, revision, payload):
        async with self.lock:
            if revision != self.data["revision"]:
                raise ValueError
            updated = {**self.data, **clean(payload), "router_checked":True, "revision":revision+1}
            await self.store.async_save(updated)
            self.data = updated
            return self.view()

    async def observe(self, rows, deco):
        if not rows or (deco is not None and not deco.get("mac")):
            self.previous = {}
            return
        async with self.lock:
            known = dict.fromkeys(self.data["known"])
            current = {}
            names = {}
            baseline = not self.data["ready"]
            for d in rows:
                mac = d.get("mac")
                if not valid_mac(mac):
                    continue
                if baseline:
                    known[mac] = None
                if d.get("online"):
                    current[mac] = "Synology" if d.get("link")=="wifi" else ""
                    names[mac] = d.get("name")
            if deco:
                for mac,c in deco.get("members",{}).items():
                    if valid_mac(mac):
                        current[mac] = "Deco" if c.get("band","").startswith("Wi-Fi") else ""
                        names[mac] = names.get(mac) or c.get("name")
            if not current:
                self.previous = {}
                return
            events = list(self.data["events"])
            for mac, node in current.items():
                old = self.previous.get(mac)
                if not baseline and (mac not in known or (old and node and old!=node)):
                    events.insert(0,dict(mac=mac, name=str(names.get(mac) or "")[:64],
                                  kind="new" if mac not in known else "move",
                                  source=old or "", target=node, at=int(time()*1000)))
                if mac not in known:
                    known[mac] = None
            if len(known)>2048:
                known = dict.fromkeys([m for m in known if m not in current]+list(current))
            updated = {**self.data,"ready":True,"known":list(known)[-2048:],"events":events[:50]}
            if updated != self.data:
                await self.store.async_save(updated)
                self.data = updated
            self.previous = current
