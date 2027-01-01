"""Apply the overview's explicit CG3006 source unit before recording."""
def normalize(data, mode, key):
    raw=data.get("temp_raw")
    if raw is not None and mode in ("c","f"):
        data[key]=round((raw-32)*5/9,1) if mode=="f" else raw
        data["temp_mode"]=mode
    return data
