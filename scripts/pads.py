#!/usr/bin/env python3
"""Prepare three CC0 strikes per Kit 16 pad. These travel with the session."""
import argparse
import csv
import hashlib
from pathlib import Path
import tempfile

import numpy as np
import soundfile as sf

from build import ROOT, check
from mapping import levels

# Kit.slots order, soft to loud. Keep the three original takes separate.
RUSTY = "rusty/Samples/"
PERC = "virtuosity/Samples/perc/close/"


def hits(pattern, numbers):
    return [pattern.format(i) for i in numbers]


PADS = [
    ("kick", hits(RUSTY+"kick_24/kick/kick/k_vl{}_rr1.flac", [5, 10, 14])),
    ("snare", hits(RUSTY+"snare_14/center/top/sn_center_vl{}_rr1.flac", [4, 7, 10])),
    ("clap", hits("snares/Samples/xtra_claps/clap_{}_rr1.flac", ["person2", "person1", "stack"])),
    ("rim", hits(RUSTY+"snare_14/sidestick/top/sn_ss_vl{}_rr1.flac", [2, 3, 4])),
    ("closed-hat", hits(RUSTY+"hihat_14/cl/cl/ht_cl_vl{}_rr1.flac", [2, 4, 6])),
    ("pedal-hat", hits(RUSTY+"hihat_14/chik/cl/ht_chik_vl{}_rr1.flac", [2, 4, 5])),
    ("open-hat", hits(RUSTY+"hihat_14/open/cl/ht_open_vl{}_rr1.flac", [2, 4, 6])),
    ("ride", hits(RUSTY+"ride_22/rd/cl/rd_vl{}_rr1.flac", [4, 7, 10])),
    ("tom-low", hits(RUSTY+"tom_18/center/cl/t18_vl{}_rr1.flac", [3, 6, 8])),
    ("tom-mid", hits(RUSTY+"tom_15/center/cl/t15_vl{}_rr1.flac", [3, 5, 7])),
    ("tom-high", hits(RUSTY+"tom_14/center/cl/t14_vl{}_rr1.flac", [2, 4, 6])),
    ("crash", hits(RUSTY+"crash_17/cr/cl/cr_vl{}_rr1.flac", [2, 4, 5])),
    ("shaker", hits(PERC+"shaker/LShaker_Shake1D_rr{}_Close.wav", [1, 4, 7])),
    ("tambourine", hits(PERC+"tambourine/Tamb1_Shake_rr{}_Close.wav", [1, 5, 9])),
    ("bongo", hits(PERC+"bongoh/BongoH_Hit1_v{}_rr1_Close.wav", [1, 2, 3])),
    ("cowbell", hits(PERC+"cowbell/Cowbell1_Normal_v{}_rr1_Close.wav", [1, 2, 3])),
]


def prepare(sources, verify):
    raw = (sources/"raw").resolve(strict=True)
    target = ROOT/"one-shots"
    ledger = ROOT/"provenance"/"kit-16.tsv"
    check(not target.is_symlink() and not ledger.parent.is_symlink(), "Invalid output folder")
    if not verify:
        target.mkdir(exist_ok=True)
        ledger.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT if not verify else None) as temp:
        stage = Path(temp)
        rows = []
        for i, (name, paths) in enumerate(PADS, 1):
            check(len(set(paths)) == 3, "Duplicate take")
            for j, path in enumerate(paths, 1):
                source = raw/path
                check(source.resolve().is_relative_to(raw) and not source.is_symlink(), path)
                data, rate = sf.read(source, dtype="float32", always_2d=True)
                peak, rms = levels(source)
                check(peak > .0001 and rms > 0 and np.isfinite(data).all(), path)
                # Retain the source attack, stereo image, pitch and full tail.
                # Match short-window level, with spare headroom for the pads.
                target_db = [-24, -21, -19][j-1]
                gain = min([.37, .53, .74][j-1]/peak, 10**(target_db/20)/rms)
                file = f"{i:02}-{name}-{j}.wav"
                dest = stage/file
                sf.write(dest, data*gain, rate, subtype="PCM_24")
                restored, fs = sf.read(dest, dtype="float32", always_2d=True)
                check(fs == rate and restored.shape == data.shape and np.max(np.abs(restored-data*gain)) < 2e-7, file)
                rows.append([i, j, file, hashlib.sha256(dest.read_bytes()).hexdigest(),
                             f"{gain:.8f}", path, hashlib.sha256(source.read_bytes()).hexdigest()])
        check(len(rows) == 48, "Missing Kit 16 pad")
        with (stage/ledger.name).open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, delimiter="\t", lineterminator="\n")
            writer.writerow(["pad", "layer", "file", "sha256", "linearGain", "source", "originalSHA256"])
            writer.writerows(rows)
        for file in sorted(stage.iterdir()):
            out = ledger if file.name == ledger.name else target/file.name
            check(not out.is_symlink(), str(out))
            if verify:
                check(file.read_bytes() == out.read_bytes(), f"Stale {out.name}")
            else:
                file.replace(out)
        print("Kit 16 · 16 pads · 48 CC0 strikes · verified" if verify else "Prepared 48 Kit 16 strikes")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--sources", type=Path, required=True)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    prepare(args.sources, args.check)
