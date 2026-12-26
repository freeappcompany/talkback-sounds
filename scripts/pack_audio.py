"""Produce sample-accurate local release material. No network or audio playback."""
from collections import defaultdict
import hashlib
from pathlib import Path
import tempfile
import math
import csv
import numpy as np
import soundfile as sf

from build import ROOT, encode, check, validate, SLUG

# Target decoded size, so auditioning one note never has to decode a whole library.
TARGET = 56 << 20
GUARD = 64
CC0 = "CC0 1.0 · https://creativecommons.org/publicdomain/zero/1.0/"
BY3 = "CC BY 3.0 · https://creativecommons.org/licenses/by/3.0/"
BY4 = "CC BY 4.0 · https://creativecommons.org/licenses/by/4.0/"


def preset(name, **values):
    check(0 < len(name) <= 24 and name.strip() == name, f"Check preset name {name}")
    return dict(name=name,values=values)


def groups(rows, raw):
    """Stop at a rate, channel or depth change. Pack neighbouring notes together."""
    sort = defaultdict(list)
    for row in rows:
        path = row["_path"]
        check(path.resolve().is_relative_to(raw.resolve()) and not path.is_symlink(), str(path))
        sort[path].append(row)
    bins = defaultdict(list)
    for path in sorted(sort,key=lambda p:(min(z["low"] for z in sort[p]),p.as_posix())):
        info = sf.info(path)
        key = info.samplerate,info.channels,info.subtype
        check(info.subtype in ("PCM_16","PCM_24") and info.channels in (1,2),str(path)+" "+str(key))
        bins[key].append((path,info.frames,sort[path]))
    for key in sorted(bins):
        total = 0
        part = []
        for record in bins[key]:
            cost = (record[1]+2*GUARD)*key[1]*4
            if part and total+cost > TARGET:
                yield key,part
                part,total = [],0
            part.append(record)
            total += cost
        if part: yield key,part


def write_part(target, name, key, part, raw, ledger, single):
    rate,channels,bits = key
    path = target/name
    zeros = np.zeros((0 if single else GUARD,channels),dtype="int32")
    expected = hashlib.sha256()
    with sf.SoundFile(path, "x", rate, channels, subtype=bits, format="FLAC", compression_level=0.5) as audio:
        length = 0
        def write(data):
            nonlocal length
            if len(data):
                audio.write(data)
                length += len(data)
                expected.update(data.tobytes())
        for source,frames,rows in part:
            samples,sr = sf.read(source,dtype="int32",always_2d=True)
            check(len(samples)==frames and sr==rate and samples.shape[1]==channels, str(source))
            # Some very quiet notes need more than the player's +24 dB trim.
            # Raise by an exact power of two only when every PCM bit survives.
            peak = int(np.abs(samples.astype(np.int64)).max())
            check(peak>0, f"Silent take {source}")
            step = 20*math.log10(2)
            shift = max(0,math.ceil((max(z.get("gain",0) for z in rows)-24)/step))
            if shift:
                check(peak<<shift < 2**31, str(source)+" gain out of range")
                samples <<= shift
            write(zeros)
            offset = length
            write(samples)
            write(zeros)
            with source.open("rb") as asset:
                digest = hashlib.file_digest(asset, "sha256").hexdigest()
            ledger.writerow([name,offset,frames,shift,source.relative_to(raw).as_posix(),digest])
            for z in rows:
                del z["_path"]
                z["file"] = name
                if shift:
                    z["gain"] = round(z.get("gain",0)-shift*step,3)
                if not single:
                    check(0 <= z.get("start",0) < z.get("end",frames) <= frames,str(source))
                    z["start"] = offset+z.get("start",0)
                    z["end"] = offset+z.get("end",frames)
                    if "loopStart" in z:
                        z["loopStart"] += offset
                        z["loopEnd"] += offset
                validate(z)
    # Independently decode the result, including inter-recording silence.
    got = hashlib.sha256()
    with sf.SoundFile(path) as audio:
        check(audio.frames==length and audio.samplerate==rate and audio.channels==channels, name)
        for block in audio.blocks(65536,dtype="int32",always_2d=True):
            got.update(block.tobytes())
    check(got.digest()==expected.digest(), "PCM round trip failed for "+name)
    return length*channels*4


class Author:
    def __init__(self, base, selected=()):
        self.raw = base/"raw"
        self.selected = set(selected)
        self.written = set()

    def wants(self, slug):
        return not self.selected or slug in self.selected

    def save(self, slug, kind, title, detail, variant, credit, license, source, presets, zones):
        if not self.wants(slug): return
        check(SLUG.fullmatch(slug) and slug not in self.written, slug)
        check(source.startswith("https://") and license in (CC0,BY3,BY4),slug)
        check(0<len(zones)<=16384,slug)
        single = kind in ("glass","reel")
        check(not single or len(zones)==1,slug)
        data = dict(id=slug,instrument=kind,title=title,detail=detail,variant=variant,version=1,
                    credit=credit,license=license,source=source,reviewed=True,
                    presets=presets,zones=[dict(z) for z in zones])
        destination = ROOT/"recordings"/slug
        evidence = ROOT/"provenance"/(slug+".tsv")
        manifest = ROOT/"packs"/(slug+".json")
        for d in (destination,evidence.parent,manifest.parent):
            check(not d.is_symlink(),str(d))
            d.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            scratch = Path(folder)
            cost = 0
            with (scratch/evidence.name).open("w",encoding="utf-8",newline="") as f:
                ledger = csv.writer(f,delimiter="\t",lineterminator="\n")
                ledger.writerow(["asset","frame","length","shift","source","sha256"])
                for i,(key,part) in enumerate(groups(data["zones"],self.raw)):
                    name = f"{slug}-{i+1:03}.flac"
                    cost += write_part(scratch,name,key,part,self.raw,ledger,single)
            check(cost <= 2_800_000_000, f"Split {slug} before using it on an 8 GB Mac")
            assets = sorted(scratch.glob("*.flac"))
            sounds = len(set(z["_path"] for z in zones))
            index = scratch/manifest.name
            index.write_bytes(encode(data))
            for asset in assets: asset.replace(destination/asset.name)
            (scratch/evidence.name).replace(evidence)
            index.replace(manifest)
            self.written.add(slug)
            print(slug, len(presets),"patches",sounds,"takes",len(zones),"zones",len(assets),"assets",
                  round(cost/2**20,1),"MiB decoded",flush=True)
