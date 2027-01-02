"""Portable settings only. Deliberately omit credentials and observation history."""
from .network_book import clean
from .health import LOCAL, custom_targets, private

FLAGS=("enabled","public","alerts","recovery")
ADV=("timeline","notify_new","follow")
FORMAT="casa-network-settings-1"

def bundle(book,data):
    health=data.get("health",{})
    advanced=data.get("insights",{})
    h={k:health[k] for k in (*FLAGS,*LOCAL,"nas_port","custom") if k in health}
    a={k:advanced[k] for k in (*ADV,"modem_unit") if k in advanced}
    if any(type(h[k]) is not bool for k in FLAGS if k in h) or any(type(a[k]) is not bool for k in ADV if k in a):
        raise ValueError
    for k in LOCAL:
        if k in h and (not isinstance(h[k],str) or not private(h[k])):
            raise ValueError
    port=h.get("nas_port",5001)
    if type(port) is not int or not 1<=port<=65535 or a.get("modem_unit","auto") not in ("auto","c","f"):
        raise ValueError
    if not isinstance(h.get("custom",""),str) or len(h.get("custom",""))>4096:
        raise ValueError
    custom_targets(h.get("custom",""))
    return dict(format=FORMAT,book=clean(dict(layout=[],router_model="")|book),health=h,insights=a)

def validate(payload):
    if (payload.get("format")!=FORMAT or
        not all(isinstance(payload.get(k),dict) for k in ("book","health","insights"))):
        raise ValueError
    checked=bundle(payload["book"],payload)
    if checked!=payload:
        raise ValueError
    return checked
