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


def decorate(hass,recorder,rows):
    data=dict(recorder.data)
    cfg=recorder.cfg
    data["cameras"]=cfg.get("cameras",{}) if "cameras" in cfg else cameras(hass)
    data["doors"]=[]
    for ip in cfg.get("doors",[]):
        device=next((d for d in rows or [] if d.get("ip")==ip),None)
        entity="camera."+ip.replace(".","_")
        data["doors"].append(dict(ip=ip,online=device.get("online") if device else None,
                                 camera=entity if hass.states.get(entity) else None))
    return data
