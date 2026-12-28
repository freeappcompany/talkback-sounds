#!/usr/bin/env python3
"""Check the real catalogue, keyboard coverage, complete alternate groups and source ledgers offline."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import sys
if __package__:
    from .build import DRUMS, ROOT, check, unique, validate
else:
    from build import DRUMS, ROOT, check, unique, validate

ALL = (1<<127)-1
RANGE = {"pianos":(21,108),"bass":(28,67),"reel":(36,96),"glass":(24,96),
         "chamber":(24,96),"strings":(36,84),"tonewheel":(24,96),"clav":(29,88),
         "acoustic":(40,88),"guitar":(40,88),"tape":(43,77)}
# Decoded bytes. A Mac gives a pack a third of its memory, so this one needs 16 GB.
LIMIT = 2_800_000_000
LARGE = {"steinway-d": 5_000_000_000}
ELECTRIC = [(28,100),(33,96),(29,89),(21,108)]


def read(path):
    return json.loads(path.read_bytes(),object_pairs_hook=unique)


def coverage(data):
    kind,slug = data["instrument"],data["id"]
    takes = defaultdict(Counter)
    hits = defaultdict(int)
    for z in data["zones"]:
        validate(z)
        # Only the pianos have a pedal that is heard. A key that is let go is 1.
        check(kind=="pianos" or z.get("trigger",0)<2,f"{slug} has the noise of a pedal")
        group = tuple(z.get(c) for c in ("low","high","soft","loud","model","articulation","layer","string","trigger","alternates"))
        takes[group][z.get("alternate",0)] += 1
        if z.get("trigger",0)!=0 or z.get("alternate",0)!=0:
            continue
        band = (1<<z["loud"])-(1<<(z["soft"]-1))
        for key in range(z["low"],z["high"]+1):
            hits[key,z.get("model"),z.get("articulation"),z.get("layer")] |= band
    for group,counts in takes.items():
        check(set(counts)==set(range(group[-1] or 1)) and len(set(counts.values()))==1,
              f"{slug} incomplete alternates {group} {counts}")
    if kind=="drums":
        keys = {p["key"]:range(len(p["articulations"])) for p in DRUMS}
    else:
        low,high = ELECTRIC[data["variant"]] if kind=="electric" else RANGE[kind]
        styles = range(3) if kind in ("bass","acoustic","chamber") else ((0,2) if data["variant"] else (0,)) if kind=="guitar" else (None,)
        keys = {k:styles for k in range(low,high+1)}
    models = {"chamber":range(4),"tonewheel":range(2),"drums":range(3)}.get(kind,[data["variant"]])
    for key,styles in keys.items():
        for model in models:
            for style in styles:
                mask = 0
                expected = range(9) if kind=="tonewheel" else range(6) if kind=="strings" else ()
                layers = Counter()
                for (n,m,s,l),v in hits.items():
                    if n==key and m in (None,model) and s in (None,style):
                        mask |= v
                        layers[l] |= v
                check(mask==ALL,f"{slug} gap at key {key}, model {model}, articulation {style}")
                check(all(layers[l]==ALL for l in expected),f"{slug} missing register at {key}/{model}")


def flac(path):
    """The first STREAMINFO block describes the entire strip."""
    with path.open("rb") as f:
        header = f.read(42)
    check(len(header)==42 and header[:4]==b"fLaC" and header[4]&127==0 and header[5:8]==b"\0\0\x22",str(path))
    fields = int.from_bytes(header[18:26],"big")
    rate = fields >> 44
    channels = ((fields>>41)&7)+1
    frames = fields & ((1<<36)-1)
    check(8000<=rate<=192000 and channels<=2 and 2<=frames<=268435456,str(path))
    return frames,frames*channels*4


def provenance(data, raw, known):
    slug = data["id"]
    unique_files = {z["file"] for z in data["zones"]}
    real = ROOT/"recordings"/slug
    check(not real.is_symlink() and all(not f.is_symlink() for f in real.glob("*.flac")), f"{slug} link in recordings")
    check({f.name for f in real.glob("*.flac")}==unique_files, f"{slug} missing or stale FLAC")
    intervals = defaultdict(list)
    with (ROOT/"provenance"/(slug+".tsv")).open(encoding="utf-8",newline="") as stream:
        for record in csv.DictReader(stream,delimiter="\t"):
            f = record["asset"]
            offset = int(record["frame"])
            length = int(record["length"])
            # A take that was read in part has the checksum its archive gives for the whole file.
            hashed = "sha256" in record
            digest = record["sha256"] if hashed else record["crc32"]
            source = record["source"]
            check(f in unique_files and length>=2 and 0<=int(record["shift"])<30,f)
            check(bool(source) and "\\" not in source and not Path(source).is_absolute() and ".." not in Path(source).parts and re.fullmatch("[a-f0-9]{64}" if hashed else "[a-f0-9]{8}",digest),source)
            if source not in known and raw and hashed:
                path = raw/source
                check(path.resolve().is_relative_to(raw.resolve()) and not path.is_symlink(),source)
                with path.open("rb") as asset:
                    check(hashlib.file_digest(asset,"sha256").hexdigest()==digest,f"Source changed {source}")
            check(known.setdefault(source,digest)==digest,f"Source conflict {source}")
            intervals[f].append((offset,offset+length))
    memory = 0
    check(set(intervals)==unique_files,slug)
    for f,rows in intervals.items():
        length,size = flac(real/f)
        memory += size
        guard = 0 if data["instrument"] in ("reel","glass") else 64
        last = 0
        for i,(start,end) in enumerate(rows):
            # Silence before every take. The strips of pack_audio.py have it after each as well.
            check(start-last in ((guard,2*guard) if i else (guard,)),f"{f} guard missing")
            last = end
        check(length-last in (0,guard),f"{f} incomplete file")
    check(memory<=LARGE.get(slug,LIMIT),slug+" would exceed the memory of the Mac it is for")
    for z in data["zones"]:
        rows = intervals[z["file"]]
        start,end = z.get("start",0),z.get("end",rows[-1][1])
        check(any(a<=start<end<=b for a,b in rows),f"{slug} sample crosses into another take")
        check(z.get("crossfade",0)<=max(0,z.get("loopStart",0)-start),slug+" loop fade")
    return sum(map(len,intervals.values()))


def audit(sources=None):
    known = {}
    patches,ids,assets = set(),set(),set()
    recorded = zones = rows = count = 0
    for path in sorted((ROOT/"packs").glob("*.json")):
        data = read(path)
        slug,kind = data["id"],data["instrument"]
        check(path.stem==slug and slug not in ids,slug)
        ids.add(slug)
        for preset in data["presets"]:
            pair = (kind,preset["name"].casefold())
            check(pair not in patches,f"Duplicate patch {pair}")
            patches.add(pair)
        if not data["zones"]: continue
        check(data.get("reviewed") is True and data.get("source","").startswith("https://")
              and "https://creativecommons.org/" in data["license"],slug+" approval or credit missing")
        coverage(data)
        rows += provenance(data,sources/"raw" if sources else None,known)
        recorded += 1
        count += len(data["presets"])
        zones += len(data["zones"])
        assets.update(z["file"] for z in data["zones"])
    total = len(assets)+len(ids)+1+int(recorded > 0)  # catalogue and recording credits
    check(total<=1000,f"{total} assets exceed the planned release size")
    print(f"{recorded} recorded packs and {len(ids)-recorded} setting packs, {len(patches)} presets ({count} recorded)")
    print(f"{zones} zones, {rows} takes with {len(set(known.values()))} distinct source checksums, {len(assets)} FLAC assets")
    print(f"All key, velocity, stroke, alternate and register checks passed. {total} release files.")


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--sources",type=Path,help="Also verify every used raw recording against its original SHA-256")
    try:
        audit(cli.parse_args().sources)
    except (OSError,ValueError,KeyError) as e:
        sys.exit(str(e))
