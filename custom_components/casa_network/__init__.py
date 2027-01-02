"""Casa Network local network overview."""
from pathlib import Path
from time import monotonic, time
from datetime import timedelta
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.components import websocket_api
from homeassistant.core import callback
from .health import Health
from .tplink import Ports, SwitchError
from .port_test import PortTest
from .network_book import Book, LinkWatch
from .identity import inventory_names
from homeassistant.helpers.storage import Store
from . import gateway
from .gateway import dashboard
from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.helpers import entity_registry as er
from .native import BOOL, LABELS, MODEM, ModemPoller, Poller, uid
from .discovery import discover
from .const import DOMAIN, PATH, VERSION

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]
URL = "/casa-network-assets/panel.js"


async def async_setup_entry(hass, entry):
    if "modem_model" in entry.data:
        return await gateway.async_setup_entry(hass, entry)
    registry = er.async_get(hass)
    sources = discover(registry.entities.values(), entry.options)
    poller = None
    if entry.data.get("srm"):
        poller = Poller(hass, entry)
        poller.router.track_packets = bool(entry.data.get("tplink"))
        await poller.async_refresh()
        for key in LABELS:
            domain = "binary_sensor" if key in BOOL else "sensor"
            item = registry.async_get_or_create(
                domain, DOMAIN, uid(entry, key), config_entry=entry,
                suggested_object_id="casa_network_srm_" + key,
            )
            if item.disabled_by is None:
                sources[key] = item.entity_id
            else:
                sources.pop(key, None)
    modem = None
    if entry.data.get("cg3006"):
        modem = ModemPoller(hass, entry)
        await modem.async_refresh()
        for key in MODEM:
            item = registry.async_get_or_create(
                "binary_sensor" if key == "cable" else "sensor", DOMAIN, uid(entry, key),
                config_entry=entry, suggested_object_id="casa_network_cg3006_" + key)
            if item.disabled_by is None:
                sources[key] = item.entity_id
            else:
                sources.pop(key, None)
    book = Book(Store(hass, 1, f"casa_network.map_{entry.entry_id}", private=True))
    await book.load()
    if poller and entry.data.get("tplink"):
        book.adopt_router_label()
    entry.runtime_data = {"book": book, "sources": sources, "poller": poller, "modem": modem}
    if entry.data.get("tplink"):
        ports = Ports(entry.data["tplink"])
        ports.history.store = Store(hass,1,f"casa_network.traffic_{entry.entry_id}",private=True)
        await ports.history.load()
        entry.runtime_data["tplink"] = ports
    from homeassistant.components import persistent_notification
    uid_health=f"casa_health_{entry.entry_id}"
    def notify_health(messages):
        if messages:
            persistent_notification.async_create(hass,"\n\n".join(messages),
                title="Casa Network · Diagnosztika",notification_id=uid_health)
        else:
            persistent_notification.async_dismiss(hass,uid_health)
    health=Health(entry.data,Store(hass,1,f"casa_network.health_{entry.entry_id}",private=True),notify_health)
    def recovered(names):
        persistent_notification.async_create(hass,"Ismét elérhető · "+", ".join(names),
            title="Casa Network · Helyreállás",notification_id=uid_health+"_restored")
    health.recovered=recovered
    await health.load()
    entry.runtime_data["health"]=health
    from .intercom import attach
    entry.runtime_data["intercom"] = attach(hass, entry, health)
    if not health.opts.get("alerts"):
        notify_health([])
    if DOMAIN not in hass.data:
        websocket_api.async_register_command(hass, ws_settings)
        websocket_api.async_register_command(hass, ws_health)
        websocket_api.async_register_command(hass, ws_overview)
        websocket_api.async_register_command(hass, ws_timeline)
        websocket_api.async_register_command(hass, ws_meter_ids)
        websocket_api.async_register_command(hass, ws_ports)
        websocket_api.async_register_command(hass, ws_switch_restart)
        websocket_api.async_register_command(hass, ws_port_test)
        websocket_api.async_register_command(hass, ws_edit_book)
        websocket_api.async_register_command(hass, ws_inventory)
        await hass.http.async_register_static_paths([
            StaticPathConfig(URL, str(Path(__file__).with_name("panel.js")), False)
        ])
        hass.data[DOMAIN] = True
    await panel_custom.async_register_panel(
        hass, frontend_url_path=PATH, webcomponent_name="casa-network-panel",
        sidebar_title="Casa Network", sidebar_icon="mdi:lan",
        module_url=f"{URL}?v={VERSION}", require_admin=False,
        config={"cg": modem is not None, "model": "KAON CG3006" if modem else entry.data.get("kaon", {}).get("model"), "sources": sources, "direct": poller is not None, "version": VERSION},
    )
    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except BaseException:
        if poller:
            await poller.router.close()
        frontend.async_remove_panel(hass, PATH)
        raise
    await dashboard.async_overview(hass,True)
    from .media_discovery import Media
    import logging
    media = Media()
    try:
        await media.start(hass)
    except Exception:
        await media.close()
        logging.getLogger(__name__).warning("Casa Network media discovery unavailable", exc_info=True)
    else:
        entry.runtime_data["media"] = media
    if entry.data.get("nvr"):
        from .nvr import Recorder
        from homeassistant.components import persistent_notification
        def notify(key,bad):
            if entry.runtime_data.get("nvr") is not recorder:
                return
            uid=f"casa_nvr_{entry.entry_id}_{key}"
            if not bad:
                persistent_notification.async_dismiss(hass,uid)
                return
            msg=("A rögzítő lemezhibát jelez." if key=="disk" else
                 f"A(z) {key[-1]}. kamera két egymást követő méréskor offline volt." if key.startswith("camera")
                 else f"A(z) {key[-1]}. csatornán két ellenőrzéskor sem látható folyamatos rögzítés.")
            persistent_notification.async_create(hass,msg,title="Casa Network · NVR",notification_id=uid)
        recorder = Recorder(entry.data["nvr"],notify)
        entry.runtime_data["nvr"] = recorder
        entry.async_on_unload(async_track_time_interval(hass, recorder.refresh, timedelta(seconds=60)))
        hass.async_create_task(recorder.refresh())
    if poller:
        from homeassistant.components import persistent_notification
        from html import escape
        def link_notify(mac, name):
            uid = f"casa_network_link_{entry.entry_id}_{mac.replace(':','')}"
            if name is None:
                persistent_notification.async_dismiss(hass,uid)
                return
            safe = escape(str(name)[:64]).replace("`","")
            persistent_notification.async_create(hass,
                f"Az SRM három egymást követő méréskor offline állapotot jelzett.\n\n`{safe}`",
                title="Casa Network · Hálózati kapcsolat",notification_id=uid)
        watch = LinkWatch(link_notify)
        entry.runtime_data["link_watch"] = watch
        @callback
        def observe_links():
            monitor = entry.runtime_data.get("deco")
            rows = poller.router.inventory if poller.last_update_success and not poller.failure else None
            watch.observe(book.data["profiles"],rows,monitor.data if monitor else None,health.blocked)
        entry.async_on_unload(poller.async_add_listener(observe_links))
        watch.sync(book.data["profiles"])
        @callback
        def clear_links():
            watch.sync({})
        entry.async_on_unload(clear_links)

        async def sample_map(_now=None):
            monitor = entry.runtime_data.get("deco")
            rows = poller.router.inventory if poller.last_update_success and not poller.failure else None
            await book.observe(rows, monitor.data if monitor else None)

    if entry.data.get("deco") and poller:
        from .deco import Deco
        monitor = hass.data.get("casa_network_deco_pending",{}).pop(entry.entry_id,None)
        if monitor is None or monitor.settings != entry.data["deco"]:
            monitor = Deco(entry.data["deco"])
        entry.runtime_data["deco"] = monitor

        async def update_deco(_now=None):
            await monitor.refresh(hass)
            await sample_map()

        entry.async_on_unload(async_track_time_interval(hass,update_deco,timedelta(seconds=60)))
        hass.async_create_task(update_deco() if not monitor.last else sample_map())
    if entry.data.get("tplink"):
        def clients():
            if poller and poller.last_update_success and not poller.failure:
                rows = getattr(poller.router, "wired", None)
                unit = entry.runtime_data.get("deco")
                if rows and unit:
                    return [d for d in rows if d["mac"] not in unit.data.get("members", {})]
                return rows
            return None

        from homeassistant.components import persistent_notification
        def alert(port, message):
            persistent_notification.async_create(hass, message,
                title=f"Casa Network · TP-Link · {port}. port",
                notification_id=f"casa_switch_{entry.entry_id}_{port}")
        ports.clients = clients
        ports.notify = alert
        if poller:
            ports.traffic = poller.router.take_packets
        if poller:
            from homeassistant.components import network
            try:
                local_ip = await network.async_get_source_ip(hass, target_ip=entry.data["tplink"]["host"])
            except OSError:
                local_ip = None

            def excluded():
                skip={local_ip,entry.data["tplink"]["host"],entry.data["srm"]["host"]}
                addresses=set()
                for device in poller.router.inventory or []:
                    ip=device.get("ip")
                    if not device.get("online"):
                        continue
                    if ip in addresses or device.get("link")!="ethernet":
                        skip.add(ip)
                    addresses.add(ip)
                return skip
            history = Store(hass, 1, f"casa_network.port_tests_{entry.entry_id}", private=True)
            test = PortTest(ports,book,excluded,ports.session.read,history)
            if recorder := entry.runtime_data.get("nvr"):
                test.doors = set(recorder.cfg.get("doors") or [])
            await test.load()
            entry.runtime_data["port_test"] = test
        entry.async_on_unload(async_track_time_interval(hass,ports.refresh,timedelta(seconds=60)))
        hass.async_create_task(ports.refresh())
    if poller and not entry.data.get("deco"):
        entry.async_on_unload(async_track_time_interval(hass, sample_map, timedelta(seconds=60)))
        hass.async_create_task(sample_map())
    from .insights import capture, collect, inventory, meters, follow
    options=entry.data.get("insights",{})
    if not options.get("timeline",True):
        health.state["frames"]=[]
    def sample_insights(now):
        metrics,health.nas=meters(hass,entry,registry)
        collect(health.state,metrics,now)
        if not poller or not poller.last_update_success or poller.failure:
            return
        devices=poller.router.inventory
        unit=entry.runtime_data.get("deco")
        if not devices or (unit and unit.data.get("error")):
            return
        known=inventory_names(hass,entry,devices)["known"]
        items=inventory(devices,book.data,known,unit.data if unit else {})
        if not items:
            return
        health.names={m:x["name"] for m,x in items.items()}
        health.targets=follow(entry.data,items,health.state.setdefault("pins",{}),health.base)
        new=capture(health.state,items,now,options,book.data.get("profiles",{}))
        if new:
            persistent_notification.async_create(hass,
                f"{len(new)} új eszköz jelent meg. Ellenőrizd a Térkép fülön.\n\n"+
                ", ".join(m for m in new[:10] if len(m)==17),
                title="Casa Network · Új eszköz",notification_id=f"casa_new_{entry.entry_id}")
    entry.runtime_data["sample_insights"]=sample_insights
    async def observe_health(_now=None):
        await health.refresh(entry.runtime_data)
    entry.async_on_unload(async_track_time_interval(hass, observe_health, timedelta(seconds=60)))
    hass.async_create_task(observe_health())
    return True


def _health(hass):
    for entry in hass.config_entries.async_entries(DOMAIN):
        runtime=getattr(entry,"runtime_data",None)
        if isinstance(runtime,dict) and runtime.get("health"):
            return runtime["health"]
    return None


@websocket_api.websocket_command({"type":"casa_network/summary"})
@websocket_api.require_admin
@callback
def ws_overview(hass,connection,msg):
    monitor=_health(hass)
    connection.send_result(msg["id"],dict(monitor.summary(),nas=monitor.nas,
        space=[[int(k),v["space"][0]/v["space"][1]] for k,v in monitor.state.get("metrics",{}).items() if "space" in v]) if monitor else {})


@websocket_api.websocket_command({"type":"casa_network/timeline","at":int})
@websocket_api.require_admin
@callback
def ws_timeline(hass,connection,msg):
    monitor=_health(hass)
    connection.send_result(msg["id"],monitor.history(msg["at"]) if monitor else {})


@websocket_api.websocket_command({"type":"casa_network/settings","action":str,"payload":dict,"revision":int})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_settings(hass,connection,msg):
    from .settings_backup import bundle,validate
    for entry in hass.config_entries.async_entries(DOMAIN):
        runtime=getattr(entry,"runtime_data",None)
        if not isinstance(runtime,dict) or not runtime.get("book"):
            continue
        book=runtime["book"]
        try:
            if msg["action"]=="export":
                connection.send_result(msg["id"],dict(revision=book.data["revision"],file=bundle(book.view(),entry.data)))
                return
            data=validate(msg["payload"])
            if msg["action"]!="restore" or getattr(runtime.get("port_test"),"job",None):
                raise ValueError
            # A stale preview must never overwrite a later map edit.
            before=book.view()
            await book.edit(msg["revision"],data["book"])
            try:
                hass.config_entries.async_update_entry(entry,data={**entry.data,"health":data["health"],"insights":data["insights"]})
            except Exception:
                await book.edit(msg["revision"]+1,before)
                raise
            connection.send_result(msg["id"],{"saved":True})
            hass.async_create_task(hass.config_entries.async_reload(entry.entry_id))
            return
        except (ValueError,TypeError,AttributeError,KeyError):
            break
    connection.send_error(msg["id"],"invalid_settings","Invalid settings, running test or stale map")


@websocket_api.websocket_command({"type":"casa_network/health"})
@websocket_api.require_admin
@callback
def ws_health(hass,connection,msg):
    for entry in hass.config_entries.async_entries(DOMAIN):
        runtime=getattr(entry,"runtime_data",None)
        if isinstance(runtime,dict) and runtime.get("health"):
            result = runtime["health"].view()
            result["intercom"] = runtime["intercom"].view(hass.states.get, time())
            connection.send_result(msg["id"], result)
            return
    connection.send_result(msg["id"],{})


@websocket_api.websocket_command({"type":"casa_network/map_save", "entry_id":str, "revision":int, "payload":dict})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_edit_book(hass, connection, msg):
    for entry in hass.config_entries.async_entries(DOMAIN):
        runtime = getattr(entry, "runtime_data", None)
        if entry.entry_id == msg["entry_id"] and isinstance(runtime,dict) and runtime.get("book"):
            try:
                before = runtime["book"].view()
                result = await runtime["book"].edit(msg["revision"], msg["payload"])
            except ValueError:
                break
            if test := runtime.get("port_test"):
                test.after_save(before, result)
            if watch := runtime.get("link_watch"):
                watch.sync(result["profiles"])
            connection.send_result(msg["id"], result)
            return
    connection.send_error(msg["id"], "invalid_map", "Invalid or changed map")


@websocket_api.websocket_command({"type": "casa_network/meter_ids"})
@callback
def ws_meter_ids(hass, connection, msg):
    """Expose only readable sensor references. Values come from HA states."""
    from .gateway.dashboard_data import describe_entity

    keys = {"ds_power_min", "ds_power_max", "us_power_min", "us_power_max",
            "snr_min", "ds_uncorrectable", "temperature", "uptime",
            "downstream_channels", "upstream_channels"}
    entries = []
    registry = er.async_get(hass)
    for entry in hass.config_entries.async_entries(DOMAIN):
        if ("modem_model" not in entry.data or dashboard.entry_model(entry) != "kaon_cg3006"
                or not getattr(entry, "runtime_data", None) or entry.options.get("factory_reset_pending")):
            continue
        items = []
        for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
            eid = entity.entity_id
            if not eid.startswith("sensor.") or not connection.user.permissions.check_entity(eid, "read"):
                continue
            item = describe_entity(entity, entry, hass.states.get(eid))
            if item and item["key"] in keys:
                items.append({"domain": "sensor", "key": item["key"], "entity_id": eid})
        if items:
            entries.append({"model": "kaon_cg3006", "entities": items})
    connection.send_result(msg["id"], {"entries": entries})


@websocket_api.websocket_command({"type": "casa_network/inventory"})
@websocket_api.require_admin
@callback
def ws_inventory(hass, connection, msg):
    """Return only the current admin panel's local inventory, never raw SRM records."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        runtime = getattr(entry, "runtime_data", None)
        if not isinstance(runtime, dict) or "poller" not in runtime:
            continue
        poller = runtime["poller"]
        switch = runtime.get("tplink")
        devices = None
        if poller and poller.last_update_success and not poller.failure:
            devices = poller.router.inventory
        from .nvr_map import decorate
        names = inventory_names(hass, entry, devices)
        connection.send_result(msg["id"], {
            "deco": runtime["deco"].data if runtime.get("deco") else None,
            "nvr": decorate(hass,runtime["nvr"],devices,names["known"]) if runtime.get("nvr") else None,
            "media": runtime["media"].view() if runtime.get("media") else {},
            **names,
            "watch": runtime["link_watch"].states.copy() if runtime.get("link_watch") else {},
            "router": poller.router.identity if poller else None,
            "devices": devices, "direct": bool(poller), "book": runtime["book"].view(), "switch_id": entry.entry_id,
            "switch": switch.snapshot if switch else None,
        })
        return
    connection.send_result(msg["id"], {})


@websocket_api.websocket_command({"type":"casa_network/port_test","entry_id":str,"action":str})
@websocket_api.require_admin
@callback
def ws_port_test(hass,connection,msg):
    for entry in hass.config_entries.async_entries(DOMAIN):
        runtime=getattr(entry,"runtime_data",None)
        if entry.entry_id!=msg["entry_id"] or not isinstance(runtime,dict):
            continue
        test=runtime.get("port_test")
        if not test:
            break
        if msg["action"]=="stop":
            test.stop()
        elif msg["action"]!="start" or not test.start(hass):
            break
        connection.send_result(msg["id"],test.view())
        return
    connection.send_error(msg["id"],"not_ready","No available test")


@websocket_api.websocket_command({"type":"casa_network/switch_restart","entry_id":str,"confirm":str})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_switch_restart(hass,connection,msg):
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.entry_id != msg["entry_id"]:
            continue
        data = getattr(entry,"runtime_data",None)
        switch = data.get("tplink") if isinstance(data,dict) else None
        if not switch or msg["confirm"] != "RESTART" or switch.settings.get("allow_reboot") is not True:
            break
        test = data.get("port_test")
        if test and test.job:
            break
        try:
            await switch.restart()
        except SwitchError:
            break
        connection.send_result(msg["id"], {"sent":True})
        return
    connection.send_error(msg["id"], "restart_unconfirmed", "Switch restart not confirmed")


@websocket_api.websocket_command({"type":"casa_network/ports"})
@websocket_api.require_admin
@callback
def ws_ports(hass,connection,msg):
    for entry in hass.config_entries.async_entries(DOMAIN):
        runtime=getattr(entry,"runtime_data",None)
        if isinstance(runtime,dict) and runtime.get("tplink") and entry.data.get("tplink"):
            switch = runtime["tplink"]
            clients = switch.clients()
            now = monotonic()
            links = switch.discovery.suggestions(clients, now)
            poller = runtime.get("poller")
            reason = poller.router.packet_status if poller else "starting"
            if reason == "ok" and not poller.router.packet_samples and entry.data["srm"]["interval"] > 60:
                reason = "slow"
            connection.send_result(msg["id"], {**switch.snapshot,
                "port_stats":runtime["health"].state["ports"],
                "history":switch.history.report(time()),
                "switch_host":switch.settings["host"],
                "test":runtime["port_test"].view() if runtime.get("port_test") else None,
                "deco": runtime["deco"].data if runtime.get("deco") else None,
                "traffic": dict(state=switch.match.state, reason=reason, count=len(switch.match.samples),
                                minimum=switch.match.minimum, window=switch.match.window,
                                details={d["mac"]: switch.match.details.get(d["mac"])
                                         for d in clients or []}),
                "suggestions": switch.match.combine(links, clients, now),
                "media": runtime["media"].view() if runtime.get("media") else {},
                **inventory_names(hass, entry, poller.router.inventory if clients is not None and poller else clients),
                "router": poller.router.identity if poller else None,
                "clients": clients, "book": runtime["book"].view(), "switch_id": entry.entry_id})
            return
    connection.send_result(msg["id"],{})


async def async_unload_entry(hass, entry):
    if "modem_model" in entry.data:
        return await gateway.async_unload_entry(hass, entry)
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    frontend.async_remove_panel(hass, PATH)
    await dashboard.async_overview(hass,False)
    if health := entry.runtime_data.get("health"):
        await health.close()
    if test := entry.runtime_data.pop("port_test",None):
        if job := test.job:
            import asyncio
            test.stop()
            await asyncio.gather(job, return_exceptions=True)
    if ports := entry.runtime_data.get("tplink"):
        ports.stopped = True
        async with ports.lock:
            await ports.history.store.async_save(ports.history.dump())
    if media := entry.runtime_data.pop("media", None):
        await media.close()
    if recorder := entry.runtime_data.pop("nvr",None):
        recorder.stopped=True
    if monitor := entry.runtime_data.get("deco"):
        await monitor.close(hass)
    if poller := entry.runtime_data["poller"]:
        await poller.router.close()
    return True


async def async_remove_entry(hass, entry):
    if "modem_model" in entry.data:
        await gateway.async_remove_entry(hass, entry)
    else:
        from homeassistant.components import persistent_notification
        for key in ("health","new"):
            persistent_notification.async_dismiss(hass,f"casa_{key}_{entry.entry_id}")
        await Store(hass, 1, f"casa_network.health_{entry.entry_id}", private=True).async_remove()
        await Store(hass, 1, f"casa_network.map_{entry.entry_id}", private=True).async_remove()
        await Store(hass, 1, f"casa_network.port_tests_{entry.entry_id}", private=True).async_remove()
        await Store(hass, 1, f"casa_network.traffic_{entry.entry_id}", private=True).async_remove()
