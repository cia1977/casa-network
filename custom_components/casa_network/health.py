"""Minute observations. Only configured hosts, no discovery or service credentials."""
import asyncio
from ipaddress import IPv4Address, IPv4Network
from time import time

LAN = tuple(map(IPv4Network, ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")))
PUBLIC = {"Cloudflare":"1.1.1.1","Google":"8.8.8.8"}
LOCAL = {"nas":("Synology NAS",None),"hue":("Hue Bridge",443),"alarm":("DSC",None),
         "door1":("Kaputelefon 1",None),"door2":("Kaputelefon 2",None),"modem":("Modem",None)}


def private(host):
    try:
        addr = IPv4Address(host)
        return str(addr) if any(addr in net and addr not in (net.network_address,net.broadcast_address)
                                for net in LAN) else None
    except ValueError:
        return None


async def check(host, port=None):
    if port:
        try:
            async with asyncio.timeout(3):
                _,writer = await asyncio.open_connection(host,port)
                writer.close()
                await writer.wait_closed()
            return {"ok":True,"tcp":port}
        except OSError:
            return {"ok":False,"tcp":port}
    try:
        from icmplib import async_ping
        async with asyncio.timeout(6):
            reply=await async_ping(host,count=3,interval=.25,timeout=1,privileged=False)
        return {"ok":reply.is_alive,"loss":round(reply.packet_loss*100,2),
                "ms":reply.avg_rtt if reply.is_alive else None,
                "jitter":reply.jitter if reply.packets_received>1 else None}
    except Exception:
        return {"ok":None}


def custom_targets(text):
    """One named LAN endpoint per line. No ranges or hostnames."""
    import re
    out={}
    for line in text.splitlines():
        if not line.strip():
            continue
        name,sep,address=line.partition("=")
        name=name.strip()
        host,colon,port=address.strip().partition(":")
        if (not sep or not re.fullmatch(r"[\w .()+-]{1,40}",name) or not private(host)
                or colon and (not re.fullmatch("[0-9]{1,5}",port) or not 1<=int(port)<=65535)
                or len(out)>=8 or name.casefold() in {k[7:].casefold() for k in out}):
            raise ValueError("invalid endpoint")
        out["Egyedi "+name]=(host,int(port) if colon else None)
    return out


def targets(data):
    opts=data.get("health",{})
    out={}
    if opts.get("enabled"):
        out.update(custom_targets(opts.get("custom","")))
        for key,(title,port) in LOCAL.items():
            value=opts.get(key)
            if not value and key.startswith("door"):
                doors=data.get("nvr",{}).get("doors") or []
                value=(doors+["",""])[int(key[-1])-1]
            if key=="modem" and not value:
                value=(data.get("cg3006") or data.get("kaon") or {}).get("host")
            if ip:=private(value):
                out[title]=(ip,port)
                if key=="nas":
                    out["Synology DSM"]=(ip,opts.get("nas_port",5001))
        if ip:=private(data.get("srm",{}).get("host")):
            out["Router"]=(ip,None)
    if opts.get("public"):
        out.update({name:(ip,None) for name,ip in PUBLIC.items()})
    return out


class Health:
    def __init__(self,data,store,alert):
        self.opts=data.get("health",{})
        self.targets=targets(data)
        self.names={}
        self.nas=[]
        self.base=dict(self.targets)
        self.switch_host=data.get("tplink",{}).get("host")
        self.store,self.alert=store,alert
        self.lock=asyncio.Lock()
        self.stopped=False
        self.state={"hours":{},"outages":[],"clients":{},"ports":{}}
        self.current={}
        self.last=0
        self.blocked=set()
        self.pending={}
        self.recovered=None
        self.last_members=set()

    async def load(self):
        saved=await self.store.async_load()
        if saved:
            self.state=saved
        if self.state.get("router")!=self.targets.get("Router",(None,None))[0]:
            for hour in self.state["hours"].values():
                hour.pop("Router",None)
        switch=self.switch_host
        if self.state.get("switch")!=switch:
            self.state["ports"]={}
            self.state.pop("reported_ports",None)
        self.state["switch"]=switch
        self.state["router"]=self.targets.get("Router",(None,None))[0]

    async def close(self):
        self.stopped=True
        async with self.lock:
            await self.store.async_save(self.state)

    async def refresh(self,runtime):
        if self.lock.locked() or self.stopped:
            return
        async with self.lock:
            test=runtime.get("port_test")
            if test and test.job:
                return
            if sample:=runtime.get("sample_insights"):
                try:
                    sample(int(time()))
                except Exception:
                    import logging
                    logging.getLogger(__name__).exception("Optional local observations failed")
            results=await asyncio.gather(*(check(*target) for target in self.targets.values()),return_exceptions=True)
            if self.stopped:
                return
            rows={key:dict(result if isinstance(result,dict) else {"ok":None},ip=self.targets[key][0])
                  for key,result in zip(self.targets,results)}
            self.observe(runtime,rows,int(time()))
            if getattr(self,"saved",None)!=self.last//300:
                self.store.async_delay_save(lambda:self.state,10)
                self.saved=self.last//300

    def observe(self,runtime,rows,now):
        fresh=0<now-self.last<=100
        if not fresh:
            self.pending.clear()
        self.last=now
        poll=runtime.get("poller")
        valid=poll and poll.last_update_success and not poll.failure
        devices=poll.router.inventory if valid else None
        book=runtime["book"].data
        unit=runtime.get("deco")
        deco=unit.data if unit else {}
        switch=runtime.get("tplink")
        snap=switch.snapshot if switch else {}
        recorder=runtime.get("nvr")
        for title,status in (("Deco",deco),("Hikvision NVR",recorder.data if recorder else {}),("TP-Link",snap)):
            if status:
                rows[title]={"ok":None if status.get("error")=="waiting" else not status.get("error"),"api":True}
        if poll:
            rows["Synology SRM"]={"ok":bool(valid),"api":True}
        rows["Home Assistant"]={"ok":True,"internal":True}
        issues={}
        blocked=set()
        if snap.get("error") in ("tp_busy","tp_restart"):
            rows["TP-Link"]["ok"]=None
        if snap.get("system",{}).get("mac"):
            mac=snap["system"]["mac"]
            if self.state.get("switch_mac",mac)!=mac:
                self.state["ports"]={}
            self.state["switch_mac"]=mac
        ports=self.state["ports"]
        if not snap.get("error") and snap.get("time"):
            for p in snap.get("ports",[]):
                key=str(p["port"])
                if p.get("speed") is None:
                    continue
                up=bool(p["speed"])
                item=ports.setdefault(key,{"drops":0})
                if item.get("sample")!=snap["time"]:
                    if up and item.get("up") is False:
                        item["connected"]=now
                    if not up and item.get("up") is True:
                        item["drops"]+=1
                    item.update(up=up,sample=snap["time"])
                if not up:
                    members=[book.get("links",{}).get(key),*book.get("branches",{}).get(key,[])]
                    members=[m for m in members if m]
                    if len(members)>1 or "router" in members or (deco.get("mac") and deco["mac"] in members):
                        if item.get("connected") or item["drops"] or self.opts.get("alerts"):
                            issues["port"+key]=f'{key}. port · megszakadt a közös kapcsolat. Ellenőrizd a kábelt és a csatlakozó eszközt.'
                            blocked.update(members)
        if deco.get("mac") and deco.get("members"):
            self.last_members=set(deco["members"])
        if deco.get("mac"):
            if deco["mac"] in blocked:
                blocked.update(self.last_members)
        if rows.get("Deco",{}).get("ok") is False:
            blocked.update(self.last_members)
            if not any(k.startswith("port") for k in issues):
                issues["deco"]="A Deco lekérdezése sikertelen. Ellenőrizd a kapcsolatot és a bejelentkezést."
        if recorder and rows["Hikvision NVR"].get("ok") is False:
            issues["Hikvision NVR"]="A rögzítő nem ad adatot. A kamerák állapota nem állapítható meg. Ellenőrizd az NVR kapcsolatát és a hozzáférést."
        if self.opts.get("alerts"):
            parent_blocked=blocked.copy()
            for device in devices or []:
                for label,row in rows.items():
                    if row.get("ip") and row["ip"]==device.get("ip") and row.get("ok") is False:
                        if device.get("mac") in parent_blocked:
                            row["grouped"]=True
                        blocked.add(device.get("mac"))
        self.blocked=blocked if self.opts.get("alerts") else set()
        self.clients(devices,deco,now,fresh)
        self.record(rows,now,fresh)
        if rows.get("Internet",{}).get("ok") is False:
            router=rows.get("Router",{}).get("ok")
            issues["internet"]=("A router sem válaszol. Ellenőrizd a helyi kapcsolatot." if router is False else
                "A router válaszol, de egyik külső cím sem. Ellenőrizd a modemet és a szolgáltatást." if router else
                "Egyik külső cím sem válaszol. Az ICMP-szűrés is okozhatja.")
        elif rows.get("Router",{}).get("ok") is False:
            issues["router"]="A router nem válaszol a pingre."
        for label,row in rows.items():
            if row.get("grouped") or label in PUBLIC or label in ("Internet","Router","Deco","Hikvision NVR") or row["ok"] is not False:
                continue
            if label=="Synology NAS" and rows.get("Synology DSM",{}).get("ok") is not None:
                # A working DSM port proves reachability even if ICMP is filtered.
                continue
            if label=="Synology DSM":
                ping=rows.get("Synology NAS",{}).get("ok")
                info=("A NAS válaszol a pingre." if ping else
                      "A NAS a pingre sem válaszol." if ping is False else "Nincs pingmérés.")
                issues[label]=f"Synology DSM · A TCP-kapcsolat sikertelen a(z) {row['tcp']}. porton. {info}"
                continue
            if label.startswith("Kaputelefon") and all(rows.get(f"Kaputelefon {i}",{}).get("ok") is False for i in (1,2)):
                issues["doors"]="Mindkét kaputelefon elérhetetlen. Ellenőrizd a közös PoE switchet és a kábelét."
                continue
            suffix="API-hiba" if row.get("api") else "a TCP-kapcsolat sikertelen" if row.get("tcp") else "nincs pingválasz"
            issues[label]=label+" · "+suffix
        camera_notes=[]
        if recorder and not recorder.data.get("error"):
            for ch in recorder.data.get("channels",[]):
                if ch.get("online") is False and ch.get("id") in recorder.data.get("watched",[]):
                    camera_notes.append(f'NVR elérhető · {ch["id"]}. kamera kiesett. Ellenőrizd a kamerát és a PoE-kábelt.')
                if ch.get("id") in recorder.data.get("watched",[]):
                    rows[f'Kamera {ch["id"]}']={"ok":ch.get("online"),"api":True}
        if "internet" in issues and rows.get("Router",{}).get("ok"):
            if rows.get("Modem",{}).get("ok") is False:
                issues["internet"]="A router válaszol, a modem és mindkét külső cél néma. Ellenőrizd a modem kapcsolatát."
                issues.pop("Modem",None)
        if "deco" in issues and deco.get("mac"):
            port=next((k for k,m in book.get("links",{}).items() if m==deco["mac"]),None)
            if port:
                issues["deco"]+=f" Ellenőrizd a(z) {port}. portot is."
        if "doors" in issues:
            shared=next((k for k,label in book.get("labels",{}).items()
                         if "hikvision" in label.lower() and "poe" in label.lower()),None)
            if shared:
                issues["doors"]+=f" A címke alapján a(z) {shared}. port lehet az összeköttetés."
                if "port"+shared in issues:
                    issues.pop("doors")
        self.track(rows,now,fresh,issues,snap)
        self.pending={k:self.pending.get(k,0)+1 for k in issues}
        active=[msg for k,msg in issues.items() if self.pending[k]>=3]
        if self.opts.get("alerts") and (active!=self.current.get("active") or not fresh):
            self.alert(active)
        self.current=dict(rows=rows,time=now,active=active,issues=list(issues.values())+camera_notes,
                          wifi=deco.get("wifi",{}),signals=deco.get("signals",{}))

    def clients(self,devices,deco,now,fresh):
        clients=self.state["clients"]
        if not devices or deco.get("error"):
            return
        seen={d["mac"]:(d.get("name"),"Synology" if d.get("link")=="wifi" else "LAN",d.get("online")) for d in devices}
        for mac,d in deco.get("members",{}).items():
            seen[mac]=(d.get("name"),"Deco" if d.get("band","").startswith("Wi-Fi") else "LAN",True)
        for mac,(name,node,up) in seen.items():
            old=clients.get(mac,{})
            if up is None or (not old and (node=="LAN" or not up)):
                continue
            valid=fresh and 0<now-old.get("sample",0)<=100
            if old and node=="LAN" and up:
                clients.pop(mac,None)
                continue
            old.update(name=str(name or old.get("name") or mac)[:64],sample=now)
            if not up:
                if valid and old.get("up"):
                    old.setdefault("drops",[]).append(now)
                old["up"]=False
            else:
                if valid and old.get("up") and node!=old["node"] and "LAN" not in (node,old["node"]):
                    old.setdefault("moves",[]).append(now)
                if not valid or not old.get("up") or node!=old.get("node"):
                    old["since"]=now
                old.update(up=True,node=node)
            for k in ("moves","drops"):
                old[k]=[t for t in old.get(k,[]) if t>now-86400][-100:]
            clients[mac]=old
        self.state["clients"]=dict(sorted(((k,v) for k,v in clients.items() if v["sample"]>now-86400),
                                         key=lambda x:x[1]["sample"])[-512:])

    def record(self,rows,now,fresh):
        hours=self.state["hours"]
        hour=now//3600
        self.state["hours"]={k:v for k,v in hours.items() if hour-1512<int(k)<=hour}
        replies=[rows.get(k,{}).get("ok") for k in PUBLIC]
        internet=True if any(replies) else False if replies==[False,False] else None
        outages=self.state["outages"]
        if outages and "end" not in outages[0] and (not fresh or internet is None):
            outages[0]["end"]=None
        if internet is not None:
            rows["Internet"]={"ok":internet}
            if not internet and (not outages or "end" in outages[0]):
                outages.insert(0,{"start":now})
                del outages[512:]
            if internet and outages and "end" not in outages[0]:
                outages[0]["end"]=now
        for key in (*PUBLIC,"Router","Internet"):
            row=rows.get(key)
            if not row or row.get("ok") is None:
                continue
            bucket=self.state["hours"].setdefault(str(hour),{}).setdefault(key,[0]*8)
            bucket[0]+=1
            bucket[1]+=int(row["ok"])
            for i,attr in enumerate(("ms","jitter","loss")):
                if row.get(attr) is not None:
                    bucket[2+i*2]+=row[attr]
                    bucket[3+i*2]+=1

    def track(self,rows,now,fresh,issues,snap):
        records=self.state.setdefault("checks",{})
        recovered=[]
        hour=now//3600
        for key in list(records):
            if key not in rows and now-records[key]["last"]>86400:
                del records[key]
        for name,row in rows.items():
            ident=[row.get("ip"),row.get("tcp")]
            if records.get(name,{}).get("id")!=ident:
                records[name]=dict(id=ident,bins={},events=[])
            rec=records[name]
            events=rec["events"]
            ok=row.get("ok")
            if events and "end" not in events[0] and (
                    not fresh or now-rec.get("last",0)>100 or ok is None):
                events[0]["end"]=None
            rec["last"]=now
            bins=rec["bins"]={k:v for k,v in rec["bins"].items() if hour-24<int(k)<=hour}
            if ok is None:
                continue
            cell=bins.setdefault(str(hour),[0,0])
            cell[0]+=1
            cell[1]+=int(ok)
            if not ok:
                if not events or "end" in events[0]:
                    events.insert(0,dict(start=now))
                    del events[20:]
            elif events and "end" not in events[0]:
                events[0]["end"]=now
            issue={"Internet":"internet","Router":"router","Deco":"deco"}.get(name,name)
            if name in ("Kaputelefon 1","Kaputelefon 2") and "doors" in issues:
                issue="doors"
            if not ok and issue in issues and self.pending.get(issue,0)>=2:
                rec["reported"]=bool(self.opts.get("alerts"))
            if ok and rec.pop("reported",False):
                recovered.append(name)
        ports=self.state.setdefault("reported_ports",{})
        if not self.opts.get("alerts") or not snap:
            ports.clear()
        elif not snap.get("error"):
            for port in snap.get("ports",[]):
                key="port"+str(port["port"])
                if key in issues and self.pending.get(key,0)>=2:
                    ports[key]=True
                if port.get("speed") and ports.pop(key,False):
                    recovered.append(str(port["port"])+". port")
        if recovered and self.recovered and self.opts.get("alerts") and self.opts.get("recovery",True):
            self.recovered(recovered)

    def checks(self,now):
        out={}
        for name,rec in self.state.get("checks",{}).items():
            if name not in self.current.get("rows",{}):
                continue
            bins=[[int(k)*3600,*v] for k,v in rec["bins"].items() if now//3600-24<int(k)<=now//3600]
            out[name]=dict(bins=sorted(bins),events=rec["events"])
        return out

    def score(self):
        # Each group has equal weight. Missing observations cannot improve a group.
        groups={"Internet":[],"Helyi hálózat":[],"Szolgáltatások":[]}
        for name,row in self.current.get("rows",{}).items():
            if name in PUBLIC or row.get("internal") or row.get("ok") is None:
                continue
            if name=="Synology NAS" and not row["ok"] and self.current["rows"].get("Synology DSM",{}).get("ok"):
                continue
            group="Internet" if name=="Internet" else "Szolgáltatások" if row.get("api") or row.get("tcp") else "Helyi hálózat"
            groups[group].append((name,row["ok"]))
        clients=[c for c in self.state["clients"].values() if self.last-c["sample"]<100]
        if clients:
            groups["Wi-Fi"]=[(self.names.get(m) or c.get("name") or "Wi-Fi",
                             sum(t>self.last-86400 for t in c.get("drops",[]))<3)
                             for m,c in self.state["clients"].items() if self.last-c["sample"]<100]
        lost=[name for name,count in self.pending.items() if count and name.startswith("port") and name[4:].isdigit()]
        for name in lost:
            groups["Helyi hálózat"].append((name[4:]+". port",False))
        parts=[dict(name=k,value=round(100*sum(v for _,v in items)/len(items)),
                    failures=[n for n,v in items if not v],count=len(items))
               for k,items in groups.items() if items]
        total=round(sum(x["value"] for x in parts)/len(parts)) if parts else None
        return dict(total=total,parts=parts)

    def summary(self):
        return dict(score=self.score(),**{key:self.current.get(key) for key in ("time","issues","rows")})

    def history(self,at):
        frames=self.state.get("frames",[])
        previous=next((x for x in frames if x["at"]==at),None) if at else (frames[0] if frames else None)
        changes=[]
        remaining=100
        for i in range(len(frames)-1,0,-1):
            a,b=frames[i-1]["nodes"],frames[i]["nodes"]
            diff=[[m,a.get(m),b.get(m)] for m in sorted(a.keys()|b.keys()) if a.get(m)!=b.get(m)][:remaining]
            if diff:
                changes.append([frames[i]["at"],diff])
                remaining-=len(diff)
            if not remaining:
                break
        return dict(times=[x["at"] for x in frames],before=previous,latest=frames[-1] if frames else None,changes=changes)

    def view(self):
        now=int(time())
        return {**self.current,"checks":self.checks(now),"metrics":self.state.get("metrics",{}),"enabled":bool(self.opts.get("enabled")),"public":bool(self.opts.get("public")),
                "alerts":bool(self.opts.get("alerts")),"hours":self.state["hours"],"outages":self.state["outages"],
                "automatic":[k for k in self.targets if k not in self.base],
                "clients":[dict(mac=m,name=self.names.get(m) or v["name"],node=v.get("node"),since=v.get("since") if v.get("up") and now-v["sample"]<100 else None,
                                drops=sum(t>now-86400 for t in v["drops"]),moves=sum(t>now-86400 for t in v["moves"]))
                           for m,v in self.state["clients"].items() if now-v["sample"]<86400]}
