# Flow stubs adapted from poli27 v0.1.5 (MIT), see custom_components/casa_network/gateway/LICENSE.
"""Offline regression for unified entry point and binding; no network or running HA."""
import asyncio
import json
import importlib
from pathlib import Path
import sys
import threading
import types
import unittest
from unittest.mock import patch, AsyncMock, MagicMock

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

def module(name,**attrs):
    m=types.ModuleType(name);m.__dict__.update(attrs);sys.modules[name]=m;return m
class Field:
    def __init__(self,key,**kwargs):self.key=key;self.default=kwargs.get("default")
class Schema:
    def __init__(self,schema):self.schema=schema
class AbortFlow(Exception):pass
class ConfigEntryError(Exception):pass
class Flow:
    def __init_subclass__(cls,**kwargs):super().__init_subclass__()
    def async_show_form(self,**kwargs):return {"type":"form",**kwargs}
    def async_show_menu(self,**kwargs):return {"type":"menu",**kwargs}
    def async_show_progress(self,**kwargs):return {"type":"progress",**kwargs}
    def async_show_progress_done(self,**kwargs):return {"type":"progress_done",**kwargs}
    def async_update_progress(self,progress):self.progress=progress
    def async_abort(self,**kwargs):return {"type":"abort",**kwargs}
    def async_create_entry(self,**kwargs):return {"type":"create",**kwargs}
    async def async_set_unique_id(self,v):self.unique_id=v
    def _abort_if_unique_id_configured(self):
        if any(e.domain==reg.DOMAIN and e.unique_id==self.unique_id for e in self.hass.config_entries.async_entries()):
            raise AbortFlow("already_configured")
    def _abort_if_unique_id_mismatch(self):
        if self.unique_id!=self._entry.unique_id:raise AbortFlow("unique_id_mismatch")
    def _get_reauth_entry(self):return self._entry
    def _get_reconfigure_entry(self):return self._entry
    def async_update_reload_and_abort(self,entry,**kwargs):return {"type":"reload",**kwargs}
    def async_update_and_abort(self,entry,**kwargs):return {"type":"update",**kwargs}
class Selector:
    def __init__(self,*args,**kwargs):pass
module("voluptuous",Required=Field,Optional=Field,Schema=Schema,In=lambda x:x,All=lambda *a:a,Range=dict,Length=dict,Coerce=lambda x:x)
module("homeassistant")
module("homeassistant.config_entries",ConfigFlow=Flow,ConfigFlowResult=dict,OptionsFlow=Flow,ConfigEntry=object)
module("homeassistant.const",CONF_HOST="host",CONF_USERNAME="username",CONF_PASSWORD="password")
module("homeassistant.core",callback=lambda x:x,HomeAssistant=object)
module("homeassistant.exceptions",ConfigEntryError=ConfigEntryError)
module("homeassistant.data_entry_flow",AbortFlow=AbortFlow)
module("homeassistant.helpers")
module("homeassistant.helpers.selector",TextSelector=Selector,TextSelectorConfig=dict,TextSelectorType=types.SimpleNamespace(PASSWORD="password"))
ha=sys.modules["homeassistant"]
ha.config_entries=sys.modules["homeassistant.config_entries"]
ha.config_entries.OptionsFlowWithReload=Flow
sys.modules["homeassistant.helpers"].entity_registry=object()
sel=sys.modules["homeassistant.helpers.selector"]
sel.EntitySelector=Selector
sel.EntitySelectorConfig=dict
package=module("custom_components.casa_network")
package.__path__=[str(ROOT/"custom_components/casa_network")]
from custom_components.casa_network.config_flow import CasaFlow,Sources
from custom_components.casa_network.gateway import registry as reg
from custom_components.casa_network.gateway.config_flow import _duplicates
from types import SimpleNamespace as Obj
async def check():
    entries=[]
    f=CasaFlow()
    root=ROOT/"custom_components/casa_network"
    for filename in ("strings.json","translations/hu.json","translations/en.json"):
        steps=json.loads((root/filename).read_text())["config"]["step"]
        for key,desc in steps.items():
            for step in (key,*desc.get("menu_options",{})):
                assert callable(getattr(f,"async_step_"+step,None)), (filename,step)
    empty=await f.async_step_discovery_results()
    assert empty["step_id"]=="discovery_empty"
    assert empty==await f.async_step_discovery_empty()
    f.hass=Obj(config_entries=Obj(async_entries=lambda domain=None:entries))
    assert len(reg.MODELS)==9
    for model in reg.MODELS:
        assert (ROOT/"custom_components"/"casa_network"/"gateway"/"models"/model/"__init__.py").is_file()
    assert 'overview' in (await f.async_step_user())['menu_options']
    assert (await f.async_step_overview())['step_id']=='overview'
    overview=Obj(data={"srm":{}},unique_id="casa_network",entry_id='overview',domain='casa_network')
    entries.append(overview)
    f._entry=overview
    async def check_menu():
        menu=await f.async_step_reconfigure()
        assert menu['step_id']=='overview_settings'
        assert menu==await f.async_step_overview_settings()
        for option in menu["menu_options"]:
            result=await getattr(f,"async_step_"+option)()
            assert result["step_id"]==option and result["type"]=="form"
    await check_menu()
    assert isinstance(f.async_get_options_flow(overview),Sources)
    menu=await f.async_step_user()
    assert 'overview' not in menu['menu_options'] and 'manual' in menu['menu_options']
    assert (await f.async_step_manual())['step_id']=='manual'
    overview.data['cg3006']={'host':'10.0.0.2'}
    await check_menu()
    assert _duplicates(f.hass,'10.0.0.2')
    f._entry=Obj(data={'modem_model':'kaon_cg3006','host':'10.0.0.3','username':'admin'})
    assert (await f.async_step_reconfigure())['step_id']=='reconfigure'
    print('OK: 9 adapters, existing SRM overview, new modem flow, duplicate check and reconfigure')
asyncio.run(check())
