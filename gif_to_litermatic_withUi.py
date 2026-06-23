import gzip
from nbt.nbt import NBTFile

def load_nbt(path):
    try:
        with gzip.open(path, 'rb') as f:
            return NBTFile(buffer=f)
    except:
        with open(path, 'rb') as f:
            return NBTFile(buffer=f)

good = load_nbt("good2.litematic")
bad = load_nbt("debug_axes_single.litematic")
good_states = good["Regions"]["Unnamed"]["BlockStates"].value
bad_states = bad["Regions"]["Unnamed"]["BlockStates"].value
print("good2 BlockStates (hex):", [hex(x) for x in good_states])
print("bad BlockStates (hex):", [hex(x) for x in bad_states])
print("good2 BlockStates (bytes):", good_states[0].to_bytes(8, 'big', signed=False))
print("bad BlockStates (bytes):", bad_states[0].to_bytes(8, 'big', signed=False))