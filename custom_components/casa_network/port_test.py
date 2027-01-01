"""Opt-in link diagnostics for listed local, wired SRM clients only."""
import asyncio
from ipaddress import IPv4Address, IPv4Network
from time import monotonic

LAN = tuple(map(IPv4Network, ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")))
PATTERN = (0, 7, 0, 13, 0)


def targets(rows, book, exclude):
    used = set(book["links"].values())
    for group in book.get("branches", {}).values():
        used.update(group)
    result = {}
    seen = set()
    for row in rows or []:
        ip, mac = row.get("ip"), row["mac"]
        try:
            addr = IPv4Address(ip)
        except (ValueError,TypeError):
            continue
        if ip in seen:
            result.pop(ip, None)
            continue
        seen.add(ip)
        if (mac in used or ip in exclude or not any(addr in net for net in LAN)
                or addr.packed[-1] in (0,255) or not row.get("online",True)):
            continue
        result[ip] = mac
    return result


def compare(samples, reserved):
    # Both directions must independently reproduce both bursts above quiet windows.
    if len(samples)!=6:
        return None
    possible=[]
    for group in zip(*(rows for _,rows in samples)):
        number=group[0]["port"]
        if str(number) in reserved or not group[0]["speed"]:
            continue
        if any(not p["enabled"] or p["speed"]!=group[0]["speed"] or p["port"]!=number for p in group):
            continue
        def matches(key):
            diffs=[b[key]-a[key] for a,b in zip(group,group[1:])]
            elapsed=[b[0]-a[0] for a,b in zip(samples,samples[1:])]
            if min(diffs)<0 or min(elapsed)<1 or max(elapsed)>4:
                return False
            rates=[n/t for n,t in zip(diffs,elapsed)]
            for j in (1,3):
                left,right=rates[j-1],rates[j+1]
                extra=diffs[j]-elapsed[j]*(left+right)/2
                if abs(left-right)*elapsed[j]>4 or abs(extra-PATTERN[j])>2.5:
                    return False
            return True
        if matches("rx") and matches("tx"):
            possible.append(number)
    return possible[0] if len(possible)==1 else None


async def echo(ip,count):
    from icmplib import async_ping
    reply=await async_ping(ip,count=count,interval=0.11,timeout=0.45,privileged=False)
    return reply.packets_received==count


class PortTest:
    def __init__(self, switch, book, exclude, read):
        self.switch,self.book,self.exclude,self.read=switch,book,exclude,read
        self.job=None
        self.until=0
        self.status={"state":"idle"}

    def candidates(self):
        return targets(self.switch.clients(),self.book.data,self.exclude())

    def start(self,hass):
        if self.job or monotonic()<self.until or self.switch.snapshot.get("error"):
            return False
        candidates=self.candidates()
        if not candidates or not any(p["speed"] and str(p["port"]) not in self.book.data["links"]
                                     for p in self.switch.snapshot["ports"]):
            return False
        self.status=dict(state="running",total=len(candidates),results=[],revision=self.book.data["revision"])
        self.job=hass.async_create_background_task(self.run(candidates),"Casa Network port test")
        self.job.add_done_callback(self.finished)
        return True

    def finished(self,job):
        if self.job is job:
            self.status["state"]="stopped"
            self.job=None

    def stop(self):
        if self.job:
            self.job.cancel()

    def view(self):
        result=dict(self.status)
        if result.get("finished") and monotonic()-result["finished"]>300:
            result=dict(state="idle")
        result.pop("finished",None)
        valid=self.candidates()
        result["remaining"]=len(valid)
        result["results"]=[r for r in result.get("results",[]) if valid.get(r["ip"])==r["mac"]
                           and str(r.get("port")) not in self.book.data["links"]]
        result["cooldown"]=max(0,int(self.until-monotonic()+0.99))
        return result

    async def run(self,candidates):
        try:
            for ip,mac in candidates.items():
                if self.book.data["revision"]!=self.status["revision"]:
                    self.status["state"]="changed"
                    return
                if self.candidates().get(ip)!=mac:
                    continue
                self.status["current"]=ip
                async with self.switch.lock:
                    if self.switch.snapshot.get("error"):
                        self.status["state"]="switch"
                        return
                    result=await self.read(self.switch.settings,lambda fetch:self.measure(ip,mac,fetch))
                self.status["results"].append(dict(mac=mac,ip=ip,**result))
                await asyncio.sleep(0.3)
            self.status["state"]="done"
        except asyncio.CancelledError:
            self.status["state"]="stopped"
            raise
        except Exception:
            self.status["state"]="switch"
        finally:
            self.status.pop("current",None)
            self.status["finished"]=monotonic()
            self.until=monotonic()+15
            self.job=None

    async def measure(self,ip,mac,fetch):
        first=await fetch()
        samples=[(monotonic(),first)]
        for count in PATTERN:
            start=monotonic()
            if self.book.data["revision"]!=self.status["revision"] or self.candidates().get(ip)!=mac:
                return dict(reason="changed")
            if count:
                try:
                    if not await echo(ip,count):
                        return dict(reason="loss")
                except Exception:
                    return dict(reason="icmp")
            await asyncio.sleep(max(0,1.8-(monotonic()-start)))
            rows=await fetch()
            samples.append((monotonic(),rows))
        port=compare(samples,self.book.data["links"])
        return dict(reason="match",port=port) if port else dict(reason="uncertain")
