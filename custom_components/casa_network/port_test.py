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


def filtered_tx(row, details):
    """Estimate common egress from two or more quiet, independent peers."""
    peers = [d["tx"] for d in details if d is not row and not d["rx_ok"]]
    if len(peers) < 2:
        return None
    floor = [min(values) for values in zip(*peers)]
    # Require the same two references to track the floor across all windows.
    close = [peer for peer in peers if all(v-base <= 10 for v,base in zip(peer,floor))]
    if len(close) < 2 or max(floor)-min(floor) < 5:
        return None
    signal = [v-base for v,base in zip(row["tx"],floor)]
    if all(abs(v-count) <= 2 and raw >= count
           for v,count,raw in zip(signal,PATTERN,row["tx"])):
        return signal
    return None


def analyse(samples, reserved):
    details = []
    def result(reason, **kwargs):
        return dict(reason=reason, diagnostics=details, **kwargs)

    if len(samples) != len(PATTERN) + 1:
        return result("incomplete")
    elapsed = [b[0]-a[0] for a,b in zip(samples,samples[1:])]
    stalled = any(a[1] == b[1] for a,b in zip(samples,samples[1:]))
    possible = []
    partial = []
    unstable = False
    noisy = False
    for group in zip(*(rows for _,rows in samples)):
        number = group[0]["port"]
        if str(number) in reserved or not any(p["speed"] for p in group):
            continue
        row = dict(port=number)
        details.append(row)
        for key in ("rx","tx"):
            row[key] = [b[key]-a[key] for a,b in zip(group,group[1:])]
        if (min(row["rx"]+row["tx"]) < 0 or
                any(not p["enabled"] or p["speed"] != group[0]["speed"]
                    or p["port"] != number for p in group)):
            row["issue"] = "reset"
            unstable = True
            continue
        if min(elapsed) < 1 or max(elapsed) > 4 or stalled:
            continue
        for key in ("rx","tx"):
            # Egress includes broadcasts. Accept moderate extra variation
            # only when ingress independently reproduces both replies.
            counts = row[key]
            rates = [n/t for n,t in zip(counts,elapsed)]
            spread_limit, tolerance = (5, 2.5) if key == "rx" else (10, 4)
            valid = True
            for j in (1,3):
                left,right = rates[j-1],rates[j+1]
                extra = counts[j]-elapsed[j]*(left+right)/2
                if abs(left-right)*elapsed[j] > spread_limit:
                    noisy = True
                    valid = False
                if abs(extra-PATTERN[j]) > tolerance or counts[j] < PATTERN[j]:
                    valid = False
            row[key+"_ok"] = valid
        if row["rx_ok"] and row["tx_ok"]:
            possible.append(number)
        elif row["rx_ok"] or row["tx_ok"]:
            partial.append(number)
    if stalled:
        return result("stalled")
    if min(elapsed) < 1 or max(elapsed) > 4:
        return result("timing")
    if unstable:
        return result("reset")
    if len(possible) > 1:
        return result("multiple")
    if possible:
        return result("match", port=possible[0])
    # Only rescue a unique RX match. Never infer a port from TX alone.
    replies = [d for d in details if d["rx_ok"]]
    if len(replies) == 1:
        row = replies[0]
        signal = filtered_tx(row, details)
        if signal is not None:
            row["filtered"] = signal
            return result("match", port=row["port"])
    if partial:
        return result("partial")
    return result("noise" if noisy else "absent")


def compare(samples, reserved):
    return analyse(samples, reserved).get("port")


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
        if result.get("finished") and monotonic()-result["finished"]>900:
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
            await asyncio.sleep(max(0,2.4-(monotonic()-start)))
            rows=await fetch()
            samples.append((monotonic(),rows))
        return analyse(samples,self.book.data["links"])
