#!/usr/bin/env python3
"""Generate readable recording credits and the optional offline app snapshot."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
NAME = "ATTRIBUTION.md"
BYLINES = "recording-credits.json"


def reviewed(root, packs):
    """Match approved notices. Preserve the pack's own credit for other sources."""
    path = root / BYLINES
    if not path.exists():
        return {}
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a local {BYLINES}")
    sources = json.loads(path.read_bytes())
    for url, entry in sources.items():
        label = entry["byline"]
        if not label.strip() or len(label) > 90 or not label.isprintable():
            raise ValueError(f"Check the short byline for {url}")
        music = entry.get("publication")
        if music is not None and (not music.isprintable() or url not in music or
                                  any(part not in music for part in entry["license"].split(" · "))):
            raise ValueError(f"Check the publication credit and licence for {url}")
        selected = [p for p in packs if p.get("source") == url]
        if any(p["license"] != entry["license"] for p in selected):
            raise ValueError(f"Review the changed licence for {url}")
        entry["credits"] = sorted({p["credit"] for p in selected})
    return sources


def markdown(packs, sources):
    """One notice per creator, licence and source, with every affected pack."""
    groups = defaultdict(list)
    for p in packs:
        groups[p["credit"], p["license"], p["source"]].append(f'{p["title"]} v{p["version"]}')
    lines = ["# Talkback Studio recording credits", "",
             "Thank you to the musicians, recording engineers and sample makers whose work is heard in Talkback Studio. "
             "These credits cover the optional Sound Library recordings. The starter presets contain settings only. "
             "No endorsement by the creators is implied.", ""]
    publications = sorted({sources.get(url, {}).get("publication") for _, _, url in groups} - {None})
    if publications:
        lines.extend(["## Credit for published music", "",
                      "The choir publisher asks for this credit when the choir appears in a release. "
                      "In the app, open **Window › Sound Library**, find the choir and click its byline. "
                      "Choose **Copy choir credit**.", ""])
        for credit in publications:
            lines.extend(["> " + credit, ""])
    for license in sorted({key[1] for key in groups}):
        name, _, link = license.partition(" · ")
        lines.extend([f"## {name}", ""])
        if link:
            lines.extend([f"[{name} licence and terms]({link})", ""])
        for (credit, terms, source), names in sorted(groups.items()):
            if terms != license:
                continue
            byline = sources.get(source, {}).get("byline", "Recording source")
            lines.extend([f"### {', '.join(sorted(names))}", "", credit, "",
                          f"[{byline}]({source})", ""])
    return ("\n".join(lines).rstrip()+"\n").encode()


def sync(path, data, check):
    if path.is_symlink():
        raise ValueError(f"Unexpected link at {path}")
    if path.is_file() and path.read_bytes() == data:
        return
    if check:
        raise ValueError(f"Missing or stale {path}")
    path.write_bytes(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare only")
    parser.add_argument("--app", type=Path, help="also sync the adjacent Talkback Studio source checkout")
    args = parser.parse_args()
    rows = (json.loads(p.read_bytes()) for p in sorted((ROOT/"packs").glob("*.json")))
    packs = [p for p in rows if p["zones"]]
    sources = reviewed(ROOT, packs)
    if {p["source"] for p in packs} != set(sources):
        raise ValueError(f"Review all current recording bylines in {BYLINES}")
    document = markdown(packs, sources)
    sync(ROOT/NAME, document, args.check)
    if args.app:
        resources = args.app/"Sources"/"TalkbackStudio"/"Resources"
        if not resources.is_dir():
            raise ValueError("Choose the Talkback Studio checkout with --app")
        data = (json.dumps(sources, sort_keys=True, indent=2, ensure_ascii=False)+"\n").encode()
        sync(resources/BYLINES, data, args.check)
        sync(args.app/NAME, document, args.check)
    print(f"{len(packs)} recorded packs · {len(sources)} sources · {NAME}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as error:
        sys.exit(str(error))
