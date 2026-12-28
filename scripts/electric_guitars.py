#!/usr/bin/env python3
"""The three guitars of Studio Guitar: Emilyguitar, and the Green and the Black Guitar by Karoryfer Lecolds. No network.

Emilyguitar: get https://github.com/sfzinstruments/karoryfer.emilyguitar/archive/b4920dc662fd9cad6dcaccdeecffdd91c8725d8c.zip
and put its folders notes/ and release/ in sources/raw/emily-guitar/.

The other two come in one archive. Get the file Black And Green Guitars v1.000.zip from the releases of
https://github.com/sfzinstruments/karoryfer.black-and-green-guitars (SHA-256 ba95221d…40c0, checked below by its WAV files). Do
not use the repository's own archive: its line ending rules have damaged the WAV files. Put the folders ord/, stac/ and rel/ of
Samples/green in sources/raw/green-guitar/ and those of Samples/black in sources/raw/black-guitar/.

Articulation 0 is a string that rings and 2 one that is stopped at once. Emilyguitar has no short notes. What is heard when a
key is let go belongs to all of them. The takes are mono and stay at 44.1 kHz.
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

NOTES = {n: i for i, n in enumerate("c db d eb e f gb g ab a bb b".split())}
RATE = 44100
EMILY = {"p": (1, 40), "mp": (41, 75), "mf": (76, 108), "f": (109, 127)}
TWANG = {"p": (1, 42), "mf": (43, 88), "f": (89, 127)}
# Folder, what is in it, octave of C4 in the file names, articulation, trigger.
RINGS, STOPS, ENDS = (0, 0), (2, 0), (None, 1)
PACKS = [
    dict(id="emily-guitar", title="Emilyguitar", variant=0, count=288, octave=1, dynamics=EMILY,
         folders=dict(notes=RINGS, release=ENDS), keys=(28, 96),
         detail="A solid body with flat strings, recorded straight from both pickups at four dynamics with three takes each.",
         credit="Emilyguitar by Karoryfer Lecolds. Mapped, tuned and levelled by Talkback Studio.",
         source="https://github.com/sfzinstruments/karoryfer.emilyguitar",
         preset=("Emilyguitar", dict(amp=.34, drive=.1, spring=.12))),
    dict(id="green-guitar", title="Green Guitar", variant=1, count=806, octave=0, dynamics=TWANG,
         folders=dict(ord=RINGS, stac=STOPS, rel=ENDS), keys=(28, 96),
         detail="A hollow body with twang, every fret recorded at three dynamics with up to four takes, and short notes.",
         credit="Black And Green Guitars by Karoryfer Lecolds, recorded by Brian Wood. Mapped, tuned and levelled by Talkback Studio.",
         source="https://github.com/sfzinstruments/karoryfer.black-and-green-guitars",
         preset=("Green Guitar", dict(amp=.34, drive=.1, spring=.2))),
    dict(id="black-guitar", title="Black Guitar", variant=2, count=806, octave=0, dynamics=TWANG,
         folders=dict(ord=RINGS, stac=STOPS, rel=ENDS), keys=(28, 96),
         detail="A dark hollow body for jazz, every fret recorded at three dynamics with up to four takes, and short notes.",
         credit="Black And Green Guitars by Karoryfer Lecolds, recorded by Brian Wood. Mapped, tuned and levelled by Talkback Studio.",
         source="https://github.com/sfzinstruments/karoryfer.black-and-green-guitars",
         preset=("Black Guitar", dict(amp=.34, drive=.1, spring=.12))),
]


def measure(job):
    """Where a take has sunk 60 dB below its loudest, how loud its first 0.3 s are, and how many cents it is off its key."""
    path, key, tuned = job
    x, rate = sf.read(path, dtype="int32", always_2d=True)
    check(rate == RATE and x.shape[1] == 1, str(path))
    y = x[:, 0]/2**31
    step = RATE//100
    power = np.array([(y[i:i+step]**2).mean() for i in range(0, len(y)-step, step)])
    top = power.max()
    check(top > 0, f"{path} is silent")
    on = int(np.argmax(power > top*1e-3))*step
    length = min(len(x), int(np.flatnonzero(power > top*1e-6)[-1]+4)*step)
    loud = 10*np.log10((y[on:on+int(.3*RATE)]**2).mean())
    cents = 0
    if tuned:
        part = y[on+RATE//8:on+RATE//8+int(.6*RATE)]
        size = 2**20
        power = np.abs(np.fft.rfft(part*np.hanning(len(part)), size))
        hertz = np.fft.rfftfreq(size, 1/RATE)
        base = 440*2**((key-69)/12)
        found = []
        for n in (1, 2, 3):
            near = np.flatnonzero((hertz > base*n*2**(-60/1200)) & (hertz < base*n*2**(60/1200)))
            best = near[np.argmax(power[near])]
            found.append((power[best], 1200*np.log2(hertz[best]/(base*n))))
        cents = max(found)[1]
    return length, loud, cents


def make(pack):
    slug = pack["id"]
    raw = ROOT/"sources"/"raw"/slug
    takes = []
    for folder, (articulation, trigger) in pack["folders"].items():
        for path in sorted((raw/folder).glob("*.wav")):
            m = re.fullmatch(r"(?:[a-z]+_)?([a-g]b?)(\d)_(?:(p|mp|mf|f|release)_)?rr(\d)\.wav", path.name)
            check(m, f"Unexpected file {path}")
            takes.append(dict(path=path, key=NOTES[m[1]]+12*(int(m[2])+pack["octave"]), dynamic=m[3] if m[3] in pack["dynamics"] else None,
                              turn=int(m[4]), articulation=articulation, trigger=trigger))
    check(len(takes) == pack["count"], f"Expected {pack['count']} takes in {raw}, found {len(takes)}")
    with ProcessPoolExecutor(6) as pool:
        jobs = [(t["path"], t["key"], t["articulation"] == 0) for t in takes]
        for t, (length, loud, cents) in zip(takes, pool.map(measure, jobs, chunksize=16)):
            t.update(length=length, loud=loud, cents=cents)
    # The octaves of the names differ between the two libraries. A guitar says which it is.
    check(all(abs(t["cents"]) < 45 for t in takes), "A take is not at its pitch")
    takes.sort(key=lambda t: (t["trigger"], t["articulation"] or 0, t["key"], t["dynamic"] or "", t["turn"]))
    out = ROOT/"recordings"/slug
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.flac"):
        old.unlink()
    pad = np.zeros((GUARD, 1), "i4")
    parts, strip, at, rows = [], [], 0, []
    for t in takes:
        file = f"{slug}-{len(parts)+1:03}.flac"
        x = sf.read(t["path"], dtype="int32", always_2d=True, stop=t["length"])[0]
        strip += [pad, x]
        t.update(file=file, start=at+GUARD, end=at+GUARD+len(x))
        source = f"{slug}/{t['path'].relative_to(raw).as_posix()}"
        rows.append([file, at+GUARD, len(x), 0, source, hashlib.sha256(t["path"].read_bytes()).hexdigest()])
        at += GUARD+len(x)
        if at*4 > TARGET:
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

    sets = {}
    for t in takes:
        sets.setdefault((t["trigger"], t["articulation"], t["dynamic"], t["key"]), []).append(t)
    zones, counts = [], Counter()
    for (trigger, articulation, dynamic, key), turns in sets.items():
        keys = sorted(k for a, b, c, k in sets if (a, b, c) == (trigger, articulation, dynamic))
        i = keys.index(key)
        # Between two that were recorded, the upper one goes down and the lower one up, half way each.
        low = pack["keys"][0] if i == 0 else (keys[i-1]+key)//2+1
        high = pack["keys"][1] if i == len(keys)-1 else (key+keys[i+1])//2
        soft, loud = pack["dynamics"].get(dynamic, (1, 127))
        counts[trigger, articulation, len(turns)] += 1
        for n, t in enumerate(sorted(turns, key=lambda t: t["turn"])):
            zone = dict(file=t["file"], start=t["start"], end=t["end"], root=key, low=low, high=high, soft=soft, loud=loud,
                        cents=round(-t["cents"], 2), gain=round(max(-24, min(24, (-20 if trigger == 0 else -44)-t["loud"])), 3), tracking=.8,
                        alternate=n, alternates=len(turns))
            if articulation is not None:
                zone["articulation"] = articulation
            if trigger:
                zone["trigger"] = trigger
            zones.append(zone)
    name, values = pack["preset"]
    base = dict(model=pack["variant"], technique=0, neck=.8, bridge=.8, tone=.5, tremolo=0, noise=.24, output=.74)
    data = dict(id=slug, instrument="guitar", title=pack["title"], variant=pack["variant"], version=1, reviewed=True, zones=zones,
                detail=pack["detail"], presets=[dict(name=name, values=base | values)], credit=pack["credit"], license=CC0, source=pack["source"])
    (ROOT/"packs"/(slug+".json")).write_bytes(encode(data))
    print(slug, len(takes), "takes", len(zones), "zones", len(parts), "assets", round(sum(map(len, parts))*4/1e6), "MB in memory",
          round(sum(f.stat().st_size for f in out.glob("*.flac"))/1e6), "MB to download", dict(counts))


if __name__ == "__main__":
    try:
        for pack in PACKS:
            make(pack)
    except (OSError, ValueError, KeyError) as error:
        sys.exit(str(error))
