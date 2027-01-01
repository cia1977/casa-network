"""Opt-in link diagnostics for listed local, wired SRM clients only."""
import asyncio
from ipaddress import IPv4Address, IPv4Network
from time import monotonic, time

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


def analyse(samples, reserved, mapped=()):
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
        free = [d for d in details if str(d["port"]) not in mapped]
        signal = filtered_tx(row, free) if mapped else None
        if signal is None:
            signal = filtered_tx(row, details)
        if signal is not None:
            row["filtered"] = signal
            return result("match", port=row["port"])
    if partial:
        return result("partial")
    return result("noise" if noisy else "absent")


def evaluate(samples, links):
    """Include saved downstream ports, but never offer the router uplink."""
    result = analyse(samples, {k for k,v in links.items() if v == "router"}, links)
    rows = result["diagnostics"]
    if result["reason"] not in ("noise", "absent", "partial"):
        return result

    # Use quiet peers as a second check when background variation narrowly
    # missed the normal thresholds. Require independent repeats before saving.
    plausible = []
    for row in rows:
        rx = row["rx"]
        if any(rx[i] < n or row["tx"][i] < n for i,n in enumerate(PATTERN)):
            continue
        if max(rx[::2])-min(rx[::2]) > 6:
            continue
        if any(abs(rx[i]-(rx[i-1]+rx[i+1])/2-PATTERN[i]) > 3.5 for i in (1,3)):
            continue
        refs = [d for d in rows if d is not row and not d["rx_ok"]]
        free = [d for d in refs if str(d["port"]) not in links]
        peers = [d["tx"] for d in (free if len(free) >= 2 else refs)]
        if len(peers) < 2:
            continue
        floor = [min(values) for values in zip(*peers)]
        close = [p for p in peers if all(v-b <= 10 for v,b in zip(p,floor))]
        if len(close) < 2:
            continue
        # A single reference can have an unrelated burst. Check both
        # signal windows against the same peer, including quiet periods.
        for peer in close:
            delta = [v-b for v,b in zip(row["tx"],peer)]
            if (all(abs(delta[i]-PATTERN[i]) <= 2 for i in (1,3))
                    and max(map(abs,delta[::2])) <= 5):
                plausible.append(row["port"])
                break
    if len(plausible) == 1 and not any(
            d["rx_ok"] and d["port"] != plausible[0] for d in rows):
        result.update(hint=plausible[0], evidence="paired")
        return result

    # Busy video links can bury both bursts. A process-of-elimination
    # hint is never promoted to a match, even on repeated runs.
    if not plausible and not any(d["rx_ok"] or d["tx_ok"] for d in rows):
        busy = []
        for d in rows:
            if str(d["port"]) in links:
                continue
            rx = d["rx"]
            if all(rx[i] >= PATTERN[i] and d["tx"][i] >= PATTERN[i]
                   and rx[i] >= min(rx[i-1],rx[i+1])+PATTERN[i]-3 for i in (1,3)):
                busy.append(d)
            elif min(rx[::2]) >= 50:
                busy.append(d)
        if len(busy) == 1 and min(busy[0]["rx"][::2]) >= 50:
            result.update(hint=busy[0]["port"], evidence="busy")
    return result


def summarize(row, history):
    """Only current two-way evidence can produce a saveable suggestion."""
    item = dict(row)
    port = row.get("port") or row.get("hint")
    item["runs"] = len(history)
    if not port:
        return item
    same = [r for r in history if r.get("port",r.get("hint")) == port]
    item["hits"] = len(same)
    if row.get("evidence") == "busy":
        return item
    votes = [r for r in history if r.get("port") or r.get("evidence") == "paired"]
    if any(r.get("port",r.get("hint")) != port for r in votes):
        item.pop("port",None)
        item.update(reason="conflict",hint=port)
    elif len(votes) >= 2:
        item.update(port=port,reason="match",confidence="repeat",hits=len(votes))
    elif row.get("port"):
        item["confidence"] = "single"
    return item


def rx_port(row):
    """Read unique inbound evidence, including stored 0.8.17 samples."""
    if row.get("reason") not in ("match", "partial", "noise", "absent"):
        return None
    ports = [d["port"] for d in row.get("diagnostics", []) if d.get("rx_ok")]
    if len(ports) != 1:
        return None
    port = ports[0]
    if any(d.get("tx_ok") and d["port"] != port for d in row["diagnostics"]):
        return None
    return port


def direct_port(row):
    """Elimination is never a direct vote, including in older saved tests."""
    return row.get("port") or (row.get("hint") if row.get("evidence") == "paired"
                               else rx_port(row))


def compatible(row, port):
    # A busy alternative is not proof of movement. Both bursts must still
    # fit the live counters before presenting an earlier port for review.
    sample = next((d for d in row.get("diagnostics",[]) if d["port"] == port), None)
    if not sample or sample.get("issue"):
        return False
    rx, tx = sample.get("rx",[]), sample.get("tx",[])
    return (len(rx) == len(tx) == len(PATTERN)
            and all(min(rx[i],tx[i]) >= PATTERN[i] and
                    rx[i] > min(rx[i-1],rx[i+1]) for i in (1,3)))


def review(row, history):
    item = summarize(row, history)
    votes = [direct_port(r) for r in history if direct_port(r)]
    current = direct_port(row)
    if len(set(votes + ([current] if current else []))) > 1:
        for key in ("port","hint","confidence","evidence","hits"):
            item.pop(key,None)
        item["reason"] = "conflict"
        return item
    if item.get("port") or item.get("reason") == "conflict":
        return item
    busy = row.get("evidence") == "busy"
    if not current and votes and row.get("reason") in ("noise","absent","partial"):
        item.pop("hint",None)
        item.pop("evidence",None)
        item.pop("hits",None)
        port = votes[0]
        if (not any(d.get("rx_ok") or d.get("tx_ok") for d in row.get("diagnostics",[]))
                and compatible(row,port)):
            item.update(rx=port, hint=port, hits=len(votes), prior=True)
            if len(votes) >= 2:
                item.update(review=port,basis="history")
        else:
            item["reason"]="unconfirmed"
        return item
    if busy:
        item.update(review=row["hint"],basis="busy")
    elif current:
        item.update(rx=current, hits=len(votes))
        if len(votes) >= 2:
            item.update(review=current,basis="rx")
    return item


def group_reviews(rows, doors, book, clients):
    """Keep proposals requiring a human decision separate from bulk saves."""
    by_port = {}
    for row in rows:
        number = row.get("port") or row.get("rx") or row.get("review")
        if number:
            by_port.setdefault(str(number), []).append(row)
    by_mac = {c["mac"]:c.get("ip") for c in clients or [] if c.get("online",True)}
    for key, group in by_port.items():
        linked = book["links"].get(key)
        members = [linked, *book.get("branches",{}).get(key,[])]
        known_door = any(by_mac.get(mac) in doors for mac in members)
        label = book.get("labels",{}).get(key,"").casefold()
        peers = [r for r in group if r.get("basis") != "busy"]
        pair = (len(peers) == 2 and "hikvision" in label and "poe" in label)
        for row in group:
            if row.get("basis") == "busy":
                if linked or len(group) > 1:
                    row.pop("review",None)
                continue
            if pair or (row["ip"] in doors and
                        (known_door or any(p is not row and p["ip"] in doors for p in peers))):
                row["shared"] = True
                if row.get("rx") and not row.get("review"):
                    row.update(review=int(key),basis="shared")
        # Devices independently identified on the same port form one branch.
        # Keep the entire group manual when one member needs review.
        ready = [r for r in peers if r.get("port") or r.get("review")]
        if len(ready) > 1 or linked:
            for row in ready:
                row["shared"] = True
        # A mixed pair must be presented together, outside the bulk action.
        if any(r.get("shared") and r.get("review") for r in peers):
            for row in peers:
                if row.get("shared") and row.get("port"):
                    row.update(review=row.pop("port"),basis="shared")


def compare(samples, reserved):
    return analyse(samples, reserved).get("port")


async def echo(ip,count):
    from icmplib import async_ping
    reply=await async_ping(ip,count=count,interval=0.11,timeout=0.45,privileged=False)
    return reply.packets_received==count


class PortTest:
    def __init__(self, switch, book, exclude, read, store=None):
        self.doors = set()
        self.store = store
        self.history = []
        self.switch,self.book,self.exclude,self.read=switch,book,exclude,read
        self.job=None
        self.until=0
        self.status={"state":"idle"}

    async def load(self):
        if self.store:
            saved = await self.store.async_load() or {}
            if saved.get("host") == self.switch.settings.get("host"):
                self.history = saved.get("rows", [])
        self.prune()

    def prune(self):
        now = time()
        self.history = [r for r in self.history if 0 <= now-r["at"] < 7*86400][-256:]

    def recent(self, row):
        return [r for r in self.history if r["mac"] == row["mac"] and r["ip"] == row["ip"]][-5:]

    async def record(self, results):
        self.prune()
        self.history.extend(dict(r,at=int(time())) for r in results)
        self.prune()
        if self.store:
            await self.store.async_save(dict(host=self.switch.settings.get("host"),rows=self.history))

    def candidates(self):
        return targets(self.switch.clients(),self.book.data,self.exclude())

    def start(self,hass):
        if self.job or monotonic()<self.until or self.switch.snapshot.get("error"):
            return False
        candidates=self.candidates()
        if not candidates or not any(p["speed"] and self.book.data["links"].get(str(p["port"])) != "router"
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

    def after_save(self, before, after):
        # Book edits are serialized. While measuring, recheck every target
        # against the live book instead of cancelling unrelated probes.
        if self.status.get("state") == "running" and self.status["revision"] == before["revision"]:
            self.status["revision"] = after["revision"]
            return
        # Keep unrelated fresh results usable after accepting one proposal.
        if self.status.get("state") != "done" or self.status.get("revision") != before["revision"]:
            return
        def owners(book):
            return {mac:key for key,primary in book["links"].items()
                    for mac in [primary,*book.get("branches",{}).get(key,[])]}
        old, new = owners(before), owners(after)
        if not old.items() <= new.items() or old == new:
            return
        offered = set()
        for row in self.status["results"]:
            item = review(row, self.recent(row))
            number = item.get("port") or item.get("review") or item.get("rx")
            if number:
                offered.add((item["mac"],str(number)))
        if (new.items()-old.items()) <= offered:
            self.status["revision"] = after["revision"]

    def view(self):
        result=dict(self.status)
        if result.get("finished") and monotonic()-result["finished"]>900:
            result=dict(state="idle")
        result.pop("finished",None)
        valid=self.candidates()
        result["remaining"]=len(valid)
        self.prune()
        current = [r for r in result.get("results",[]) if valid.get(r["ip"]) == r["mac"]]
        result["results"] = []
        if result["state"] == "done" and result.get("revision") != self.book.data["revision"]:
            result["state"] = "changed"
        for row in current:
            history = self.recent(row)
            result["results"].append(review(row,history) if result["state"] == "done" else row)
        if result["state"] == "done":
            group_reviews(result["results"],self.doors,self.book.data,self.switch.clients())
        if result["state"] == "idle":
            latest = {r["mac"]: r for r in self.history if valid.get(r["ip"]) == r["mac"]}
            if latest:
                result["state"] = "archive"
                for row in latest.values():
                    item = review(row,self.recent(row))
                    item.pop("review",None)
                    result["results"].append(item)
        result["cooldown"]=max(0,int(self.until-monotonic()+0.99))
        return result

    async def run(self,candidates):
        try:
            for index,(ip,mac) in enumerate(candidates.items()):
                self.status["processed"] = index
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
                if self.candidates().get(ip) == mac and result.get("reason") != "changed":
                    self.status["results"].append(dict(mac=mac,ip=ip,**result))
                await asyncio.sleep(0.3)
            if self.book.data["revision"] != self.status["revision"]:
                self.status["state"]="changed"
                return
            try:
                valid = self.candidates()
                self.status["results"] = [r for r in self.status["results"]
                                          if valid.get(r["ip"]) == r["mac"]]
                await self.record(self.status["results"])
            except Exception:
                self.status["unsaved"] = True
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
        blocked = self.exclude()
        skip = {c["mac"] for c in self.switch.clients() or [] if c.get("ip") in blocked}
        links = dict(self.book.data["links"])
        for port,primary in links.items():
            members = [primary,*self.book.data.get("branches",{}).get(port,[])]
            if skip.intersection(members):
                links[port] = "router"
        return evaluate(samples,links)
