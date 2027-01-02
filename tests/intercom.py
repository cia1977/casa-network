from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
import runpy,time
m=runpy.run_path(str(Path(__file__).resolve().parents[1]/"custom_components/casa_network/intercom.py"))
store={}
t=time.time()-100
def stamp(n):return datetime.fromtimestamp(n,timezone.utc).isoformat()
watch=m["Intercom"](store,["camera.demo"])
ring,call,motion,binary=m["WATCH"]
assert not watch.observe(ring,None,stamp(t-50),t)
assert not watch.observe(call,'unavailable','ringing',t)
assert watch.observe(ring,'unknown',stamp(t),t)
assert watch.observe(call,'idle','ringing',t+1)
assert len(watch.data['calls'])==1 and watch.data['calls'][0]['call']==watch.data['calls'][0]['ring']==1
assert watch.observe(ring,stamp(t),stamp(t+2),t+2)
assert watch.data['calls'][0]['ring']==2
assert watch.observe(call,'idle','ringing',t+10)
assert len(watch.data['calls'])==2
assert watch.observe(motion,None,stamp(t+11),t+11)
assert watch.observe(binary,'off','on',t+12)
assert not watch.observe(binary,'on','off',t+13)
watch=m['Intercom'](store,['camera.demo'])
assert len(watch.data['calls'])==2
for i in range(60):watch.observe(binary,'off','on',t+20+i)
v=watch.view({'camera.demo':SimpleNamespace(state='idle')}.get,t+100)
assert len(v['log'])==40 and v['cameras']['camera.demo']=='idle'
assert watch.view({}.get,t+90000) is None
print('OK')
