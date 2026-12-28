#!/usr/bin/env python3
"""Build a flat, deterministic Sound Library release. No network or third-party modules."""
import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

if __package__:
    from . import credits
else:
    import credits

ROOT = Path(__file__).resolve().parents[1]
META = ("id", "instrument", "title", "detail", "variant", "version", "credit", "license")
KINDS = "electric pianos drums bass guitar chamber acoustic glass tonewheel tape strings clav reel kit".split()
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,95}")
MAX = 16 * 1024 * 1024
CONTROLS = json.loads((ROOT/"scripts"/"controls.json").read_text(encoding="utf-8"))
DRUMS = json.loads((ROOT/"scripts"/"drums.json").read_text(encoding="utf-8"))
ZONE_FIELDS = frozenset(("file root low high soft loud gain pan cents tracking untuned start end "
                         "crossfade model layer articulation alternate alternates trigger loopStart loopEnd string").split())


def unique(pairs):
    """Report a duplicate field instead of silently taking the last value."""
    result = {}
    for key, value in pairs:
        check(key not in result, f"duplicate field {key}")
        result[key] = value
    return result


def check(ok, message):
    if not ok:
        raise ValueError(message)


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()


def fingerprint(file):
    digest = hashlib.sha256()
    with file.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return dict(file=file.name, bytes=file.stat().st_size, sha256=digest.hexdigest())


def in_range(value, low, high, integer=True):
    return (type(value) is int or (not integer and type(value) is float)) and low <= value <= high


def validate(zone):
    check(isinstance(zone, dict) and set(zone) <= ZONE_FIELDS, "unknown recording field")
    for field in ("root", "low", "high"):
        check(in_range(zone[field], 0, 127), field)
    check(zone["low"] <= zone["high"], "key range")
    check(in_range(zone["soft"], 1, 127) and in_range(zone["loud"], zone["soft"], 127), "velocity range")
    for key, low, high in [
        ("start", 0, 10**9), ("end", zone.get("start", 0) + 2, 10**9),
        ("trigger", 0, 3), ("alternates", 1, 64), ("alternate", 0, zone.get("alternates", 1) - 1),
        ("model", 0, 126), ("layer", 0, 126), ("articulation", 0, 126), ("string", 0, 5), ("crossfade", 0, 10**9),
    ]:
        check(key not in zone or in_range(zone[key], low, high), key)
    for field, a, b in [("gain", -96, 24), ("pan", -1, 1), ("tracking", 0, 1), ("cents", -1200, 1200)]:
        check(field not in zone or in_range(zone[field], a, b, False), field)
    check("untuned" not in zone or type(zone["untuned"]) is bool, "untuned")
    if "loopStart" in zone or "loopEnd" in zone:
        check(in_range(zone["loopStart"], zone.get("start", 0), 10**9)
              and in_range(zone["loopEnd"], zone["loopStart"] + 8, zone.get("end", 10**9)), "loop")


def build_pack(path, stage, recordings):
    check(not path.is_symlink() and path.resolve().parent == (ROOT/"packs").absolute(), "no links")
    check(path.is_file() and path.stat().st_size <= MAX, "invalid source size")
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    check(isinstance(data, dict) and set(data) <= set(META) | {"presets", "zones", "source", "reviewed"},
          "unknown field in pack")
    row = {k: data[k] for k in META}
    slug, version = row["id"], row["version"]
    check(SLUG.fullmatch(slug) and path.stem == slug, "id must match file")
    check(row["instrument"] in KINDS, "unknown instrument")
    check(in_range(version, 1, 999999) and in_range(row["variant"], 0, 255), "version or variant")
    for k in ("title", "detail", "credit", "license"):
        check(isinstance(row[k], str) and row[k].strip() and len(row[k]) <= 1000 and row[k].isprintable(), k)
    if "source" in data:
        url = urlsplit(data["source"])
        check(data["source"].startswith("https://") and url.hostname and "@" not in url.netloc
              and len(data["source"]) < 2048 and data["source"].isprintable(), "source URL")
        row["source"] = data["source"]
    presets, zones = data["presets"], data["zones"]
    check(isinstance(presets, list) and isinstance(zones, list), "presets and zones must be arrays")
    check((presets or zones) and len(presets) <= 1024 and len(zones) <= 16384, "empty or oversized pack")
    names = set()
    for preset in presets:
        check(isinstance(preset, dict) and set(preset) == {"name", "values"}, "preset fields")
        name, values = preset["name"], preset["values"]
        check(name and name.strip() == name and name.isprintable() and len(name) <= 24 and name.casefold() not in names, "preset name")
        names.add(name.casefold())
        check(isinstance(values, dict) and 0 < len(values) <= 256, "preset values")
        for key, value in values.items():
            rule = CONTROLS[row["instrument"]].get(key)
            check(rule is not None, f"{name}: unknown control {key}")
            check(in_range(value, rule["min"], rule["max"], False)
                  and (not rule["integer"] or value == int(value)), f"{name}: invalid value for {key}")
    if zones:
        check(recordings, "recordings require a licence review and --with-recordings")
        check("source" in row and data.get("reviewed") is True, "missing source or review for recordings")
        check(row["instrument"] != "kit", "Kit 16 expansions contain kits only")
        check(row["instrument"] not in ("reel", "glass") or len(zones) == 1, "one recording per sampler")
    for zone in zones:
        validate(zone)
        if row["instrument"] == "drums":
            check(zone.get("trigger", 0) == 0 and zone.get("layer", 0) < 3,
                  "drums take an attack and a close, overhead or room microphone")
            check(any(zone["low"] <= p["key"] <= zone["high"]
                      and zone.get("model", 0) < len(p["models"])
                      and zone.get("articulation", 0) < len(p["articulations"])
                      for p in DRUMS),
                  f'{zone["file"]}: use the original key, model and stroke from scripts/drums.json')
    check(not zones or any(zone.get("trigger", 0) == 0 for zone in zones), "no attack zone")
    assets = []
    for name in sorted(set(z["file"] for z in zones)):
        check(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,95}\.(wav|aiff?|flac|caf)", name), "invalid audio file name")
        src = ROOT/"recordings"/slug/name
        check(not src.is_symlink() and src.resolve().parent == (ROOT/"recordings"/slug).absolute(), "no links")
        check(src.is_file() and 0 < src.stat().st_size <= 1024**3, name)
        dest = stage/name
        if dest.exists():
            check(fingerprint(src) == fingerprint(dest), "different files share a release name")
        else:
            shutil.copyfile(src, dest)
        assets.append(fingerprint(dest))
    index = stage/f"{slug}-v{version}.json"
    check(len(index.stem) <= 96, "pack id too long for version suffix")
    index.write_bytes(encode(dict(presets=presets, zones=zones)))
    check(index.stat().st_size <= MAX and len(assets) < 12000, "pack index too large")
    row["files"] = [fingerprint(index)] + assets
    return row, len(presets)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare generated assets with release/")
    parser.add_argument("--with-recordings", action="store_true", help="include manually approved recordings")
    args = parser.parse_args()
    output = ROOT/"release"
    check(not output.is_symlink(), "release/ must be a local directory")
    check(set(CONTROLS) == set(KINDS), "instrument controls are out of date")
    check(not (ROOT/"packs").is_symlink(), "packs/ must be a local directory")
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        stage = Path(folder)
        rows, n = [], 0
        for path in sorted((ROOT/"packs").glob("*.json")):
            try:
                row, count = build_pack(path, stage, args.with_recordings)
                rows.append(row)
                n += count
            except (KeyError, ValueError, TypeError, OSError, AttributeError) as err:
                raise ValueError(f"{path.name} — {err}") from err
        check(0 < len(rows) <= 2000, "missing or excessive packs")
        rows.sort(key=lambda p: (KINDS.index(p["instrument"]), p["variant"], p["id"]))
        recorded = [row for row in rows if len(row["files"]) > 1]
        if recorded:
            notices = credits.markdown(recorded, credits.reviewed(ROOT, recorded))
            (stage/credits.NAME).write_bytes(notices)
        index = stage/"catalog.json"
        index.write_bytes(encode(dict(schema=1, packs=rows)))
        check(index.stat().st_size <= MAX, "catalogue too large")
        files = sorted(stage.iterdir(), key=lambda p: p == index)
        if args.check:
            check(output.is_dir(), "run scripts/build.py first")
            for file in files:
                target = output/file.name
                check(target.is_file() and not target.is_symlink() and fingerprint(file) == fingerprint(target), f"stale release/{file.name}")
            check({f.name for f in files} == {f.name for f in output.iterdir() if f.name != ".DS_Store"},
                  "unexpected files in release/ — build into a fresh folder before publishing")
        else:
            output.mkdir(exist_ok=True)
            for file in files:
                target = output/file.name
                check(not target.is_symlink() and (not target.exists() or target.is_file()), f"invalid {target.name}")
            for file in files:
                file.replace(output/file.name)
        print(f"{len(rows)} packs · {n} presets · {len(files)} release files · {output/'catalog.json'}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
