#!/usr/bin/env python3
"""Meta Upright: every key of an upright at four dynamics, from Meta Open Sound. No network.

Meta Piano has no noise of the keys or the pedal. The keys are from Upright Y and the pedal is from Knight Upright, both CC0
and in recordings/ already. Get https://github.com/facebookincubator/Meta-open-sound/releases/download/meta-piano-v1.0.1/
meta-open-sound-meta-piano-wav.zip (SHA-256 c477e7e538c78a8fdfab16b3604d7df91ce5500d1b6a6cfee292cab88d68931d) and put its 352
WAV files in sources/raw/meta-piano/.
"""
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
from pathlib import Path
import re
import sys

import numpy as np
import soundfile as sf

from build import ROOT, check, encode

ID = "meta-upright"
RATE = 48000
GUARD = 64
TARGET = 56 << 20
NOTES = {n: i for i, n in enumerate("C Cs D Ds E F Fs G Gs A As B".split())}
VELOCITIES = {1: (1, 40), 2: (41, 72), 3: (73, 100), 4: (101, 127)}
CREDIT = ("Meta Piano by Meta’s Creative Audio team, Meta Open Sound. Key noise from Upright Y and pedal noise from Knight Upright, "
          "VCSL Keys by Versilian Studios, the latter recorded by Simon Dalzell of Ivy Audio. Mapped and levelled by Talkback Studio.")


def other(pack):
    return json.loads((ROOT/"packs"/(pack+".json")).read_bytes())["zones"]


def origin(pack, zone):
    """Which original a stretch of one of our own strips is."""
    with (ROOT/"provenance"/(pack+".tsv")).open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            at = int(row["frame"])
            if row["asset"] == zone["file"] and at <= zone["start"] < zone["end"] <= at+int(row["length"]):
                return row["source"], row["sha256"]
    raise ValueError(f"{pack}: no origin for {zone['file']} at {zone['start']}")


def tonal(zone):
    """How much of a release is the string and not the key."""
    x, rate = sf.read(ROOT/"recordings"/"upright-y"/zone["file"], start=zone.get("start", 0), stop=zone.get("end"))
    x = x.mean(1) if x.ndim > 1 else x
    base = 440*2**((zone["root"]-69)/12)
    power = np.abs(np.fft.rfft(x*np.hanning(len(x)), 2**18))**2
    hertz = np.fft.rfftfreq(2**18, 1/rate)
    return sum(power[(hertz > base*h*.975) & (hertz < base*h*1.026)].sum() for h in range(1, 9))/power.sum()


def jobs():
    out = []
    for path in sorted((ROOT/"sources"/"raw"/"meta-piano").glob("*.wav")):
        m = re.search(r"Vel0(\d)_([A-G]s?)(\d)_", path.name)
        key, (soft, loud) = NOTES[m[2]]+12*(int(m[3])+1), VELOCITIES[int(m[1])]
        out.append((path, None, dict(root=key, low=key, high=key, soft=soft, loud=loud, tracking=.93)))
    out.sort(key=lambda j: (j[2]["root"], j[2]["soft"]))
    check(len(out) == 352, "Expected 88 keys at four dynamics")
    hard = [20*np.log10(np.sqrt((sf.read(p, dtype="float32")[0][:12000].astype("f8")**2).mean())) for p, _, z in out if z["loud"] == 127]
    trim = round(-19.8-float(np.percentile(hard, 72)), 3)
    for _, _, z in out:
        z["gain"] = trim
    noise = {}
    for q in other("upright-y"):
        if q.get("trigger", 0) == 1 and q.get("alternate", 0) == 0 and q["root"] not in noise and tonal(q) < .3:
            noise[q["root"]] = q
    roots = sorted(noise)
    for i, root in enumerate(roots):
        low = 21 if i == 0 else (roots[i-1]+root)//2+1
        high = 89 if i == len(roots)-1 else (root+roots[i+1])//2
        if low <= 89:
            q = noise[root]
            out.append((ROOT/"recordings"/"upright-y"/q["file"], ("upright-y", q),
                        dict(root=root, low=low, high=min(89, high), soft=1, loud=127, trigger=1, untuned=True, tracking=.93,
                             gain=round(q.get("gain", 0), 3))))
    for q in other("upright-knight"):
        if q.get("trigger", 0) > 1:
            keep = {k: q[k] for k in ("root", "low", "high", "soft", "loud", "trigger", "alternate", "alternates", "gain") if k in q}
            out.append((ROOT/"recordings"/"upright-knight"/q["file"], ("upright-knight", q), keep | dict(untuned=True)))
    return out


def audio(job):
    path, taken, _ = job
    zone = taken[1] if taken else {}
    x, rate = sf.read(path, dtype="int32", always_2d=True, start=zone.get("start", 0), stop=zone.get("end"))
    if rate != RATE:  # in the spectrum, with silence around it
        n = len(x)
        q = np.pad(x.astype("f8"), ((rate//10, rate//10), (0, 0)))
        m = len(q)//rate*RATE+round(len(q) % rate*RATE/rate)
        f = np.fft.rfft(q, axis=0)
        g = np.zeros((m//2+1, x.shape[1]), complex)
        g[:len(f)] = f
        y = np.fft.irfft(g, m, axis=0)*m/len(q)
        a = RATE//10
        x = np.clip(np.round(y[a:a+n*RATE//rate]), -2**31, 2**31-1).astype("i4")
    return np.repeat(x, 2, 1) if x.shape[1] == 1 else x


def presets():
    base = dict(model=2, close=.8, player=.46, room=.28, tone=.5, touch=.5, felt=0, age=0, tape=0, resonance=.45, sympathetic=.4,
                reverb=.08, width=.62, keyRelease=.3, damper=.6, pedal=.24, output=.79)
    return [dict(name=name, values=base | more) for name, more in [
        ("Meta Upright", {}), ("Meta Felt Practice", dict(felt=.32, tone=.44, touch=.6, close=.86)),
        ("Meta Front Room", dict(player=.7, room=.55, reverb=.16)), ("Meta Close and Dry", dict(player=0, room=0, reverb=0))]]


def main():
    out = ROOT/"recordings"/ID
    out.mkdir(parents=True, exist_ok=True)
    todo = jobs()
    pad = np.zeros((GUARD, 2), "i4")
    with ThreadPoolExecutor(8) as pool:
        heard = list(pool.map(audio, todo))
    parts, strip, at, zones, rows = [], [], 0, [], []
    for x, (path, taken, z) in zip(heard, todo):
        name = f"{ID}-{len(parts)+1:03}.flac"
        strip += [pad, x]
        zones.append(dict(z, file=name, start=at+GUARD, end=at+GUARD+len(x)))
        source = origin(*taken) if taken else ("meta-piano/"+path.name, hashlib.sha256(path.read_bytes()).hexdigest())
        rows.append([name, at+GUARD, len(x), 0, *source])
        at += GUARD+len(x)
        if at*8 > TARGET:
            parts.append(strip)
            strip, at = [], 0
    if strip:
        parts.append(strip)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda i: sf.write(out/f"{ID}-{i+1:03}.flac", np.concatenate(parts[i]), RATE, subtype="PCM_24",
                                         format="FLAC", compression_level=0.5), range(len(parts))))
    with (ROOT/"provenance"/(ID+".tsv")).open("w", encoding="utf-8", newline="") as stream:
        table = csv.writer(stream, delimiter="\t", lineterminator="\n")
        table.writerow(["asset", "frame", "length", "shift", "source", "sha256"])
        table.writerows(rows)
    data = dict(id=ID, instrument="pianos", title="Meta Upright", variant=2, version=1, reviewed=True, presets=presets(), zones=zones,
                detail="A warm upright with every one of its 88 keys recorded at four dynamics.", credit=CREDIT,
                license="CC0 1.0 · https://creativecommons.org/publicdomain/zero/1.0/",
                source="https://github.com/facebookincubator/Meta-open-sound")
    (ROOT/"packs"/(ID+".json")).write_bytes(encode(data))
    print(ID, len(zones), "zones", len(parts), "assets")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as error:
        sys.exit(str(error))
