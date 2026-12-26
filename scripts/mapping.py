"""Common data-only readers and note/velocity mapping for the reviewed source revisions."""
from collections import defaultdict
from functools import lru_cache
import math
from pathlib import Path
import re
import numpy as np
import soundfile as sf


def note(text, c4=60):
    """Octave names vary. SFZ says C4=60. Older Versilian filename tags use C3=60."""
    text = str(text)
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    m = re.fullmatch(r"([a-gA-G])([s#b]?)(-?\d+)", text)
    if not m:
        raise ValueError(f"Unknown note {text}")
    letter, accidental, octave = m.groups()
    return (c4 + 12*(int(octave)-4) + [9,11,0,2,4,5,7][ord(letter.lower())-97]
            + {"b":-1, "":0, "#":1, "s":1}[accidental])


def only(folder, pattern):
    files = sorted(folder.glob(pattern))
    if len(files) != 1:
        raise ValueError(f"{folder}/{pattern} returned {len(files)} files")
    return files[0]


def regions(file):
    """Read the subset of SFZ used here. Never run or follow instrument scripts or includes."""
    text = file.read_text(encoding="utf-8-sig", errors="replace")
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    for name,value in re.findall(r"^#define\s+(\$\w+)\s+([^ \n\t]+)",text,flags=re.M):
        text = text.replace(name,value)
    text = re.sub(r"^\s*#.*$", "", text, flags=re.M)
    tags = re.split(r"<([a-zA-Z_]+)>",text)
    layers = ["control","global","master","group","region"]
    state = [{},{},{},{},{}]
    for tag,body in zip(tags[1::2],tags[2::2]):
        if tag not in layers:
            continue
        i = layers.index(tag)
        for j in range(i,len(state)):
            state[j] = {}
        for op,value in re.findall(r"(?:^|\s)([A-Za-z0-9_]+)\s*=\s*(.*?)(?=\s+[A-Za-z0-9_]+\s*=|$)",body,flags=re.S):
            state[i][op] = value.strip()
        if tag != "region":
            continue
        row = {k:v for layer in state for k,v in layer.items()}
        if "sample" not in row or row["sample"].startswith("*"):
            continue
        yield row


def zone(path, root, low, high, soft=1, loud=127, **kwargs):
    if not 0 <= low <= high <= 127 or not 1 <= soft <= loud <= 127 or not 0 <= root <= 127:
        raise ValueError((path,root,low,high,soft,loud))
    out = dict(_path=path,root=root,low=low,high=high,soft=soft,loud=loud)
    out.update((key,value) for key,value in kwargs.items() if value is not None)
    if out.get("alternates")==1:
        out.pop("alternates")
        out.pop("alternate",None)
    return out


def sfz_notes(file, *, accept=None, tracking=0.85, release_trim=-9, floor=0, ceiling=127, **kwargs):
    """Use recorded tuning, offsets, level corrections, loop boundaries, releases and pedal noises."""
    out = []
    for row in regions(file):
        if accept and not accept(row):
            continue
        path = file.parent/(row.get("default_path","")+row["sample"]).replace("\\","/")
        if not path.resolve().is_relative_to(file.parent.resolve()) or not path.is_file():
            raise ValueError(f"{file} references missing or external sample {path}")
        trigger = 1 if row.get("trigger","").startswith("release") else 0
        if "on_locc64" in row:
            trigger = 2 if int(row["on_locc64"]) > 0 else 3
        low = note(row.get("lokey",row.get("key",0)))
        high = note(row.get("hikey",row.get("key",127)))
        root = note(row.get("pitch_keycenter",row.get("key",(low+high)//2)))
        if trigger>1:
            low = high = root = 60
        loud = min(127,int(row.get("hivel",127)))
        soft = max(1,int(row.get("lovel",1)))
        start = int(row.get("offset",0))
        opts = dict(kwargs)
        if start:
            opts["start"] = start
        if "end" in row:
            opts["end"] = int(row["end"])+1
        if "loop_start" in row and "loop_end" in row and row.get("loop_mode") != "no_loop":
            opts.update(loopStart=int(row["loop_start"]), loopEnd=int(row["loop_end"])+1,
                        crossfade=min(256,max(0,int(row["loop_start"])-start)))
        if int(row.get("seq_length",1))>1:
            opts.update(alternates=int(row["seq_length"]), alternate=int(row["seq_position"])-1)
        if row.get("pitch_keytrack") == "0" or trigger>1:
            opts["untuned"] = True
        cents = float(row.get("tune",0)) + int(row.get("transpose",0))*100
        if cents: opts["cents"] = round(cents,3)
        if trigger: opts["trigger"] = trigger
        trim = sum(float(row.get(key,0)) for key in ["volume","group_volume","global_volume"])
        opts["gain"] = round(trim+(release_trim if trigger else 0), 3)
        opts["tracking"] = 0 if trigger else tracking
        if low <= ceiling and high >= floor:
            out.append(zone(path, root,max(floor,low),min(high,ceiling),soft,loud,**opts))
    return out


def span(centers, low, high):
    """Nearest-note regions with shared boundaries and no duplicate keys."""
    keys = sorted(set(centers))
    for i, root in enumerate(keys):
        first = max(low,(keys[i-1]+root)//2 + 1 if i else low)
        last = min(high,(keys[i+1]+root)//2 if i+1<len(keys) else high)
        if first<=last:
            yield root, first, last


def bands(count, limits=None):
    if count<=0:
        raise ValueError(count)
    cuts = (limits or {}).get(count)
    if cuts is None:
        cuts = [round(127*(i/count)**0.78) for i in range(1,count)]
    if not len(cuts)==count-1:
        raise ValueError("Invalid velocity table")
    return list(zip([1]+[x+1 for x in cuts],cuts+[127]))


def multisample(items, low, high, *, limits=None, **options):
    """Items are (note, velocity layer, RR, path). Sparse dynamic layers stretch to neighbours."""
    by_key = defaultdict(lambda:defaultdict(list))
    for key, dynamic, rr, path in items:
        by_key[key][dynamic].append((rr,path))
    out = []
    for root,lo,hi in span(by_key,low,high):
        dynamics = by_key[root]
        for (soft,loud),dynamic in zip(bands(len(dynamics),limits),sorted(dynamics)):
            files = sorted(dynamics[dynamic])
            for i,(_,path) in enumerate(files):
                out.append(zone(path,root,lo,hi,soft,loud,alternate=i,alternates=len(files),**options))
    if not out:
        raise ValueError("No recordings for mapping")
    return out


def extend(zones, low, high):
    """Match the visible keyboard at its ends, keeping releases and velocity layers together."""
    first = min(z["low"] for z in zones if not z.get("trigger"))
    last = max(z["high"] for z in zones if not z.get("trigger"))
    for z in zones:
        if z.get("trigger",0)<2:
            if z["low"]==first: z["low"] = min(first,low)
            if z["high"]==last: z["high"] = max(last,high)
    return zones


@lru_cache(maxsize=40000)
def levels(path):
    """Peak and strongest short window. Preserve differences between strikes of a given player."""
    with sf.SoundFile(path) as sound:
        if sound.channels not in (1,2) or not 8000 <= sound.samplerate <= 192000 or not 2 <= len(sound) <= 268435456:
            raise ValueError(path)
        peak = 0.0
        power = 0.0
        window = sound.samplerate//12
        for data in sound.blocks(window*32, dtype="float32", always_2d=True):
            high = float(np.abs(data).max())
            if not math.isfinite(high) or high>1.001:
                raise ValueError(f"Check sample data in {path}")
            peak = max(peak,high)
            n = len(data)//window
            if n:
                power = max(power,float(np.mean(np.square(data[:n*window].reshape(n,-1)),axis=1).max()))
            else:
                power = max(power,float(np.mean(np.square(data))))
        return peak,math.sqrt(power)


def db(x):
    return 20*math.log10(max(1e-8,x))


def adjust(zones, target=-21, *, safety=-3, fixed=None):
    """A common trim per recording set, based on strong notes. No per-note peak normalization."""
    if not zones: raise ValueError("Empty set")
    attacks = [z for z in zones if not z.get("trigger")]
    loud = [z for z in attacks if z["loud"]>=120] or attacks
    peaks = [db(levels(z["_path"])[0])+z.get("gain",0) for z in attacks]
    energies = [db(levels(z["_path"])[1])+z.get("gain",0) for z in loud]
    trim = fixed if fixed is not None else min(target-float(np.percentile(energies,72)),
                                              safety-float(np.percentile(peaks,99)))
    for z in zones:
        gain = z.get("gain",0)+trim
        peak = db(levels(z["_path"])[0])
        z["gain"] = round(max(-96,min(gain,-0.25-peak)),3)
    return zones
