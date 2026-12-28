#!/usr/bin/env python3
"""Steinway D, from the bitKlavier Grand on archive.org. Eight of sixteen dynamics and three of nine microphone pairs.

    steinway.py list            read the directories of the three archives (names, sizes, CRC-32, positions)
    steinway.py fetch [name..]  get the beginning of every take that is used, a few megabytes of each, about 2.6 GB
    steinway.py build           write recordings/, packs/ and provenance/ for steinway-d
    steinway.py ledger          write provenance/ again for the pack that is there

The three archives have 8.3 GB and arrive slowly, so a take is read straight out of its archive and only as far as it is used. Its original
SHA-256 can't be known that way. The ledger names it by the CRC-32 and size its archive has for the whole file.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
import re
import struct
import time
import urllib.request
import zlib

from build import ROOT, check, encode

ID = "steinway-d"
MICS = ["StageLidORTF", "Binaural", "HouseORTF"]
NOTES = {"C": 0, "D#": 3, "F#": 6, "A": 9}
# The highest velocity of each of the sixteen dynamics.
TOP = dict(zip(range(1, 17), [26, 34, 36, 43, 46, 50, 56, 64, 72, 80, 88, 96, 104, 112, 120, 127]))
USED = list(range(2, 17, 2))
RATE = 48000
GUARD = 64
TARGET = 56 << 20
HOME = ROOT/"sources"/"raw"/"bitklavier"
CREDIT = ("bitKlavier Grand Sample Library by Daniel Trueman, Princeton University. Recorded by Andrés Villalta, played by Matt Wang. "
          "Eight of sixteen dynamics and three of nine microphone pairs, shortened, mapped and levelled by Talkback Studio.")


def archive(mic):
    return f"bitKlavierGrand_{mic}_48k24b"


def get(url, first, last, tries=5):
    for attempt in range(tries):
        try:
            request = urllib.request.Request(url, headers={"Range": f"bytes={first}-{last}", "User-Agent": "curl"})
            with urllib.request.urlopen(request, timeout=60) as answer:
                return answer.read()
        except OSError:
            if attempt == tries-1:
                raise
            time.sleep(2+3*attempt)


def listing(mic):
    """The directory at the end of the archive."""
    name = archive(mic)
    with urllib.request.urlopen(f"https://archive.org/metadata/{name}", timeout=60) as answer:
        data = json.load(answer)
    check(data["metadata"].get("licenseurl", "").rstrip("/").endswith("creativecommons.org/licenses/by/4.0"), f"{name} licence")
    size = next(int(f["size"]) for f in data["files"] if f["name"] == name+".zip")
    url = f"https://archive.org/download/{name}/{name}.zip"
    tail = get(url, size-400000, size-1)
    end = tail.rfind(b"PK\x05\x06")
    at = struct.unpack("<I", tail[end+16:end+20])[0]-(size-len(tail))
    files = {}
    while tail[at:at+4] == b"PK\x01\x02":
        crc, packed, whole, n, x, c = struct.unpack("<IIIHHH", tail[at+16:at+34])
        path = tail[at+46:at+46+n].decode("utf-8", "replace")
        if path.endswith(".wav") and "__MACOSX" not in path:
            files[path.rsplit("/", 1)[-1]] = dict(crc32=f"{crc:08x}", bytes=whole, packed=packed, offset=struct.unpack("<I", tail[at+42:at+46])[0])
        at += 46+n+x+c
    return dict(url=url, files=files)


def directory(mic):
    return json.loads((HOME/(mic+".json")).read_bytes())


def takes(files):
    """Every take that is used, in order, with where it plays."""
    notes = sorted((NOTES[k]+12*(o+1), f"{k}{o}") for o in range(9) for k in NOTES if 21 <= NOTES[k]+12*(o+1) <= 108)
    out = []
    for i, (key, name) in enumerate(notes):
        low = 21 if i == 0 else key-1
        high = 108 if i == len(notes)-1 else key+1
        for j, v in enumerate(USED):
            out.append((f"{name}v{v}.wav", dict(root=key, low=low, high=high, soft=TOP[USED[j-1]]+1 if j else 1, loud=TOP[v])))
        if key <= 89:
            for v, (soft, loud) in {1: (1, 50), 2: (51, 90), 3: (91, 127)}.items():
                if f"harm{name}v{v}.wav" in files:
                    out.append((f"harm{name}v{v}.wav", dict(root=key, low=low, high=high, soft=soft, loud=loud, trigger=1)))
    out += [(f"rel{k}.wav", dict(root=20+k, low=20+k, high=20+k, soft=1, loud=127, trigger=1)) for k in range(1, 89)]
    for trigger, letter in ((2, "D"), (3, "U")):
        for n in (1, 2):
            out.append((f"pedal{letter}{n}.wav", dict(root=60, low=0, high=127, soft=1, loud=127, trigger=trigger,
                                                      alternate=n-1, alternates=2, untuned=True)))
    return out


def fetch(names):
    """The start of a take: 26 s in the bass and 4 s at the top, 8 s for releases and pedals."""
    jobs = []
    for mic in MICS:
        source = directory(mic)
        (HOME/mic).mkdir(exist_ok=True)
        jobs += [(mic, source["url"], name, source["files"][name], place) for name, place in takes(source["files"])
                 if not names or name in names]

    def one(job):
        mic, url, name, file, place = job
        path = HOME/mic/name
        if path.exists():
            return
        seconds = 8 if "trigger" in place else max(4, min(26, 26-(place["root"]-33)*0.33))
        want = min(file["bytes"], int(seconds*RATE*6)+4096)
        part = min(1, want/file["bytes"]*1.12)
        packed = file["packed"] if part == 1 else min(file["packed"], int(file["packed"]*part)+60000)
        head = get(url, file["offset"], file["offset"]+430+packed)
        n, x = struct.unpack("<HH", head[26:30])
        data = zlib.decompressobj(-15).decompress(head[30+n+x:][:file["packed"]])[:want]
        scratch = path.with_suffix(".part")
        scratch.write_bytes(data)
        scratch.replace(path)
        print(mic, name, flush=True)

    with ThreadPoolExecutor(12) as pool:
        list(pool.map(one, jobs))


def read(mic, name):
    """soundfile refuses a file that ends early, so the samples are read here."""
    import numpy as np
    b = (HOME/mic/name).read_bytes()
    at = 12
    while b[at:at+4] != b"data":
        size = int.from_bytes(b[at+4:at+8], "little")
        if b[at:at+4] == b"fmt ":
            channels, rate, bits = (int.from_bytes(b[at+i:at+j], "little") for i, j in ((10, 12), (12, 16), (22, 24)))
        at += 8+size+(size & 1)
    check((channels, rate, bits) == (2, RATE, 24), f"{mic} {name}")
    size = min(int.from_bytes(b[at+4:at+8], "little"), len(b)-at-8)//6*6
    d = np.frombuffer(b[at+8:at+8+size], "u1").reshape(-1, 3)
    return ((d[:, 0].astype("i4") << 8) | (d[:, 1].astype("i4") << 16) | (d[:, 2].astype("i4") << 24)).reshape(-1, 2)


def take(name):
    """The same frames of every pair. It ends where the closest has sunk 72 dB, and fades."""
    import numpy as np
    heard = [read(m, name) for m in MICS]
    n = min(map(len, heard))
    energy = (heard[0][:n].astype("f8")/2**31)**2
    hop = 2400
    level = np.array([energy[i:i+hop].mean() for i in range(0, n-hop, hop)])
    alive = np.nonzero(level > level[:20].max()*10**-7.2)[0]
    end = min(n, (alive[-1]+3)*hop) if len(alive) else n
    f = min(end//3, 12000)
    fade = np.cos(np.linspace(0, np.pi/2, f))[:, None]**2
    out = []
    for x in heard:
        x = x[:end].copy()
        x[-f:] = (x[-f:]*fade).astype("i4") & ~255
        out.append(x)
    return out


def ledger(zones):
    """One row for each take of each pair. Zones are in the order of `takes`, with the three pairs together."""
    files = {m: directory(m)["files"] for m in MICS}
    used = takes(files[MICS[0]])
    check(len(zones) == 3*len(used), "zones and takes differ")
    with (ROOT/"provenance"/(ID+".tsv")).open("w", encoding="utf-8", newline="") as stream:
        table = csv.writer(stream, delimiter="\t", lineterminator="\n")
        table.writerow(["asset", "frame", "length", "shift", "source", "crc32", "bytes"])
        for i, z in enumerate(zones):
            name, place = used[i//3]
            mic = MICS[i % 3]
            check(z["layer"] == i % 3 and all(z.get(k) == v for k, v in place.items()), name)
            table.writerow([z["file"], z["start"], z["end"]-z["start"], 0, f"bitklavier/{archive(mic)}/{name}",
                            files[mic][name]["crc32"], files[mic][name]["bytes"]])


def presets():
    base = dict(model=0, close=.8, player=.42, room=.5, tone=.5, touch=.5, felt=0, age=0, tape=0, resonance=.5, sympathetic=.4,
                reverb=.05, width=.77, keyRelease=.3, damper=.6, pedal=.24, output=.79)
    return [dict(name=name, values=base | more) for name, more in [
        ("Steinway D", {}), ("D From the Bench", dict(close=.5, player=.8, room=.3)),
        ("D in the Hall", dict(close=.62, player=.3, room=.8, reverb=.12)),
        ("D Close and Dry", dict(player=0, room=0, reverb=0)),
        ("D Soft Evening", dict(felt=.3, tone=.42, touch=.6, room=.62, reverb=.16))]]


def write(zones):
    data = dict(id=ID, instrument="pianos", title="Steinway D", variant=0, version=1, reviewed=True,
                detail="A concert grand in a hall, heard by three pairs of microphones at once: at the lid, at the player’s head and in the audience.",
                credit=CREDIT, license="CC BY 4.0 · https://creativecommons.org/licenses/by/4.0/",
                source="https://bitklavier.com/the-bitklavier-grand/", presets=presets(), zones=zones)
    (ROOT/"packs"/(ID+".json")).write_bytes(encode(data))
    ledger(zones)


def make():
    import numpy as np
    import soundfile as sf
    out = ROOT/"recordings"/ID
    out.mkdir(parents=True, exist_ok=True)
    used = takes(directory(MICS[0])["files"])
    hard = []
    for name, place in used:
        if "trigger" not in place and place["loud"] == 127:
            hard.append(20*np.log10(np.sqrt(((read(MICS[0], name)[:12000]/2**31)**2).mean())))
    trim = round(-19.8-float(np.percentile(hard, 72)), 3)
    pad = np.zeros((GUARD, 2), "i4")
    zones, strips, at, number = [], [[], [], []], 0, 1

    def flush():
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(lambda i: sf.write(out/f"{ID}-{number:03}-{'abc'[i]}.flac", np.concatenate(strips[i]), RATE,
                                             subtype="PCM_24", format="FLAC", compression_level=0.5), range(3)))
    for name, place in used:
        heard = take(name)
        for i, x in enumerate(heard):
            strips[i] += [pad, x]
            zones.append(dict(place, layer=i, gain=trim, tracking=.93, start=at+GUARD, end=at+GUARD+len(x),
                              file=f"{ID}-{number:03}-{'abc'[i]}.flac"))
        at += GUARD+len(heard[0])
        if at*8 > TARGET:
            flush()
            strips, at, number = [[], [], []], 0, number+1
    if at:
        flush()
    write(zones)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["list", "fetch", "build", "ledger"])
    parser.add_argument("names", nargs="*", help="only these takes")
    args = parser.parse_args()
    HOME.mkdir(parents=True, exist_ok=True)
    if args.step == "list":
        for mic in MICS:
            (HOME/(mic+".json")).write_text(json.dumps(listing(mic), indent=1, sort_keys=True))
    elif args.step == "fetch":
        fetch(set(args.names))
    elif args.step == "build":
        make()
    else:
        ledger(json.loads((ROOT/"packs"/(ID+".json")).read_bytes())["zones"])


if __name__ == "__main__":
    main()
