// Casa Network · HA state, history and confirmed modem Wi-Fi controls.
const names = {
 cm_status:"Modem lekérdezése",ds_count:"Vételi csatornák",us_count:"Adási csatornák",ds_max:"Vételi szint · max.",us_min:"Adási szint · min.",
 external:"Külső SRM-hozzáférés",nat:"NAT mögött",wanport:"WAN port",lan1:"LAN 1",lan2:"LAN 2",lan3:"LAN 3",lan4:"LAN 4",
 online:"WAN-kapcsolat", latency:"Válaszidő",rx:"Letöltés",tx:"Feltöltés",clients:"Kliensek",wifi24:"2,4 GHz",wifi5:"5 GHz",wired:"Vezetékes",rcpu:"Router CPU",rram:"Router RAM",
 cable:"DOCSIS",ds:"Letöltési jelszint",us:"Feltöltési jelszint",snr:"Jel-zaj viszony",errors:"Javíthatatlan hibák",modem_temp:"Modemhőmérséklet",modem_uptime:"Üzemidő",
 cpu:"CPU",ram:"Memória",temp:"Hőmérséklet",volume:"1. kötet",space:"Kötethasználat",used:"Felhasznált hely",nasrx:"NAS letöltés",nastx:"NAS feltöltés",
 hacpu:"CPU",hatemp:"Hőmérséklet",disk:"Szabad SSD",backup:"Utolsó mentés"
};
for(let i=1;i<=4;i++){names['drive'+i]='HDD '+i;names['temp'+i]='HDD '+i+' hőmérséklet'}
const escapeText=x=>String(x).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const valid=s=>s && !['unavailable','unknown',''].includes(s.state);
function modemCelsius(sensor){
 const raw=sensor?.state,unit=sensor?.attributes?.unit_of_measurement;
 if(raw==null||!String(raw).trim()||!Number.isFinite(+raw))return NaN;
 if(unit==='°F'||unit==='F')return Math.round((+raw-32)*50/9)/10;
 if(unit==='K')return Math.round((+raw-273.15)*10)/10;
 return !unit||unit==='°C'||unit==='C'?+raw:NaN;
}
const fmt=x=>Number(x).toLocaleString('hu-HU',{maximumFractionDigits:2});
const when=t=>new Date(t).toLocaleString('hu-HU',{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'});
const duration=t=>t<60000?Math.round(t/1000)+' mp':Math.floor(t/60000)+' perc';
function timeline(rows,start,end){
 let last=start,status='unknown',up=0,down=0;
 const spans=[];
 function add(stop){
   const ms=stop-last;
   if(ms<=0)return;
   if(status==='on')up+=ms;
   if(status==='off')down+=ms;
   spans.push({start:last,end:stop,status});last=stop;
 }
 for(const r of rows){
   const t=Date.parse(r.last_changed||r.last_updated);
   if(!Number.isFinite(t)||t>end||t<last&&t>start)continue;
   const next=['on','off'].includes(r.state)?r.state:'unknown';
   if(next!==status){add(Math.max(start,t));status=next}
 }
 add(end);
 return {spans,up,down,unknown:end-start-up-down};
}
function portLed(port,stale){
 const mode=stale?'unknown':port.enabled===false||port.speed===0?'down':port.speed>0?'up':'unknown';
 const busy=mode==='up'&&port.pps>0;
 const label=mode==='unknown'?'Nincs friss állapot':mode==='down'?(port.enabled===false?'Letiltva':'Nincs kapcsolat'):
  'Aktív kapcsolat'+(busy?' · Forgalom az előző mérés óta':'');
 return `<span class="port-led ${mode}${busy?' busy':''}" role="img" aria-label="${label}" title="${label}" style="--pace:${Math.max(.45,3/(1+Math.log10(1+(port.pps||0))))}s;--delay:-${(+port.port*397)%2600}ms"></span>`
}
const css=`
.panbox{overflow:auto;cursor:grab;height:405px;background:#10101480;border-radius:20px;margin-top:12px;overscroll-behavior:contain}.panbox:active{cursor:grabbing}.panmap{width:max-content;min-width:100%;text-align:center;padding:18px;user-select:none}.panbranches{display:flex;border-top:1px solid #ffda9088;margin-top:14px}.panbranch{position:relative;padding:32px 5px 0;width:180px}.panbranch:before{content:'';position:absolute;top:0;left:50%;height:28px;width:2px;background:#ffda90aa}.panbranch.broken:before{background:#ff7761;width:4px}.panbranch.broken b{color:#ff998b}.panbranch button{width:100%;padding:12px 5px;margin-top:6px;overflow-wrap:anywhere;display:block}.panbranch small{display:block}
.ratings{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,190px),1fr));gap:16px;margin:12px 0}
.ratings progress{width:100%;height:8px;accent-color:#85dfc7}.ratings b{float:right}.ratings small{overflow-wrap:anywhere}
.switchroot{padding:18px 10px 0;border-top:3px solid #e8bb70}.nested{margin-left:13px;border-left:1px solid #e8bb7088;padding-left:6px}
.panbranch .arrows{display:flex;justify-content:center;gap:6px}.arrows button.pill{width:42px;padding:4px}
@keyframes packets{to{background-position:0 15px}}
@media(prefers-reduced-motion:no-preference){.panbranch.moving:before{background:repeating-linear-gradient(#80e1c5 0 7px,transparent 7px 15px);animation:packets var(--pace,1.2s) linear infinite}}
@media(max-width:720px){main .quality-grid{grid-template-columns:1fr}}

.quality-grid,.health-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,290px),1fr));gap:10px;margin:12px 0}
.health-grid{align-items:start}
.health-grid article{position:relative;text-align:left}
.health-grid article:has([aria-expanded=true]){border-color:#dfb767}
.health-grid button[data-check]{background:none;border:0;color:inherit;font:inherit;font-weight:bold;text-align:left;padding:0;cursor:pointer}
.health-grid button[data-check]:after{content:'';position:absolute;inset:0;border-radius:20px}
.health-grid .copy-ip,.check-details{position:relative;z-index:1}
.check-details{margin-top:12px;border-top:1px solid #ffffff20;padding-top:10px;max-height:300px;overflow:auto}
.health-grid .good:before{content:'';display:inline-block;width:7px;height:7px;margin:0 6px 1px 0;border-radius:50%;background:#76e3bf;box-shadow:0 0 7px #76e3bf}
@media(prefers-reduced-motion:no-preference){.health-grid .good:before{animation:casaPulse 2.4s ease-in-out infinite}}
@keyframes casaPulse{50%{opacity:.42;box-shadow:none}}
.health-grid small{display:block}.quality-grid{grid-template-columns:repeat(2,minmax(0,1fr))}
.health-grid .block,.quality-grid .block{margin:0;min-width:0;overflow-wrap:anywhere}
button.copy-ip{border:0;background:transparent;box-shadow:none;padding:2px 0;margin:0;text-align:left;color:inherit;font:inherit;overflow-wrap:anywhere;white-space:normal}
button.copy-ip:hover{text-decoration:underline;color:#ffda90}summary[data-fold]{cursor:pointer}

.traffic .line{flex-wrap:wrap;gap:8px}.traffic .pill{white-space:normal;overflow-wrap:anywhere;max-width:100%}.traffic .pill[aria-pressed=true]{border-color:#f6cb83;color:#f6cb83}
.portbars{display:flex;height:110px;gap:1%;margin:12px 0 4px;background:repeating-linear-gradient(to top,#ffffff16 0 1px,transparent 1px 25%)}
.barpair{flex:1;min-width:0;display:flex;align-items:flex-end;justify-content:center;max-width:15%;color:#999}.barpair i{width:45%;max-width:28px;background:#80e1c5;border-radius:3px 3px 0 0}.barpair i+i{background:#eec178}

.bands{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,290px),1fr));gap:12px}
.band{padding:18px;text-align:left;display:flex;align-items:center;gap:14px}
.band:disabled{opacity:.65;cursor:default}.band:enabled:hover{border-color:var(--gold)}
.band i{margin-left:auto;background:#55555c;padding:4px;border-radius:20px;min-width:48px}
.band i:before{content:"";display:block;width:20px;height:20px;border-radius:100%;background:#fff}
.band[aria-checked=true] i{background:#bc852d}.band[aria-checked=true] i:before{transform:translateX(20px)}
.modem-nav{display:flex;gap:4px;padding:4px;border:1px solid #ffcf7638;background:#111114;border-radius:22px;width:fit-content;max-width:100%;margin:0 auto 15px}
.modem-nav button{padding:9px 16px;border-radius:18px;color:#ddd;font-size:14px}
.modem-nav [aria-pressed=true]{background:#ffcf7824;color:#ffda90;box-shadow:inset 0 0 0 1px #ffcf7666}
.open-modem{display:block;color:#ffda94;border-radius:20px;padding:18px;border:1px solid #ffc36770;background:linear-gradient(145deg,#70400eaa,#20180eee);font-weight:bold}
:host{display:block;color:#fffbf6;background:radial-gradient(ellipse at 98% 56%,#55301c75,transparent 55%),linear-gradient(145deg,#16181c,#0d0e11 68%);height:100%;overflow:auto;font:15px/1.45 system-ui;--gold:#ffda90;--muted:#d0ccca;color-scheme:dark}
*{box-sizing:border-box}main{max-width:1510px;margin:auto;padding:clamp(12px,2.4vw,36px);padding-bottom:80px}
header,nav,.line,.legend{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
header{margin-bottom:20px}h1,h2,p{margin:0}h1{font-size:clamp(25px,3vw,34px);letter-spacing:-.7px}ha-icon{color:var(--gold);--mdc-icon-size:26px}
small,p,.empty{color:var(--muted)}small{font-size:13px}.right{margin-left:auto}button{color:inherit;font:inherit;cursor:pointer;background:none;border:0}
button:focus-visible{outline:3px solid #ffdc93;outline-offset:-4px}
nav{display:grid;grid-template-columns:repeat(auto-fit,minmax(108px,1fr));margin-bottom:22px}
.glass,nav button{background:radial-gradient(ellipse at 23% -18%,#ffffff38,transparent 58%),linear-gradient(148deg,#303035eb,#141418e8 76%);border:1px solid #fff0d64d;border-radius:26px;box-shadow:inset 0 2px 3px #ffffff65,inset 0 -4px 10px #0005,inset 0 0 0 3px #ffffff08,0 5px 14px #0003}
nav button{padding:11px 6px;font-weight:600;min-height:46px}
nav [aria-pressed=true]{background:radial-gradient(ellipse at 25% -15%,#fff3cc66,transparent 58%),linear-gradient(145deg,#965f1d,#412506);border-color:#ffda8b}
h2{font-size:19px;margin:22px 0 10px}.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}
.metric{padding:18px;text-align:left;min-width:0;overflow-wrap:anywhere;display:flex;flex-direction:column;justify-content:center;gap:6px;min-height:112px}
.metric:disabled{cursor:default}.metric:enabled:hover{border-color:var(--gold)}
strong{font-size:clamp(19px,2vw,29px);font-weight:600;line-height:1.24}
.good{color:#86e6c6}.bad{color:#ff998b}.none{color:#cbc5c0;font-size:16px}.gold{color:var(--gold)}
.block{padding:20px;margin-top:16px}.track{display:flex;border-radius:8px;overflow:hidden;height:13px;margin:18px 0 12px}
.track i{background:#747781}.track .on{background:#70d9ba}.track .off{background:#ff8878}
.legend{gap:10px 24px;font-size:14px}.log{border-top:1px solid #ffffff25;margin-top:10px;padding-top:10px}
svg{display:block;width:100%;height:130px;margin:12px 0;background:repeating-linear-gradient(transparent 0 31px,#ffffff17 31px 32px)}
table{width:100%;margin-top:16px;border-collapse:collapse;font-variant-numeric:tabular-nums}th,td{text-align:right;padding:9px;border-bottom:1px solid #ffffff20}th{color:var(--gold)}.chart{display:grid;gap:14px;grid-template-columns:repeat(2,minmax(0,1fr))}
a{color:var(--gold)}.note{margin-top:20px;font-size:14px}
.pill{padding:7px 13px;border:1px solid #ffd58770;border-radius:22px;margin:3px}.pill[aria-pressed=true]{background:#724b18;color:#ffe1a6}
select[data-assignment]{display:block;width:100%;max-width:100%;box-sizing:border-box;margin:8px 0;padding:10px;border:1px solid #75654e;border-radius:10px;color:#fff;background:#232329;font:inherit}
.match-info{margin:12px 0;overflow-wrap:anywhere}.match-info .line{padding:7px 0;border-bottom:1px solid #ffffff20}.match-info>small{display:block;margin-top:8px}.ports{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:7px;margin-top:18px}
.ports button{position:relative;padding:12px 3px;border-radius:13px;font-size:14px}.ports b{font-size:21px}.ports small{display:inline-block;max-width:95%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.port-led{position:absolute;top:7px;left:7px;width:8px;height:8px;border-radius:50%;color:#9ba1a8;background:currentColor;box-shadow:0 0 0 1px #0009,0 0 6px currentColor;pointer-events:none}
.port-led.up{color:#55fa93}.port-led.down{color:#ffd447}
@keyframes portActivity{0%,62%,77%,100%{opacity:1}68%{opacity:.32}}
@media(prefers-reduced-motion:no-preference){.port-led.busy{animation:portActivity var(--pace,2.6s) ease-in-out var(--delay) infinite}}
@media(max-width:550px){.port-led{width:6px;height:6px;left:5px;top:5px}}
.ports .port-icon{position:absolute;right:5px;top:4px;--mdc-icon-size:15px;color:var(--gold);pointer-events:none}.ports [aria-pressed=true]{outline:2px solid currentColor}
@media(max-width:1100px){.ports{grid-template-columns:repeat(6,minmax(0,1fr))}}
@media(max-width:550px){.ports{grid-template-columns:repeat(4,minmax(0,1fr))}}
@media(max-width:920px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.chart{grid-template-columns:1fr}}
.spine{display:flex;justify-content:center;align-items:center;margin:20px auto 0}
.node{min-width:0;overflow-wrap:anywhere;display:flex;text-align:left;align-items:center;gap:12px;padding:13px 22px;position:relative}
.node+.node{margin-left:34px}.node+.node:before{content:"";position:absolute;right:100%;width:35px;height:2px;background:#d7ad64}
.topology small,.directory td small{display:block;margin:3px 0}
dialog{background:#202127;color:#fff;border:1px solid #ffffff50;border-radius:20px;padding:24px;width:min(380px,90%)}
dialog::backdrop{background:#0009}dialog input,dialog select{display:block;width:100%;margin:6px 0 16px;padding:10px;border-radius:9px;color:white;background:#313137;border:1px solid #ffffff44}
.event{overflow-wrap:anywhere;border-top:1px solid #ffffff20;padding:8px 0}
@media(min-width:1900px){main{max-width:2100px}.health-grid{grid-template-columns:repeat(4,minmax(0,1fr))}}
.health-grid{align-items:stretch}.health-grid article{min-height:110px}
summary{cursor:pointer}main.wide{max-width:none;width:100%}
.wide .branch{align-self:stretch;padding:10px;display:flex;align-items:center;justify-content:center;flex-direction:column}
.wide .note{margin-top:8px}.wide .spine{margin-top:10px}
.tree{margin:12px 0;border-top:1px solid #ffffff24;padding-top:12px}
.tree .ports{margin:8px 0 12px}.tree .ports button{padding:7px 3px;min-width:0;min-height:44px}
.tree .ports b{font-size:16px}.tree .ports small{display:block;margin:auto;font-size:12px}
.tree .ports button:hover{border-color:var(--gold)}
.folds,.leaves{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:8px;align-items:start}
.folds details{border-radius:14px;background:#0002;border:1px solid #ffffff20;min-width:0}
.nvr summary{padding:10px 0 0;color:var(--gold)}.nvr .leaves{padding:12px 0 0}.folds summary{padding:10px 14px;overflow-wrap:anywhere;font-weight:600}
.folds details[open]{grid-column:1/-1}.leaves{padding:0 12px 12px}
.twig{border-left:2px solid #cfaf778c;padding:4px 10px;overflow-wrap:anywhere}
.twig ha-icon,.directory ha-icon{--mdc-icon-size:18px;margin-right:6px;color:var(--gold)}
.directory button[data-profile]{float:right;width:34px;height:34px;border-radius:50%;padding:0}
.directory button[data-profile] ha-icon{margin:0}.directory button[data-profile]:hover{background:#ffda9030}
.directory td{padding:5px 8px}.directory td small{margin:0}.directory .filters button{font-size:14px}
.directory .filters{display:flex;flex-wrap:wrap;gap:3px}.directory .filters button{margin:0}
.directory [hidden]{display:none}
dialog.viewer{width:min(960px,95vw);padding:12px}.disk{margin:8px 0}.disk progress{flex:1;min-width:60px;height:12px;accent-color:#88e1c4}
#nvr .leaves{padding:10px 0}#nvr{overflow-wrap:anywhere}#nvr small{display:block;color:var(--muted)}
@media(min-width:651px){.branches.has-nvr{grid-template-columns:repeat(4,minmax(0,1fr))}.branches.has-nvr:after{left:calc(12.5% - 6px);right:calc(12.5% - 6px)}.branches.has-nvr.with-deco{grid-template-columns:repeat(5,minmax(0,1fr))}.branches.has-nvr.with-deco:after{left:calc(10% - 6.4px);right:calc(10% - 6.4px)}}
.branches{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;position:relative;padding-top:42px}
.branches.with-deco{grid-template-columns:repeat(4,minmax(0,1fr))}
.branches.with-deco:after{left:calc(12.5% - 6px);right:calc(12.5% - 6px)}
.deco{border-color:#d1a45988;background:linear-gradient(150deg,#85572140,#11111688)}
.branches:before,.branches:after,.branch:before{content:"";position:absolute;background:#cfaf778c}
.branches:before{top:0;height:21px;width:1px;left:50%}
.branches:after{top:20px;height:1px;left:calc(16.6667% - 5.33px);right:calc(16.6667% - 5.33px)}
.branch{position:relative;border:1px solid #ffffff26;background:#0d0e124d;border-radius:16px;padding:14px;align-self:start;overflow-wrap:anywhere}
.branch:before{left:50%;width:1px;height:22px;bottom:100%}
.branch ha-icon{display:block;margin:0 auto 6px;width:26px}
.branch span{display:block;text-align:left;padding:6px;border-top:1px solid #ffffff15}
.branch:hover,.node:hover,.branch[aria-pressed=true]{border-color:var(--gold);background-color:#66400950}
.directory input{border:1px solid #ffda9066;border-radius:22px;background:#121316aa;padding:11px 16px;color:inherit;width:min(350px,100%);font:inherit}
.directory table{table-layout:fixed;margin-bottom:12px}.directory td,.directory th{text-align:left;overflow-wrap:anywhere}
.filters{margin-top:12px}.directory tr[hidden]{display:none}
@media(max-width:1000px){nav{grid-template-columns:repeat(3,minmax(0,1fr))}.directory thead{display:none}.directory tr{display:grid;grid-template-columns:1fr 1fr;border-top:1px solid #ffffff30;padding:8px 0}.directory td{padding:5px;border:none;font-size:14px}.directory td small{font-size:12px}}
@media(max-width:650px){.branches{display:flex;flex-direction:column;gap:8px;padding:12px 0 0 14px;border-left:1px solid #cfaf778c;margin-left:12px}.branch{width:100%;text-align:left}.branch ha-icon{float:left;margin-right:10px}.branch span{clear:both}.branches:before,.branches:after{display:none}.branch:before{height:1px;width:15px;left:-15px;top:24px}.spine{flex-direction:column;align-items:stretch}.node+.node{margin:14px 0 0}.node+.node:before{left:24px;width:1px;height:15px;bottom:100%}}
@media(max-width:580px){nav{grid-template-columns:1fr 1fr}.metric,.block{padding:14px;border-radius:20px}.grid,nav{gap:8px}.right{margin-left:0}header small{width:100%}}
`;
const modemKeys={
 ds_power_min:'ds',ds_power_max:'ds_max',us_power_min:'us_min',us_power_max:'us',
 snr_min:'snr',ds_uncorrectable:'errors',temperature:'modem_temp',uptime:'modem_uptime',
 downstream_channels:'ds_count',upstream_channels:'us_count'
};
const modemRoute=h=>['casa-modem','casa-modem-modems','casa-modem-monitor'].find(path=>h?.panels?.[path]);
const reception=['ds_count','ds','snr','errors'];
function readReason(code){
 if(typeof code!=='string')return '';
 const known={
  cg_timeout_443:'Lejárt a válaszidő.',cg_connection_443:'Megszakadt a HTTPS-kapcsolat.',
  cg_pin_443:'A tanúsítvány ujjlenyomata eltér.',cg_tls_443:'TLS-kapcsolati hiba.',
  cg_refused_443:'A modem elutasította a kapcsolatot.',cg_data_empty:'Üres válasz.',
  cg_data_html:'A modem weboldalt küldött.',cg_data_gzip:'Sérült tömörített válasz.',
  cg_data_syntax:'Hiányos vagy hibás JSON.',cg_data_shape:'Hiányzik az eredmény.',
  cg_data_large:'Túl nagy válasz.',cg_data_id:'Hibás vagy hiányzó kérésazonosító.',
  cg_data_version:'Eltérő JSON-RPC-verzió.',channel_shape:'Ismeretlen csatornaválasz.',
  rpc_error:'JSON-RPC hiba.'
 };
 if(Object.hasOwn(known,code))return ' '+known[code];
 const match=/^(http|ubus|rpc)_(-?[0-9]{1,5})$/.exec(code);
 return match?' '+({http:'HTTP',ubus:'ubus',rpc:'JSON-RPC'})[match[1]]+' hibakód '+match[2]+'.':'';
}
const dsNotes={
 request:'A letöltési csatornák lekérése sikertelen volt.',
 format:'A letöltési csatornák válasza nem tartalmazott feldolgozható csatornalistát.',
 empty:'A modem üres letöltési csatornalistát adott.',
 unlocked:'Nincs szinkronizált letöltési csatorna.'
};
function decoSnapshot(states,rows,direct){
 const mac=value=>{
  const raw=String(value||'').replace(/[:-]/g,'').toUpperCase();
  return /^[A-F0-9]{12}$/.test(raw)&&raw!=='000000000000'?raw.match(/../g).join(':'):'';
 };
 const trackers=Object.entries(states).filter(([id,s])=>id.startsWith('device_tracker.')&&s.state==='home')
  .map(([,s])=>s.attributes||{});
 const nodes=trackers.filter(a=>a.device_type==='deco'&&mac(a.mac));
 const byMac=new Map(rows.map(d=>[d.mac,d]));
 const named=rows.filter(d=>/^deco[ _-]*m4r?(?:[ _-].*)?$/i.test((d.name||'').trim()));
 if(direct?.mac&&!direct.error){
  const existing=byMac.get(direct.mac)||named.find(d=>d.ip===direct.ip&&d.online);
  const device={...existing,online:true,mac:existing?.mac||direct.mac,link:'ethernet',ip:direct.ip,name:existing?.name||'Deco '+direct.model};
  return {device,model:direct.model||device.name,members:direct.members,tracked:true,direct:true}
 }
 // Match SRM by hardware address first. Only use IP for a unique named, online Deco.
 const matches=nodes.map(a=>{
  const candidates=named.filter(d=>d.online&&d.ip&&d.ip===a.ip_address);
  return {a,device:byMac.get(mac(a.mac))||(candidates.length===1?candidates[0]:null)}
 }).filter(m=>m.device);
 const match=matches.length===1?matches[0]:matches.find(m=>m.a.master===true);
 const device=match?.device||(named.length===1?named[0]:null);
 if(!device)return null;
 const parent=mac(match?.a.mac)||device.mac;
 const members={};
 if(device.online)for(const a of trackers){
  const key=mac(a.mac);
  if(!key||key===device.mac||a.device_type!=='client'||mac(a.deco_mac)!==parent)continue;
  const band=({band5:'Wi-Fi 5 GHz',band2_4:'Wi-Fi 2,4 GHz',wired:'LAN',band6:'Wi-Fi 6 GHz'})[a.connection_type];
  members[key]={down_speed:a.down_kilobytes_per_s,up_speed:a.up_kilobytes_per_s,band:typeof band==='string'?band:'Kapcsolódva',ip:String(a.ip_address||''),name:String(a.friendly_name||'')};
 }
 return {device,model:String(match?.a.device_model||device.name||'Deco'),members,tracked:!!match};
}
class CasaNetwork extends HTMLElement{
 constructor(){super();this.attachShadow({mode:'open'});this.tab=0;this.history={};this.seq=0;
 this.labels={};try{this.labels=JSON.parse(localStorage.getItem('casa-tplink-labels')||'{}')||{}}catch{}
 this.links={};
 this.shadowRoot.addEventListener('input',e=>{
  if(e.target.dataset.search!==undefined){this.limit=10;this.search=e.target.value;this.filterDevices()}
 });
 this.shadowRoot.addEventListener('change',e=>{
  if(e.target.dataset.compare!==undefined){this.loadTimeline(+e.target.value);return}
  const add=e.target.dataset.branchAdd;
  if(add&&!this.saving&&this.book){
   const value=e.target.value;
   if(value&&!this.owner(value)&&this.ports.clients?.some(c=>c.mac===value)&&this.links[add]&&this.links[add]!=='router'){
    this.setMembers(add,[...this.members(add),value]);this.persist()
   }
   return
  }
  const port=e.target.dataset.assignment;
  if(this.saving){this.draw();return}
  if(!port||!this.linkKey)return;
  const mac=e.target.value;
  if(mac==='router'?!this.ports.router:mac&&!this.ports.clients?.some(c=>c.mac===mac))return;
  this.saveLink(port,mac);
  this.draw()
 });
 this.shadowRoot.addEventListener('click',e=>{
  const fold=e.target.closest('summary[data-fold]');
  if(fold){this.folds??={};this.folds[fold.dataset.fold]=!fold.parentElement.open;return}
  if(e.target.closest('[data-log]'))this.logOpen=!e.target.closest('details').open;
  const b=e.target.closest('button');if(!b)return;
  if(b.dataset.settings){this.settings(b.dataset.settings==='restore');return}
  if(b.dataset.shift!==undefined&&this.admin&&this.book&&!this.saving){
   const i=+b.dataset.shift,j=i+Number(b.dataset.delta),order=[...this.order];
   if(order[i]&&order[j]){[order[i],order[j]]=[order[j],order[i]];this.persist(null,order)}
   return
  }
  if(b.dataset.pdf!==undefined&&this.admin){this.monthlyReport(+b.dataset.pdf);return}
  if(b.dataset.info!==undefined){this.deviceInfo(+b.dataset.info);return}
  if(b.dataset.pan!==undefined){this.panOpen=!this.panOpen;this.draw();return}
  if(b.dataset.zoom!==undefined){this.zoomLevel=+b.dataset.zoom?Math.max(.5,Math.min(2,(this.zoomLevel||1)+.25*Number(b.dataset.zoom))):1;this.draw();return}
  if(b.dataset.time!==undefined){this.timeOpen=!this.timeOpen;this.draw();if(this.timeOpen)this.loadTimeline();return}
  if(b.dataset.check!==undefined&&this.admin){
   this.openCheck=this.openCheck===b.dataset.check?null:b.dataset.check;
   this.draw();this.shadowRoot.querySelector('[data-check][aria-expanded="true"]')?.focus({preventScroll:true});return
  }
  if(b.dataset.quality){this.qualitySpan=+b.dataset.quality;this.draw();return}
  if(b.dataset.copy){this.copyValue(b);return}
  if(b.dataset.seen!==undefined){
   this.seenAt=this.book.events[0].at;
   try{localStorage.setItem(this.linkKey+'-seen',String(this.seenAt))}catch{}
   this.draw();return
  }
  if(b.dataset.more!==undefined){
   this.limit=+b.dataset.more;this.filterDevices();
   if(this.limit===10)this.shadowRoot.querySelector('.directory').scrollIntoView({block:'start'});
   return
  }
  if(b.dataset.live){this.live(b.dataset.live);return}
  if(b.dataset.nvr!==undefined){this.shadowRoot.querySelector('#nvr')?.scrollIntoView({block:'center'});return}
  if(b.dataset.tree!==undefined){this.treeOpen=!this.treeOpen;this.draw();return}
  if(this.saving)return;
  if(b.dataset.trafficSpan){this.trafficSpan=+b.dataset.trafficSpan;this.draw();return}
  if(b.dataset.rank){this.selectedPort=+b.dataset.rank;this.draw();return}
  if(b.dataset.restartSwitch){this.restartSwitch();return}
  if(b.dataset.testRun){this.portTest(b.dataset.testRun);return}
  if(b.dataset.detach){
   const port=b.dataset.detach;
   this.setMembers(port,this.members(port).filter(m=>m!==b.dataset.mac));this.persist();return
  }
  if(b.dataset.confirmPort||b.dataset.reviewPort){
   const manual=!!b.dataset.reviewPort,selected=b.dataset.reviewPort||b.dataset.confirmPort;
   const groups=this.testSuggestions(manual);
   if(manual){
    const rows=groups.get(+selected);
    if(!rows)return;
    const names=rows.map(r=>[this.profiles?.[r.mac]?.name||this.ports.clients.find(c=>c.mac===r.mac)?.name,r.ip].filter(Boolean).join(' · ')).join('\n');
    const why=rows.some(r=>r.prior)?'Korábbi mérés alapján lehetséges, a friss mérés önmagában bizonytalan.':rows.some(r=>r.basis==='busy')?'Kizárásos tipp, a nagy forgalom elfedi a pingeket.':'Az RX-minta alapján valószínű a kapcsolat.';
    if(!window.confirm(why+'\n'+names+'\nHozzáadod a(z) '+selected+'. porthoz?'))return
   }
   if(selected!=='all'&&!groups.has(+selected))return;
   for(const [port,rows] of groups){
    if(selected!=='all'&&port!==+selected)continue;
    this.setMembers(port,[...this.members(port),...rows.map(r=>r.mac)]);
    this.selectedPort=port
   }
   if(groups.size)this.persist(this.ports.test);
   return
  }
  if(b.dataset.import!==undefined&&this.legacy){
   this.links={...this.legacy.links};this.labels={...this.legacy.labels};this.persist();return
  }
  if(b.dataset.routerModel!==undefined){
   const value=window.prompt('Synology router típusa (üresen automatikus)',this.routerModel||'');
   if(value===null)return;
   if(!/^[a-zA-Z0-9 ._+-]{0,32}$/.test(value)){window.alert('Legfeljebb 32 karaktert adj meg latin betűkkel és számokkal.');return}
   this.routerModel=value.trim();this.persist();return
  }
  if(b.dataset.watchEdit){this.editDevice(b.dataset.watchEdit);return}
  if(b.dataset.profile){this.editDevice(b.dataset.profile);return}
  if(b.dataset.socket){this.selectedPort=+b.dataset.socket;this.tab=4;this.draw();this.refresh();return}
  if(b.dataset.group!==undefined){
   this.limit=10;this.group=this.group===b.dataset.group?'':b.dataset.group;
   this.draw();this.shadowRoot.querySelector('.directory')?.scrollIntoView({block:'nearest'});return
  }
  if(b.dataset.paired){
   this.selectedPort=Number(b.dataset.paired);this.draw();
   this.shadowRoot.querySelector('[data-port="'+this.selectedPort+'"]')?.scrollIntoView({block:'center'});
   return
  }
  if(b.dataset.jump){
   this.selectedPort=Number(b.dataset.jump);this.tab=4;this.draw();this.refresh();return
  }
  if(b.dataset.discover!==undefined){
   this.showDiscovery=!this.showDiscovery;this.draw();
   if(this.showDiscovery)this.refresh();
   return
  }
  if(b.dataset.approve){
   const candidate=this.candidates().find(c=>String(c.port)===b.dataset.approve&&c.mac===b.dataset.mac);
   if(candidate){this.saveLink(candidate.port,candidate.mac);this.selectedPort=candidate.port;this.draw()}
   return
  }
  if(b.dataset.view!==undefined){
   this.detailsOpen=b.dataset.view==='details';this.draw();
   if(!this.detailsOpen)this.refresh();
   return
  }
  if(b.dataset.tab!==undefined){this.detailsOpen=false;this.tab=Number(b.dataset.tab);this.draw();this.shadowRoot.querySelector('nav [aria-pressed=true]')?.focus({preventScroll:true});this.refresh()}
  else if(b.dataset.span){this.spanDays=+b.dataset.span;this.draw()}
  else if(b.dataset.limit!==undefined)this.setHeat()
  else if(b.dataset.port){this.selectedPort=+b.dataset.port;this.draw()}
  else if(b.dataset.rename){
   const n=b.dataset.rename,v=window.prompt('Port neve',this.labels[n]||'');
   if(v!==null){this.labels[n]=v.trim().slice(0,40);if(this.book){this.persist();return}try{localStorage.setItem('casa-tplink-labels',JSON.stringify(this.labels))}catch{}this.draw()}
  }
  else if(b.dataset.band!==undefined)this.toggleBand(Number(b.dataset.band));
  else if(b.dataset.key && this.ids[b.dataset.key])this.dispatchEvent(new CustomEvent('hass-more-info',{detail:{entityId:this.ids[b.dataset.key]},bubbles:true,composed:true}));
 })}
 set panel(p){this.cfg=p?.config||{};this.history={};this.draw();this.refresh()}
 set hass(h){this.h=h;if(this.viewer){if(this.admin)this.viewer.hass=h;else this.shadowRoot.querySelector('dialog.viewer')?.close()}if(this.detailPanel)this.detailPanel.hass=h;this.draw();if(!this.started)this.refresh()}
 get admin(){return this.h?.user?.is_admin===true}
 get ids(){return {...this.autoModem,...this.cfg?.sources}}
 async syncModem(token){
  let entry=null;
  if((!this.admin || modemRoute(this.h)) && this.h.callWS && !this.cfg.cg){
   try{
    const data=await this.h.callWS({type:this.admin?'casa_network/dashboard':'casa_network/meter_ids'});
    if(data.entries.length===1 && data.entries[0].model==='kaon_cg3006' && !data.entries[0].pending)
     entry=data.entries[0];
   }catch{/* Leave the manual sources usable while the modem panel reloads. */}
  }
  if(token!==this.seq)return;
  this.autoModem={};this.kaon=Boolean(entry);
  this.heat=entry?.thermal?{...entry.thermal,id:entry.entry_id}:null;
  this.telekom=entry?.entry_id && Array.isArray(entry.primary_wifi)?{id:entry.entry_id,bands:entry.primary_wifi}:null;
  this.dsNote=entry && Object.hasOwn(dsNotes,entry.ds_status)?dsNotes[entry.ds_status]+readReason(entry.ds_reason):'';
  for(const item of entry?.entities||[]){
   if(item.domain==='sensor' && Object.hasOwn(modemKeys,item.key) && item.entity_id?.startsWith('sensor.'))
    this.autoModem[modemKeys[item.key]]=item.entity_id;
  }
 }
 heatPanel(){
  const h=this.heat;if(!h?.days?.length)return '';
  const count=this.spanDays||7,days=h.days.slice(-count),today=days.at(-1),rows=days.filter(r=>r.count);
  const lo=Math.min(...rows.map(r=>r.low))-1,hi=Math.max(...rows.map(r=>r.high))+1;
  const y=v=>112-94*(v-lo)/(hi-lo);
  const plot=days.map((r,i)=>{
   const x=12+576*i/(count-1),label=r.date.slice(5).replace('-','.');
   const date=i===0||i===count-1||count===7||i%6===0?'<text x="'+x+'" y="128" text-anchor="middle" fill="#ddd" font-size="9">'+label+'</text>':'';
   if(!r.count)return date;
   const tip=label+' · '+fmt(r.low)+' – '+fmt(r.high)+' °C · átlag '+fmt(r.avg)+' °C';
   return date+'<g><title>'+tip+'</title><path d="M'+x+' '+y(r.low)+' V'+y(r.high)+'" stroke="#77d9fb" stroke-width="7" stroke-linecap="round"/><circle cx="'+x+'" cy="'+y(r.avg)+'" r="3.5" fill="#ffda90"/></g>';
  }).join('');
  const value=k=>today.count?fmt(today[k])+' °C':'–';
  return `<section class="glass block"><div class="line"><b>Modemhőmérséklet · ma</b><div class="right">${[7,30].map(n=>'<button class="pill" data-span="'+n+'" aria-pressed="'+(n===count)+'">'+n+' nap</button>').join('')}</div></div>
  ${h.source?'<small>KAON · Eredeti modemadat · '+escapeText(h.source)+'</small>':''}
  <div class="line"><span>Minimum <b>${value('low')}</b></span><span class="gold">Átlag <b>${value('avg')}</b></span><span>Maximum <b>${value('high')}</b></span><small>${today.count||0} mérés</small></div>
  ${rows.length?`<svg viewBox="-8 0 616 136" role="img" aria-label="Napi minimum, átlag és maximum Celsius-fokban">${plot}</svg><small>Kék · napi tartomány &nbsp; <span class="gold">Arany · napi átlag</span> · ${rows.length}/${count} nap adata</small>`:'<p>Még nincs hőmérsékleti mérés.</p>'}
  <div class="line log"><span>Home Assistant-értesítés · ${h.limit?h.limit+' °C-tól':'kikapcsolva'}</span><button class="pill right" data-limit>Határ beállítása</button></div><small role="status">${escapeText(this.heatMsg||'Saját értesítési határ. A mérések helyben gyűlnek.')}</small></section>`;
 }
 async setHeat(){
  const v=window.prompt('Értesítési határ °C-ban (1–150 egész szám, 0 = kikapcsolás)',String(this.heat.limit));
  if(v===null)return;
  if(!/^[0-9]{1,3}$/.test(v.trim())||+v>150){this.heatMsg='0 és 150 közötti egész számot adj meg.';this.draw();return}
  try{
   const r=await this.h.callWS({type:'casa_network/heat',entry_id:this.heat.id,limit:+v});
   this.heat.limit=r.limit;this.heatMsg='Mentve. Az ellenőrzés a következő méréskor indul.';
  }catch{this.heatMsg='Nem sikerült menteni a határt.'}
  this.draw()
 }
 modemNav(){
  return '<div class="modem-nav" role="group" aria-label="Kábelmodem nézet">'+
   ['Összefoglaló','Részletek és csatornák'].map((title,i)=>'<button data-view="'+(i?'details':'summary')+'" aria-pressed="'+(Boolean(this.detailsOpen)===Boolean(i))+'">'+title+'</button>').join('')+'</div>';
 }
 async mountDetails(slot){
  if(!slot)return;
  try{
   if(!customElements.get('casa-modem-panel'))await import('/casa_network_assets/panel-0.13.1.js');
   if(!slot.isConnected||!this.detailsOpen||this.tab!==2)return;
   const panel=document.createElement('casa-modem-panel');
   panel.setAttribute('embedded','');panel.hass=this.h;
   this.detailPanel=panel;slot.replaceChildren(panel);
  }catch{
   const link=document.createElement('a');link.href='/'+modemRoute(this.h);link.textContent='Modemadatok megnyitása a régi címen →';slot.replaceChildren(link);
  }
 }
 acceptBook(r){
  if(!r.book||this.saving||this.book?.revision>r.book.revision)return;
  this.routerModel=r.book.router_model||'';this.book=r.book;this.entry=r.switch_id;
  this.branches={...r.book.branches};this.links={...r.book.links};this.labels={...r.book.labels};this.profiles={...r.book.profiles};
  this.legacy=null;
  try{
   const links=JSON.parse(localStorage.getItem(this.linkKey)||'{}');
   const labels=JSON.parse(localStorage.getItem('casa-tplink-labels')||'{}');
   if(!r.book.revision&&(Object.keys(links).length||Object.keys(labels).length))this.legacy={links,labels}
  }catch{}
 }
 async persist(acceptedTest=null,layout=null){
  if(!this.book||this.saving)return;
  this.saving=true;this.linkWarning='Mentés…';this.draw();
  const payload={...(layout?{layout}:{}),branches:{...this.branches},router_model:this.routerModel||'',links:{...this.links},labels:{...this.labels},profiles:{...this.profiles}};
  try{
   const book=await this.h.callWS({type:'casa_network/map_save',entry_id:this.entry,revision:this.book.revision,payload});
   if(acceptedTest&&acceptedTest===this.ports?.test)acceptedTest.revision=book.revision;
   this.saving=false;this.acceptBook({book,switch_id:this.entry});this.linkWarning='Mentve a Home Assistantban.'
  }catch{
   this.saving=false;this.acceptBook({book:this.book,switch_id:this.entry});
   this.linkWarning='Nem sikerült menteni. Ellenőrizd a friss adatokat, majd próbáld újra.';this.refresh()
  }
  this.draw()
 }
 storageStatus(){
  if(!this.book)return '';
  return '<p class="note" role="status">'+(this.linkWarning||'A neveket és a párosításokat a Home Assistant tárolja.')+
   (this.legacy?' <button class="pill" data-import>Korábbi böngészős párosítások és portnevek átvétele</button>':'')+'</p>'
 }
 editDevice(mac){
  const profile=this.profiles?.[mac]||{};
  const dialog=document.createElement('dialog');
  const icons={lan:'Eszköz',cellphone:'Telefon',laptop:'Számítógép',server:'Szerver',camera:'Kamera',television:'TV',printer:'Nyomtató','robot-vacuum':'Robotporszívó',speaker:'Hangszóró','access-point':'Wi-Fi','home-assistant':'Home Assistant',lightbulb:'Világítás','shield-home':'Riasztó'};
  dialog.innerHTML='<form method="dialog"><b>Eszköz szerkesztése</b><p>'+escapeText(mac)+'</p><label>Saját név<input maxlength="48" name="alias" placeholder="Eredeti név"></label><label>Ikon<select name="symbol">'+Object.entries(icons).map(([v,n])=>'<option value="'+v+'">'+n+'</option>').join('')+'</select></label><p><button class="pill" value="save">Mentés</button> <button class="pill" value="cancel">Mégse</button></p></form>';
  const form=dialog.firstChild;
  const trust=document.createElement('label');
  trust.innerHTML='<input name="trusted" type="checkbox" style="width:auto;margin-right:8px">Megbízható eszköz';
  form.lastElementChild.before(trust);form.elements.trusted.checked=!!profile.trusted;
  if(this.inventory?.direct||profile.watch){
   const label=document.createElement('label');
   label.innerHTML='<input name="watch" type="checkbox" style="display:inline-block;width:auto;margin-right:8px">Kapcsolat figyelése<small>Home Assistant-értesítés 3 egymást követő offline SRM-mérés után.</small>';
   form.lastElementChild.before(label);
   form.elements.watch.checked=!!profile.watch
  }
  form.elements.alias.value=profile.name||'';form.elements.symbol.value=profile.icon||'lan';
  dialog.onclose=()=>{
   if(dialog.returnValue==='save'&&!this.saving){
    const name=form.elements.alias.value.trim(),icon=form.elements.symbol.value;
    const watch=!!form.elements.watch?.checked;
    const trusted=form.elements.trusted.checked;
    if(name||icon!=='lan'||watch||trusted)this.profiles[mac]={name,icon,watch,...(trusted?{trusted:true}:{})};else delete this.profiles[mac];
    this.persist()
   }
   dialog.remove()
  };
  this.shadowRoot.append(dialog);dialog.showModal()
 }
 logView(){
  const events=this.book?.events||[];
  if(!events.length)return '';
  let last=0;
  try{last=Number(localStorage.getItem(this.linkKey+'-seen'))||0}catch{}
  const count=events.filter(e=>e.kind==='new'&&e.at>Math.max(last,this.seenAt||0)).length;
  return '<div class="glass block">'+(count?'<p role="status" class="gold">'+count+' új eszköz · <button class="pill" data-seen>Megnéztem</button></p>':'')+
   '<details '+(this.logOpen?'open':'')+'><summary data-log>Új eszközök és Wi-Fi-váltások · '+events.length+'</summary>'+
   events.map(e=>'<p class="event">'+escapeText(when(e.at))+' · '+escapeText(this.profiles?.[e.mac]?.name||e.name||e.mac)+' · '+escapeText(e.mac)+' · '+(e.kind==='new'?'Új eszköz':escapeText(e.source+' → '+e.target))+'</p>').join('')+'</details></div>'
 }
 members(port){return [this.links[port],...(this.branches?.[port]||[])].filter(Boolean)}
 owner(mac){return mac&&Object.keys(this.links).find(k=>this.members(k).includes(mac))}
 setMembers(port,values){
  if(values.length)this.links[port]=values[0];else delete this.links[port];
  this.branches??={};
  if(values.length>1)this.branches[port]=values.slice(1);else delete this.branches[port]
 }
 async portTest(action){
  if(this.testBusy||!this.admin)return;
  this.testBusy=true;this.testError='';this.draw();
  try{
   const test=await this.h.callWS({type:'casa_network/port_test',entry_id:this.entry,action});
   if(this.ports)this.ports.test=test
  }catch{this.testError='A teszt nem indítható. Ellenőrizd a switch és az SRM állapotát.'}
  finally{this.testBusy=false;this.draw();this.refresh()}
 }
 portIcon(port,device){
  const mac=this.links[port];
  if(!mac)return '';
  const label=[this.labels?.[port],this.profiles?.[mac]?.name,device?.name].filter(Boolean).join(' ');
  let icon=mac==='router'?'router-network':this.branches?.[port]?.length?'switch':this.profiles?.[mac]?.icon;
  if(!icon){
   const types=[[/hikvision.*poe/i,'switch'],[/nvr|dvr/i,'cctv'],[/dsc|riasztó/i,'shield-home'],[/hue bridge/i,'lightbulb'],[/jbl/i,'speaker'],[/apple.?tv|samsung.?tv/i,'television'],[/home.?assistant/i,'home-assistant'],[/deco/i,'access-point'],[/server|nas\b/i,'server']];
   icon=types.find(([re])=>re.test(label))?.[1]||device?.icon||'lan'
  }
  return `<ha-icon class="port-icon" icon="mdi:${escapeText(icon)}" aria-label="${mac==='router'?'Uplink':escapeText(label||'Párosított eszköz')}"></ha-icon>`
 }
 testSuggestions(manual=false){
  const groups=new Map(),s=this.ports,t=s?.test;
  if(!this.admin||!this.book||this.saving||this.testBusy||s?.error||t?.state!=='done'||(t.revision!=null&&t.revision!==this.book.revision))return groups;
  const seen=new Set();
  for(const row of t.results||[]){
   const port=manual?row.review:row.port;
   if(manual?!['rx','busy','shared','history'].includes(row.basis):row.reason!=='match')continue;
   if(manual&&row.basis==='busy'&&this.links[port])continue;
   if(!Number.isInteger(port)||this.owner(row.mac)||this.links[port]==='router')continue;
   if(!s.ports.some(p=>p.port===port&&p.speed)||!s.clients?.some(c=>c.mac===row.mac&&c.ip===row.ip&&c.online!==false))continue;
   if(seen.has(row.mac))return new Map();
   seen.add(row.mac);
   if(!groups.has(port))groups.set(port,[]);
   groups.get(port).push(row)
  }
  for(const [port,rows] of groups)if(rows.length+this.members(port).length>24)groups.delete(port);
  return groups
 }
 testView(){
  const eligible=this.testSuggestions(),reviews=this.testSuggestions(true);
  const s=this.ports,t=s.test;
  if(!t||!this.book)return '';
  const running=t.state==='running',rows=t.results||[],free=s.ports.filter(p=>p.speed&&!this.links[p.port]);
  const reason={conflict:'Eltérő portokra mutató mérések',unconfirmed:'A korábbi portot most nem sikerült megerősíteni',multiple:'Több port mintája egyezik',partial:'Csak egy irányban van egyezés',noise:'Ingadozó háttérforgalom, nincs egyezés',reset:'Portállapot vagy számláló változott',absent:'Nem látszik a két pingminta',stalled:'Két egymást követő switchadat azonos',timing:'Pontatlan mérési időköz',incomplete:'Hiányos mérés',loss:'Hiányos pingválasz',icmp:'A ping nem érhető el',uncertain:'Nincs egyértelmű egyezés',changed:'Megváltozott a kapcsolat'};
  const message={archive:'Korábbi mérések · mentéshez mérj újra.',done:'A mérés befejeződött.',stopped:'A mérés leállt.',switch:'Megszakadt a switch lekérdezése.',changed:'A párosítások változtak, a teszt megállt.'};
  const groups=new Map();
  for(const row of rows){
   if(this.owner(row.mac)||this.links[row.port]==='router')continue;
   const key=row.review?'manual-'+row.review:row.port||row.mac;
   if(!groups.has(key))groups.set(key,[]);
   groups.get(key).push(row)
  }
  const lines=[...groups.values()].map(group=>{
   const port=group[0].port;
   const names=group.map(r=>{
    const title=escapeText([this.profiles?.[r.mac]?.name||s.clients?.find(c=>c.mac===r.mac)?.name,r.ip].filter(Boolean).join(' · '));
    const level=r.prior?'Korábbi egyezés · friss mérés bizonytalan':r.basis==='rx'?'Ismétlődő RX-egyezés':r.basis==='shared'?'Közös ág · RX-egyezés':r.confidence==='repeat'?'Többször megerősítve':r.confidence==='single'?'Kétirányú egyezés':r.evidence==='busy'?'Kizárásos tipp, nagy forgalom':r.reason==='conflict'?'Ellentmondó mérések':r.evidence==='paired'?'Ismétlés szükséges':'';
    const stats=[level,r.runs?(r.hits?r.hits+' / '+r.runs+' egyező mérés':r.runs+' mérés'):'',r.at?when(r.at*1000):''].filter(Boolean).join(' · ');
    return title+(stats?'<br><small>'+escapeText(stats)+'</small>':'')
   }).join('<br>');
   const ok=port&&eligible.get(port)?.length===group.length;
   const hints=(group[0].diagnostics||[]).filter(d=>d.rx_ok||d.tx_ok).map(d=>Number(d.port)+'. port '+(d.rx_ok?'RX':'TX'));
   const status=group[0].hint?Number(group[0].hint)+'. port · '+(group[0].reason==='conflict'?'ellenőrizendő':'lehetséges'):group[0].reason==='partial'&&hints.length?'Részleges egyezés · '+hints.join(', '):reason[group[0].reason];
   const detail=group.map(r=>{
    if(!r.diagnostics?.length)return '';
    const key='test-'+escapeText(r.mac);
    const opened=!!this.folds?.[key];
    const cells=r.diagnostics.map(d=>{
     const series=k=>escapeText(d[k].join(' · '))+(d[k+'_ok']?' ✓':'');
     return `<div class="twig"><b>${Number(d.port)}. port${d.issue?' · megszakadt':''}</b><br>RX · ${series('rx')}<br>TX · ${series('tx')}${d.filtered?'<br>Szűrt TX · '+escapeText(d.filtered.join(' · '))+' ✓':''}</div>`
    }).join('');
    return `<details class="nvr" ${opened?'open':''}><summary data-fold="${key}">Mérési adatok · ${escapeText(r.ip)}</summary>
     <small>Csomagok sorrendje · háttér / 7 ping / háttér / 13 ping / háttér. RX a porton beérkező, TX a kimenő forgalom. ✓ Egyező minta.</small><div class="leaves">${cells}</div></details>`
   }).join('');
   const manual=group[0].review;
   const shared=group.some(r=>r.shared)||group.length>1||this.links[port||manual];
   const manualOK=manual&&reviews.get(manual)?.length===group.length;
   const label=manual?manual+'. port · '+(shared?'közös ág ellenőrzése':'ellenőrizendő'):port?port+'. port · '+(shared?'közös ág':'javaslat'):status||'Nincs találat';
   const button=manualOK?`<button class="pill" data-review-port="${manual}">${shared?'Közös ág jóváhagyása':'Tipp jóváhagyása'}</button>`:ok?`<button class="pill" data-confirm-port="${port}">Párosítás mentése</button>`:'';
   return `<div class="line"><span>${names}</span><b class="right">${label}</b>${button}</div>${detail}`
  }).join('');
  return `<section class="glass block match-info"><div class="line"><b>Aktív portteszt</b>
   <button class="pill right" data-test-run="${running?'stop':'start'}" ${this.testBusy||(!running&&(s.error||!s.ports.some(p=>p.speed&&this.links[p.port]!=='router')||!t.remaining||t.cooldown))?'disabled':''}>${running?'Leállítás':t.cooldown?'Újra · '+t.cooldown+' mp':'Teszt indítása'}</button></div>
   <small>${running?('Mérés · '+(t.processed??rows.length)+' / '+t.total+' · '+escapeText(t.current||'')):escapeText(this.testError||message[t.state]||'')} · ${t.remaining} vizsgálható eszköz · Szabad aktív portok · ${free.map(p=>p.port).join(', ')||'—'}</small>
   ${t.unsaved?'<small>Az előzmények mentése sikertelen.</small>':''}
   ${lines&&!running&&(!eligible.size&&!reviews.size||t.state==='archive')?`<details ${this.folds?.finished?'open':''}><summary data-fold="finished">Mérési részletek · ${rows.length}</summary>${lines}</details>`:lines}
   ${eligible.size?`<button class="pill" data-confirm-port="all">Összes javaslat mentése · ${[...eligible.values()].flat().length} eszköz</button>`:''}
   <small>${running?'Kb. 10–20 mp/eszköz.':'A közös mentés kihagyja a tippeket.'}</small></section>`
 }
 saveLink(port,mac){
  if(this.branches?.[port]?.length)return;
  const old=this.owner(mac);
  if(old&&this.branches?.[old]?.length)return;
  if(old)this.setMembers(old,[]);
  this.setMembers(port,mac?[mac]:[]);
  if(this.book){this.persist();return}
  try{localStorage.setItem(this.linkKey,JSON.stringify(this.links));this.linkWarning=''}
  catch{this.linkWarning='A böngésző nem mentette a társítást.'}
 }
 candidates(){
  const s=this.ports;
  if(!s||s.error)return [];
  return (s.suggestions||[]).filter(c=>!this.deco?.members[c.mac]&&c.mac!==this.deco?.device.mac&&!this.links[c.port]&&!this.owner(c.mac)
   &&s.clients?.some(d=>d.mac===c.mac)&&s.ports.some(p=>p.port===c.port&&p.speed>0));
 }
 discoveryView(){
  const items=this.candidates();
  const t=this.ports.traffic;
  const progress=!t||this.ports.clients==null?'':({
    starting:'Forgalmi összevetés indul…',
    missing:({
     starting:'Várakozás az első SRM-mérésre…',
     ok:'Az SRM válaszolt. A következő switchmérés egy percen belül várható.',
     slow:'Ritka az SRM-mérés. Állítsd az SRM frissítési időközét 60 másodpercre.',
     no_clients:'Az SRM listáján nincs aktív vezetékes kliens.',
     timeout:'Az SRM forgalmi lekérdezésére nem maradt elég idő.',
     connection:'A forgalmi adatok lekérése sikertelen. A panel újrapróbálja.',
     rejected:'Az SRM elutasította a forgalmi lekérdezést.',
     format:'Az SRM forgalmi válasza ismeretlen formátumú.',
     empty:'Az SRM üres forgalmi listát adott vissza.',
     unmatched:'A forgalmi listában nincs egyező vezetékes MAC-cím.',
     fields:'A vezetékes kliensekhez nem érkezett használható csomagszám.'
    })[t.reason]||'Várakozás az SRM forgalmi adataira…',
    collecting:'Már csatlakozott eszközök · '+t.count+' / '+t.minimum+' mérési időszak · kb. '+(t.minimum-t.count)+' perc van hátra.',
    ready:'Eszközönként 12 közös mérés szükséges az utolsó '+(t?.window||12)+' időszakból.'
  })[t.state]||'';
  const reasonText={partial:'Hiányos mérés',stale:'Nincs friss minta',ports:'Nincs folyamatos portmérés',
   quiet:'Kevés vagy túl egyenletes forgalom',weak:'Eltérő forgalom',ambiguous:'Több hasonló jelölt',match:'Hasonló forgalom'};
  const pending=(this.ports.clients||[]).filter(d=>!this.deco?.members[d.mac]&&d.mac!==this.deco?.device.mac
    &&!this.owner(d.mac)&&!items.some(c=>c.mac===d.mac));
  const diagnostics=t?.state==='ready'&&t.details&&pending.length?
   '<div class="match-info"><b>Miért nincs párosítás?</b>'+pending.map(d=>{
    const row=t.details[d.mac];
    const reason=row?.status==='match'?'Ütközés vagy már foglalt port':reasonText[row?.status]||'Nincs SRM-csomagadat';
    return '<div class="line"><span>'+escapeText(this.profiles?.[d.mac]?.name||d.name||d.ip||d.mac)+'</span><small>'+
     escapeText(d.ip||'')+'</small><small class="right">'+(row?.count||0)+' / '+t.minimum+' · '+reason+'</small></div>'
   }).join('')+'<small>Ha kevés a forgalom, indíts változó terhelésű letöltést a kérdéses vezetékes eszközön. A párosításhoz mindkét irányban egyértelmű egyezés kell.</small></div>':'';
  const status=this.ports.clients==null?'A felderítéshez közvetlen SRM-kapcsolat szükséges.':
   'Még nincs új párosítási javaslat. A rendszer percenként figyeli az új kapcsolatokat. A már aktív eszközöket kézzel is kiválaszthatod.';
  return `<div class="glass block"><button class="pill" data-discover aria-expanded="${!!this.showDiscovery}">Automatikus felderítés${items.length?' · '+items.length:''}</button>
   ${this.showDiscovery&&progress?'<p>'+progress+'</p>':''}
   ${this.showDiscovery?diagnostics:''}
   ${this.showDiscovery?(items.length?'<p>A párosítás becslés. Mentés előtt ellenőrizd a párosítást.</p>'+items.map(c=>{
    const d=this.ports.clients.find(x=>x.mac===c.mac);
    return `<div class="line gold" style="overflow-wrap:anywhere"><b>${c.port}. port · ${c.reason==='traffic'?'Hasonló forgalom':'Egyidejű csatlakozás'}</b><span>${escapeText([d.name,d.ip,d.mac].filter(Boolean).join(' · '))}</span><button class="pill" data-approve="${c.port}" data-mac="${escapeText(c.mac)}">Jóváhagyás</button></div>`
   }).join(''):'<p>'+status+'</p>'):''}</div>`
 }
 async settings(restore){
  if(!this.admin||this.busySettings)return;
  if(restore){
   const picker=document.createElement('input');picker.type='file';picker.accept='.json';
   picker.onchange=()=>{if(picker.files[0])this.transferSettings(picker.files[0])};picker.click()
  }else await this.transferSettings()
 }
 async transferSettings(file){
  if(!this.admin||this.busySettings)return;
  this.busySettings=true;
  const call=(action,payload={},revision=0)=>this.h.callWS({type:'casa_network/settings',action,payload,revision});
  try{
   const backup=await call('export');
   if(!backup?.file)throw Error();
   const save=()=>{
    const url=URL.createObjectURL(new Blob([JSON.stringify(backup.file,null,2)],{type:'application/json'}));
    const a=document.createElement('a');a.href=url;a.download='Casa-Network-'+new Date().toISOString().replaceAll(':','-')+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),12000)
   };
   if(!file){save();return}
   if(file.size>500000)throw Error();
   const input=JSON.parse(await file.text());
   if(input.format!=='casa-network-settings-1')throw Error();
   if(!confirm('A mentés lecseréli a térképet, az eszközprofilokat, a diagnosztikai és speciális beállításokat. Portok száma: '+Object.keys(input.book.links).length+' · Profilok: '+Object.keys(input.book.profiles).length+'\nÚj helyi célok: '+(input.health.custom||'—')+'\nKülső ping: '+(input.health.public?'be':'ki')+'\n'+(input.insights.timeline===false?'Az időgép kikapcsol, az állapotképek törlődnek.\n':'')+'A jelenlegi beállításokról mentés indul. Folytatod?'))return;
   save();await call('restore',input,backup.revision);
   alert('Beállítások mentve. A Casa Network újratöltése elindult. Frissítsd az oldalt.')
  }catch{alert('Sikertelen művelet. Ellenőrizd a mentést, a jogosultságot és hogy fut-e portteszt.')}
  finally{this.busySettings=false}
 }
 settingsTools(){
  if(!this.admin)return '';
  return '<details class="glass block" '+(this.folds?.settings?'open':'')+'><summary data-fold="settings">Casa Network · Mentés és visszaállítás</summary><p>Térkép, portok, eszközprofilok, diagnosztika és speciális beállítások. A fájl helyi címeket tartalmaz. Jelszavak, hozzáférési adatok és előzmények nem kerülnek bele.</p><button class="pill" data-settings="export">Mentés letöltése</button> <button class="pill" data-settings="restore">Visszaállítás fájlból</button></details>'
 }
 overviewHealth(){
  const d=this.overview;
  if(!this.admin||!d?.time)return '';
  const expired=Date.now()/1000-d.time>150,score=d.score;
  const total=expired?'Korábbi állapot':score?.total==null?'Nincs elég adat':score.total+' / 100';
  const details=(score?.parts||[]).map(p=>'<div><small>'+escapeText(p.name)+' · '+p.count+'</small><b class="'+(expired?'none':p.value===100?'good':'gold')+'">'+p.value+'%</b><progress max="100" value="'+p.value+'"></progress><small>'+escapeText(p.failures.join(', '))+'</small></div>').join('');
  return '<section class="glass block"><div class="line"><b>Hálózati állapot · '+total+'</b><button class="pill right" data-tab="6">Diagnosztika →</button></div><div class="ratings">'+details+'</div>'+
   (d.issues||[]).map(i=>'<p class="gold">'+escapeText(i)+'</p>').join('')+
   '<details><summary>Számítás és mérési hiányok</summary><small>Az elérhető csoportok egyenlő súlyú átlaga. Az aktuális sikeres próbák aránya számít. Wi-Fi esetén a 24 órában háromnál kevesebb megszakítást mutató kliensek arányát mérjük. A hiányzó mérések kimaradnak. Ismeretlen állapot · '+escapeText(Object.keys(d.rows||{}).filter(k=>d.rows[k].ok==null).join(', ')||'—')+'</small></details></section>'
 }
 nasView(){
  if(!this.admin||!this.overview)return '';
  const points=(this.overview.space||[]).filter(([t])=>Date.now()/3600000-t<=720).sort((a,b)=>a[0]-b[0]);
  const first=points[0],last=points.at(-1),delta=last?.[1]-first?.[1],hours=last?.[0]-first?.[0];
  const forecast=hours>=168&&points.length>=144&&delta>.1&&Date.now()/3600000-last[0]<3?`Kb. ${Math.ceil((100-last[1])*hours/delta/24)} nap a telítődésig, ha az átlagos növekedés változatlan marad.`:'Legalább 7 napnyi, növekvő százalékos foglaltság szükséges a becsléshez.';
  const rows=this.overview.nas||[];
  return `<section class="glass block"><b>Tárhely-előrejelzés</b><p>${forecast}</p>
   ${rows.length?`<details ${this.folds?.nas?'open':''}><summary data-fold="nas">Synology DSM érzékelők · ${rows.length}</summary>${rows.map(([name,value,u])=>`<div class="line"><span>${escapeText(name)}</span><b class="right">${escapeText(value+' '+u)}</b></div>`).join('')}</details>`:'<small>Nincs további aktív DSM-érzékelő.</small>'}</section>`
 }
 async loadTimeline(at=0){
  if(!this.admin)return;
  const stamp=this.timeToken=(this.timeToken||0)+1;
  let r;
  try{r=await this.h.callWS({type:'casa_network/timeline',at})}catch{r={failed:true}}
  if(this.admin&&this.tab===5&&stamp===this.timeToken){this.frames=r;this.draw()}
 }
 timeView(){
  const f=this.frames;
  if(!this.timeOpen)return '<button class="pill" data-time>Időgép</button>';
  const before=f?.before?.nodes||{},now=f?.latest?.nodes||{};
  const diff=[...new Set([...Object.keys(before),...Object.keys(now)])].filter(m=>JSON.stringify(before[m])!==JSON.stringify(now[m]));
  const show=x=>x?escapeText([x[0],x[1],x[2],x[3]&&x[3]+'. port'].filter(Boolean).join(' · ')):'—';
  const events=[];
  for(const [a,b] of f?.changes||[]){
   const state=a?when(a*1000):'';
   for(const [m,from,to] of b)events.push(`<p>${state} · ${escapeText(m)} · ${from?to?'Változás':'Eltűnt':'Megjelent'} · ${show(from)} → ${show(to)}</p>`)
  }
  return `<button class="pill" data-time>Időgép bezárása</button><section class="match-info">${!f?'Betöltés…':!f.latest?'Nincs mentett állapot.':`<label>Összehasonlítás a legutóbbi állapottal · ${when(f.latest.at*1000)}
    <select data-compare>${[...f.times].reverse().map(t=>`<option value="${t}" ${f.before?.at===t?'selected':''}>${when(t*1000)}</option>`).join('')}</select></label>
    ${!f.before?'A kiválasztott állapot már nem érhető el.':diff.length?diff.map(m=>`<p>${escapeText(m)} · ${show(before[m])} → ${show(now[m])}</p>`).join(''):'Nincs eltérés.'}
    <details><summary>Legutóbbi változások · ${events.length}</summary>${events.join('')}</details>
    <details><summary>Korábbi eszközök · ${Object.keys(before).length}</summary>${Object.entries(before).map(([m,x])=>`<p>${escapeText(m)} · ${show(x)}</p>`).join('')}</details>`}</section>`
 }
 deviceInfo(index){
  const d=this.detailDevices?.[index];
  if(!d||!this.admin)return;
  const el=document.createElement('dialog'),id=d.identified?.device_id;
  el.innerHTML=`<form method="dialog"><h2>${escapeText(d.name||d.ip||'Eszköz')}</h2>
  <p>${d.online?'Online':'Offline'} · ${escapeText(d.via||d.link||'—')} ${d.port?' · '+d.port.port+'. port':''}</p>
  <p>${this.copyButton(d.ip)} · ${this.copyButton(d.mac)}</p>
  <p>${escapeText([d.identified?.manufacturer||d.vendor,d.identified?.model||d.media?.model].filter(Boolean).join(' · '))}</p>
  ${/^[a-f0-9]{32}$/i.test(id||'')?`<a href="/config/devices/device/${id}">Home Assistant-eszköz →</a>`:''}
  <button class="pill">Bezárás</button></form>`;
  el.querySelectorAll('[data-copy]').forEach(b=>b.type='button');
  el.onclose=()=>el.remove();this.shadowRoot.append(el);el.showModal()
 }
 mapTools(devices,ports,sw,nvr,uplink){
  this.detailDevices=devices;
  const button='<button class="pill" data-pan>'+(this.panOpen?'Fizikai térkép bezárása':'Nagyítható térkép')+'</button>';
  if(!this.panOpen)return button;
  const groups=new Map(),add=(k,d,i)=>{if(!groups.has(k))groups.set(k,[]);groups.get(k).push([d,i])};
  const router=ports.find(p=>this.links[p.port]==='router');
  for(const p of ports)if(p!==router&&(p.speed||this.members(p.port).length||this.labels[p.port]))groups.set(p.port,[]);
  const poe=ports.filter(p=>/hikvision/i.test(this.labels[p.port]||'')&&/poe/i.test(this.labels[p.port]));
  const doors=nvr?.doors||[],clients=[];
  devices.forEach((d,i)=>{
   if(!d.online&&!d.mac)return;
   if(d.via){clients.push([d,i]);return}
   const port=d.port||ports.find(p=>d.mac&&this.members(p.port).includes(d.mac));
   const door=doors.find(x=>x.ip&&x.ip===d.ip);
   if(d.ip&&d.ip===this.inventory?.router?.ip)return;
   const k=port?port.port:door&&poe.length===1?poe[0].port:d.link==='wifi'?'Synology Wi-Fi':d.online?'Ismeretlen port':'Offline';
   add(k,door?{...d,name:door.role||(doors.indexOf(door)?'Kültéri kaputelefon':'Beltéri kaputelefon'),estimate:!port}:d,i)
  });
  const leaf=([d,i])=>'<button class="glass '+(d.online?'':'bad')+'" data-info="'+i+'">'+escapeText(d.name||d.ip||d.mac)+'<small>'+escapeText(d.ip||'')+(d.estimate?' · címke alapján':'')+'</small></button>';
  const cameras=()=>!nvr||nvr.error?'':(nvr.channels||[]).filter(c=>c.online||nvr.watched?.includes(c.id)).map(c=>'<button class="glass '+(c.online===false?'bad':'')+'" data-nvr>↳ '+escapeText(c.name||c.id+'. kamera')+'</button>').join('');
  const nested=items=>'<div class="nested">'+items+'</div>';
  if(clients.length&&!devices.some(d=>d.mac&&d.mac===this.deco?.device?.mac))groups.set('Deco',clients);
  const draw=([k,list],index)=>{
   const p=ports.find(p=>p.port===k),error=p&&!sw?.error&&(p.speed===0||p.errors_delta>0);
   const name=p?k+'. port'+(this.labels[k]?' · '+escapeText(this.labels[k]):''):escapeText(k);
   const controls=p&&this.book?'<div class="arrows">'+[-1,1].map(delta=>'<button class="pill" aria-label="'+k+'. port '+(delta<0?'balra':'jobbra')+'" data-shift="'+index+'" data-delta="'+delta+'" '+(index+delta<0||index+delta>=this.order.length||this.saving?'disabled':'')+'>'+(delta<0?'←':'→')+'</button>').join('')+'</div>':'';
   const leaves=list.map(item=>{
    const d=item[0];
    return leaf(item)+(d.mac&&d.mac===this.deco?.device?.mac?nested(clients.map(leaf).join('')):d.ip&&d.ip===nvr?.host?nested(cameras()):'')
   }).join('');
   const speed=p&&!sw?.error&&p.pps>0?Math.max(.35,2.4/(1+Math.log10(1+p.pps))):0;
   return '<div class="panbranch '+(error?'broken':speed?'moving':'')+'" style="--pace:'+speed+'s"><b>'+name+'</b>'+controls+(leaves||'<small>Nincs hozzárendelés</small>')+'</div>'
  };
  const saved=this.book?.layout||[],rank=k=>saved.includes(k)?saved.indexOf(k):24+k;
  const wired=[...groups].filter(([k])=>typeof k==='number').sort(([a],[b])=>rank(a)-rank(b));
  this.order=wired.map(([k])=>k);
  const other=[...groups].filter(([k])=>typeof k!=='number');
  return button+' <button class="pill" data-zoom="-1">−</button><button class="pill" data-zoom="0">100%</button><button class="pill" data-zoom="1">+</button>'+
   '<div class="panbox" tabindex="0"><div class="panmap" style="zoom:'+(this.zoomLevel||1)+'"><b>Synology SRM</b><div class="panbranches">'+
   (wired.length?'<div class="switchroot"><b>TP-Link TL-SG1024DE · '+(router?'Uplink '+router.port+'. port':'Uplink ismeretlen')+'</b><div class="panbranches">'+wired.map(draw).join('')+'</div></div>':'')+other.map(draw).join('')+
   '</div></div></div><small>A nyilak mentik az ágak sorrendjét. A vonal sebessége a mért csomagforgalmat jelzi. A címke alapján becsült kapcsolatot külön jelöljük.</small>'
 }
 bindPan(){
  const box=this.shadowRoot.querySelector('.panbox');
  if(!box)return;
  box.scrollTo(this.panX||0,this.panY||0);
  box.onscroll=()=>{this.panX=box.scrollLeft;this.panY=box.scrollTop};
  box.onpointerdown=e=>{
   if(e.target.closest('button')||e.pointerType==='touch')return;
   box.setPointerCapture(e.pointerId);
   const x=e.clientX+box.scrollLeft,y=e.clientY+box.scrollTop;
   box.onpointermove=p=>box.scrollTo(x-p.clientX,y-p.clientY)
  };
  box.onlostpointercapture=()=>box.onpointermove=null
 }

 monthlyReport(offset){
  const d=this.health,t=new Date(),start=new Date(t.getFullYear(),t.getMonth()+offset,1),end=new Date(t.getFullYear(),t.getMonth()+offset+1,1);
  const from=+start/1000,to=Math.min(Date.now(),+end)/1000;
  const lines=[],metrics=d.metrics||{},days=new Map();
  let total=0,ok=0;
  for(let h=Math.floor(from/3600);h*3600<to;h++){
   const r=d.hours?.[h]||{},m=metrics[h]||{};
   if(!Object.keys(r).length&&!Object.keys(m).length)continue;
   const day=new Date(h*3600000).getDate();
   if(!days.has(day))days.set(day,Array(12).fill(0));
   const a=days.get(day);
   total+=r.Internet?.[0]||0;ok+=r.Internet?.[1]||0;
   a[0]+=r.Internet?.[0]||0;a[1]+=r.Internet?.[1]||0;
   for(const k of ['Google','Cloudflare'])for(let i=2;i<8;i++)a[i]+=r[k]?.[i]||0;
   for(const [k,i] of [['ds',8],['us',10]])for(let j=0;j<2;j++)a[i+j]+=m[k]?.[j]||0
  }
  const ratio=(n,count)=>count?fmt(n/count):'—';
  lines.push('Mért internetelérés   '+(total?fmt(ok*100/total)+'%':'nincs adat')+'     Minták   '+total+'     Sikertelen   '+(total-ok),
  'Napi átlagok · két külső célpont együtt, csak a ténylegesen mért időszakokra.',
  ['Nap','Elérés %','Ping ms','Jitter ms','Veszteség %','DS dBmV','US dBmV']);
  for(const [day,a] of days)lines.push([String(day),ratio(100*a[1],a[0]),...[2,4,6,8,10].map(i=>ratio(a[i],a[i+1]))]);
  lines.push('','Külső pingkimaradások · első sikertelen mérés és első visszatérő válasz');
  const gaps=(d.outages||[]).filter(o=>o.start<to&&(o.end??(o.end===null?o.start:to))>=from);
  if(!gaps.length)lines.push('Nincs rögzített kimaradás ebben az időszakban.');
  for(const o of gaps)lines.push(when(o.start*1000)+'  –  '+(o.end?when(o.end*1000)+'     '+fmt((o.end-o.start)/60)+' perc':o.end===null?'hiányos mérés':'nyitott mérés'));
  lines.push('', 'Böngésző szerinti helyi idő. A hiányzó mérés nem számít kiesésnek.',
  'A sikertelen ping oka lehet helyi hálózati hiba vagy válaszszűrés is.',
  'A napló legfeljebb 512 kimaradást tárol. A jelentés nem szolgáltatói igazolás.');
  const month=start.getFullYear()+'-'+String(start.getMonth()+1).padStart(2,'0');
  const pages=Math.ceil(lines.length/44),parts=[],offsets=[0],enc=new TextEncoder();
  let length=0;
  const put=x=>{const bytes=typeof x==='string'?enc.encode(x):x;parts.push(bytes);length+=bytes.length};
  const obj=(n,body)=>{offsets[n]=length;put(n+' 0 obj\n'+body+'\nendobj\n')};
  put('%PDF-1.4\n');obj(1,'<< /Type /Catalog /Pages 2 0 R >>');
  obj(2,'<< /Type /Pages /Count '+pages+' /Kids ['+Array.from({length:pages},(_,i)=>(3+i*3)+' 0 R').join(' ')+'] >>');
  const c=document.createElement('canvas');c.width=1240;c.height=1754;
  const ctx=c.getContext('2d');
  for(let p=0;p<pages;p++){
   ctx.fillStyle='#fff';ctx.fillRect(0,0,c.width,c.height);
   ctx.fillStyle='#19242b';ctx.fillRect(0,0,c.width,155);ctx.fillStyle='#efc980';ctx.font='bold 30px sans-serif';ctx.fillText('CASA NETWORK     /     '+month,55,60);
   ctx.fillStyle='#fff';ctx.font='bold 36px sans-serif';ctx.fillText('Telekom · Havi kapcsolatminőség',55,115);
   lines.slice(p*44,p*44+44).forEach((line,i)=>{
    const y=212+i*33;
    ctx.fillStyle='#19313c';ctx.font='22px sans-serif';
    if(Array.isArray(line)){
     if(i%2===0){ctx.fillStyle='#edf3f4';ctx.fillRect(46,y-25,1140,33)}
     ctx.fillStyle='#19313c';line.forEach((v,j)=>ctx.fillText(v,[55,158,325,490,654,880,1050][j],y))
    }else ctx.fillText(line,55,y,1120)
   });
   ctx.fillText((p+1)+' / '+pages,1100,1700);
   const id=3+p*3,cmd='q 595 0 0 842 0 0 cm /Im Do Q\n';
   obj(id,'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /XObject << /Im '+(id+2)+' 0 R >> >> /Contents '+(id+1)+' 0 R >>');
   obj(id+1,'<< /Length '+cmd.length+' >>\nstream\n'+cmd+'endstream');
   const img=Uint8Array.from(atob(c.toDataURL('image/jpeg',.92).split(',')[1]),x=>x.charCodeAt(0));
   offsets[id+2]=length;
   put((id+2)+' 0 obj\n<< /Type /XObject /Subtype /Image /ColorSpace /DeviceRGB /BitsPerComponent 8 /Width 1240 /Height 1754 /Filter /DCTDecode /Length '+img.length+' >>\nstream\n');
   put(img);put('\nendstream\nendobj\n')
  }
  const xref=length;
  put('xref\n0 '+offsets.length+'\n0000000000 65535 f \n');
  offsets.slice(1).forEach(n=>put(String(n).padStart(10,'0')+' 00000 n \n'));
  put('trailer\n<< /Size '+offsets.length+' /Root 1 0 R >>\nstartxref\n'+xref+'\n%%EOF\n');
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob(parts,{type:'application/pdf'}));a.download='Casa-Network-'+month+'.pdf';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),60000)
 }

 async readHealth(token){
  let r;
  try{r=await this.h.callWS({type:'casa_network/health'})}catch{r={failed:true}}
  if(token===this.seq&&this.admin){this.health=r||{failed:true};this.draw()}
 }
 async copyValue(button){
  const value=button.dataset.copy;
  try{
   if(navigator.clipboard?.writeText)await navigator.clipboard.writeText(value);
   else{
    const box=document.createElement('textarea');box.value=value;this.shadowRoot.append(box);
    try{box.select();if(!document.execCommand('copy'))throw Error()}finally{box.remove()}
   }
   button.textContent='Másolva ✓';setTimeout(()=>button.textContent=value,1300)
  }catch{window.prompt('Cím másolása',value)}
 }
 copyButton(value){
  return value?`<button class="copy-ip" title="Másolás" data-copy="${escapeText(value)}">${escapeText(value)}</button>`:'—'
 }
 healthChart(d){
  const span=this.qualitySpan||24, step=span===24?1:24, now=Math.floor(Date.now()/3600000);
  const keys=['Internet','Router','Cloudflare','Google'];
  const times=Array.from({length:span/step},(_,i)=>now+1-span+i*step);
  const charts=keys.map(key=>{
   const sums=times.map(h=>{
    const values=Array(8).fill(0);
    for(let i=0;i<step;i++)d.hours?.[h+i]?.[key]?.forEach((n,j)=>values[j]+=n);
    return values
   });
   const total=sums.reduce((a,b)=>a.map((v,i)=>v+b[i]));
   if(!total[0])return '';
   const internet=key==='Internet';
   const pct=v=>v[0]?100*v[1]/v[0]:null;
   const avg=(v,i)=>v[i+1]?v[i]/v[i+1]:null;
   const values=sums.map(v=>internet?pct(v):avg(v,2));
   const peak=internet?100:Math.max(1,...values);
   const metric=(n,unit)=>n==null?'—':fmt(n)+unit;
   const describe=v=>internet?metric(pct(v),'%'):`${metric(avg(v,2),' ms')} · jitter ${metric(avg(v,4),' ms')} · veszteség ${metric(avg(v,6),'%')}`;
   return `<article class="glass block"><b>${key}</b> · ${describe(total)}
    <div class="portbars" aria-label="${key} · ${internet?'Elérhetőség':'Átlagos válaszidő'}">${values.map((v,i)=>`<div class="barpair" title="${when(times[i]*3600000)} · ${describe(sums[i])}">${v==null&&!sums[i][0]?'·':`<i style="width:95%;height:${Math.max(3,100*v/peak)}%;background:${sums[i][0]!==sums[i][1]?'#ff9576':internet?'#80e1c5':'#eec178'}"></i>`}</div>`).join('')}</div>
    <div class="line"><small>${when(times[0]*3600000)}</small><small class="right">${total[0]} mérés</small></div></article>`
  }).join('');
  return `<div class="line traffic"><h2>Kapcsolatminőség</h2>${[[24,'24 óra'],[168,'7 nap'],[720,'30 nap']].map(([n,label])=>`<button class="pill" data-quality="${n}" aria-pressed="${span===n}">${label}</button>`).join('')}</div>
    ${charts?`<small>${step===1?'Óránként':'24 óránként'} · A pont mérés nélküli időszak, a piros oszlop válasz nélkül maradt mérést jelez. Az internet elérhető, ha legalább az egyik külső cím válaszol.</small><section class="quality-grid">${charts}</section>`:'<p>Még nincs pingmérés ebben az időszakban.</p>'}`
 }
 checkDetails(name,stale){
  const check=this.health.checks?.[name],bins=check?.bins||[],events=check?.events||[];
  const total=bins.reduce((n,b)=>n+b[1],0),up=bins.reduce((n,b)=>n+b[2],0);
  const eventText=e=>when(e.start*1000)+' · '+(e.end?fmt((e.end-e.start)/60)+' perc':e.end===null||stale?'hiányos mérés':'folyamatban · '+fmt(Math.max(0,this.health.time-e.start)/60)+' perc');
  const label=total?fmt(100*up/total)+'% · '+up+'/'+total+' sikeres mérés':'Nincs értékelhető mérés';
  return '<small>'+label+' · 24 órás ablak</small><small>Utolsó kiesés · '+(events.length?eventText(events[0]):'nincs rögzítve')+'</small>'+
   (this.openCheck===name?'<div class="check-details"><b>Kiesések · '+events.length+'</b>'+events.map(e=>'<small>'+eventText(e)+'</small>').join('')+
   '<p><b>Óránként · sikeres / összes</b></p>'+bins.slice().reverse().map(([t,n,ok])=>'<small>'+when(t*1000)+' · '+ok+' / '+n+' · '+fmt(ok*100/n)+'%</small>').join('')+'</div>':'')
 }
 intercomView(d){
  if(!this.admin||!d)return '';
  const calls=d.calls.slice().reverse(),log=d.log.slice().reverse(),last=calls[0];
  const names={ring:'Csengetési esemény',call:'Bejövő hívás',motion:'Mozgási esemény',binary:'Mozgásérzékelő',idle:'Nyugalmi állapot',talking:'Beszélgetés',answered:'Fogadott hívás',hangup:'Hívás vége',change:'Hívásállapot változott'};
  const clock=t=>new Date(t*1000).toLocaleTimeString('hu-HU',{hour12:false});
  const motion=log.find(e=>['binary','motion'].includes(e.kind));
  const label=c=>[c.ring?'esemény × '+c.ring:'',c.call?'hívás × '+c.call:''].filter(Boolean).join(' · ');
  const repeat=c=>c.ring>1||c.call>1;
  const cameras=Object.entries(d.cameras);
  return `<h2>Kaputelefon · utolsó 24 óra</h2><section class="health-grid">
   <article class="glass block"><b>Legutóbbi csengetés</b><p>${last?when(last.at*1000):'Csengetésre vár'}</p><small>${last?label(last):'Automatikus figyelés'}</small></article>
   <article class="glass block"><b>Mozgás</b><p>${motion?when(motion.at*1000):'Még nincs új jel'}</p><small>Érzékelő · ${escapeText(d.states.binary)}</small></article>
   <article class="glass block"><b>Hívásállapot</b><p>${escapeText(d.states.call)}</p><small>Csengetési esemény · ${d.states.ring==='unknown'?'még nincs adat':escapeText(d.states.ring)}</small></article>
   <article class="glass block"><b>Ismétlődés gyanúja</b><p class="${calls.some(repeat)?'gold':''}">${calls.filter(repeat).length} eset</p><small>Azonos forrásból 8 mp-en belül</small></article>
   </section><section class="glass block" style="overflow-wrap:anywhere">
   <b>Kameraentitások</b>${cameras.length?cameras.map(([e,v])=>`<p>${escapeText(e)} · <b class="${['unknown','unavailable'].includes(v)?'gold':'good'}">${escapeText(v)}</b></p>`).join(''):' · nincs azonosított kamera'}
   <small>Az állapot nem igazolja az élőképet. A figyelés nem indít videót.</small>
   <details ${this.folds?.intercom?'open':''}><summary data-fold="intercom">Eseménynapló · ${log.length} jel</summary>
   <p>Az eseményt és a hívásjelzést 8 másodpercig egy csengetéshez soroljuk. Ismételt gombnyomás is okozhat több jelet. Legfeljebb 40 jel és 40 csengetés marad meg.</p>
   ${calls.filter(repeat).map(c=>`<p class="gold">${clock(c.at)} · ${label(c)}</p>`).join('')}
   ${log.map(e=>`<div class="line">${clock(e.at)} · ${escapeText(names[e.kind]||'Esemény')}</div>`).join('')}
   </details></section>`;
 }
 healthView(){
  const d=this.health;
  if(!d)return '<p>Állapotok betöltése…</p>';
  if(d.failed)return '<p class="bad">A diagnosztika nem érhető el.</p>';
  const stale=!d.time||Date.now()/1000-d.time>150;
  const rows=Object.entries(d.rows||{});
  const clients=(d.clients||[]).slice().sort((a,b)=>b.drops-a.drops||b.moves-a.moves);
  const alerts=d.issues||[];
  const state=rows.length===1&&rows[0][1].internal?'Állíts be mérési célokat':stale?'Nincs friss mérés':alerts.length?alerts.length+' ellenőrizendő jelzés':rows.some(([,v])=>v.ok==null)?'Hiányos mérés':'A mért kapcsolatok rendben';
  return `<section class="glass block">
   <div class="line"><b class="${stale||alerts.length?'gold':'good'}">${state}</b><small class="right">${d.time?when(d.time*1000):'Első mérés folyamatban'}</small></div>
   ${alerts.map(msg=>`<p>${escapeText(msg)} <small>${d.active?.includes(msg)?'Tartós jelzés':'Ellenőrzés alatt'}</small></p>`).join('')}
   <small>Helyi próbák ${d.enabled?'be':'ki'} · Külső ping ${d.public?'be':'ki'} · Összevont értesítések ${d.alerts?'be':'ki'}</small>
   <a href="/config/integrations/integration/casa_network">Casa Network → Újrakonfigurálás → Diagnosztika</a></section>
   <h2>Eszközök és szolgáltatások</h2><section class="health-grid">${rows.map(([name,r])=>`<article class="glass block">
    <div class="line"><button data-check="${escapeText(name)}" aria-expanded="${this.openCheck===name}">${this.openCheck===name?'▾':'▸'} ${escapeText(({"Kaputelefon 1":"Beltéri kaputelefon","Kaputelefon 2":"Kültéri kaputelefon"})[name]||name)}</button><b class="right ${stale||r.ok==null?'none':r.ok?'good':'bad'}">${stale||r.ok==null?'Ismeretlen':r.ok?'Elérhető':'Nincs válasz'}</b></div>
    <small>${r.ip?this.copyButton(r.ip)+(d.automatic?.includes(name)?' · Auto':'')+' · ':''}${r.internal?'Belső mérés':r.api?'Adatlekérés':r.tcp?'TCP '+r.tcp:name==='Internet'?'Két külső célpont':'Ping'}</small>
    ${!stale&&r.loss!=null?`<small>${r.ms!=null?fmt(r.ms)+' ms · ':''}${r.jitter!=null?'Jitter '+fmt(r.jitter)+' ms · ':''}Veszteség ${fmt(r.loss)}%</small>`:''}${this.checkDetails(name,stale)}</article>`).join('')}</section>
   ${this.intercomView(d.intercom)}
   ${this.healthChart(d)}
   <div class="line"><b>Telekom · Havi PDF</b><button class="pill" data-pdf="0">Aktuális hónap ↓</button><button class="pill" data-pdf="-1">Előző hónap ↓</button></div>
   ${d.outages?.length?`<details class="glass block" ${this.folds?.outages?'open':''}><summary data-fold="outages">Külső pingkimaradások · ${d.outages.length}</summary>${d.outages.map(o=>`<p>${when(o.start*1000)} – ${o.end?when(o.end*1000)+' · '+fmt((o.end-o.start)/60)+' perc':o.end===null||stale?'hiányos mérés':'folyamatban'}</p>`).join('')}</details>`:''}
   <details class="glass block match-info" ${this.folds?.clients?'open':''}><summary data-fold="clients">Wi-Fi · utolsó 24 óra · ${clients.length} eszköz</summary>
   ${Object.entries(d.wifi||{}).map(([k,v])=>`<span class="pill">${escapeText(k)} · ${stale?'—':v?'Be':'Ki'}</span> `).join('')}
   ${Object.entries(d.signals||{}).map(([k,v])=>`<p>Deco · ${escapeText(k)} · jelszint ${stale?'—':v}</p>`).join('')}
   ${clients.length?clients.map(c=>`<div class="line"><b>${escapeText(c.name)}</b><small>${escapeText(c.node||'')} · ${c.since&&!stale?'észlelve '+when(c.since*1000)+' óta':'nincs friss kapcsolat'}</small><span class="right ${c.drops>=3?'gold':''}">${c.moves} váltás · ${c.drops} megszakadás</span></div>`).join(''):'<p>Még nincs Wi-Fi kliensadat.</p>'}
   <small>A jelzett váltások a Synology és a Deco között történtek. Három megszakadástól kiemeljük az eszközt.</small></details>`
 }
 portQuality(s,r){
  const stats=s.port_stats?.[r.port];
  const errors=r.tx_bad+r.rx_bad,total=r.rx+r.tx+errors;
  return `<p>Hibaarány · ${total?(errors&&100*errors/total<.01?'&lt;0,01':fmt(100*errors/total))+'%':'—'} a switch számlálói szerint${stats?' · '+stats.drops+' megfigyelt megszakadás'+(stats.connected?' · Utolsó csatlakozás '+when(stats.connected*1000):''):''}</p>`
 }

 async readInventory(token){
  let r;
  try{r=await this.h.callWS({type:'casa_network/inventory'})}catch{r={error:true}}
  if(token!==this.seq)return;
  this.inventory=r;
  if(this.timeOpen)this.loadTimeline(this.frames?.before?.at||0);
  if(r.switch_id)this.loadLinks(r.switch_id);this.acceptBook(r);
  this.draw()
 }
 loadLinks(id){
  const key='casa-tplink-links-'+(id||'default');
  if(this.linkKey!==key){
   this.linkKey=key;this.links={};
   try{const saved=JSON.parse(localStorage.getItem(key));if(saved&&typeof saved==='object'&&!Array.isArray(saved))this.links=saved}catch{}
  }
 }
 filterDevices(){
  if(this.group==='deco'&&!this.deco)this.group='';
  const root=this.shadowRoot, term=(this.search||'').trim().toLowerCase();
  let n=0;
  const limit=this.limit||10;
  for(const row of root.querySelectorAll('[data-device]')){
   const match=this.group?row.dataset.device===this.group:term||row.dataset.device!=='off';
   row.hidden=!(match&&row.textContent.toLowerCase().includes(term)&&++n<=limit);
  }
  const count=root.querySelector('[data-count]'),more=root.querySelector('[data-more]');
  if(count)count.textContent=n?(n>limit?limit+' / ':'')+n+' találat':'Nincs találat';
  if(more){
   more.hidden=n<=10;
   more.dataset.more=String(n>limit?n:10);
   more.textContent=n>limit?'További '+(n-limit)+' eszköz':'Lista rövidítése';
  }
 }
 async live(id){
  if(!this.admin||!id?.startsWith('camera.')||!this.h.states[id])return;
  const dialog=document.createElement('dialog');
  dialog.className='viewer';
  dialog.innerHTML='<form method="dialog"><button class="pill">Bezárás</button></form><div>Élőkép betöltése…</div>';
  dialog.onclose=()=>{dialog.remove();this.viewer=null;this.draw()};
  this.shadowRoot.append(dialog);dialog.showModal();
  try{
   const helpers=await window.loadCardHelpers();
   if(!dialog.open||!this.admin)return;
   const card=helpers.createCardElement({type:'picture-entity',entity:id,camera_view:'live',show_state:false,show_name:true});
   card.hass=this.h;this.viewer=card;
   dialog.lastElementChild.replaceChildren(card)
  }catch{
   dialog.close();
   this.dispatchEvent(new CustomEvent('hass-more-info',{detail:{entityId:id},bubbles:true,composed:true}))
  }
 }
 nvrView(r){
  const n=r.nvr;
  if(!n)return '';
  const row=(r.devices||[]).find(d=>d.online&&d.ip===n.host);
  const port=row&&r.switch?.ports?.find(p=>this.members(p.port).includes(row.mac));
  const badge=port?`<button class="pill" data-jump="${port.port}">TP-Link · ${port.port}. port</button>`:'';
  const heading=`<div class="line"><ha-icon icon="mdi:cctv"></ha-icon><b>Hikvision NVR</b><small>${escapeText(n.host||'')}</small>${badge}`;
  const live=id=>id?.startsWith('camera.')&&this.h.states[id]?`<button class="pill" data-live="${escapeText(id)}">▶ Élőkép</button>`:'';
  const state=v=>v==null?'Ismeretlen':v?'Online':'Offline';
  const doors=(n.doors||[]).length?'<div class="leaves">'+n.doors.map((d,i)=>`<div class="twig"><b>Kaputelefon ${i+1} · ${escapeText(d.role||(i===0?'Beltéri egység':'Kültéri egység'))}</b> · ${escapeText(d.ip)} · ${state(d.online)} ${live(d.camera)}</div>`).join('')+'</div>':'';
  if(n.error){
  const msg=({waiting:'Kapcsolódás…',nvr_auth:'Hozzáférés megtagadva · ellenőrizd a belépést',nvr_pin:'Megváltozott a tanúsítvány',nvr_model:'Eltérő modell',nvr_api:'Hibás ISAPI-válasz'})[n.error]||'A rögzítő nem érhető el';
   return '<section id="nvr" class="glass block">'+heading+'<span class="right gold">'+msg+'</span></div>'+doors+'</section>'
  }
  const rows=n.channels||[],active=rows.filter(c=>c.online||n.watched?.includes(c.id)),rest=rows.filter(c=>!active.includes(c));
  const online=active.filter(c=>c.online===true).length,unknown=active.filter(c=>c.online==null).length;
  const percent=n.capacity>0&&n.free!=null&&n.free<=n.capacity?100*(1-n.free/n.capacity):null;
  const meta=[n.model,n.firmware&&'Firmware '+n.firmware,n.uptime!=null&&'Üzemidő '+Math.floor(n.uptime/86400)+' nap '+Math.floor(n.uptime/3600%24)+' óra',n.disk?'HDD · '+n.disk:'HDD · nincs adat',n.capacity>0&&'Kapacitás '+fmt(n.capacity/1024)+' GiB',n.free!=null&&'Szabad '+fmt(n.free/1024)+' GiB',n.overwrite?'Felülírás engedélyezve (kézi jelzés)':'Felülírás · nincs megerősítve'].filter(Boolean);
  const item=c=>{
   const rec=c.recording!=null?(c.recording?'Rögzítés aktív':'Rögzítés inaktív'):c.recent==null?'Rögzítés · nincs adat':c.recent?'Van felvétel az ellenőrzés előtti 15 percből':'Nincs találat az ellenőrzés előtti 15 percből';
   const date=c.oldest?new Date(c.oldest*1000).toLocaleString('hu-HU'):'';
   return `<div class="twig"><b>${c.id}. csatorna · ${escapeText(c.name||'—')}</b> ${live(n.cameras?.[c.id])}
    <p>${escapeText(c.ip||'—')} · <span class="${c.online==null?'none':c.online?'good':'bad'}">${state(c.online)}</span></p>
    <small>${rec}${c.checked?' · '+when(c.checked*1000):''}</small>
    ${date?`<small>Legrégebbi találat · ${escapeText(date)} · ${c.at_least?'legalább ':''}${Math.floor((c.archive_checked-c.oldest)/86400)} napja</small>`:''}</div>`
  };
  return `<section class="glass block" id="nvr">${heading}<span class="right good">Online</span></div>
   <small>${escapeText(meta.join(' · '))}</small>
   ${percent==null?'':`<div class="line disk"><progress aria-label="HDD kihasználtsága" max="100" value="${percent}"></progress><b>${fmt(percent)}% foglalt</b></div>`}
   <details class="nvr" ${this.folds?.nvr===false?'':'open'}><summary data-fold="nvr">PoE kamerák · ${online} online · ${active.length-online-unknown} offline · ${unknown} ismeretlen</summary>
   <div class="leaves">${active.map(item).join('')}</div></details>
   ${rest.length?`<details class="spare" ${this.folds?.spare?'open':''}><summary data-fold="spare">További csatornák · ${rest.length}</summary><div class="leaves">${rest.map(item).join('')}</div></details>`:''}
   ${doors}<small>Újrakonfigurálás → Hikvision NVR → Kamerák és értesítések</small></section>`
 }
 mapView(){
  const r=this.inventory;
  if(!r)return '<h2>Eszközök betöltése…</h2>';
  const missing=!Array.isArray(r.devices);
  const warning=!missing?"":'<div class="glass block">'+(r.direct||r.error?'Az SRM eszközlistája jelenleg nem érhető el.':'Az eszközlistához közvetlen Synology SRM-kapcsolat szükséges.')+' <a href="/config/integrations/integration/casa_network">Beállítások</a></div>';
  if(missing&&!Object.keys(r.media||{}).length&&!Object.keys(r.extra||{}).length&&!r.deco?.mac)return this.nvrView(r)+warning;
  const sw=r.switch, ports=sw?.ports||[], state=k=>this.h.states[this.ids[k]]?.state;
  const labels={switch:'Mentett port',wired:'Vezetékes · port ismeretlen',wifi:'Wi-Fi',other:'Egyéb',off:'Offline'};
  const deco=this.deco;
  if(deco)labels.deco='Deco';
  const all=new Map((r.devices||[]).map(d=>[d.mac,d]));
  const unit=deco?.device;
  if(deco?.direct)all.set(unit.mac,unit);
  const decoMsg=({waiting:'Az első Deco-lekérdezés folyamatban.',deco_auth:'A Deco munkamenete lejárt vagy a belépést elutasították.',deco_pin:'A Deco tanúsítványa megváltozott.',deco_connect:'A Deco nem érhető el HTTPS-en.',deco_api:'A Deco elutasította a kérést.'})[r.deco?.error]||'A Deco klienslistája nem érhető el.';
  const uplink=unit&&ports.find(p=>this.members(p.port).includes(unit.mac));
  const clients=Object.entries(deco?.members||{});
  for(const [mac,c] of clients){
   const old=all.get(mac);
   all.set(mac,{...old,mac,online:true,name:old?.name||c.name,ip:c.ip||(old?.online?old.ip:''),seen:old?.online?old.seen:null,via:c.band,decoStats:c});
  }
  // Match only live, unambiguous addresses after folding in Deco clients.
  const owners=new Map();
  for(const d of all.values())if(d.online&&d.ip)owners.set(d.ip,owners.has(d.ip)?null:d);
  for(const m of Object.values(r.extra||{})){
   if(!owners.has(m.ip)){
    const row={online:true,ip:m.ip,identified:m};
    all.set('local:'+m.ip,row);owners.set(m.ip,row)
   }
  }
  for(const m of Object.values(r.media||{})){
   if(!owners.has(m.ip))all.set('mdns:'+m.ip,{online:true,ip:m.ip,seen:m.seen,media:m});
   else{
    const owner=owners.get(m.ip);
    if(owner?.mac&&owner!==unit)all.set(owner.mac,{...owner,media:m})
   }
  }
  const devices=[...all.values()].map(d=>{
   const port=!d.via&&d.link==='ethernet'&&sw?ports.find(p=>this.members(p.port).includes(d.mac)):null;
   const group=!d.online?'off':d.via||d===unit?'deco':port?'switch':d.link==='wifi'?'wifi':d.link==='ethernet'?'wired':'other';
   const identified=d.identified||r.known?.[d.mac];
   const preferred=identified?.manual||identified?.icon?identified:d.media||identified;
   return {...d,port,group,identified,original:d.name,name:this.profiles?.[d.mac]?.name||preferred?.name||d.name,
    icon:this.profiles?.[d.mac]?.icon||identified?.icon||d.media?.icon||(d.media?'cast':'lan')}
  }).sort((a,b)=>Number(b.online)-Number(a.online)||(a.name||a.mac).localeCompare(b.name||b.mac,'hu'));
  const online=devices.filter(d=>d.online);
  const counts=Object.fromEntries(Object.keys(labels).map(g=>[g,devices.filter(d=>d.group===g).length]));
  const wan=state('online'),temp=modemCelsius(this.h.states[this.ids.modem_temp]);
  const box=(tab,icon,name,info)=>`<button class="node glass" data-tab="${tab}"><ha-icon icon="mdi:${icon}"></ha-icon><span><b>${name}</b><small>${escapeText(info)}</small></span></button>`;
  const branch=(group,icon,title,sub)=>{
   const members=devices.filter(d=>d.group===group);
   return `<button data-group="${group}" class="branch" aria-pressed="${this.group===group}"><ha-icon icon="mdi:${icon}"></ha-icon><b>${title} · ${members.length}</b><small>${escapeText(sub)}</small>
</button>`
  };
  const symbol=d=>'<ha-icon icon="mdi:'+escapeText(d.icon)+'"></ha-icon>';
  const leaf=d=>'<div class="twig">'+symbol(d)+escapeText(d.name||d.ip||d.mac)+'<small>'+escapeText([d.ip,d.via||d.band].filter(Boolean).join(' · '))+'</small></div>';
  const fold=(key,title,members)=>members.length?`<details ${this.folds?.[key]?'open':''}><summary data-fold="${key}">${escapeText(title)} · ${members.length}</summary><div class="leaves">${members.map(leaf).join('')}</div></details>`:'';
  const upstream=ports.find(p=>this.links[p.port]==='router');
  const model=this.routerModel||r.router?.model;
  const route=upstream?['Uplink · '+upstream.port+'. port',sw.error?'Nincs friss mérés':upstream.speed?upstream.speed+' Mbit/s':upstream.speed===0?'Nincs kapcsolat':'Ismeretlen'].join(' · '):'';
  const socket=p=>{
   const mac=this.links[p.port],d=mac==='router'?{name:'Synology Router',online:true,ip:r.router?.ip}:mac&&devices.find(x=>x.mac===mac&&!x.via);
   const name=this.labels[p.port]||(this.branches?.[p.port]?.length?'Közös ág · '+this.members(p.port).length:'')||d?.name||mac||'Nincs párosítás';
   const hint=[p.port+'. port',mac==='router'?'Uplink':'',sw.error?'Korábbi mérés':'',p.speed?p.speed+' Mbit/s':p.speed===0?'Nincs kapcsolat':'Ismeretlen',name,d?.online&&p.speed?d.ip:''].filter(Boolean).join(' · ');
   return `<button data-socket="${p.port}" class="glass ${p.speed===1000?'good':p.speed?'gold':'none'}" title="${escapeText(hint)}" aria-label="${escapeText(hint)}">${portLed(p,sw.error)}${this.portIcon(p.port,d)}<b>${p.port}</b>${mac==='router'?'<small>Uplink · '+escapeText(r.router?.ip||'—')+'</small>':''}${p.speed?`<small>${escapeText(name)}</small><small>${p.speed} Mbit/s</small>`:''}</button>`
  };
  const shared=Object.keys(this.branches||{}).map(k=>{
   const nodes=this.members(k).map(mac=>devices.find(d=>d.mac===mac)||{mac,icon:'lan'});
   const doorIPs=new Set((r.nvr?.doors||[]).map(d=>d.ip));
   const poe=nodes.every(d=>doorIPs.has(d.ip));
   return fold('branch'+k,k+'. port · '+(this.labels[k]||(poe?'Hikvision PoE switch':'Közös ág')),nodes)
  }).join('');
  const tree=`<button class="pill" data-tree aria-expanded="${!!this.treeOpen}">${this.treeOpen?'Faábra bezárása':'Faábra · portok és kliensek'}</button>`+
   (this.treeOpen?'<div class="tree">'+
   (sw&&ports.length?'<div class="line"><b>TP-Link · '+ports.length+' port</b><small>'+ (sw.error?'Korábbi mérés · ':'')+ports.filter(p=>p.speed).length+' aktív</small></div><div class="ports">'+ports.map(socket).join('')+'</div>':'')+
   '<div class="folds">'+shared+fold('deco',(deco?.model||'Deco')+(uplink?' · '+uplink.port+'. port':' · ismeretlen port'),devices.filter(d=>d.via))+
   fold('wifi','Synology Wi-Fi',devices.filter(d=>d.group==='wifi'))+fold('wired','Vezetékes · ismeretlen port',devices.filter(d=>d.group==='wired'))+'</div></div>':'');
  const faults=ports.filter(p=>p.errors_delta>0);
  const watched=Object.entries(this.profiles||{}).filter(([,v])=>v.watch);
  const monitoring=watched.length?'<section class="glass block"><b>Kapcsolatfigyelés</b>'+watched.map(([mac,profile])=>{
   const d=devices.find(x=>x.mac===mac), w=r.watch?.[mac];
   const status=w?.online==null?'Nincs friss adat':w.online?'Online':w.count>=3?'Offline · tartós kiesés':'Offline · '+w.count+'/3';
   return `<div class="line"><button class="pill" data-watch-edit="${escapeText(mac)}">${escapeText(profile.name||d?.name||mac)}</button><small>${escapeText(d?.ip||mac)}</small><b class="right ${w?.online==null?'none':w.online?'good':w.count>=3?'bad':'gold'}">${status}</b></div>`
  }).join('')+'</section>':'';
  const rows=devices.map((d,index)=>{
   const p=d.port;
   const subtitle=[d.identified?.manufacturer||d.vendor];
   if(d.identified)subtitle.push(d.identified.source,d.identified.name,d.identified.model,d.original);
   if(d.media)subtitle.push(d.media.source,d.media.name,d.media.model,d.original);
   const detail=[...new Set(subtitle.filter(x=>x&&x!==d.name))].join(' · ');
   const link=!d.mac?(d.identified?'Közvetlen kapcsolat':'Zeroconf'):d.via?'Deco · '+escapeText(d.via)+this.decoRates(d.decoStats):p?`<button data-jump="${p.port}" class="pill">Port ${p.port}</button><small>${sw.error?'Korábbi mérés':p.speed?p.speed+' Mbit/s':p.speed===0?'Nincs kapcsolat':'Ismeretlen'}</small>`:
    d===unit?'Deco · LAN':d.link==='wifi'?'Wi-Fi '+escapeText(d.band):d.link==='ethernet'?'Vezetékes':'—';
   return `<tr data-device="${d.group}"><td>${symbol(d)}<button class="copy-ip" data-info="${index}"><b>${escapeText(d.name||'Névtelen eszköz')}</b>${this.profiles?.[d.mac]?.trusted?' ✓':''}</button>${this.book&&d.mac?'<button data-profile="'+escapeText(d.mac)+'" aria-label="Név és ikon · '+escapeText(d.name||d.mac)+'" title="Név és ikon"><ha-icon icon="mdi:pencil"></ha-icon></button>':''}<small>${escapeText(detail)}</small></td>
   <td>${this.copyButton(d.ip)}<small>${this.copyButton(d.mac)}</small></td><td>${link}</td>
   <td><b class="${d.online?'good':'none'}">${d.online?'Online':'Offline'}</b><small>${d.seen?when(d.seen*1000):'Nincs időadat'}</small></td></tr>`
  }).join('');
  return warning+`<section class="glass block topology">
   <div class="line"><b>Hálózati térkép</b><span class="right good">${online.length} online</span><small>${counts.off} offline</small></div>
   <div class="spine">${modemRoute(this.h)||this.cfg.cg?box(2,'router-wireless',this.kaon||this.cfg.cg?'KAON CG3006':'Kábelmodem',Number.isFinite(parseFloat(temp))?fmt(temp)+' °C':'Modemadatok'):''}
   ${box(1,'router-network',escapeText(model?'Synology '+model:'Synology SRM'),[r.router?.ip,wan==='on'?'Internet elérhető':wan==='off'?'WAN-kiesés':'WAN állapota ismeretlen'].filter(Boolean).join(' · '))}</div>
   ${upstream?`<div style="text-align:center;margin-top:8px"><button class="pill" data-jump="${upstream.port}"><ha-icon icon="mdi:router-network"></ha-icon> Synology ↔ TP-Link · ${escapeText(route)}</button></div>`:''}
   <div class="branches ${r.nvr?'has-nvr':''} ${deco?'with-deco':''}">
   ${branch('switch','switch','TP-Link',!sw?'Nincs beállítva':sw.error?'Nincs friss mérés':ports.filter(p=>p.speed).length+' aktív port · kézi párosítások')}
   ${deco?`<button class="branch deco" data-group="deco" aria-pressed="${this.group==='deco'}">
    <ha-icon icon="mdi:access-point"></ha-icon><b>${escapeText(/^deco/i.test(deco.model)?deco.model:'Deco '+deco.model)}</b>
    <small class="${unit.online?'good':'none'}">${unit.online?'Online':'Offline'} · ${escapeText(unit.ip||unit.mac)}</small>
    <small>${uplink?'Mentett port · '+uplink.port:'LAN · ismeretlen port'}</small>
    ${unit.online?(clients.length?`<b>${clients.length} aktív kliens</b>`:'<small>'+ (deco.tracked?'Nincs jelentett aktív kliens':r.deco?'Nincs friss klienslista':'A közvetlen kapcsolat nincs beállítva.')+'</small>'):''}
   </button>`:''}
   ${r.nvr?`<button class="branch" data-nvr><ha-icon icon="mdi:cctv"></ha-icon><b>Hikvision NVR</b><small>${r.nvr.error?'Nincs friss adat':r.nvr.channels.filter(c=>c.online).length+' online kamera'} · ${r.nvr.doors?.length||0} kaputelefon</small></button>`:''}
   ${branch('wired','ethernet','Vezetékes','Ismeretlen port')}
   ${branch('wifi','wifi','Wi-Fi','Az SRM által látott kliensek')}</div>
   ${r.deco?.error?'<p class="gold">'+escapeText(decoMsg)+'</p>':''}
   ${deco?.direct?'<small>Deco · közvetlen helyi kapcsolat · 1 perces frissítés</small>':''}
   ${r.deco?.error||(deco&&!deco.tracked&&!clients.length)?'<p class="note"><a href="/config/integrations/integration/casa_network">Casa Network</a> → ⋮ → Újrakonfigurálás → TP-Link Deco → Közvetlen kapcsolat</p>':''}
   <p class="note">Logikai csoportok. A portszámok kézi párosításokon alapulnak. A csoportokra kattintva szűrhetsz.</p>
   ${tree} ${this.mapTools(devices,ports,sw,r.nvr,uplink)} ${this.timeView()}${this.storageStatus()}
   ${!sw?.error&&faults.length?'<p class="bad">Új csomaghiba · '+faults.map(p=>p.port+'. port').join(', ')+'</p>':''}</section>
   ${monitoring}${this.nvrView(r)}${this.logView()}<section class="glass block directory"><div class="line"><b>Eszközlista</b><small data-count></small>
   <input type="search" data-search class="right" aria-label="Eszközkeresés" placeholder="Név, IP, MAC, gyártó vagy port" value="${escapeText(this.search||'')}"></div>
   <div class="filters">${[['','Online'],...Object.entries(labels)].filter(([k])=>k!=='other'||counts.other).map(([k,v])=>`<button class="pill" data-group="${k}" aria-pressed="${(this.group||'')===k}">${v} · ${k?counts[k]:online.length}</button>`).join('')}</div>
   ${devices.some(d=>d.media||d.identified)?'<small>Automatikus azonosítás · '+devices.filter(d=>d.media||d.identified).length+' felismert eszköz · A kézi név elsőbbséget élvez.</small>':''}
   <table><thead><tr><th>Eszköz / gyártó</th><th>IPv4 / MAC</th><th>Kapcsolat</th><th>Utolsó észlelés</th></tr></thead><tbody>${rows}</tbody></table>
   <button class="pill" data-more hidden></button>
   <small>Offline eszköznél az IP-cím az utolsó ismert cím. Az észlelés a router időadata vagy az integráció legutóbbi észlelése az indulás óta.</small></section>`
 }
 async switchRead(token){
  let r;
  try{r=await this.h.callWS({type:'casa_network/ports'})}catch{r={error:'tp_connection'}}
  if(token!==this.seq)return;
  this.loadLinks(r.switch_id);this.acceptBook(r);
  if(r.clients)r.clients=r.clients.map(c=>{
   const known=r.known?.[c.mac], service=r.media?.[c.ip];
   const auto=known?.manual||known?.icon?known:service&&r.clients.filter(x=>x.ip===c.ip).length===1?service:known;
   return auto?{...c,name:auto.name,icon:auto.icon||c.icon}:c
  });
  if(!r.error&&this.ports?.error==="tp_restart")this.restartMessage="A switch ismét válaszol."
  this.ports=r;this.draw();
  clearTimeout(this.testTimer);
  if(r.test?.state==='running'||r.test?.cooldown)this.testTimer=setTimeout(()=>{if(this.tab===4&&this.isConnected&&this.admin)this.refresh()},2500)
 }
 pairedGroups(clients){
  const keys=Object.keys(this.links||{}).sort((a,b)=>a-b);
  if(!keys.length)return '';
  const count=keys.reduce((n,k)=>n+this.members(k).length,0);
  const items=keys.map(k=>{
   const members=this.members(k);
   const names=members.map(mac=>{
    const d=clients.find(c=>c.mac===mac);
    const name=this.profiles?.[mac]?.name||d?.name||(mac==='router'?'Router':mac);
    return escapeText(name)+(d?.ip?' · '+escapeText(d.ip):'')
   });
   const title=this.labels?.[k]||(members.length>1?'Közös ág':'');
   return `<button class="pill" data-paired="${Number(k)}" style="text-align:left;white-space:normal;overflow-wrap:anywhere;border-radius:12px"><b>${Number(k)}. port ${escapeText(title)}</b><br>${names.join('<br>')}</button>`
  });
  return `<details class="nvr glass block" ${this.folds?.paired?'open':''}><summary data-fold="paired">Mentett párosítások · ${keys.length} port · ${count} eszköz</summary><div class="leaves">${items.join('')}</div></details>`
 }
 decoRates(c){
  if(!c)return '';
  const parts=[({main:'Főhálózat',guest:'Vendéghálózat',iot:'IoT'})[c.interface]];
  if(Number.isFinite(c.down_speed)&&c.down_speed>=0)parts.push('↓ '+fmt(c.down_speed)+' kB/s');
  if(Number.isFinite(c.up_speed)&&c.up_speed>=0)parts.push('↑ '+fmt(c.up_speed)+' kB/s');
  return parts.filter(Boolean).length?`<small title="A Deco által közölt értékek">${parts.filter(Boolean).join(' · ')}</small>`:''
 }
 switchTools(s){
  const sys=s.system||{},host=s.switch_host||'';
  const link=this.admin&&/^(?:10\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.)[\d.]+$/.test(host)?`<a href="http://${host}/" target="_blank" rel="noopener noreferrer">Switch megnyitása → Switching → Port Setting</a>`:'';
  return `<div class="line"><small>${[sys.hardware,sys.firmware&&'Firmware '+sys.firmware,sys.mac,s.alerts!=null?'Portértesítések '+(s.alerts?'bekapcsolva':'kikapcsolva'):''].filter(Boolean).map(escapeText).join(' · ')}</small>${link}
   ${this.admin&&s.can_restart&&!s.error?`<button class="pill" data-restart-switch="1" ${this.restartBusy?'disabled':''}>Switch újraindítása</button>`:''}</div>
   ${this.admin&&this.restartMessage?`<p role="status">${escapeText(this.restartMessage)}</p>`:''}`
 }
 async restartSwitch(){
  if(!this.admin||!this.ports?.can_restart||this.ports.error||this.restartBusy||!this.entry)return;
  if(!window.confirm('Újraindítod a TP-Link switchet? Az összes port és a Home Assistant hálózati kapcsolata is megszakadhat. A switch nem mentett beállításai elveszhetnek.'))return;
  this.restartBusy=true;this.restartMessage='Kérés küldése…';this.draw();
  try{
   const r=await this.h.callWS({type:'casa_network/switch_restart',entry_id:this.entry,confirm:'RESTART'});
   if(!r?.sent)throw Error();
   this.restartMessage='Kérés elküldve. Várd meg a kapcsolat helyreállását.';this.ports.error='tp_restart'
  }catch{this.restartMessage='Nincs visszaigazolás. Ellenőrizd a switch állapotát.'}
  finally{this.restartBusy=false;this.draw();this.refresh()}
 }
 trafficView(s,r,name){
  const span=this.trafficSpan||24, step=span===24?1:24, data=s.history?.series?.[span]||{},points=data[r.port]||[];
  const totals=rows=>rows.reduce((a,b)=>a.map((v,i)=>v+b[i]),[0,0,0]);
  const [rx,tx,seconds]=totals(points);
  const bytes=s.average_bytes||750;
  const rate=n=>!s.error&&Number.isFinite(n)?fmt(n)+' csomag/s · ≈ '+fmt(Math.min(r.speed||Infinity,n*bytes*8/1e6))+' Mbit/s':'—';
  const top=Object.entries(data).map(([port,rows])=>{const [a,b]=totals(rows);return [+port,a+b]}).filter(x=>x[1]>0).sort((a,b)=>b[1]-a[1]).slice(0,5);
  const peak=Math.max(1,...points.flatMap(([a,b])=>[a,b]));
  const date=i=>when((s.history.hour+1-(points.length-i)*step)*3600000);
  const bars=points.map(([a,b,t],i)=>`<div class="barpair" title="${date(i)} · ${t?'RX '+fmt(a)+' · TX '+fmt(b)+' · '+fmt(t/60)+' perc':'Nincs mérés'}">${t?`<i style="height:${100*a/peak}%"></i><i style="height:${100*b/peak}%"></i>`:'<span>·</span>'}</div>`).join('');
  return `<div class="glass block traffic">
   <div class="line"><b>${r.port}. port · Forgalom</b>${[[24,'24 óra'],[168,'7 nap'],[720,'30 nap']].map(([n,label])=>`<button class="pill" aria-pressed="${span===n}" data-traffic-span="${n}">${label}</button>`).join('')}</div>
   <div class="line"><span class="good">RX ↓ ${rate(r.rx_pps)}</span><span class="gold">TX ↑ ${rate(r.tx_pps)}</span></div>
   <small>A switch számlálói alapján becsült sebesség · ${fmt(bytes)} bájt/csomag</small>
   ${seconds?`<p>Fogadott ${fmt(rx)} · Küldött ${fmt(tx)} csomag · Mért idő ${fmt(seconds/3600)} óra</p>
   <small>${step===1?'Óránként':'24 óránként'} · Legmagasabb oszlop ${fmt(peak)} csomag · Pont jelöli a hiányzó mérést</small>
   <div class="portbars" role="img" aria-label="Fogadott és küldött csomagok">${bars}</div><div class="line"><small>${date(0)}</small><small class="right">${when(s.time)}</small></div>`:'<p>Ebben az időszakban még nincs két egymást követő érvényes mérés ezen a porton.</p>'}
   ${top.length?`<p>Legforgalmasabb portok · RX + TX csomag</p><div class="line">${top.map(([port,n])=>`<button class="pill" data-rank="${port}" aria-pressed="${r.port===port}">#${port} ${name({port})} · ${fmt(n)}</button>`).join('')}</div>`:''}</div>`
 }

 portView(){
  const s=this.ports;
  if(!s)return '<h2>TP-Link · Betöltés…</h2>';
  if(!s.ports&&!s.error)return '<h2>TP-Link TL-SG1024DE</h2><p>Casa Network → ⋮ → Újrakonfigurálás → TP-Link switch → TP-Link TL-SG1024DE</p><a class="open-modem" href="/config/integrations/integration/casa_network">Beállítások megnyitása →</a>';
  const list=s.ports||[],active=list.filter(r=>r.speed>0),gig=list.filter(r=>r.speed===1000);
  const desc=r=>!r.enabled?'Letiltva':r.speed===null?'Ismeretlen':r.speed?r.speed+' Mbit/s':'Nincs kapcsolat';
  const clients=(s.clients||[]).filter(c=>!this.deco?.members[c.mac]||this.owner(c.mac));
  const routerName='Synology '+(this.routerModel||s.router?.model||'Router');
  const isRouter=r=>this.links[r.port]==='router';
  if(s.router)clients.unshift({mac:'router',name:routerName,ip:s.router.ip});
  const client=r=>clients.find(c=>c.mac===this.links[r.port]);
  const address=r=>isRouter(r)?escapeText(s.router?.ip||'Nincs SRM-cím'):!this.links[r.port]?'':s.error||!r.speed?'—':escapeText(client(r)?.ip||'Nincs IP');
  const name=r=>escapeText(this.labels?.[r.port]||(this.branches?.[r.port]?.length?'Közös ág · '+this.members(r.port).length:'')||this.profiles?.[this.links[r.port]]?.name||client(r)?.name||'Port '+r.port);
  const reason=({tp_redirect:'A switch átirányította a Casa Network kérését.',tp_auth:'A switch elutasította a meglévő munkamenetet.',tp_login_page:'A switch újra a belépési oldalt küldte.',tp_unexpected:'A switch válaszából hiányzik a várt típusjelzés.',tp_busy:'A switch belépési válaszkódja 3 vagy 4.'})[s.pause_reason]||'A switch lekérdezése szünetel.';
  const retry=Number(s.retry_after)*1000;
  const msg=({waiting:'Első mérés folyamatban.',tp_auth:'Belépés elutasítva. Frissítsd a belépési adatokat.',tp_format:'Nem azonosítható a 24 portos válasz.',tp_restart:'Újraindítás kérve.',tp_busy:reason+(retry>Date.now()?' Automatikus újrapróbálás legkorábban ekkor · '+when(retry):' Újrapróbálás a következő méréskor.')})[s.error]||'A switch nem elérhető.';
  const selected=list.find(r=>r.port===this.selectedPort)||list[0];
  const assignment=r=>{
   const mac=this.links[r.port];
   const members=this.members(r.port);
   const more=mac&&mac!=='router'&&this.book?`<label>További eszköz ugyanazon a porton
    <select data-branch-add="${r.port}" style="width:100%;padding:8px;background:#232329;color:white"><option value="">Eszköz hozzáadása…</option>${clients.filter(c=>c.mac!=='router'&&!this.owner(c.mac)).map(c=>`<option value="${escapeText(c.mac)}">${escapeText([c.name,c.ip,c.mac].join(' · '))}</option>`).join('')}</select></label>`:'';
   if(members.length>1)return '<b>Közös ág · '+members.length+' eszköz</b>'+members.map(m=>{
    const d=clients.find(c=>c.mac===m);
    return `<div class="line"><span>${escapeText(this.profiles?.[m]?.name||d?.name||'Eszköz')} · ${this.copyButton(d?.ip)} · ${this.copyButton(m)}</span><button class="pill right" data-detach="${r.port}" data-mac="${escapeText(m)}">Leválasztás a térképről</button></div>`
   }).join('')+more;
   const options=clients.filter(c=>!this.branches?.[this.owner(c.mac)]?.length).map(c=>{
    const old=Object.keys(this.links).find(k=>this.links[k]===c.mac&&+k!==r.port);
    const label=[c.name,c.ip,c.mac==='router'?'Uplink':c.mac,old?'Áthelyezés innen: '+old+'. port':''].filter(Boolean).join(' · ');
    return '<option value="'+escapeText(c.mac)+'" '+(mac===c.mac?'selected':'')+'>'+escapeText(label)+'</option>'
   }).join('');
   return `<label>Vezetékes eszköz · SRM
    <select data-assignment="${r.port}"><option value="">Nincs hozzárendelés</option>
    ${mac&&!client(r)?'<option selected disabled>'+escapeText(mac)+' · Nem elérhető</option>':''}${options}</select></label>
    <small>${s.clients==null?'A közvetlen SRM klienslistája nem érhető el.':!clients.length?'Nincs azonosítható aktív vezetékes eszköz.':'Kézi párosítás. Átkábelezéskor válassz új eszközt.'}</small>
    ${mac==='router'?`<p><ha-icon icon="mdi:router-network"></ha-icon> ${escapeText(routerName)} · ${this.copyButton(s.router?.ip)} · Uplink · ${r.port}. port ${this.book?'<button class="pill" data-router-model>Típus</button>':''}</p>`:mac?'<p>Port '+r.port+' · IP-cím · '+(!s.error&&r.speed?this.copyButton(client(r)?.ip):'—')+' · MAC · '+this.copyButton(mac)+'</p>':''}
    ${more}`
  };
  return `<h2>TP-Link TL-SG1024DE · 24 port</h2>${s.error?'<p class="'+(s.error==='tp_busy'?'gold':'bad')+'">'+escapeText(msg)+'</p>':''}
  ${list.length?`<small>${s.error?'Korábbi állapot':'Mérés'} · ${when(s.time)} · ${active.length} aktív · ${gig.length} gigabites · ${list.filter(p=>p.speed===0).length} kapcsolat nélkül</small>
  ${this.switchTools(s)}${this.legacy||this.linkWarning?this.storageStatus():''}${this.pairedGroups(clients)}<details class="glass block" ${this.folds?.tests||s.test?.state==='running'?'open':''}><summary data-fold="tests">Portteszt és felderítés</summary>${this.testView()}${this.discoveryView()}</details>
  <small style="display:block;margin-top:12px">Zöld · aktív kapcsolat　 Sárga · nincs kapcsolat　 Szürke · ismeretlen　 Villogás · forgalom az utolsó két mérés között</small>
  <div class="ports">${list.map(r=>`<button data-port="${r.port}" aria-pressed="${selected===r}" class="glass ${r.speed===1000?'good':r.speed?'gold':'none'}" title="${name(r)} · ${desc(r)}">${portLed(r,s.error)}<b>${r.port}</b>${this.portIcon(r.port,client(r))}${this.links[r.port]?'<span class="good" aria-label="Párosítva"> ✓</span>':''}<br><small>${name(r)}</small>${this.links[r.port]?'<br><small>'+address(r)+'</small>':''}<br>${r.speed||'—'}${r.errors_delta?' ⚠':''}</button>`).join('')}</div>
  <div class="glass block"><div class="line"><b>${name(selected)} · ${desc(selected)} ${selected.duplex}</b><button class="pill right" data-rename="${selected.port}">Elnevezés</button></div>
  ${assignment(selected)}
  ${this.portQuality(s,selected)}
  <p>Adott jó / hibás csomag · ${fmt(selected.tx)} / ${fmt(selected.tx_bad)}</p><p>Fogadott jó / hibás csomag · ${fmt(selected.rx)} / ${fmt(selected.rx_bad)}</p>
  <small>Új hibák az előző mérés óta · ${selected.errors_delta??'–'} · Sebességek Mbit/s-ban</small></div>
  ${this.trafficView(s,selected,name)}<details class="glass block" ${this.folds?.portevents?'open':''}><summary data-fold="portevents">Kapcsolatváltozások · ${s.events.length}</summary>${s.events.map(e=>'<p>'+when(e.time)+' · '+name(e)+' · '+(e.speed?e.speed+' Mbit/s':'Kapcsolat megszakadt')+'</p>').join('')||'<p>Indítás óta nincs rögzített változás.</p>'}</details>`:''}`;
 }
 wifiControls(){
  if(!this.telekom)return '';
  const buttons=['2,4 GHz','5 GHz'].map((name,i)=>{
   const on=this.telekom.bands[i],known=typeof on==='boolean';
   const label=!known?'Nem elérhető':on?'Bekapcsolva':'Kikapcsolva';
   return `<button class="glass band" role="switch" aria-checked="${on===true}" data-band="${i}" ${this.busyWifi||!known?'disabled':''}><ha-icon icon="mdi:wifi"></ha-icon><span><b>${name}</b><br><small>${label}</small></span><i></i></button>`;
  }).join('');
  return '<h2>Telekom Wi-Fi · fő hálózatok</h2><div class="bands">'+buttons+'</div><p role="status">'+escapeText(this.wifiMsg||'')+'</p>';
 }
 async toggleBand(band){
  const current=this.telekom?.bands[band];
  if(this.busyWifi||typeof current!=='boolean'||![0,1].includes(band))return;
  const name=band?'5 GHz':'2,4 GHz',enabled=!current;
  if(!window.confirm((enabled?'Bekapcsolod':'Kikapcsolod')+' a Telekom '+name+'-es fő Wi-Fi-hálózatát? A modem Wi-Fi-kapcsolatai átmenetileg megszakadhatnak.'))return;
  const entry_id=this.telekom.id;
  this.busyWifi=true;this.wifiMsg='Mentés és ellenőrzés…';this.draw();
  try{
   const result=await this.h.callWS({type:'casa_network/primary_wifi',entry_id,band,enabled,confirmed:true});
   if(result?.enabled!==enabled)throw Error();
   if(this.telekom?.id===entry_id)this.telekom.bands[band]=result.enabled;
   this.wifiMsg=name+' · '+(enabled?'Bekapcsolás':'Kikapcsolás')+' visszaigazolva.';
  }catch{this.wifiMsg='A mentés nem igazolható. Ellenőrizd a modem Wi-Fi-beállítását.'}
  finally{this.busyWifi=false;this.draw();this.refresh()}
 }
 connectedCallback(){
  for(const key of ['panel','hass'])if(Object.hasOwn(this,key)){const v=this[key];delete this[key];this[key]=v}
  this.draw();this.refresh();clearInterval(this.timer);this.tick=false;this.timer=setInterval(()=>{this.tick=!this.tick;if(this.tab>=4||!this.tick)this.refresh()},30000)
 }
 disconnectedCallback(){clearTimeout(this.testTimer);clearInterval(this.timer);this.seq++;this.started=false}
 async refresh(){
  if(!this.isConnected||!this.h||!this.cfg)return;
  this.started=true;const token=++this.seq;
  if(this.tab===2&&this.detailsOpen&&modemRoute(this.h))return;
  if((this.tab===0||this.tab===3)&&this.admin&&this.h.callWS){
   Promise.resolve(this.h.callWS({type:'casa_network/summary'})).then(d=>{
    if(token===this.seq&&this.admin){this.overview=d;this.draw()}
   }).catch(()=>{})
  }
  if(this.tab===6&&this.admin)return this.readHealth(token);
  if(this.tab===5)return this.readInventory(token);
  if(this.tab===4)return this.switchRead(token);
  if(this.tab===0||this.tab===2){
   await this.syncModem(token);
   if(token!==this.seq)return;
   this.draw();
  }
  const keys=[['online','rx','tx'],['online','latency','rx','tx'],['ds','snr','us','modem_temp'],['nasrx','nastx']][this.tab];
  if(this.kaon && (this.tab===0||this.tab===2))keys.push(...reception);
  const ids=[...new Set(keys.map(k=>this.ids[k]).filter(id=>id&&this.h.states[id]))];
  if(!ids.length){this.history={};this.draw();return}
  const end=Date.now(),start=end-86400000;
  try{
   const data=await this.h.callApi('GET','history/period/'+new Date(start).toISOString()+'?filter_entity_id='+encodeURIComponent(ids.join(','))+'&end_time='+new Date(end).toISOString()+'&no_attributes');
   if(token!==this.seq)return;
   this.history=Object.fromEntries(data.filter(a=>a?.[0]?.entity_id).map(a=>[a[0].entity_id,a]));
   this.range={start,end};this.failed=false
  }catch{if(token!==this.seq)return;this.history={};this.failed=true}
  this.draw()
 }
 metric(k){
  const id=this.ids[k],s=this.h.states[id],x=s?.state,u=s?.attributes?.unit_of_measurement||'';
  let v=!id && !(this.kaon && Object.values(modemKeys).includes(k))?'Nincs beállítva':'Nincs adat',color='none';
  if(valid(s)){
    color=['rx','ds','space','clients'].includes(k)?'gold':'';
    if(this.cfg.cg&&k==='cm_status'){
      v=({ok:'Sikeres',cm_https_reply:"A modem HTTPS-oldalával (443) nem sikerült kapcsolatot létesíteni.",cm_https_timeout:"A modem HTTPS-oldala (443) nem válaszolt időben.",cm_http_status:"A modem HTTPS-oldala (443) szerverhibát jelzett.",cm_ws_reply:"A HTTPS (443) válaszolt, a WebSocket-kapcsolat (8000) nem jött létre.",cm_ws_timeout:"A HTTPS (443) válaszolt, a WebSocket (8000) időtúllépés miatt leállt.",cm_handshake:"A 8000-es port válaszolt, de a WebSocket-kézfogás sikertelen volt.",cm_login_reply:"A belépésre nem érkezett értelmezhető válasz.",cm_login_timeout:"A belépésre nem érkezett időben válasz.",cm_read_timeout:"Az adatlekérdezés túllépte az időkorlátot.",cm_read_reply:"A modemkapcsolat adatolvasás közben megszakadt.",cm_auth:'Belépés elutasítva',cm_data:'Hiányzó válasz',cm_tls:'Tanúsítványhiba',cm_model:'Eltérő típus',modem_offline:'Nem elérhető'})[x]||'Ismeretlen';color=x==='ok'?'good':'bad'
    }else if(this.cfg.cg&&k==='cable'){v=x==='on'?'Mindkét irányban':'Hiányos';color=x==='on'?'good':'bad'}
    else if((this.cfg.cg||this.kaon&&u==='s')&&k==='modem_uptime'&&Number.isFinite(+x)){v=Math.floor(+x/86400)+' nap '+Math.floor(+x%86400/3600)+' óra '+Math.floor(+x%3600/60)+' perc'}
    else if(k==='external'){v=x==='on'?'Engedélyezve':'Letiltva';color=x==='on'?'bad':'good'}
    else if(k==='nat')v=x==='on'?'Igen':'Nem';
    else if(['wanport','lan1','lan2','lan3','lan4'].includes(k)){const speed=s.attributes?.link_speed_mbps;v=x==='on'?(speed>0?fmt(speed)+' Mbit/s':'Csatlakoztatva'):'Nincs kapcsolat';color=x==='on'?'good':'none'}
    else if(id.startsWith('binary_sensor.')){v=x==='on'?'Elérhető':'Kiesés';color=x==='on'?'good':'bad'}
    else if(k==='backup'&&Number.isFinite(Date.parse(x)))v=when(x);
    else v=(x==='normal'?'Rendben':Number.isFinite(+x)?fmt(x):x)+(u?' '+u:'');
  }
  if(k==='modem_temp'&&valid(s)&&Number.isFinite(modemCelsius(s)))v=fmt(modemCelsius(s))+' °C';
  if(k==='modem_temp'&&this.heat?.limit&&this.autoModem?.modem_temp===id&&valid(s)&&Number.isFinite(+x)){
   const c=modemCelsius(s);
   color=c>=this.heat.limit?'bad':'good';
  }
  let stamp='';
  if(!valid(s) && this.kaon && reception.includes(k) && id && this.autoModem?.[k]===id){
   const last=this.history[id]?.findLast(r=>valid(r) && Number.isFinite(+r.state) &&
    Date.parse(r.last_updated||r.last_changed)>=Date.now()-86400000);
   if(last){
    const unit=u||({ds:'dBmV',snr:'dB'})[k]||'';
    v=fmt(last.state)+(unit?' '+unit:'');
    stamp='<small class="gold">Korábbi adat · '+escapeText(when(last.last_updated||last.last_changed))+'</small>';
   }
  }
  if(k==='modem_temp'&&valid(s)){
   const raw=s.attributes?.temp_source?s.attributes:(this.autoModem?.[k]===id?this.heat:null);
   const source=raw?.temp_source||raw?.source;
   const mode=raw?.temp_mode||raw?.mode;
   stamp='<small>'+escapeText(source?'KAON · '+source:'HA · '+x+' '+u)+(mode==='f'?' · kézi °F → °C':mode==='c'?' · kézi °C':'')+'</small>';
  }
  const label=(this.cfg.cg||this.autoModem?.[k]===id&&id)&&({ds:'Vételi szint · min.',us:'Adási szint · max.',snr:'SNR · min.',cable:'Csatornazár'})[k]||names[k];
  return `<button data-key="${k}" class="glass metric" ${s?'':'disabled'}><small>${label}</small><strong class="${color}">${escapeText(v)}</strong>${stamp}</button>`
 }
 channels(key,title){
  const s=this.h.states[this.ids[key]],rows=s?.attributes?.channels;
  if(!valid(s)||!Array.isArray(rows)||!rows.length)return '';
  const down=key==='ds_count';
  const num=n=>Number.isFinite(n)?fmt(n):'–';
  return '<section class="glass block" style="overflow:auto"><b>'+title+'</b><table><thead><tr><th>ID</th><th>MHz</th><th>dBmV</th>'+(down?'<th>SNR (dB)</th><th>Javíthatatlan</th>':'')+'</tr></thead><tbody>'+rows.map(r=>'<tr><td>'+num(r.id)+'</td><td>'+num(r.mhz)+'</td><td>'+num(r.power)+'</td>'+(down?'<td>'+num(r.snr)+'</td><td>'+num(r.errors)+'</td>':'')+'</tr>').join('')+'</tbody></table></section>'
 }
 uptime(){
  const rows=this.history[this.ids.online];if(!rows?.length)return '';
  const {start,end}=this.range,{up,down,unknown,spans}=timeline(rows,start,end);
  const logs=spans.filter(s=>s.status==='off').reverse();
  return `<section class="glass block"><div class="line"><b>WAN · 24 óra · lefedettség ${fmt(100*(up+down)/(end-start))}%</b><strong class="right">${up+down?fmt(100*up/(up+down))+'%':'–'}</strong></div>
  <div class="track">${spans.map(s=>`<i class="${s.status}" style="width:${100*(s.end-s.start)/(end-start)}%" title="${when(s.start)} · ${duration(s.end-s.start)}"></i>`).join('')}</div>
  <div class="legend"><span class="good">Elérhető · ${duration(up)}</span><span class="bad">Kiesés · ${duration(down)}</span><span>Nincs adat · ${duration(unknown)}</span></div>
  <small>Az elérhetőség csak az ismert időszakra vonatkozik. A naplózási szünetek külön jelzés nélkül nem ismerhetők fel.</small>
  ${logs.slice(0,5).map(s=>`<div class="line log"><span>${when(s.start)} – ${s.end===end?'az utolsó mintáig':when(s.end)}</span><b class="right">${duration(s.end-s.start)}</b></div>`).join('')}</section>`
 }
 plot(k,color){
  const id=this.ids[k],rows=this.history[id];if(!rows?.length)return '';
  const {start,end}=this.range;
  const points=rows.map(r=>[Date.parse(r.last_changed||r.last_updated),valid(r)?Number(r.state):NaN]).filter(p=>Number.isFinite(p[0]));
  const nums=points.map(p=>p[1]).filter(Number.isFinite);if(!nums.length)return '';
  const lo=nums.reduce((a,b)=>Math.min(a,b)),hi=nums.reduce((a,b)=>Math.max(a,b));
  let path='',pen=false,prev;
  for(const [t,n] of points){
   const x=Math.max(0,Math.min(600,600*(t-start)/(end-start))).toFixed(2);
   if(pen)path+=' H'+x;
   if(!Number.isFinite(n)){pen=false;continue}
   prev=hi===lo?65:120-110*(n-lo)/(hi-lo);path+=(pen?' V':' M'+x+' ')+prev.toFixed(2);pen=true
  }
  if(pen)path+=' H600';
  return `<section class="glass block"><b>${(this.cfg.cg||this.kaon)&&k==="ds"?"Vételi szint · min.":(this.cfg.cg||this.kaon)&&k==="snr"?"SNR · min.":names[k]} · 24 óra</b><svg viewBox="0 0 600 130" preserveAspectRatio="none" aria-hidden="true"><path d="${path}" fill="none" stroke="${color}" stroke-width="2" vector-effect="non-scaling-stroke"/></svg><div class="line"><small>Min. ${fmt(lo)}</small><small class="right">Max. ${fmt(hi)} ${escapeText(this.h.states[id]?.attributes.unit_of_measurement||'')}</small></div></section>`
 }
 draw(){
  if(!this.h||!this.cfg||!this.isConnected||this.shadowRoot.querySelector("dialog[open]"))return;
  if(!this.admin){this.overview=null;this.frames=null;this.health=null;if(this.tab>=4)this.tab=0}
  if(!this.admin||!modemRoute(this.h))this.detailsOpen=false;
  const detail=this.tab===2&&this.detailsOpen;
  this.deco=this.tab===5||this.tab===4?decoSnapshot(this.h.states,this.tab===5?this.inventory?.devices||[]:this.ports?.clients||[],this.tab===5?this.inventory?.deco:this.ports?.deco):null;
  const sig=detail?'details':JSON.stringify([this.admin,this.overview,this.zoomLevel,this.timeOpen,this.panOpen,this.frames,this.qualitySpan,this.openCheck,this.tab===6?this.health:null,this.trafficSpan,this.restartBusy,this.restartMessage,this.testBusy,this.testError,this.treeOpen,this.seenAt,this.book,this.profiles,this.tab,this.deco,this.group,this.tab===5?this.inventory:null,this.ports,this.labels,this.links,this.linkWarning,this.showDiscovery,this.selectedPort,this.spanDays,this.heat,this.heatMsg,this.telekom,this.busyWifi,this.wifiMsg,this.cfg.model,this.cfg.cg,this.kaon,this.dsNote,Boolean(modemRoute(this.h)),this.ids,this.range,this.failed,Object.values(this.ids).map(id=>[this.h.states[id]?.last_updated,this.h.states[id]?.state])]);
  if(sig===this.sig)return;this.sig=sig;
  const group=(n,keys)=>`<h2>${n}</h2><div class="grid">${keys.map(k=>this.metric(k)).join('')}</div>`;
  const graphs=(a,b)=>'<div class="chart">'+this.plot(a,'#ffcb74')+this.plot(b,'#75dbff')+'</div>';
  const sys=()=>group('Synology NAS',['cpu','ram','temp','space'])+group('Home Assistant',['hacpu','hatemp','disk','backup']);
  const modem=this.cfg.model?escapeText(this.cfg.model)+' · DOCSIS 3.1':'KAON · DOCSIS 3.1';
  const missing=reception.filter(k=>this.autoModem?.[k] && this.ids[k]===this.autoModem[k] && !valid(this.h.states[this.ids[k]]));
  const note=missing.length?(this.dsNote||'A vételi adatok egy része jelenleg nem érhető el. A korábbi értékek a 24 órás naplóból származnak.'):this.dsNote;
  const summary=()=>this.kaon?
   group('KAON CG3006 · DOCSIS',['us_count','us','modem_temp','modem_uptime'])+
   group('Letöltés',['ds_count','ds','snr','errors'])+
   (note?'<p class="note">'+escapeText(note)+'</p>':''):
   group('Modem · adatforrások',['ds','us','snr','errors']);
  const setupModem = '<a class="open-modem" href="/config/integrations/add?domain=casa_network">Modem hozzáadása és bejelentkezés →</a><p class="note">Ha a CG3006 felülete a /ubus címet használja, válaszd a <strong>KAON CG3006 · HTTPS /ubus</strong> sort. Más modellnél válaszd a kézi IP-megadást. A modem helyi címét és adminisztrátori adatait a Home Assistant ablakában adhatod meg.</p>';
  const pages=[
   ()=>this.overviewHealth()+group('Internet és router',['online','rx','tx','clients'])+this.uptime()+graphs('rx','tx')+(this.kaon?summary():group(modem,['ds','us','snr','errors']))+sys(),
   ()=>group(this.cfg.direct?'Synology · közvetlen SRM':'Synology RT6600ax',['online','nat','rcpu','rram','clients','wifi24','wifi5','wired'])+this.uptime()+group('Ethernet-portok',['wanport','lan1','lan2','lan3','lan4',...(this.cfg.direct?['external']:[]),...(this.ids.latency?['latency']:[])])+group('Router forgalma',['rx','tx'])+graphs('rx','tx')+this.plot('latency','#89e8cd'),
   ()=>!this.admin?summary()+graphs('ds','snr')+graphs('us','modem_temp'):modemRoute(this.h)?this.modemNav()+(detail?'<section id="modem-details" aria-label="Modem részletei">Betöltés…</section>':summary()+this.heatPanel()+this.wifiControls()+graphs('ds','snr')+(this.kaon?graphs('us','modem_temp'):'')):this.cfg.cg?group(modem,['cm_status','cable','ds_count','us_count','ds','ds_max','us_min','us','snr','errors','modem_temp','modem_uptime'])+
     '<p class="note">Csak a szinkronizált csatornák mérési adatai. A hibaszám a számlálót közlő csatornák összesített értéke.</p>'+
     graphs('ds','snr')+this.channels('ds_count','Vételi csatornák')+this.channels('us_count','Adási csatornák'):
     setupModem+(this.cfg.model?'<p class="note">'+((['KAON','KAON QuantumWide'].includes(this.cfg.model)?'A pontos típus ismeretlen. ':'Mentett típus. ')+'A bejelentkezéshez használd a fenti gombot.')+'</p>':'')+group(modem,['cable','modem_temp','modem_uptime','errors','ds','us','snr'])+graphs('ds','snr'),
   ()=>this.settingsTools()+sys()+this.nasView()+group('1. kötet és forgalom',['volume','used','nasrx','nastx'])+graphs('nasrx','nastx')+group('Merevlemezek',[1,2,3,4].flatMap(i=>['drive'+i,'temp'+i])),()=>this.portView(),()=>this.mapView(),()=>this.healthView()];
  const focus=this.shadowRoot.activeElement?.dataset;
  this.shadowRoot.innerHTML=`<style>${css}</style><main class="${this.tab===5?'wide':''}"><header><ha-icon icon="mdi:lan"></ha-icon><h1>Casa Network</h1><small class="right">v0.13.1 · ${this.cfg.direct?'Közvetlen SRM':'HA-entitások'} · ${new Set(Object.values(this.ids)).size} adatforrás</small></header><nav>${[[0,'Áttekintés'],[1,'Router'],[4,'Switch'],[5,'Térkép'],[2,'Kábelmodem'],[6,'Diagnosztika'],[3,'Rendszer']].filter(([i])=>this.admin||i<4).map(([i,n])=>`<button data-tab="${i}" aria-pressed="${this.tab===i}">${n}</button>`).join('')}</nav>${this.cfg.direct&&this.tab<2&&this.h.states[this.ids.external]?.state==='on'?'<div class="glass block">Az SRM engedélyezi a külső adminisztrációt. Az internet felőli elérhetőséget a panel nem vizsgálja.</div>':''}${pages[this.tab]()}
  <p class="note" ${detail||this.tab>=4?"hidden":""}>${this.failed?'Az előzmények lekérése sikertelen. ':''}A grafikonokhoz naplózott mérés szükséges. ${this.admin?'<a href="/config/integrations/integration/casa_network">Adatforrások beállítása</a>':''}</p></main>`;
  this.detailPanel=null;
  if(detail)this.mountDetails(this.shadowRoot.querySelector('#modem-details'));
  if(this.tab===5){
   this.filterDevices();this.bindPan();
   if(focus?.search!==undefined){this.shadowRoot.querySelector('[data-search]')?.focus({preventScroll:true});return}
  }
  if(focus)this.shadowRoot.querySelector(focus.key?'[data-key="'+focus.key+'"]':'[aria-pressed=true]')?.focus({preventScroll:true})
 }
}
if(!customElements.get('casa-network-panel'))customElements.define('casa-network-panel',CasaNetwork);
