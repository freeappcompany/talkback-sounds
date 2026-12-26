#!/usr/bin/env python3
"""Verify the approved publisher snapshots and unpack just their sounds and documentation."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
import zipfile

from get_recordings import guarded

ARCHIVES = json.loads(Path(__file__).with_name("archives.json").read_text())
LIMIT = 384 * 1024**2
BUDGET = 14 * 1024**3


def digest(path):
    with path.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def acquire(root, name, offline):
    source = ARCHIVES[name]
    if not re.fullmatch(r"[a-f0-9]{64}", source["sha256"]):
        raise ValueError(f"{name} has no approved checksum")
    folder = root / "originals"
    folder.mkdir(exist_ok=True, parents=True)
    file = guarded(folder, name)
    if not file.exists() and not offline:
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            path = Path(temp)/name
            subprocess.run(["curl", "--proto", "=https", "--proto-redir", "=https",
                            "--fail", "--location", "--retry", "3", "--max-filesize", "3600000000",
                            "--output", str(path), source["url"]], check=True)
            if digest(path) != source["sha256"]:
                raise ValueError(f"New publisher revision for {name}. Review it first.")
            path.replace(file)
    elif digest(file) != source["sha256"]:
        raise ValueError(f"Unexpected contents of {file}")
    return file


def wanted(name):
    parts = Path(name).parts
    return (not any(p.startswith((".", "__MACOSX")) for p in parts)
            and not re.search(r"\b(demos?|loops?|grooves?|backing tracks?|songs?)\b", name, re.I)
            and (name.lower().endswith((".wav", ".flac", ".aiff", ".sfz", ".sfh", ".inc", ".txt", ".md"))
                 or Path(name).name.lower() in ("license", "copying", "licence", "readme")))


def unpack(file, root):
    root.mkdir(exist_ok=True, parents=True)
    key = file.name.split(".")[0]
    target = guarded(root, key)
    marker = ".source-sha256"
    expected = ARCHIVES[file.name]["sha256"]
    if target.exists():
        if (target/marker).read_text().strip() != expected:
            raise ValueError(f"Unexpected local folder {target}")
        print(key, "verified archive already unpacked", flush=True)
        return
    total = 0
    count = 0
    with tempfile.TemporaryDirectory(dir=root) as temp:
        dest = Path(temp)/key
        dest.mkdir()

        def save(path, data):
            nonlocal total, count
            out = guarded(dest, path.replace("\\", "/"))
            total += len(data)
            if len(data) > LIMIT or total > BUDGET:
                raise ValueError("Exceeded size limit")
            out.parent.mkdir(parents=True, exist_ok=True)
            with out.open("xb") as fp:
                fp.write(data)
            count += 1

        if file.suffix == ".7z":
            # Both FreePats archives are small. Stream each regular asset to stdout.
            names = subprocess.check_output(["bsdtar", "-tf", str(file)], text=True).splitlines()
            for name in names:
                if wanted(name):
                    save(name, subprocess.check_output(["bsdtar", "-xOf", str(file), "--", name]))
        elif file.suffix == ".zip":
            with zipfile.ZipFile(file) as z:
                for info in z.infolist():
                    if info.is_dir() or stat.S_ISLNK(info.external_attr >> 16) or not wanted(info.filename):
                        continue
                    if info.file_size > LIMIT:
                        raise ValueError(info.filename)
                    save(info.filename, z.read(info))
        elif file.name.endswith(".tar.gz"):
            with tarfile.open(file, "r|gz") as t:
                for entry in t:
                    if entry.isfile() and wanted(entry.name):
                        if entry.size > LIMIT:
                            raise ValueError(entry.name)
                        save(entry.name, t.extractfile(entry).read())
        if not count:
            raise ValueError(f"No sources in {file}")
        (dest/marker).write_text(expected+"\n")
        dest.rename(target)
    print(key, count, "files", total, "bytes", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--sources", type=Path, required=True)
    cli.add_argument("--offline", action="store_true", help="never contact a publisher")
    cli.add_argument("archives", nargs="*", help="file names from scripts/archives.json")
    args = cli.parse_args()
    base = args.sources.resolve()
    for name in args.archives or ARCHIVES:
        unpack(acquire(base, name, args.offline), base/"raw")
