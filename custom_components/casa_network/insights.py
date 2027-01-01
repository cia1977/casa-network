"""Private observations for the administrator. No network calls."""
import re
from collections import Counter
from .health import private

RULES={
    "nas":r"\b(?:synology server|nas|diskstation|rackstation|ds\d{3,4}|rs\d{3,4})\b",
    "hue":r"\b(?:philips )?hue[ -]?bridge\b",
    "alarm":r"\b(?:dsc|connectalarm)\b",
    "door1":r"\bds-kh\d|beltéri (?:egység|kaputelefon)",
    "door2":r"\bds-k[vd]\d|kültéri (?:egység|kaputelefon)",
}
NAMES={"nas":"Synology NAS","hue":"Hue Bridge","alarm":"DSC","door1":"Kaputelefon 1","door2":"Kaputelefon 2"}


def inventory(rows,book,known,deco):
    ports={v:k for k,v in book.get("links",{}).items()}
    for key,members in book.get("branches",{}).items():
        ports.update({m:key for m in members})
    devices={d["mac"]:d for d in rows or [] if d.get("mac") and d.get("online")}
    for mac,d in deco.get("members",{}).items():
        devices[mac]={**devices.get(mac,{}),**d,"link":"Deco"}
    items={}
    for mac,d in devices.items():
        profile=book.get("profiles",{}).get(mac,{})
        info=known.get(mac,{})
        port=ports.get(mac,"")
        label=book.get("labels",{}).get(port,"") if not book.get("branches",{}).get(port) else ""
        name=profile.get("name") or info.get("name") or d.get("name") or label or mac
        kind=" ".join(str(x or "") for x in (name,info.get("model"),info.get("name"),label,d.get("name")))
        roles=[k for k,pat in RULES.items() if re.search(pat,kind,re.I)]
        if mac.upper().startswith("00:17:88:") and ("hue" in name.lower() or name.lower()==mac.lower().replace(":","")):
            roles.append("hue")
        if "hue" in roles and name.lower().replace(":","")==mac.lower().replace(":",""):
            name="Hue Bridge"
        items[mac]=dict(name=str(name)[:80],ip=private(d.get("ip")),port=port,
                        link=d.get("link") or "",roles=list(set(roles)))
    return items


def follow(data,items,pins,base):
    out=dict(base)
    if not data.get("health",{}).get("enabled") or not data.get("insights",{}).get("follow",True):
        return out
    counts=Counter(x["ip"] for x in items.values() if x["ip"])
    for key,label in NAMES.items():
        if data["health"].get(key):
            continue
        fixed=base.get(label,(None,None))[0]
        if pins.get(key,{}).get("seed")!=fixed:
            pins.pop(key,None)
        matches=[m for m,x in items.items() if (x["ip"]==fixed if fixed else key in x["roles"])]
        if key not in pins and len(matches)==1:
            m=matches[0]
            if counts[items[m]["ip"]]==1:
                pins[key]=dict(mac=m,seed=fixed,ip=items[m]["ip"])
        if key not in pins:
            if fixed and counts[fixed]>1:
                out.pop(label,None)
            continue
        pin=pins[key]
        item=items.get(pin["mac"])
        if item and item["ip"] and counts[item["ip"]]==1:
            pin["ip"]=item["ip"]
        elif item or counts[pin["ip"]]:
            out.pop(label,None)
            continue
        out[label]=(pin["ip"],443 if key=="hue" else None)
        if key=="nas":
            out["Synology DSM"]=(pin["ip"],data["health"].get("nas_port",5001))
    return out


def capture(state,items,now,opts,profiles):
    frames=state.setdefault("frames",[])
    if not opts.get("timeline",True):
        frames.clear()
    else:
        frames[:]=[f for f in frames if now-f["at"]<7*86400]
        nodes={m:[x["name"],x["ip"],x["link"],x["port"]] for m,x in sorted(items.items())[:256]}
        if not frames or frames[-1]["nodes"]!=nodes or now-frames[-1]["at"]>=3600:
            frames.append(dict(at=now,nodes=nodes))
            del frames[:-256]
    seen=state.get("encountered")
    state["encountered"]=list(dict.fromkeys([m for m in seen or [] if m not in items]+list(items)))[-2048:]
    if seen is None or not opts.get("notify_new"):
        return []
    return [mac for mac in items if mac not in seen and not profiles.get(mac,{}).get("trusted")]


def meters(hass,entry,registry):
    from .gateway.dashboard_data import entity_key
    sources=entry.runtime_data["sources"]
    modems={x.entry_id:x for x in hass.config_entries.async_entries("casa_network") if "modem_model" in x.data}
    result={}
    aliases={"ds_power_min":"ds","us_power_max":"us","snr_min":"snr","temperature":"modem_temp"}
    ids={key:sources.get(key) for key in ("ds","us","snr","modem_temp","space")}
    nas={}
    for e in registry.entities.values():
        if e.disabled_by is not None or not e.entity_id.startswith(("sensor.","binary_sensor.")):
            continue
        if e.platform=="synology_dsm" and e.entity_id not in sources.values():
            state=hass.states.get(e.entity_id)
            if not state or state.state in ("unknown","unavailable"):
                continue
            name=str(state.attributes.get("friendly_name") or e.entity_id)
            if re.search(r"raid|backup|mentés|service|szolgáltatás|volume|kötet|status|állapot|temperature|hőmérséklet",name+" "+e.entity_id,re.I):
                nas[e.entity_id]=[name[:80],state.state[:60],str(state.attributes.get("unit_of_measurement") or "")[:15]]
        if e.platform=="casa_network" and e.config_entry_id!=entry.entry_id:
            if len(modems)!=1 or e.config_entry_id not in modems:
                continue
            key=entity_key(e,modems[e.config_entry_id])
            if key in aliases and not ids[aliases[key]]:
                ids[aliases[key]]=e.entity_id
    for key,eid in ids.items():
        state=hass.states.get(eid) if eid else None
        if not state:
            continue
        try:
            v=float(state.state)
        except (ValueError,TypeError):
            continue
        if -1000<v<1000 and (key!="space" or state.attributes.get("unit_of_measurement")=="%" and 0<=v<=100):
            result[key]=v
    return result,list(nas.values())[:48]


def collect(state,metrics,now):
    archive=state.setdefault("metrics",{})
    hour=now//3600
    for key in list(archive):
        if not hour-1512<int(key)<=hour:
            del archive[key]
    for key,value in metrics.items():
        row=archive.setdefault(str(hour),{}).setdefault(key,[0,0,value,value])
        row[0]+=value
        row[1]+=1
        row[2]=min(row[2],value)
        row[3]=max(row[3],value)
