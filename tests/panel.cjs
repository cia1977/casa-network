const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict');
const code=fs.readFileSync(__dirname+'/../custom_components/casa_network/panel.js','utf8');
class Element {
 attachShadow(){this.shadowRoot={addEventListener(){},querySelector(){return null}}}
}
const ctx={HTMLElement:Element,customElements:{get(){},define(k,c){ctx.Panel=c}}};
vm.runInNewContext(code,ctx);
for(const [unit,value] of [['°F',25.6],['°C',78]])assert.equal(ctx.modemCelsius({state:'78',attributes:{unit_of_measurement:unit}}),value);
assert(Number.isNaN(ctx.modemCelsius(undefined)));
const time=(n,state)=>({last_changed:new Date(n).toISOString(),state});
let x=ctx.timeline([time(100,'on'),time(300,'unavailable'),time(400,'off'),time(900,'on')],0,1000);
assert.deepEqual([x.up,x.down,x.unknown],[300,500,200]);
assert.equal(ctx.timeline([],0,500).unknown,500);
assert.equal(ctx.timeline([time(10,'off')],100,200).down,100);
(async()=>{
 const p=new ctx.Panel();p.isConnected=true;
 p.panel={config:{sources:{online:'binary_sensor.link',rx:'sensor.rx'}}};
 const states={'binary_sensor.link':{state:'on'},'sensor.rx':{state:'0',attributes:{unit_of_measurement:'<test>'}}};
 let requests=0;
 p.hass={user:{is_admin:true},states,callApi:async(method,url)=>{
  requests++;assert.equal(method,'GET');assert.match(url,/^history\/period\//);
  return Object.entries(states).map(([entity_id,v])=>[{entity_id,...time(Date.now()-10000,v.state)}])
 }};
 await p.refresh();
 assert.match(p.shadowRoot.innerHTML,/&lt;test&gt;/);
 assert.match(p.shadowRoot.innerHTML,/100%/);
 assert.match(p.shadowRoot.innerHTML,/svg/);
 for(const [i,t] of ['Internet és router','Synology RT6600ax','KAON','Merevlemezek'].entries()){
  p.tab=i;p.draw();assert.ok(p.shadowRoot.innerHTML.includes(t))
 }
 p.panel={config:{sources:{}}};const before=requests;await p.refresh();assert.equal(requests,before);
 assert.ok(p.shadowRoot.innerHTML.includes('Nincs beállítva'));
 console.log('OK: four views, history, missing data, output escaping');
})().catch(err=>{console.error(err);process.exitCode=1})
const ports=new ctx.Panel();
ports.cfg={sources:{nat:'binary_sensor.nat',lan1:'binary_sensor.lan1'}};
ports.h={states:{'binary_sensor.nat':{state:'on'},'binary_sensor.lan1':{state:'off'}}};
assert.match(ports.metric('nat'),/Igen/);
assert.match(ports.metric('lan1'),/Nincs kapcsolat/);
assert.doesNotMatch(ports.metric('lan1'),/Kiesés/);
ports.h.states['binary_sensor.lan1']={state:'on',attributes:{link_speed_mbps:1000}};
assert.match(ports.metric('lan1'),/Mbit/);
ports.cfg.sources.external='binary_sensor.external';
ports.h.states['binary_sensor.external']={state:'unavailable'};
assert.match(ports.metric('external'),/Nincs adat/);
ports.h.states['binary_sensor.external']={state:'on'};
assert.match(ports.metric('external'),/Engedélyezve/);
const modemPanel = new ctx.Panel();
modemPanel.isConnected=true;
modemPanel.h={user:{is_admin:true},states:{}};
modemPanel.cfg={model:'KAON QuantumWide',sources:{}};
modemPanel.tab=2;
modemPanel.draw();
assert.match(modemPanel.shadowRoot.innerHTML,/KAON QuantumWide/);
assert.match(modemPanel.shadowRoot.innerHTML,/pontos típus ismeretlen/);
modemPanel.cfg={cg:true,model:'KAON CG3006',sources:{ds_count:'sensor.ds_count',cm_status:'sensor.result',errors:'sensor.err'}};
modemPanel.h.states={'sensor.ds_count':{state:'1',attributes:{channels:[{id:2,mhz:432,power:-3,snr:35,errors:0}]}},'sensor.result':{state:'ok'},'sensor.err':{state:'0'}};
modemPanel.draw();
assert.match(modemPanel.shadowRoot.innerHTML,/Sikeres/);
assert.match(modemPanel.shadowRoot.innerHTML,/<td>432<\/td>/);
assert.match(modemPanel.shadowRoot.innerHTML,/<td>0<\/td>/);
assert.match(modemPanel.shadowRoot.innerHTML,/Vételi szint · min/);
for(const model of [undefined,'KAON QuantumWide','KAON CG3006']){
 modemPanel.cfg={model,sources:{}};
 modemPanel.draw();
 assert.match(modemPanel.shadowRoot.innerHTML,/href="\/config\/integrations\/add\?domain=casa_network"/);
 assert.match(modemPanel.shadowRoot.innerHTML,/Modem hozzáadása és bejelentkezés/);
}
modemPanel.h.panels={'casa-modem':{}};
modemPanel.draw();
assert.match(modemPanel.shadowRoot.innerHTML,/Részletek és csatornák/);
assert.doesNotMatch(modemPanel.shadowRoot.innerHTML,/href="\/casa-modem"/);
(async()=>{
 const p=new ctx.Panel();
 p.isConnected=true;p.tab=2;p.cfg={sources:{us:'sensor.manual'}};
 const entry={model:'kaon_cg3006',ds_status:'format',entities:[
  {domain:'sensor',key:'upstream_channels',entity_id:'sensor.renamed'},
  {domain:'sensor',key:'us_power_max',entity_id:'sensor.max'},
  {domain:'sensor',key:'temperature',entity_id:'sensor.modem'}]};
 const entries=[entry];
 p.h={user:{is_admin:true},panels:{'casa-modem':{}},states:{
  'sensor.manual':{state:'33'},'sensor.renamed':{state:'6'},
  'sensor.modem':{state:'79',attributes:{unit_of_measurement:'°C'}}},
  callWS:async q=>{assert.equal(q.type,'casa_network/dashboard');return {entries}},
  callApi:async()=>[]};
 await p.refresh();
 assert.equal(p.ids.us,'sensor.manual');
 assert.equal(p.ids.us_count,'sensor.renamed');
 assert.match(p.shadowRoot.innerHTML,/79 °C/);
 assert.match(p.shadowRoot.innerHTML,/feldolgozható/);
 assert.doesNotMatch(p.shadowRoot.innerHTML,/Nincs beállítva/);
 p.tab=0;await p.refresh();assert.match(p.shadowRoot.innerHTML,/79 °C/);
 entries.push(entry);await p.refresh();assert.equal(p.ids.us_count,undefined);
 console.log('OK: CG3006 auto mapping, manual override, missing downstream, multiple modems');
})().catch(err=>{console.error(err);process.exitCode=1});
const missing=new ctx.Panel();
missing.kaon=true;missing.autoModem={ds:'sensor.signal'};
missing.cfg={sources:{}};
missing.h={states:{'sensor.signal':{state:'unavailable'}}};
missing.history={'sensor.signal':[time(Date.now()-10000,'7.4'),time(Date.now(),'unavailable')]};
assert.match(missing.metric('ds'),/Korábbi adat/);
assert.match(missing.metric('ds'),/7,4 dBmV/);
missing.history['sensor.signal']=[time(Date.now()-90000000,'7.4')];
assert.match(missing.metric('ds'),/Nincs adat/);
missing.h.states['sensor.signal'].state='8';
assert.doesNotMatch(missing.metric('ds'),/Korábbi adat/);
assert.match(ctx.readReason('http_503'),/HTTP hibakód 503/);
assert.match(ctx.readReason('rpc_-32001'),/JSON-RPC hibakód -32001/);
assert.equal(ctx.readReason('untrusted message'),'');
(async()=>{
 const p=new ctx.Panel(),sent=[];
 p.telekom={id:'demo',bands:[true,false]};
 assert.match(p.wifiControls(),/Telekom Wi-Fi/);
 assert.equal((p.wifiControls().match(/role="switch"/g)||[]).length,2);
 p.h={callWS:async q=>{sent.push(q);return {enabled:q.enabled}}};
 ctx.window={confirm:()=>false};await p.toggleBand(0);assert.equal(sent.length,0);
 ctx.window.confirm=()=>true;await p.toggleBand(0);await p.toggleBand(1);
 assert.deepEqual(p.telekom.bands,[false,true]);
 p.h.callWS=async()=>({enabled:false});
 await p.toggleBand(0);assert.equal(p.telekom.bands[0],false);
 assert.match(p.wifiMsg,/nem igazolható/);
 assert.deepEqual(sent.map(q=>[q.type,q.band,q.enabled,q.confirmed]),[
  ['casa_network/primary_wifi',0,false,true],['casa_network/primary_wifi',1,true,true]]);
 p.telekom.bands=[null,null];await p.toggleBand(0);assert.equal(sent.length,2);
 console.log('OK: Telekom Wi-Fi panel, confirmation, command scope, unavailable states');
})().catch(err=>{console.error(err);process.exitCode=1});

{
 const unit={mac:'02:A1:00:00:00:01',name:'deco-M4R',ip:'192.168.10.2',online:true,link:'ethernet'};
 const s={'device_tracker.phone':{state:'home',attributes:{device_type:'client',deco_mac:'02-a1-00-00-00-01',mac:'02-a1-00-00-00-02',connection_type:'band2_4'}}};
 const read=()=>ctx.decoSnapshot(s,[unit]);
 assert.equal(read().members['02:A1:00:00:00:02'].band,'Wi-Fi 2,4 GHz');
 s['device_tracker.phone'].state='not_home';
 assert.equal(Object.keys(read().members).length,0);
 s['device_tracker.phone'].state='home';
 s['device_tracker.phone'].attributes.deco_mac='02-A1-00-00-00-03';
 assert.equal(Object.keys(read().members).length,0);
 assert.equal(ctx.decoSnapshot(s,[]),null);
 console.log('OK: Deco parent matching and offline exclusion')
}
{
 const p=new ctx.Panel();
 p.showDiscovery=true;
 p.ports={ports:[],clients:[{mac:'a',name:'<test>'},{mac:'b'}],traffic:{state:'ready',minimum:12,window:16,details:{a:{count:9,status:'partial'}}}};
 const html=p.discoveryView();
 assert.match(html,/9 \/ 12 · Hiányos mérés/);
 assert.match(html,/Nincs SRM-csomagadat/);
 assert.match(html,/&lt;test&gt;/);
 console.log('OK: discovery diagnostics');
}
{
 const panel=new ctx.Panel();
 const d={calls:[{at:50,ring:2,call:1}],log:[{at:50,kind:'ring'}],states:{ring:'unknown',call:'idle',binary:'off'},cameras:{'camera.test':'<test>'}};
 assert.equal(panel.intercomView(d),'');
 panel.h={user:{is_admin:true}};
 assert.match(panel.intercomView(d),/1 eset/);
 assert.match(panel.intercomView(d),/&lt;test&gt;/);
 d.calls[0].ring=1;
 assert.match(panel.intercomView(d),/0 eset/);
}
