"""An unknown WAN state is never an outage."""
def connectivity(state):
    return {"on": True, "off": False}.get(state)


def missing(states):
    return sum(value in (None, "unavailable", "unknown", "") for value in states)
