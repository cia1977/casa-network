"""Local camera and intercom associations, restricted to the admin map."""
import re


def cameras(hass):
    result={}
    for state in hass.states.async_all("camera"):
        match=re.fullmatch(r"camera\.(?:network_video_recorder|nvr)_(?:([1-8])_csatorna|(?:channel|csatorna)_([1-8]))",state.entity_id)
        if match:
            key=next(x for x in match.groups() if x)
            result[key]=state.entity_id if key not in result else ""
    return result


def doors(rows,host):
    matches=[d for d in rows or [] if d.get("ip") and d["ip"]!=host and
             "hikvision" in (str(d.get("name"))+" "+str(d.get("vendor"))).lower()
             and not re.search("nvr|dvr",str(d.get("name")),re.I)]
    return sorted(d["ip"] for d in matches) if len(matches)==2 else []


def decorate(hass,recorder,rows,known=None):
    data=dict(recorder.data)
    cfg=recorder.cfg
    data["cameras"]=cfg.get("cameras",{}) if "cameras" in cfg else cameras(hass)
    data["doors"]=[]
    units=list(cfg.get("doors",[]))
    detected={}
    for row in rows or []:
        ip=row.get("ip")
        if not ip or ip==cfg["host"] or not row.get("online"):
            continue
        if sum(1 for d in rows if d.get("online") and d.get("ip")==ip)!=1:
            continue
        match=(known or {}).get(row.get("mac"),{})
        text=" ".join(str(v) for v in (match.get("model"),match.get("name"),row.get("name")))
        code=re.search(r"\bDS-K(V|D|H)[0-9][A-Z0-9-]*",text,re.I)
        if code:
            detected[ip]="Beltéri egység" if code[1].upper()=="H" else "Kültéri egység"
    if not units:
        units=sorted(detected)[:2]
    for ip in units:
        device=next((d for d in rows or [] if d.get("ip")==ip and d.get("online")),None)
        if not device:
            device=next((d for d in rows or [] if d.get("ip")==ip),None)
        entity=cfg.get("door_cameras",{}).get(ip) or "camera."+ip.replace(".","_")
        data["doors"].append(dict(ip=ip,online=device.get("online") if device else None,
                                 role=detected.get(ip),
                                 camera=entity if entity.startswith("camera.") and hass.states.get(entity) else None))
    return data
