"""Local sources only. All bindings are optional and replaceable."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import EntitySelector, EntitySelectorConfig
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType
from .cg3006 import Modem
from .gateway.config_flow import TelekomConfigFlow
from .kaon import MODELS, detect, manual_choice
from .srm import Router, Failure
from .discovery import BINARY
from .const import DEFAULTS, DOMAIN, GROUPS


class CasaFlow(TelekomConfigFlow, config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            return await self.async_step_manual(user_input)
        choices = ["kaon_https", "kaon_pinned", "manual", "search", "full_search", "reachability"]
        if not any("modem_model" not in e.data for e in self.hass.config_entries.async_entries(DOMAIN)):
            choices.insert(0, "overview")
        return self.async_show_menu(step_id="user", menu_options=choices)

    async def async_step_overview(self, user_input=None):
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if user_input is None:
            return self.async_show_form(step_id="overview", data_schema=vol.Schema({}))
        found = {k: v for k, v in DEFAULTS.items() if self.hass.states.get(v) is not None}
        return self.async_create_entry(title="Casa Network", data={}, options=found)

    async def async_step_reconfigure(self, user_input=None):
        entry = self._get_reconfigure_entry()
        if "modem_model" in entry.data:
            return await super().async_step_reconfigure(user_input)
        return await self.async_step_overview_settings(user_input)

    async def async_step_overview_settings(self, user_input=None):
        entry = self._get_reconfigure_entry()
        choices=["router_menu","switch_menu"]
        if "srm" in entry.data or "deco" in entry.data:
            choices.append("deco_menu")
        choices.append("nvr_menu")
        if "nvr" in entry.data:
            choices.append("intercom")
        return self.async_show_menu(step_id="overview_settings",menu_options=choices+["modem_menu","health","advanced_menu"])

    def _section(self,key,items):
        return self.async_show_menu(step_id=key,menu_options=items+["overview_settings"])

    async def async_step_router_menu(self,user_input=None):
        return self._section("router_menu",["direct"]+(["disconnect"] if "srm" in self._get_reconfigure_entry().data else []))

    async def async_step_switch_menu(self,user_input=None):
        return self._section("switch_menu",["tplink"]+(["remove_tplink"] if "tplink" in self._get_reconfigure_entry().data else []))

    async def async_step_deco_menu(self,user_input=None):
        return self._section("deco_menu",["deco"]+(["remove_deco"] if "deco" in self._get_reconfigure_entry().data else []))

    async def async_step_nvr_menu(self,user_input=None):
        return self._section("nvr_menu",["nvr"]+(["nvr_monitor","remove_nvr"] if "nvr" in self._get_reconfigure_entry().data else []))

    async def async_step_modem_menu(self,user_input=None):
        return self._section("modem_menu",["cg3006","remove_cm"] if "cg3006" in self._get_reconfigure_entry().data else ["kaon","manual_modem"])

    async def async_step_advanced_menu(self,user_input=None):
        entry=self._get_reconfigure_entry()
        if user_input is not None:
            return self.async_update_reload_and_abort(entry,data_updates={"insights":dict(user_input)})
        saved=entry.data.get("insights",{})
        return self.async_show_form(step_id="advanced_menu",data_schema=vol.Schema({
            vol.Required("modem_unit",default=saved.get("modem_unit","auto")):vol.In({"auto":"Auto","c":"°C","f":"°F → °C"}),
            vol.Required("timeline",default=saved.get("timeline",True)):bool,
            vol.Required("notify_new",default=saved.get("notify_new",False)):bool,
            vol.Required("follow",default=saved.get("follow",True)):bool,
        }))

    async def async_step_nvr(self,user_input=None):
        from .deco import address, fingerprint, DecoFailure
        entry=self._get_reconfigure_entry()
        saved=entry.data.get("nvr",{})
        poller=(getattr(entry,"runtime_data",None) or {}).get("poller")
        candidates=[d["ip"] for d in (getattr(getattr(poller,"router",None),"inventory",None) or [])
                    if d["online"] and d["ip"] and any(k in (d.get("name") or "").lower() for k in ("nvr","dvr"))]
        errors={}
        if user_input is not None:
            try:
                self._nvr_host=address(user_input["host"])
                self._nvr_pin="" if user_input["http"] else await self.hass.async_add_executor_job(fingerprint,self._nvr_host)
            except DecoFailure as err:
                errors["base"]="tp_host" if str(err)=="tp_host" else "nvr_connect"
            else:
                return await self.async_step_nvr_login()
        return self.async_show_form(step_id="nvr",errors=errors,data_schema=vol.Schema({
            vol.Required("host",default=saved.get("host",candidates[0] if len(candidates)==1 else "")):str,
            vol.Required("http",default=False):bool,
        }))

    async def async_step_nvr_login(self,user_input=None):
        from .nvr import Recorder
        entry=self._get_reconfigure_entry()
        errors={}
        if user_input is not None:
            if not (user_input["confirm"] and user_input["username"].strip() and user_input["password"]):
                errors["base"]="nvr_confirm"
            else:
                cfg=dict(entry.data.get("nvr",{}) if entry.data.get("nvr",{}).get("host")==self._nvr_host else {},host=self._nvr_host,pin=self._nvr_pin,username=user_input["username"].strip(),
                         password=user_input["password"])
                monitor=Recorder(cfg)
                await monitor.refresh()
                if "error" in monitor.data:
                    errors["base"]=monitor.data["error"]
                else:
                    return self.async_update_reload_and_abort(entry,data_updates={"nvr":cfg},
                                                               reload_even_if_entry_is_unchanged=True)
        return self.async_show_form(step_id="nvr_login",errors=errors,
            description_placeholders={"host":self._nvr_host,"transport":("HTTPS · SHA-256 "+self._nvr_pin if self._nvr_pin else "HTTP · Digest")},
            data_schema=vol.Schema({
                vol.Required("username",default=entry.data.get("nvr",{}).get("username","")):str,
                vol.Required("password"):TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
                vol.Required("confirm",default=False):bool,
            }))

    async def async_step_intercom(self,user_input=None):
        from .deco import address, DecoFailure
        from .nvr_map import doors
        entry=self._get_reconfigure_entry()
        saved=entry.data["nvr"]
        runtime=getattr(entry,"runtime_data",None) or {}
        router=getattr(runtime.get("poller"),"router",None)
        suggested=doors(getattr(router,"inventory",None),saved["host"])
        ips=(saved.get("doors") or suggested)+["",""]
        errors={}
        if user_input is not None:
            try:
                units=[address(user_input[k].strip()) for k in ("door1","door2") if user_input.get(k,"").strip()]
                if len(set(units))!=len(units) or saved["host"] in units:
                    raise ValueError
                door_cameras={}
                for i in (1,2):
                    if entity:=user_input.get(f"door_cam{i}"):
                        if not entity.startswith("camera.") or not self.hass.states.get(entity):
                            raise ValueError
                        door_cameras[address(user_input.get(f"door{i}","").strip())]=entity
            except (ValueError,DecoFailure):
                errors["base"]="nvr_mapping"
            else:
                cfg=dict(saved,doors=units,door_cameras=door_cameras)
                return self.async_update_reload_and_abort(entry,data_updates={"nvr":cfg})
        fields={
            vol.Optional("door1",default=ips[0]):str,vol.Optional("door2",default=ips[1]):str}
        for i in (1,2):
            value=saved.get("door_cameras",{}).get(ips[i-1])
            key=vol.Optional(f"door_cam{i}",default=value) if value else vol.Optional(f"door_cam{i}")
            fields[key]=EntitySelector(EntitySelectorConfig(domain="camera"))
        return self.async_show_form(step_id="intercom",data_schema=vol.Schema(fields),errors=errors)

    async def async_step_nvr_monitor(self,user_input=None):
        from .deco import address, DecoFailure
        from .nvr_map import cameras
        entry=self._get_reconfigure_entry()
        saved=entry.data["nvr"]
        runtime=getattr(entry,"runtime_data",None) or {}
        mapping=saved.get("cameras",cameras(self.hass))
        watched=saved.get("watch",getattr(runtime.get("nvr"),"data",{}).get("watched",[]))
        errors={}
        if user_input is not None:
            try:
                cams={str(i):user_input[f"cam{i}"] for i in range(1,9) if user_input.get(f"cam{i}")}
                if any(not v.startswith("camera.") or not self.hass.states.get(v) for v in cams.values()):
                    raise ValueError
                watch=[i for i in range(1,9) if user_input.get(f"watch{i}")]
            except (ValueError,DecoFailure):
                errors["base"]="nvr_mapping"
            else:
                cfg=dict(saved,cameras=cams,watch=watch,overwrite=user_input["overwrite"],
                         continuous=user_input["continuous"])
                return self.async_update_reload_and_abort(entry,data_updates={"nvr":cfg})
        fields={
            vol.Required("overwrite",default=saved.get("overwrite",False)):bool,
            vol.Required("continuous",default=saved.get("continuous",False)):bool,
        }
        for i in range(1,9):
            fields[vol.Required(f"watch{i}",default=i in watched)]=bool
            value=mapping.get(str(i))
            key=vol.Optional(f"cam{i}",default=value) if value else vol.Optional(f"cam{i}")
            fields[key]=EntitySelector(EntitySelectorConfig(domain="camera"))
        return self.async_show_form(step_id="nvr_monitor",data_schema=vol.Schema(fields),errors=errors)

    async def async_step_remove_nvr(self,user_input=None):
        entry=self._get_reconfigure_entry()
        if user_input is None:
            return self.async_show_form(step_id="remove_nvr",data_schema=vol.Schema({}))
        data=dict(entry.data)
        data.pop("nvr",None)
        return self.async_update_reload_and_abort(entry,data=data)

    async def async_step_deco(self,user_input=None):
        from .deco import address, fingerprint, DecoFailure
        entry=self._get_reconfigure_entry()
        saved=entry.data.get("deco",{})
        errors={}
        poller=(getattr(entry,"runtime_data",None) or {}).get("poller")
        candidates=[d["ip"] for d in (getattr(getattr(poller,"router",None),"inventory",None) or [])
                    if d["online"] and d["ip"] and d["name"].lower().startswith("deco")]
        if user_input is not None:
            try:
                self._deco_host=address(user_input["host"])
                self._deco_pin=await self.hass.async_add_executor_job(fingerprint,self._deco_host)
            except DecoFailure as err:
                errors["base"]=str(err)
            else:
                return await self.async_step_deco_login()
        return self.async_show_form(step_id="deco",errors=errors,data_schema=vol.Schema({
            vol.Required("host",default=saved.get("host",candidates[0] if len(candidates)==1 else "")):str,
        }))

    async def async_step_deco_login(self,user_input=None):
        from .deco import Deco
        entry=self._get_reconfigure_entry()
        errors={}
        if user_input is not None:
            if not user_input.get("confirm") or not user_input.get("password"):
                errors["base"]="deco_confirm"
            else:
                settings=dict(host=self._deco_host,pin=self._deco_pin,password=user_input["password"])
                monitor=Deco(settings)
                await monitor.refresh(self.hass)
                if "error" in monitor.data:
                    errors["base"]=monitor.data["error"]
                    await monitor.close(self.hass)
                else:
                    # Reuse the tested session across the config-entry reload.
                    cache=self.hass.data.setdefault("casa_network_deco_pending",{})
                    cache[entry.entry_id]=monitor
                    return self.async_update_reload_and_abort(entry,data_updates={"deco":settings},
                                                               reload_even_if_entry_is_unchanged=True)
        return self.async_show_form(step_id="deco_login",errors=errors,
            description_placeholders={"host":self._deco_host,"pin":self._deco_pin},
            data_schema=vol.Schema({
                vol.Required("password"):TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
                vol.Required("confirm",default=False):bool,
            }))

    async def async_step_remove_deco(self,user_input=None):
        entry=self._get_reconfigure_entry()
        if user_input is None:
            return self.async_show_form(step_id="remove_deco",data_schema=vol.Schema({}))
        data=dict(entry.data)
        data.pop("deco",None)
        return self.async_update_reload_and_abort(entry,data=data)

    async def async_step_health(self,user_input=None):
        from .health import private,LOCAL,custom_targets
        entry=self._get_reconfigure_entry()
        saved=entry.data.get("health",{})
        errors={}
        if user_input is not None:
            cfg={k:user_input.get(k,False) for k in ("enabled","public","alerts")}
            cfg["nas_port"]=int(user_input.get("nas_port",5001))
            cfg["custom"]=user_input.get("custom","").strip()
            cfg["recovery"]=user_input.get("recovery",True)
            try:
                custom_targets(cfg["custom"])
            except ValueError:
                errors["custom"]="invalid_target"
            for key in LOCAL:
                value=user_input.get(key,"").strip()
                if value and not private(value):
                    errors[key]="tp_host"
                elif value:
                    cfg[key]=value
            if not errors:
                return self.async_update_reload_and_abort(entry,data_updates={"health":cfg})
            saved=user_input
        schema={vol.Required(k,default=saved.get(k,False)):bool for k in ("enabled","public","alerts")}
        for key in LOCAL:
            schema[vol.Optional(key,default=saved.get(key,""))]=str
            if key=="nas":
                schema[vol.Required("nas_port",default=saved.get("nas_port",5001))]=vol.All(vol.Coerce(int),vol.Range(min=1,max=65535))
        schema[vol.Required("recovery",default=saved.get("recovery",True))]=bool
        schema[vol.Optional("custom",default=saved.get("custom",""))]=TextSelector(TextSelectorConfig(multiline=True))
        from .insights import NAMES
        runtime=getattr(entry,"runtime_data",None) or {}
        monitor=runtime.get("health")
        detected=", ".join(f"{label} {ip}" for label,(ip,_) in getattr(monitor,"targets",{}).items()
                           if any(name==label and not saved.get(k) for k,name in NAMES.items()))
        return self.async_show_form(step_id="health",errors=errors,data_schema=vol.Schema(schema),
                                    description_placeholders={"auto":detected or "—"})

    async def async_step_tplink(self,user_input=None):
        from .tplink import read_ports, SwitchError
        entry=self._get_reconfigure_entry()
        saved=entry.data.get("tplink",{})
        errors={}
        if user_input is not None:
            try:
                await read_ports(user_input)
            except SwitchError as err:
                errors["base"]=str(err)
            else:
                return self.async_update_reload_and_abort(entry,data_updates={"tplink":dict(user_input)})
        return self.async_show_form(step_id="tplink",errors=errors,data_schema=vol.Schema({
            vol.Required("host",default=saved.get("host","")):str,
            vol.Required("username",default=saved.get("username","admin")):vol.All(str,vol.Length(min=1)),
            vol.Required("password"):TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
            vol.Required("local_http",default=False):bool,
            vol.Required("average_bytes",default=saved.get("average_bytes",750)):vol.All(vol.Coerce(int),vol.Range(min=64,max=1500)),
            vol.Required("port_alerts",default=saved.get("port_alerts",True)):bool,
            vol.Required("allow_reboot",default=saved.get("allow_reboot",False)):bool,
        }))

    async def async_step_remove_tplink(self,user_input=None):
        entry=self._get_reconfigure_entry()
        if user_input is None:
            return self.async_show_form(step_id="remove_tplink",data_schema=vol.Schema({}))
        data=dict(entry.data)
        data.pop("tplink",None)
        return self.async_update_reload_and_abort(entry,data=data)

    async def async_step_cg3006(self, user_input=None):
        entry = self._get_reconfigure_entry()
        saved = entry.data.get("cg3006", {})
        defaults = user_input or saved or entry.data.get("kaon", {})
        errors = {}
        if user_input is not None:
            try:
                if any(e.data.get("host") == user_input["host"].strip() and "modem_model" in e.data
                       for e in self.hass.config_entries.async_entries()):
                    return self.async_abort(reason="already_configured")
                modem = Modem(user_input)
                if not user_input.get("password"):
                    await modem.sample(check_only=True)
                    return self.async_abort(reason="cm_ready")
                await modem.sample()
            except Failure as err:
                errors["base"] = str(err)
            else:
                return self.async_update_reload_and_abort(entry, data_updates={"cg3006": dict(user_input)})
        return self.async_show_form(step_id="cg3006", errors=errors, data_schema=vol.Schema({
            vol.Required("host", default=defaults.get("host", "")): str,
            vol.Required("fingerprint", default=defaults.get("fingerprint", "")): str,
            vol.Optional("password"): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
            vol.Required("interval", default=defaults.get("interval", 180)): vol.All(
                vol.Coerce(int), vol.Range(min=60, max=1800)),
        }))

    async def async_step_remove_cm(self, user_input=None):
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            data = dict(entry.data)
            data.pop("cg3006", None)
            return self.async_update_reload_and_abort(entry, data=data)
        return self.async_show_form(step_id="remove_cm", data_schema=vol.Schema({}))

    async def async_step_kaon(self, user_input=None):
        entry = self._get_reconfigure_entry()
        errors = {}
        if user_input is not None:
            try:
                model = await detect(user_input["host"], user_input.get("fingerprint", ""))
            except Failure as err:
                if str(err) == "no_model":
                    self._unidentified = user_input["host"]
                    return await self.async_step_manual_modem()
                errors["base"] = str(err)
            else:
                self._candidate = {"host": user_input["host"], "model": model}
                return await self.async_step_confirm_model()
        host = (user_input or entry.data.get("kaon", {})).get("host", "")
        return self.async_show_form(step_id="kaon", errors=errors, data_schema=vol.Schema({
            vol.Required("host", default=host): str,
            vol.Optional("fingerprint"): str,
        }))

    async def async_step_manual_modem(self, user_input=None):
        entry = self._get_reconfigure_entry()
        saved = entry.data.get("kaon", {})
        errors = {}
        if user_input is not None:
            try:
                choice = manual_choice(user_input["host"].strip(), user_input["model"])
            except Failure as err:
                errors["base"] = str(err)
            else:
                return self.async_update_reload_and_abort(entry, data_updates={"kaon": choice})
        host = getattr(self, "_unidentified", saved.get("host", ""))
        default = saved.get("model", "KAON") if saved.get("host") == host else "KAON"
        return self.async_show_form(step_id="manual_modem", errors=errors, data_schema=vol.Schema({
            vol.Required("host", default=host): str,
            vol.Required("model", default=default): vol.In(list(MODELS)),
        }))

    async def async_step_confirm_model(self, user_input=None):
        if user_input is not None:
            return self.async_update_reload_and_abort(self._get_reconfigure_entry(),
                                                     data_updates={"kaon": self._candidate})
        return self.async_show_form(step_id="confirm_model", data_schema=vol.Schema({}),
                                    description_placeholders=self._candidate)

    async def async_step_disconnect(self, user_input=None):
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            data = dict(entry.data)
            data.pop("srm", None)
            return self.async_update_reload_and_abort(entry, data=data)
        return self.async_show_form(step_id="disconnect", data_schema=vol.Schema({}))

    async def async_step_direct(self, user_input=None):
        entry = self._get_reconfigure_entry()
        defaults = dict(entry.data.get("srm", {}))
        errors = {}
        if user_input is not None:
            defaults.update(user_input)
            client = None
            try:
                client = Router(user_input)
                await client.sample()
            except Failure as err:
                errors["base"] = str(err)
            else:
                return self.async_update_reload_and_abort(entry, data_updates={"srm": dict(user_input)})
            finally:
                if client:
                    await client.close()
        schema = vol.Schema({
            vol.Required("host", default=defaults.get("host", "")): str,
            vol.Required("port", default=defaults.get("port", 8001)): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
            vol.Required("certificate", default=defaults.get("certificate", "")): str,
            vol.Required("username", default=defaults.get("username", "")): vol.All(str, vol.Length(min=1)),
            vol.Required("password"): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
            vol.Required("interval", default=defaults.get("interval", 60)): vol.All(vol.Coerce(int), vol.Range(min=30, max=900)),
        })
        return self.async_show_form(step_id="direct", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        if "modem_model" in config_entry.data:
            return TelekomConfigFlow.async_get_options_flow(config_entry)
        return Sources()


class Sources(config_entries.OptionsFlowWithReload):
    async def async_step_init(self, user_input=None):
        return self.async_show_menu(step_id="init", menu_options=list(GROUPS))

    async def async_step_router(self, user_input=None):
        return self._edit("router", user_input)

    async def async_step_modem(self, user_input=None):
        return self._edit("modem", user_input)

    async def async_step_system(self, user_input=None):
        return self._edit("system", user_input)

    def _edit(self, group, user_input):
        current = dict(self.config_entry.options)
        if user_input is not None:
            for key in GROUPS[group]:
                current.pop(key, None)
                if key == "auto_srm" or user_input.get(key):
                    current[key] = user_input[key]
            return self.async_create_entry(title="", data=current)
        registry = er.async_get(self.hass)
        excluded = [e.entity_id for e in registry.entities.values() if e.platform == DOMAIN]
        fields = {}
        for key in GROUPS[group]:
            if key == "auto_srm":
                fields[vol.Required(key, default=current.get(key, True))] = bool
                continue
            domain = "binary_sensor" if key in BINARY else (
                ["binary_sensor", "sensor"] if key == "cable" else "sensor")
            fields[vol.Optional(key)] = EntitySelector(EntitySelectorConfig(domain=domain, exclude_entities=excluded))
        return self.async_show_form(
            step_id=group,
            data_schema=self.add_suggested_values_to_schema(vol.Schema(fields), current),
        )
