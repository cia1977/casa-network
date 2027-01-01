import importlib,sys,types
from pathlib import Path
pkg=types.ModuleType("cn")
pkg.__path__=[str(Path(__file__).resolve().parents[1]/"custom_components/casa_network")]
sys.modules["cn"]=pkg
from cn.insights import inventory,follow,capture,collect
from cn.health import Health,targets
from cn.network_book import clean

mac="02:00:11:00:00:01"
row=dict(mac=mac,ip="10.0.0.5",online=True,link="ethernet",name="server")
book=clean(dict(links={"21":mac},profiles={mac:dict(name="",icon="lan",trusted=True)},labels={"21":"Synology Server"}))
assert book["profiles"][mac]["trusted"]
cfg=dict(health={"enabled":True,"nas_port":29000})
pins={}
def refresh(rows):
    items=inventory(rows,book,{},{})
    return follow(cfg,items,pins,targets(cfg))
assert refresh([row])["Synology DSM"]==("10.0.0.5",29000)
assert refresh([dict(row,ip="10.0.0.6")])["Synology NAS"]==("10.0.0.6",None)
assert "Synology NAS" not in refresh([dict(row,mac="different",ip="10.0.0.6")])
assert "Synology NAS" not in refresh([row,dict(row,mac="other")])
cfg["health"]["nas"]="10.0.0.20"
assert refresh([row])["Synology NAS"][0]=="10.0.0.20"
h=Health(cfg,None,None)
a=inventory([row],book,{},{})
o={"notify_new":True}
assert not capture(h.state,a,1,o,{})
b=inventory([dict(row,ip="10.0.0.8"),dict(row,mac="new")],book,{},{})
assert capture(h.state,b,61,o,{})==["new"]
assert not capture(h.state,b,121,o,{})
assert h.history(1)["times"]==[1,61] and len(h.history(1)["changes"][0][1])==2
assert not capture(h.state,{**b,"safe":a[mac]},181,o,{"safe":{"trusted":True}})
capture(h.state,b,241,{"timeline":False},{})
assert not h.history(0)["times"]
collect(h.state,{"space":80},1)
collect(h.state,{"space":84},60)
assert h.state["metrics"]["0"]["space"]==[164,2,80,84]
print("OK: MAC tracking, collisions, fixed addresses, network history, trusted clients, metrics")
