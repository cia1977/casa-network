from pathlib import Path
import os
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.getenv("PLAYWRIGHT_CHROMIUM_EXECUTABLE","/usr/bin/chromium"),args=["--no-sandbox"])
    page=browser.new_page()
    errors=[]
    page.on("pageerror",lambda e: errors.append(str(e)))
    modem=Path(__file__).resolve().parents[1]/"custom_components/casa_network/gateway/www/panel.js"
    page.route("https://ha.test/**", lambda route: route.fulfill(
        content_type="text/javascript", body=modem.read_text()
    ) if route.request.url.endswith("/casa_network_assets/panel-0.13.1.js") else route.fulfill(
        content_type="text/html", body='<body style="margin:0"><casa-network-panel></casa-network-panel></body>'
    ))
    page.goto("https://ha.test/")
    page.add_script_tag(path=str(Path(__file__).resolve().parents[1]/'custom_components/casa_network/panel.js'))
    page.evaluate("""()=>{
      const p=document.querySelector('casa-network-panel');
      const days=Array.from({length:30},(_,i)=>({date:'2026-12-'+String(i+1).padStart(2,'0'),avg:78.5,low:77,high:80,count:5}));
      p.panel={config:{sources:{}}};
      p.hass={user:{is_admin:true},panels:{'casa-modem':{}},states:{'sensor.m':{state:'78',attributes:{unit_of_measurement:'°C'}}},callApi:async()=>[],callWS:async q=>q.type==='casa_network/ports'?
        {router:{ip:"10.0.0.1",model:"RT6600ax"},traffic:{state:"ready",count:12,minimum:12},suggestions:[{port:12,reason:"traffic",mac:"02:11:22:33:44:66"},{port:2,mac:"02:11:22:33:44:55"}],clients:[{mac:"02:11:22:33:44:55",name:"Teszt <NAS>",ip:"192.168.1.20"},{mac:"02:11:22:33:44:66",name:"Printer",ip:"192.168.1.42"}],ports:Array.from({length:24},(_,i)=>({port:i+1,speed:i%2?1000:100,enabled:true,tx:1,rx:2,tx_bad:0,rx_bad:0})),time:new Date().toISOString(),events:[]}:
        {entries:[{entry_id:'m',title:'Tesztmodem',freshness:{status:'fresh'},model_name:'KAON',model:'kaon_cg3006',thermal:{limit:80,days},entities:[{domain:'sensor',key:'temperature',entity_id:'sensor.m'}]}]}};
    }""")
    page.get_by_text("Kábelmodem",exact=True).click()
    page.get_by_text("30 nap",exact=True).click(timeout=3000)
    assert page.locator("svg circle").count()==30
    page.get_by_text("Részletek és csatornák",exact=True).click()
    page.get_by_text("Diagnosztikai napló letöltése",exact=True).wait_for(timeout=5000)
    assert page.locator("casa-modem-panel[embedded]").count()==1
    page.evaluate("()=>{const p=document.querySelector('casa-network-panel');window.before=p.detailPanel;p.hass={...p.h};}")
    assert page.evaluate("window.before.isConnected")
    page.get_by_text("Összefoglaló",exact=True).click()
    assert page.locator("casa-modem-panel").count()==0
    assert page.locator("svg circle").count()==30
    page.get_by_text("Switch",exact=True).click()
    page.locator('[data-port="24"]').click(timeout=3000)
    assert page.locator('[data-port]').count()==24
    assert page.locator('[data-port] .port-led').count()==24
    page.evaluate("()=>{const p=document.querySelector('casa-network-panel');p.ports.ports[23].pps=4;p.draw()}")
    led=page.locator('[data-port="24"] .port-led.up.busy')
    assert led.evaluate("el=>getComputedStyle(el).animationName")=="portActivity"
    page.emulate_media(reduced_motion="reduce")
    assert led.evaluate("el=>getComputedStyle(el).animationName")=="none"
    page.emulate_media(reduced_motion="no-preference")
    assert page.locator("nav button").all_text_contents()==["Áttekintés","Router","Switch","Térkép","Kábelmodem","Diagnosztika","Rendszer"]
    page.locator('[data-assignment="24"]').select_option("router")
    assert '10.0.0.1' in page.locator('[data-port="24"]').inner_text()
    assert 'RT6600ax' in page.locator('[data-port="24"]').inner_text()
    page.locator('[data-assignment="24"]').select_option("02:11:22:33:44:55")
    tile=page.locator('[data-port="24"]')
    assert "192.168.1.20" in tile.inner_text()
    page.evaluate("""()=>{const p=document.querySelector('casa-network-panel');p.ports.clients[0].ip="192.168.1.22";p.draw()}""")
    assert "192.168.1.22" in tile.inner_text()
    page.evaluate("""()=>{const p=document.querySelector('casa-network-panel');p.ports.ports[23].speed=0;p.draw()}""")
    assert "192.168.1.22" not in tile.inner_text()
    assert tile.locator('.port-led.down').count()==1
    page.locator('[data-fold="tests"]').click()
    page.locator('[data-discover]').click()
    page.get_by_text("12. port · Hasonló forgalom",exact=True).wait_for(timeout=3000)
    assert page.locator('[data-approve="2"]').count()==0
    assert "192.168.1.42" not in page.locator('[data-port="12"]').inner_text()
    page.locator('[data-approve="12"]').click()
    assert "192.168.1.42" in page.locator('[data-port="12"]').inner_text()
    assert page.locator('[data-approve]').count()==0
    assert page.evaluate("JSON.parse(localStorage.getItem('casa-tplink-links-default'))")=={"24":"02:11:22:33:44:55","12":"02:11:22:33:44:66"}
    for width in [390,1440]:
        page.set_viewport_size(dict(width=width,height=850))
        assert page.evaluate("document.querySelector('casa-network-panel').shadowRoot.querySelector('main').scrollWidth")<=width
    page.evaluate("""()=>{
      const p=document.querySelector('casa-network-panel'), ws=p.h.callWS;
      p.h.callWS=async q=>q.type==='casa_network/inventory'?{
        switch_id:'default',switch:await ws({type:'casa_network/ports'}),devices:[
         {online:true,mac:"02:11:22:33:44:66",name:"Printer",link:"ethernet",vendor:"Example",ip:"192.168.1.42"},
         {online:true,mac:"02:11:22:33:44:99",name:"Telefon <img>",link:"wifi",band:"5 GHz",ip:"192.168.1.99"},
         {online:false,mac:"02:11:22:33:44:88",name:"Laptop",link:"ethernet",ip:""}
        ]}:await ws(q)
    }""")
    page.locator('[data-tab="5"]').click()
    page.locator('[data-jump="12"]').wait_for(timeout=4000)
    assert page.locator('[data-device]:visible').count()==2
    page.locator('[data-pan]').click(timeout=3000)
    assert 'TL-SG1024DE' in page.locator('.switchroot').inner_text()
    page.locator('[data-zoom="1"]').click(timeout=3000)
    assert page.locator('.panmap').evaluate("e=>parseFloat(e.style.zoom)")>1
    page.locator('.panmap [data-info]').first.click(timeout=3000)
    page.locator('dialog').get_by_text('Bezárás').click(timeout=3000)
    page.locator('[data-pan]').click(timeout=3000)
    page.evaluate("""()=>{
      const p=document.querySelector('casa-network-panel'), ws=p.h.callWS;
      p.h.callWS=async q=>q.type==='casa_network/timeline'?{times:[1,2],before:{at:1,nodes:{a:['First','10.1.1.2','LAN','1']}},latest:{at:2,nodes:{a:['First','10.1.1.5','LAN','1']}}}:ws(q)
    }""")
    page.locator('[data-time]').click(timeout=3000)
    page.locator('[data-compare]').wait_for(timeout=3000)
    assert '10.1.1.5' in page.locator('main').inner_text()
    page.locator('[data-time]').click(timeout=3000)
    page.evaluate("""()=>{
      const p=document.querySelector('casa-network-panel'), original=p.inventory, profiles=p.profiles;
      try{
        const ip='192.168.10.31',mac='02:00:00:aa:bb:01',d={online:true,name:'audiocast',link:'ethernet',mac,ip};
        p.inventory={devices:[d],media:{[ip]:{name:'JBL Bar 5.1',source:'Google Cast',model:'Surround <img>',ip}}};
        const render=()=>{
          const el=document.createElement('div');el.innerHTML=p.mapView();
          return el.querySelectorAll('[data-device]')
        };
        let rows=render();
        if(rows.length!==1||rows[0].querySelector('b').textContent!=='JBL Bar 5.1'||!rows[0].textContent.includes('audiocast')||rows[0].querySelector('img'))throw Error('Cast merge');
        p.inventory.known={[mac]:{name:'Hikvision NVR',icon:'cctv',source:'ISAPI',model:'Test <img>'}};
        if(render()[0].querySelector('b').textContent!=='Hikvision NVR'||render()[0].querySelector('img'))throw Error('NVR priority');
        p.profiles={[mac]:{name:'Saját név'}};
        if(render()[0].querySelector('b').textContent!=='Saját név')throw Error('Manual priority');
        p.inventory.known={};
        p.inventory.devices=[];
        p.inventory.extra={[ip]:{name:'TP-Link TL-SG1024DE',ip,source:'TP-Link',icon:'switch'}};
        if(render().length!==1||!render()[0].textContent.includes('TL-SG1024DE'))throw Error('Direct switch');
        p.inventory.extra={};
        rows=render();
        if(rows.length!==1||!rows[0].textContent.includes('Zeroconf')||rows[0].querySelector('[data-profile]'))throw Error('Standalone mDNS');
        p.inventory.devices=[d,{...d,mac:'02:00:00:aa:bb:02'}];
        if([...render()].some(row=>row.textContent.includes('JBL')))throw Error('Ambiguous IP')
      }finally{p.inventory=original;p.profiles=profiles}
    }""")
    page.locator('[data-search]').fill('Laptop')
    assert page.locator('[data-device="off"]:visible').count()==1
    page.locator('[data-search]').fill('')
    page.locator('.filters [data-group="off"]').click()
    assert page.locator('[data-device]:visible').count()==1
    page.locator('.filters [data-group=""]').click()
    assert page.locator('.directory img').count()==0
    page.locator('[data-search]').fill('example')
    assert page.locator('[data-device]:visible').count()==1
    page.locator('[data-search]').fill('')
    page.locator('.branch[data-group="wifi"]').click()
    assert page.locator('[data-device]:visible').count()==1
    assert 'Telefon' in page.locator('[data-device]:visible').inner_text()
    page.locator('.filters [data-group=""]').click()
    for width in [390,768,1440]:
        page.set_viewport_size(dict(width=width,height=850))
        assert page.evaluate("document.querySelector('casa-network-panel').shadowRoot.querySelector('main').scrollWidth")<=width
    page.locator('[data-jump="12"]').click()
    assert page.locator('[data-port="12"]').get_attribute("aria-pressed")=="true"
    page.locator('[data-tab="5"]').click()
    page.locator('[data-jump="12"]').wait_for()
    page.evaluate("""()=>{
      const p=document.querySelector('casa-network-panel');
      p.inventory.devices.push({online:true,mac:"02:11:22:33:44:77",name:"deco-M4R",link:"ethernet",ip:"192.168.1.70"});
      p.draw();
    }""")
    assert 'közvetlen kapcsolat' in page.locator('.deco').inner_text()
    page.evaluate("""()=>{
      const p=document.querySelector('casa-network-panel');
      p.hass={...p.h,states:{...p.h.states,
       'device_tracker.deco':{state:'home',attributes:{mac:'02-11-22-33-44-77',device_type:'deco',device_model:'M4R'}},
       'device_tracker.phone':{state:'home',attributes:{mac:'02-11-22-33-44-99',device_type:'client',deco_mac:'02-11-22-33-44-77',connection_type:'band5'}}
      }};
    }""")
    assert '1 aktív kliens' in page.locator('.deco').inner_text()
    assert page.locator('[data-device]').count()==4
    page.locator('.deco').click()
    assert page.locator('[data-device]:visible').count()==2
    assert 'Wi-Fi 5 GHz' in page.locator('.directory').inner_text()
    assert page.locator('.deco img').count()==0
    for width in [390,768,1440]:
        page.set_viewport_size(dict(width=width,height=850))
        assert page.evaluate("document.querySelector('casa-network-panel').shadowRoot.querySelector('main').scrollWidth")<=width
    page.evaluate("""()=>{
      const p=document.querySelector('casa-network-panel');
      p.h.states={};
      p.inventory.direct=true;p.inventory.deco={mac:'02:11:22:33:44:77',ip:'192.168.1.70',model:'M4R',members:{
       '02:11:22:33:44:99':{ip:'192.168.1.99',name:'Telefon',band:'Wi-Fi 2,4 GHz'}}};
      p.draw();
    }""")
    assert '1 aktív kliens' in page.locator('.deco').inner_text()
    assert 'Wi-Fi 2,4 GHz' in page.locator('.directory').inner_text()
    assert page.locator('[data-device]').count()==4
    page.evaluate("""()=>{const p=document.querySelector('casa-network-panel');p.inventory.deco={error:'deco_pin'};p.draw()}""")
    assert 'tanúsítványa megváltozott' in page.locator('.topology').inner_text()
    page.evaluate("""()=>{const p=document.querySelector('casa-network-panel');
      p.inventory.direct=true;p.inventory.deco={mac:'02:11:22:33:44:77',ip:'192.168.1.70',model:'M4R',members:{
        '02:11:22:33:44:99':{ip:'192.168.1.99',name:'Telefon',band:'Wi-Fi 5 GHz'}}};
      p.acceptBook({switch_id:'default',book:{revision:0,links:{},labels:{},profiles:{},events:[
       {kind:'new',at:1000,mac:'02:11:22:33:44:99',name:'Telefon'}]}});
      const old=p.h.callWS;p.h.callWS=async q=>q.type==='casa_network/map_save'?
        {...q.payload,revision:q.revision+1,events:p.book.events}:old(q);
      p.draw()
    }""")
    page.locator('[data-import]').click(timeout=4000)
    page.locator('[data-tree]').click()
    assert page.locator('[data-socket]').count()==24
    assert page.locator('[data-socket] .port-led').count()==24
    assert 'Printer' in page.locator('[data-socket="12"]').inner_text()
    assert not page.locator('.leaves').first.is_visible()
    page.locator('[data-fold="deco"]').click()
    page.locator('[data-seen]').click()
    assert page.locator('.leaves').first.is_visible()
    page.locator('.filters [data-group=""]').click()
    page.locator('[data-profile="02:11:22:33:44:99"]').click(timeout=4000)
    page.locator('dialog input[name=watch]').check(timeout=3500)
    page.locator('dialog input[name=alias]').fill('Nappali <img>')
    page.locator('dialog select').select_option('cellphone')
    page.locator('dialog button[value="save"]').click()
    page.locator('.tree .twig').filter(has_text='Nappali <img>').wait_for(state='visible',timeout=4000)
    assert 'Nappali <img>' in page.locator('.tree').inner_text()
    assert page.locator('.tree img').count()==0
    assert page.locator('[data-watch-edit]').count()==1
    assert page.locator('[data-watch-edit] img').count()==0
    for width in [390,768,1440]:
        page.set_viewport_size(dict(width=width,height=850))
        assert page.evaluate("document.querySelector('casa-network-panel').shadowRoot.querySelector('main').scrollWidth")<=width
    page.set_viewport_size(dict(width=2200,height=1000))
    assert page.locator('main').bounding_box()['width']>2000
    assert page.locator('[data-socket]').evaluate_all('(xs)=>new Set(xs.map(x=>x.offsetTop)).size')==2
    page.evaluate("""()=>{const p=document.querySelector('casa-network-panel');
      p.inventory.switch.ports[0].speed=0;
      for(let i=10;i<24;i++)p.inventory.devices.push({online:true,mac:'02:99:88:77:66:'+i,link:'wifi',name:'Test '+i});
      p.draw()
    }""")
    assert page.locator('[data-socket="1"]').inner_text().strip()=='1'
    assert page.locator('[data-device]:visible').count()==10
    page.locator('[data-more]').click()
    assert page.locator('[data-device]:visible').count()==17
    page.locator('[data-more]').click()
    assert page.locator('[data-device]:visible').count()==10
    page.evaluate("""()=>{const p=document.querySelector('casa-network-panel');
      p.inventory.router={ip:'10.0.0.1',model:'RT6600ax'};
      p.links[24]='router';
      p.h.states['camera.door']={state:'idle'};
      p.inventory.nvr={host:'192.168.1.42',model:'DS-7108NI-Q1/8P',free:0,capacity:1024,disk:'ok',overwrite:true,
       watched:[1,2],cameras:{1:'camera.demo'},doors:[{ip:'192.168.1.50',online:true,camera:'camera.door'},{ip:'192.168.1.51',online:false}],
       channels:Array.from({length:8},(_,i)=>({id:i+1,name:'PoE <img>',online:i===0?true:i===1?false:null}))};
      p.h.states['camera.demo']={state:'idle'};
      window.loadCardHelpers=async()=>({createCardElement:cfg=>{const el=document.createElement('div');el.textContent=cfg.entity+' '+cfg.camera_view;return el}});
      p.draw()
    }""")
    assert 'Uplink · 24. port' in page.locator('[data-jump="24"]').first.inner_text()
    assert '10.0.0.1' in page.locator('.spine').inner_text()
    page.locator('[data-nvr]').click(timeout=3000)
    assert page.locator('#nvr progress').evaluate('el=>el.value')==100
    assert 'Kaputelefon 2' in page.locator('#nvr').inner_text()
    assert page.locator('.spare .twig:visible').count()==0
    page.locator('[data-fold="spare"]').click()
    assert page.locator('.spare .twig:visible').count()==6
    page.locator('[data-fold="spare"]').click()
    page.locator('[data-live="camera.door"]').click(timeout=4000)
    page.locator('dialog.viewer').get_by_text('camera.door live').wait_for(timeout=3000)
    page.locator('dialog.viewer button').click()
    page.locator('dialog.viewer').wait_for(state="detached",timeout=3000)
    page.locator('[data-live="camera.demo"]').click()
    page.locator('dialog.viewer').get_by_text('camera.demo live').wait_for(timeout=3000)
    page.locator('dialog.viewer button').click()
    page.locator('dialog.viewer').wait_for(state="detached",timeout=3000)
    assert '1 online · 1 offline · 0 ismeretlen' in page.locator('.nvr').inner_text()
    assert page.locator('.nvr .twig').count()==2 and page.locator('.nvr img').count()==0
    assert page.locator('[data-device]').count()==18
    page.set_viewport_size(dict(width=390,height=850))
    assert page.evaluate("document.querySelector('casa-network-panel').shadowRoot.querySelector('main').scrollWidth")<=390
    page.evaluate("""()=>{
      const p=document.querySelector('casa-network-panel');
      const rows=[1,2].map(n=>({name:'Door '+n,mac:'02:10:20:30:40:0'+n,ip:'192.168.10.'+n,link:'ethernet',online:true}));
      p.inventory.devices.push(...rows);
      p.inventory.nvr.doors=rows;
      p.ports.clients.push(...rows);
      p.ports.test={state:'done',remaining:2,results:rows.map(x=>({...x,port:10,reason:'match',diagnostics:[{port:10,rx:[0,7,0,13,0],tx:[1,8,1,14,1],rx_ok:true,tx_ok:false,filtered:[1,7,0,13,1]}]}))};
      p.ports.ports[9].speed=100;
      p.links[24]='router';
      p.tab=4;p.draw();
    }""")
    if not page.locator('[data-fold="tests"]').evaluate('e=>e.parentElement.open'):
        page.locator('[data-fold="tests"]').click()
    page.locator('[data-fold^="test-"]').first.click(timeout=4000)
    assert 'Szűrt TX · 1 · 7 · 0 · 13 · 1 ✓' in page.locator('details[open] .twig').first.inner_text()
    assert '0 · 7 · 0 · 13 · 0 ✓' in page.locator('details[open] .twig').first.inner_text()
    page.locator('[data-confirm-port="10"]').click(timeout=4000)
    page.locator('[data-detach="10"]').first.wait_for(timeout=4000)
    assert page.locator('[data-detach="10"]').count()==2
    assert page.evaluate("document.querySelector('casa-network-panel').links[24]")== 'router'
    page.evaluate("""()=>{const p=document.querySelector('casa-network-panel');p.tab=5;p.treeOpen=true;p.draw()}""")
    page.locator('[data-fold="branch10"]').click(timeout=4000)
    assert page.locator('details').filter(has=page.locator('[data-fold="branch10"]')).locator('.twig').count()==2
    assert 'Hikvision PoE switch' in page.locator('[data-fold="branch10"]').inner_text()
    page.evaluate("""()=>{const p=document.querySelector('casa-network-panel');p.tab=4;p.draw()}""")
    page.locator('[data-detach="10"]').last.click(timeout=4000)
    page.locator('[data-branch-add="10"]').select_option("02:10:20:30:40:02",timeout=4000)
    assert page.locator('[data-detach="10"]').count()==2
    page.evaluate("""()=>{
      const p=document.querySelector('casa-network-panel');
      const more=[3,4,5].map(n=>({ip:'192.168.10.'+n,mac:'02:10:20:30:40:0'+n,online:true,name:'Endpoint '+n}));
      p.ports.clients.push(...more);
      p.ports.ports[21].speed=100;
      p.ports.test={state:'done',revision:p.book.revision,remaining:3,results:[
        {...more[0],reason:'match',port:10,confidence:'repeat',hits:2,runs:2},
        {...more[1],reason:'match',port:22,confidence:'single'},
        {...more[2],reason:'noise',hint:9,evidence:'busy'}]};
      p.draw()
    }""")
    assert '2 eszköz' in page.locator('[data-confirm-port="all"]').inner_text()
    page.locator('[data-confirm-port="all"]').click(timeout=4000)
    page.wait_for_function("""()=>{const p=document.querySelector('casa-network-panel');
        return !p.saving&&p.book.links[22]==='02:10:20:30:40:04'&&p.book.branches[10].length===2}""",timeout=4000)
    assert page.evaluate("""()=>{const p=document.querySelector('casa-network-panel');
        return p.members(10).length===3&&!p.owner('02:10:20:30:40:05')&&p.links[24]==='router'}""")
    page.evaluate("""()=>{
      const p=document.querySelector('casa-network-panel');
      const more=[6,7,8,9].map(n=>({ip:'192.168.10.'+n,mac:'02:10:20:30:40:0'+n,online:true,name:'Endpoint '+n}));
      p.ports.clients.push(...more);
      for(const i of [9,11,23])p.ports.ports[i-1].speed=100;
      p.ports.test={state:'done',revision:p.book.revision,remaining:4,results:[
        {...more[0],review:11,shared:true,basis:'shared',reason:'partial',diagnostics:[{port:11,rx:[1],tx:[1]}]},
        {...more[1],review:11,shared:true,basis:'history',prior:true,reason:'partial'},
        {...more[2],review:9,reason:'noise',hint:9,evidence:'busy',basis:'busy'},
        {...more[3],review:23,reason:'partial',basis:'rx'}]};
      p.draw()
    }""")
    assert page.locator('[data-confirm-port]').count()==0
    assert page.locator('[data-review-port]').count()==3
    assert page.locator('details[open] > [data-fold^="test-"]').count()==0
    page.once('dialog',lambda dialog:dialog.dismiss())
    page.locator('[data-review-port="9"]').click(timeout=4000)
    assert page.evaluate("!document.querySelector('casa-network-panel').links[9]")
    for port in (11,9,23):
        page.once('dialog',lambda dialog:dialog.accept())
        page.locator(f'[data-review-port="{port}"]').click(timeout=4000)
        page.wait_for_function("""n=>{const p=document.querySelector('casa-network-panel');return !p.saving&&!!p.book.links[n]}""",arg=port,timeout=4000)
    assert page.evaluate("document.querySelector('casa-network-panel').members(11).length")==2
    assert page.locator('[data-port="11"] .port-icon').get_attribute('icon')=='mdi:switch'
    assert page.locator('[data-port="24"] .port-icon').get_attribute('icon')=='mdi:router-network'
    page.locator('[data-fold="paired"]').click(timeout=4000)
    branch=page.locator('[data-paired="11"]')
    assert all(name in branch.inner_text() for name in ('Endpoint 6','Endpoint 7'))
    branch.click(timeout=4000)
    assert page.locator('[data-port="11"]').get_attribute("aria-pressed")=="true"
    page.evaluate("""()=>{const p=document.querySelector('casa-network-panel');p.ports.test.state='archive';p.draw()}""")
    assert page.locator('[data-confirm-port]').count()==0
    page.evaluate("""()=>{const p=document.querySelector('casa-network-panel');
      Object.assign(p.ports,{can_restart:true,error:null,system:{hardware:'Test V4'},history:{hour:490000,series:{
      24:{11:Array(24).fill([100,300,3600])},168:{11:Array(7).fill([0,5,80])},720:{11:Array(30).fill([1,1,60])}}}});
      p.draw()}""")
    assert page.locator('.barpair').count()==24
    for span,n in [(168,7),(720,30)]:
        page.locator(f'[data-traffic-span="{span}"]').click(timeout=3000)
        assert page.locator('.barpair').count()==n
    assert page.locator('[data-rank="11"]').count()==1
    page.once("dialog",lambda dialog:dialog.dismiss())
    page.locator('[data-restart-switch]').click(timeout=3000)
    assert not page.evaluate("document.querySelector('casa-network-panel').restartBusy || false")
    page.evaluate("""()=>{const p=document.querySelector('casa-network-panel'), ws=p.h.callWS;
      p.h.callWS=async q=>q.type==='casa_network/health'?{
        time:Date.now()/1000,enabled:true,public:true,alerts:true,
        checks:{Router:{bins:[[3600,4,3]],events:[{start:600,end:780}]}},
        rows:{Router:{ok:true,ms:1,jitter:0,loss:0,ip:'192.168.1.1'}},
        hours:{[Math.floor(Date.now()/3600000)]:{Internet:[3,2,0,0,0,0,0,0],Router:[3,3,3,3,0,3,0,3]}},
        clients:[{name:'Phone <img>',drops:3,moves:1,node:'Deco'}],wifi:{'Vendég':false},
        outages:[{start:100,end:160}]}:ws(q)}""")
    page.locator('[data-tab="6"]').click(timeout=3000)
    page.locator('[data-quality="168"]').wait_for(timeout=3000)
    with page.expect_download(timeout=6000) as export:
        page.locator('[data-pdf="0"]').click(timeout=3000)
    pdf=export.value.path().read_bytes()
    assert pdf.startswith(b"%PDF-1.4") and pdf.endswith(b"%%EOF\n")
    assert page.locator('.health-grid [data-copy]').count()==1
    assert "75%" in page.locator(".health-grid").inner_text()
    page.locator('[data-check="Router"]').click(timeout=3000)
    assert "3 perc" in page.locator(".check-details").inner_text()
    page.locator('[data-check="Router"]').click(timeout=3000)
    assert not page.locator(".check-details").count()
    assert page.locator('.quality-grid .barpair').count()==48
    assert page.locator('.match-info img').count()==0
    assert '66,67%' in page.locator('.quality-grid').inner_text()
    for width,span,n in [(390,168,14),(1440,720,60)]:
        page.set_viewport_size(dict(width=width,height=850))
        page.locator(f'[data-quality="{span}"]').click(timeout=3000)
        assert page.locator('.quality-grid .barpair').count()==n
        assert page.locator('main').first.evaluate("el=>el.scrollWidth")<=width
    page.evaluate("""async()=>{const p=document.querySelector('casa-network-panel');
      window.viewerCalls=[];
      p.hass={user:{is_admin:false},panels:{},states:{'sensor.m':{state:'78',attributes:{unit_of_measurement:'°C'}}},
        callApi:async()=>[],callWS:async q=>{viewerCalls.push(q.type);return {entries:[{model:'kaon_cg3006',
        entities:[{domain:'sensor',key:'temperature',entity_id:'sensor.m'}]}]}}};
      p.cfg={sources:{},direct:true};await p.refresh();
    }""")
    assert page.locator('nav [data-tab]').count()==4
    page.locator('nav [data-tab="2"]').click()
    assert '78 °C' in page.locator('main').inner_text()
    assert page.locator('a[href^="/config"],[data-band],[data-device],[data-port]').count()==0
    assert set(page.evaluate("viewerCalls"))=={'casa_network/meter_ids'}
    assert not errors,errors
    browser.close()
    print("OK: 30 day chart, Switch, 24 ports, mobile and desktop")
