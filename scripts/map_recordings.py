#!/usr/bin/env python3
"""Build the recording maps and FLAC strips from the verified local sources. No network."""
import argparse
from pathlib import Path
import bass_maps
import colour_maps
import drum_maps
import keyboard_maps
import orchestra_maps
from pack_audio import Author, ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources",type=Path,default=ROOT/"sources")
    parser.add_argument("packs",nargs="*",help="Optional recorded pack IDs to rebuild")
    args = parser.parse_args()
    author = Author(args.sources.resolve(),args.packs)
    for recipe in [keyboard_maps.pianos,keyboard_maps.salamander,keyboard_maps.electric,keyboard_maps.acoustic,
                   keyboard_maps.harpsichords,bass_maps.basses,colour_maps.tx,colour_maps.organs,
                   colour_maps.recorders,orchestra_maps.chamber,orchestra_maps.registers,orchestra_maps.tapes,
                   drum_maps.rusty,drum_maps.dry,drum_maps.snare_sets,drum_maps.virtuosity,
                   drum_maps.percussion,drum_maps.swirly]:
        recipe(author)
    missing = author.selected-author.written
    if missing:
        parser.error("Unknown recording packs: "+", ".join(sorted(missing)))
    print(len(author.written),"recorded packs mapped")


if __name__ == "__main__":
    main()
