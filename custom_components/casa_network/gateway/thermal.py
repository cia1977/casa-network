"""Local daily statistics for the CG3006. No extra modem requests."""
from datetime import timedelta
import math


def storage(hass, key):
    from homeassistant.helpers.storage import Store
    return Store(hass, 1, f"casa_network.thermal.{key}", atomic_writes=True)


class Thermal:
    def __init__(self, data=None):
        data = data or {}
        self.days = data.get("days", {})
        self.limit = data.get("limit", 0)
        self.active = data.get("active", False)
        self.last = data.get("last")
        self.scheduled = False

    def snapshot(self, today):
        rows = []
        for offset in range(29, -1, -1):
            day = (today - timedelta(days=offset)).isoformat()
            row = self.days.get(day)
            item = {"date":day}
            if row:
                item.update(low=row["low"], high=row["high"], count=row["count"],
                            avg=round(row["sum"]/row["count"], 2))
            rows.append(item)
        return {"days":rows, "limit":self.limit}

    def sample(self, stamp, value):
        if (type(value) not in (int,float) or not math.isfinite(value)
                or stamp is None or (self.last and stamp.timestamp() <= self.last)):
            return False
        self.last = stamp.timestamp()
        day = stamp.date()
        oldest = (day - timedelta(days=29)).isoformat()
        self.days = {k:v for k,v in self.days.items() if k>=oldest}
        row = self.days.setdefault(day.isoformat(),dict(low=value,high=value,count=0,sum=0))
        row.update(low=min(row["low"],value),high=max(row["high"],value),
                   count=row["count"]+1,sum=row["sum"]+value)
        return True

    def evaluate(self, value):
        if not self.limit or value < self.limit:
            self.active = False
        elif not self.active:
            self.active = True
            return True
        return False

    def dump(self):
        self.scheduled = False
        return {"limit":self.limit,"active":self.active,"days":self.days,"last":self.last}

    def changed(self):
        from homeassistant.components import persistent_notification
        from homeassistant.util import dt
        data = self.coord.data or {}
        stamp, value = data.get("last_success"), data.get("temperature")
        if not self.coord.last_update_success or not stamp or not self.sample(dt.as_local(stamp), value):
            return
        if self.evaluate(value):
            persistent_notification.async_create(self.hass,
                f"A KAON CG3006 belső hőmérséklete {value:g} °C. A beállított értesítési küszöb {self.limit} °C.",
                title="Casa Network · Modemhőmérséklet",notification_id=f"casa_heat_{self.key}")
        if not self.scheduled:
            self.scheduled = True
            self.store.async_delay_save(self.dump, 300)


async def start(hass, entry):
    store = storage(hass, entry.entry_id)
    monitor = Thermal(await store.async_load())
    monitor.hass, monitor.store, monitor.key = hass, store, entry.entry_id
    monitor.coord = entry.runtime_data
    monitor.coord.casa_heat = monitor
    monitor.changed()
    entry.async_on_unload(monitor.coord.async_add_listener(monitor.changed))
