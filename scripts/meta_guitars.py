#!/usr/bin/env python3
"""Meta Steel and Meta Nylon: every string of two guitars at three dynamics, from Meta Open Sound. No network.

Get https://github.com/facebookincubator/Meta-open-sound/releases/download/meta-steel-guitar-v1.0.1/
meta-open-sound-meta-steel-guitar-wav.zip (SHA-256 c48be95e9caf6eea324e6f60022b118b5097537765243b243dbd7af0a4952928) and
put its WAV files in sources/raw/meta-steel-guitar/. Do the same for meta-nylon-guitar
(SHA-256 3bf96ab82c6577077135210fe1c8696dbb98a562bff2dafe0fe9cf8ba56ca0dc).

A zone knows its string, so a chord sounds on the strings it is held on. There is one take of each note. Where it is played
again, up to two others take turns with it: frets near it, tuned to its pitch, and the same pitch on the strings beside it.
Only those count that sound like it, or a repeated note would change its colour each time. The five lower strings are kept up
to the 12th fret and the highest as far as it goes.
"""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
from pathlib import Path
import re
import sys

import numpy as np
import soundfile as sf

from build import ROOT, check, encode
from pack_audio import CC0, GUARD, TARGET

NOTES = {n: i for i, n in enumerate("C Cs D Ds E F Fs G Gs A As B".split())}
STRINGS = dict(LowE=(0, 40), A=(1, 45), D=(2, 50), G=(3, 55), B=(4, 59), HighE=(5, 64))
VELOCITIES = {1: (1, 48), 2: (49, 96), 3: (97, 127)}
RATE = 48000
LONGEST = 14
ALIKE = 4.5
CREDIT = "{} by Meta’s Creative Audio team, Meta Open Sound. Mapped, tuned and levelled by Talkback Studio."
PACKS = [
    ("meta-steel-guitar", "Meta Steel", 0, 375, "Meta Steel Guitar",
     "A steel string played with a pick, every string recorded fret by fret at three dynamics.",
     [("Meta Steel", dict(style=1, pick=.5, body=.2, room=.12, width=.5))]),
    ("meta-nylon-guitar", "Meta Nylon", 1, 348, "Meta Nylon Guitar",
     "A nylon string from soft fingers to a hard pick, every string recorded fret by fret.",
     [("Meta Nylon", dict(style=1, pick=.5, body=.2, room=.14, width=.5))]),
]


def measure(path):
    """Where a take has sunk 56 dB below its loudest, how loud its first 0.4 s are, and how many cents it is off its key."""
    x, rate = sf.read(path, dtype="int32", always_2d=True)
    check(rate == RATE and x.shape[1] == 2, str(path))
    m = re.search(r"String([A-Za-z]+)_Vel0(\d)[A-Za-z]*_([A-G]s?)(\d)_", path.name)
    key = NOTES[m[3]]+12*(int(m[4])+1)
    y = x.mean(1)/2**31
    step = RATE//100
    power = np.array([(y[i:i+step]**2).mean() for i in range(0, len(y)-step, step)])
    top = power.max()
    on = int(np.argmax(power > top*1e-3))*step
    heard = int(np.flatnonzero(power > top*10**-5.6)[-1]+4)*step
    length = min(len(x), heard, on+LONGEST*RATE)
    loud = 10*np.log10((y[on:on+int(.4*RATE)]**2).mean())
    part = y[on+RATE//8:on+RATE//8+int(.6*RATE)]
    size = 2**20
    power = np.abs(np.fft.rfft(part*np.hanning(len(part)), size))
    hertz = np.fft.rfftfreq(size, 1/RATE)
    base = 440*2**((key-69)/12)
    found = []
    for n in (1, 2, 3):
        near = np.flatnonzero((hertz > base*n*2**(-70/1200)) & (hertz < base*n*2**(70/1200)))
        best = near[np.argmax(power[near])]
        found.append((power[best], 1200*np.log2(hertz[best]/(base*n))))
    part = y[on:on+int(.5*RATE)]
    power = np.abs(np.fft.rfft(part*np.hanning(len(part)), size))**2
    colour = []
    for n in range(1, 11):
        f = base*n*(1+.00006*n*n)**.5
        near = (hertz > f*2**(-1/12)) & (hertz < f*2**(1/12))
        colour.append(power[near].sum() if f < 12000 else 0)
    colour = 10*np.log10(np.array(colour)/sum(colour)+1e-5)
    return dict(path=path, colour=colour, string=m[1], key=key, dynamic=int(m[2]), length=length, loud=loud, cents=max(found)[1])


def apart(a, b):
    """How different two takes sound, in dB: their first ten partials, the strong ones the most."""
    weight = np.maximum(0, np.maximum(a["colour"], b["colour"])+40)
    return float((np.abs(a["colour"]-b["colour"])*weight).sum()/weight.sum())


def make(slug, title, variant, count, name, detail, presets):
    raw = ROOT/"sources"/"raw"/slug
    paths = sorted(raw.glob("*.wav"))
    check(len(paths) == count, f"Expected {count} takes in {raw}")
    with ProcessPoolExecutor(8) as pool:
        takes = list(pool.map(measure, paths))
    kept = [t for t in takes if t["string"] == "HighE" or t["key"]-STRINGS[t["string"]][1] <= 12]
    kept.sort(key=lambda t: (STRINGS[t["string"]][0], t["key"], t["dynamic"]))
    out = ROOT/"recordings"/slug
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.flac"):
        old.unlink()
    pad = np.zeros((GUARD, 2), "i4")
    parts, strip, at, rows = [], [], 0, []
    for t in kept:
        file = f"{slug}-{len(parts)+1:03}.flac"
        x = sf.read(t["path"], dtype="int32", always_2d=True, stop=t["length"])[0]
        strip += [pad, x]
        t.update(file=file, start=at+GUARD, end=at+GUARD+len(x))
        rows.append([file, at+GUARD, len(x), 0, slug+"/"+t["path"].name, hashlib.sha256(t["path"].read_bytes()).hexdigest()])
        at += GUARD+len(x)
        if at*8 > TARGET:
            parts.append(np.concatenate(strip))
            strip, at = [], 0
    if strip:
        parts.append(np.concatenate(strip))
    for i, part in enumerate(parts):
        sf.write(out/f"{slug}-{i+1:03}.flac", part, RATE, subtype="PCM_24", format="FLAC", compression_level=0.5)
    with (ROOT/"provenance"/(slug+".tsv")).open("w", encoding="utf-8", newline="") as stream:
        table = csv.writer(stream, delimiter="\t", lineterminator="\n")
        table.writerow(["asset", "frame", "length", "shift", "source", "sha256"])
        table.writerows(rows)
    zones, counts = [], Counter()
    for string, (index, first) in STRINGS.items():
        for dynamic, (soft, loud) in VELOCITIES.items():
            mine = {t["key"]: t for t in kept if t["string"] == string and t["dynamic"] == dynamic}
            for key in mine:
                others = [mine[k] for k in (key-2, key-1, key+1, key+2) if k in mine]
                others += [t for t in kept if t["key"] == key and t["dynamic"] == dynamic and abs(STRINGS[t["string"]][0]-index) == 1]
                near = sorted((apart(mine[key], t), t["path"].name, t) for t in others)
                turns = [mine[key]]+[t for d, _, t in near[:2] if d < ALIKE]
                counts[len(turns)] += 1
                low = key
                high = key
                if index == 0 and key == first:
                    low = 28
                if index == 5 and key == max(mine):
                    high = 96
                for i, t in enumerate(turns):
                    zones.append(dict(file=t["file"], start=t["start"], end=t["end"], root=t["key"], low=low, high=high, soft=soft, loud=loud,
                                      string=index, cents=round(-t["cents"], 2), gain=round(min(24, -17-t["loud"]), 3), tracking=.93,
                                      alternate=i, alternates=len(turns)))
    base = dict(model=variant, strum=.5, humanize=.24, output=.74)
    data = dict(id=slug, instrument="acoustic", title=title, variant=variant, version=1, reviewed=True, zones=zones, detail=detail,
                presets=[dict(name=n, values=base | v) for n, v in presets], credit=CREDIT.format(name), license=CC0,
                source="https://github.com/facebookincubator/Meta-open-sound")
    (ROOT/"packs"/(slug+".json")).write_bytes(encode(data))
    print(slug, len(kept), "takes", len(zones), "zones", len(parts), "assets", round(sum(map(len, parts))*8/1e6), "MB in memory",
          round(sum(f.stat().st_size for f in out.glob("*.flac"))/1e6), "MB to download, takes in turn", dict(counts))


if __name__ == "__main__":
    try:
        for pack in PACKS:
            make(*pack)
    except (OSError, ValueError, KeyError) as error:
        sys.exit(str(error))
