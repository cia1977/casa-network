"""Simulated counters only. No connections to LAN hardware."""
import asyncio
from pathlib import Path
from unittest.mock import AsyncMock
from types import SimpleNamespace as NS
import runpy

root=Path(__file__).resolve().parents[1]/"custom_components/casa_network"
lib=runpy.run_path(str(root/"port_test.py"))
Book=runpy.run_path(str(root/"network_book.py"))["Book"]
a,b,c,d,e=[f"02:00:00:00:00:0{i}" for i in range(1,6)]
rows=[dict(mac=mac,ip=f"192.168.10.{i}") for i,mac in enumerate((a,b,c,d,e),1)]
cfg=dict(links={"12":a,"24":"router"},labels={"24":"Synology Router"},profiles={})
assert lib["targets"](rows+[dict(mac=d,ip='8.8.8.8')],cfg,{"192.168.10.5"})=={r["ip"]:r["mac"] for r in rows[1:4]}
assert rows[1]["ip"] not in lib["targets"](rows+rows[1:2],cfg,set())

def counters(hit):
    packets=0
    data=[]
    for i,amount in enumerate((0,*lib["PATTERN"])):
        packets+=amount
        data.append((i*2,[dict(port=p,enabled=True,speed=100,tx=20+i+(packets if p in hit else 0),
                             rx=40+i+(packets if p in hit else 0)) for p in (9,10,12,24)]))
    return data
match=lib["compare"]
assert match(counters({9,12}),cfg["links"])==9
assert match(counters({9,10,12}),cfg["links"]) is None
assert match(counters({12}),cfg["links"]) is None
samples=counters({9})
samples[3][1][0]["rx"]=0
assert match(samples,{}) is None
samples=counters({9})
samples[2][1][0]["speed"]=0
assert match(samples,{}) is None

analyse=lib["analyse"]
assert analyse(counters({9,10}),cfg["links"])["reason"]=="multiple"
samples=counters({9})
for _,ports in samples[2:]:
    ports[0]["tx"]+=4
result=analyse(samples,cfg["links"])
assert result["port"]==9 and len(result["diagnostics"])==2
assert result["diagnostics"][0]["tx"]==[1,12,1,14,1]
for _,ports in samples[2:]:
    ports[0]["tx"]+=7
assert analyse(samples,cfg["links"])["reason"]=="partial"
samples=counters({9})
samples[2]=(4,samples[1][1])
assert analyse(samples,cfg["links"])["reason"]=="stalled"
assert analyse(counters(set()),cfg["links"])["reason"]=="absent"
samples=counters({9})
samples[-1]=(19,samples[-1][1])
assert analyse(samples,cfg["links"])["reason"]=="timing"

def traffic(series):
    data=counters(set())
    for i,(_,ports) in enumerate(data):
        for port,(rx,tx) in zip(ports,series):
            port.update(rx=sum(rx[:i]),tx=sum(tx[:i]))
    return data

# Shared outbound traffic obscures two distinct replies.
common=[
    ([727,812,712,725,802],[456,516,414,439,491]),
    ([5,6,3,7,3],[15,44,17,26,29]),
    ([9,16,6,22,10],[16,47,16,30,29]),
    ([0]*5,[16,40,16,17,28]),
]
result=analyse(traffic(common),{})
assert result["port"]==12 and result["diagnostics"][2]["filtered"]==[1,7,0,13,1]
assert analyse(traffic(common),{"12":"saved"})["reason"]!="match"
assert analyse(traffic(common),{"24":"saved"})["reason"]=="partial"
for index in (1,3):
    invalid=traffic(common)
    for _,ports in invalid[index+1:]:
        ports[2]["tx"]-=5
    assert analyse(invalid,{})["reason"]=="partial"
assert analyse(traffic([common[2],*common[1:]]),{})["reason"]!="match"
busy=[
    ([820,750,807,742,717],[495,475,459,440,423]),
    ([0,2,1,2,0],[19,52,14,25,15]),
    ([9,10,12,10,9],[30,45,13,25,15]),
    ([0]*5,[30,44,13,24,15]),
]
assert analyse(traffic(busy),{})["reason"]=="noise"

evaluate=lib["evaluate"]
summarize=lib["summarize"]
assert evaluate(counters({10}),{"10":b})["port"]==10
assert evaluate(counters({10}),{"10":"router"}).get("port") is None
assert evaluate(counters({9,10}),{"10":b})["reason"]=="multiple"
video=evaluate(traffic(busy),{})
assert video["hint"]==9 and "port" not in summarize(video,[video]*5)
assert "hint" not in evaluate(traffic(busy),{"9":a})
# Synthetic quiet peers and weak signals, including a downstream device.
def trial(rx,tx,first,second):
    return evaluate(traffic([busy[0],(rx,tx),([1]*5,first),([0]*5,second)]),{"10":b})
for weak in (
    trial([9,17,11,25,7],[39,22,14,45,14],[44,20,12,29,19],[39,15,14,32,16]),
    trial([0,8,2,13,0],[22,67,47,31,96],[27,63,55,20,103],[22,60,47,19,101]),
    trial([3,9,3,13,3],[23,20,36,88,23],[22,13,33,73,20],[22,13,33,73,23]),
):
    assert weak["hint"]==10,weak
    assert "port" not in summarize(weak,[weak])
    assert summarize(weak,[weak,weak])["port"]==10
    assert summarize(weak,[dict(port=9),weak])["reason"]=="conflict"

review=lib["review"]
group=lib["group_reviews"]
def inbound(port, device):
    return dict(reason="partial",mac=device["mac"],ip=device["ip"],
                diagnostics=[dict(port=port,rx_ok=True,tx_ok=False)])
one=inbound(10,rows[1])
two=inbound(10,rows[2])
assert "review" not in review(one,[one])
again=review(one,[one,one])
assert again["review"]==10 and again["basis"]=="rx" and "port" not in again
other=inbound(11,rows[1])
assert "review" not in review(one,[other,one,one])
outbound=dict(one,diagnostics=[dict(port=10,tx_ok=True,rx_ok=False)])
assert "review" not in review(outbound,[outbound,outbound])
dupe=dict(one,diagnostics=one["diagnostics"]+other["diagnostics"])
assert "review" not in review(dupe,[dupe,dupe])
assert review(video,[video,video])["basis"]=="busy"
doors={one["ip"],two["ip"]}
pair=[review(one,[one]),review(two,[two])]
group(pair,doors,cfg,rows)
assert all(x.get("shared") and x["review"]==10 for x in pair)
mixed=[dict(one,reason="match",port=10),review(two,[two])]
group(mixed,doors,cfg,rows)
assert all(x.get("review")==10 and not x.get("port") for x in mixed)
single=[review(two,[two])]
group(single,doors,dict(cfg,links={"10":b}),rows)
assert single[0]["review"]==10
split=[review(other,[other]),review(two,[two])]
group(split,doors,cfg,rows)
assert not any("review" in x for x in split)
saved=lib["PortTest"](None,None,None,None)
saved.history=[one,one,two]
saved.status=dict(state="done",revision=1,results=[one,two])
saved.after_save(dict(cfg,revision=1),dict(cfg,links={**cfg["links"],"11":b},revision=2))
assert saved.status["revision"]==1
saved.after_save(dict(cfg,revision=1),dict(cfg,links={**cfg["links"],"10":b},branches={"10":[c]},revision=2))
assert saved.status["revision"]==2

# Recreate two previously identified endpoints and a busy unrelated link.
def latest(endpoint, rx, tx, busy=False):
    sample=dict(endpoint,reason="noise",diagnostics=[dict(port=10,rx=rx,tx=tx)])
    if busy:
        sample.update(evidence="busy",hint=9)
    return sample

inside=latest(one,[4,8,3,13,3],[16,19,37,28,30])
outside=latest(two,[3,11,8,17,9],[44,20,26,35,38],True)
recorder=dict(video,**rows[3])
observations=[review(inside,[one,inside]),review(outside,[two,two,outside]),
              review(recorder,[recorder]*3)]
group(observations,set(),dict(cfg,labels={"10":"Hikvision PoE"}),rows)
assert [r.get("review") for r in observations]==[10,10,9]
assert all(r["shared"] and r["prior"] and "port" not in r for r in observations[:2])
assert observations[2]["basis"]=="busy"
assert review(two,[outside,two,two])["review"]==10
silent=latest(two,[0]*5,[0]*5,True)
assert review(silent,[two,two,silent])["reason"]=="unconfirmed"
assert "review" not in review(silent,[two,two,silent])
assert review(outside,[inbound(11,rows[2]),two,outside])["reason"]=="conflict"
assert "review" not in review(outside,[two,outside])

async def main():
    store=AsyncMock()
    book=Book(store)
    await book.edit(0,cfg)
    obj=lib["PortTest"](NS(clients=lambda:rows[:3],settings={},lock=asyncio.Lock(),snapshot=dict(ports=counters({9})[0][1])),book,lambda:{rows[0]["ip"]},None,AsyncMock())
    async def read(settings,measure):
        return await measure(AsyncMock(side_effect=[x[1] for x in counters({9,12})]))
    obj.read=read
    class Clock:
        value=10
        async def sleep(self,seconds):
            self.value+=seconds
    clock=Clock()
    g=obj.run.__globals__
    g["monotonic"]=lambda:clock.value
    g["asyncio"]=NS(sleep=clock.sleep,CancelledError=asyncio.CancelledError)
    g["echo"]=AsyncMock(return_value=True)
    hass=NS(async_create_background_task=lambda coro,name:asyncio.create_task(coro))
    assert obj.start(hass)
    assert not obj.start(hass)
    await obj.job
    assert obj.view()["state"]=="done"
    assert [r["port"] for r in obj.view()["results"]]==[9,9]
    assert [x.args[1] for x in g["echo"].call_args_list]==[7,13,7,13]
    assert book.view()["links"]==cfg["links"]
    obj.store.async_load.return_value=obj.store.async_save.call_args.args[0]
    restored_test=lib["PortTest"](obj.switch,book,obj.exclude,read,obj.store)
    await restored_test.load()
    assert restored_test.view()["state"]=="archive"
    assert restored_test.view()["results"][0]["runs"]==1
    clock.value+=20
    assert restored_test.start(hass)
    await restored_test.job
    assert restored_test.view()["results"][0]["confidence"]=="repeat"
    assert not restored_test.recent(dict(mac=b,ip="192.168.10.55"))
    restored_test.history[0]["at"]=0
    restored_test.prune()
    assert len(restored_test.history)==3
    # A user maps a device during the first burst. Only that MAC drops
    # out, and the next endpoint is measured with the current settings.
    for saved_mac in (b,c,d):
        live=Book(AsyncMock())
        await live.edit(0,cfg)
        monitor=lib["PortTest"](obj.switch,live,obj.exclude,read)
        async def edit_on_echo(ip,count):
            if live.data["revision"]==1:
                before=live.view()
                after=await live.edit(1,dict(cfg,links={**cfg["links"],"10":saved_mac}))
                monitor.after_save(before,after)
            return True
        g["echo"]=AsyncMock(side_effect=edit_on_echo)
        assert monitor.start(hass)
        await monitor.job
        current=monitor.view()
        assert current["state"]=="done" and current["revision"]==2
        expected={b,c}-{saved_mac}
        assert {r["mac"] for r in current["results"]}==expected
        assert {r["mac"] for r in monitor.history}==expected
        assert all(r["port"]==9 for r in current["results"])
        assert g["echo"].await_count=={b:3,c:2,d:4}[saved_mac]
    grouped=dict(cfg,links={**cfg["links"],"9":b},branches={"9":[c]})
    for invalid in ({"9":[a]},{"9":[b]},{"9":[c,c]},{"24":[c]},{"20":[d]}):
        try: await book.edit(1,dict(grouped,branches=invalid))
        except ValueError: pass
        else: raise AssertionError
    await book.edit(1,grouped)
    assert not obj.view()["results"]
    store.async_load.return_value=store.async_save.call_args.args[0]
    restored=Book(store)
    await restored.load()
    assert restored.view()["branches"]=={"9":[c]}
    assert restored.view()["links"]["12"]==a
    try: await restored.edit(2,cfg)
    except ValueError: pass
    else: raise AssertionError
    assert lib["targets"](rows[:3],restored.data,set())=={}
asyncio.run(main())
print("OK: dual pulse, noisy/ambiguous matches, excluded addresses, shared links and restoration")
