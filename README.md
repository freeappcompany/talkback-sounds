# Talkback Sounds

The optional Sound Library for Talkback Studio. The catalogue has 121 packs and 386 presets. The 85 sampled packs hold 278 presets built from 20,528 distinct source recordings. The remaining 36 packs supply 108 presets for the built-in instruments. The complete download is 7.72 GB. The catalogue, 121 indices, 680 FLAC files and [recording credits](ATTRIBUTION.md) make up 803 release assets.

## Play the library

If Talkback Studio asks you about sounds on first launch, click **Download in Background** for everything or **Choose Packs…** to pick a few. Want the recordings on another drive? Click **Choose Folder…** before you start.

If you clicked **Later**, open **Window › Sound Library** any time. You can also click **Get sounds** in an instrument or **Get recordings** in Studio Drums and Drum Trigger. If a session is missing a pack, click the warning in the instrument to get just that pack.

Open **Downloads** in the library to see what’s left. You can close the library and keep working. If you quit Talkback Studio, open **Downloads** again and click **Resume all**. To move installed packs, go to **Settings › Storage**.

If you’ve already picked another catalogue, click the drive at the bottom left of the library, then **Source…** and **Talkback Sounds**. On older builds, paste this address into **Source…** and click **Use catalogue**.

```text
https://github.com/freeappcompany/talkback-sounds/releases/download/v1.2.0/catalog.json
```

[Browse the v1.2.0 release](https://github.com/freeappcompany/talkback-sounds/releases/tag/v1.2.0) for individual files. The app checks each download and keeps installed sounds available offline. Click the byline on a recorded pack to see its creators, original source, changes and licence.

## Giving credit

Read the [pack-by-pack credits](ATTRIBUTION.md) or the [source notes and demo credits](CREDITS.md). In the app, choose **Credits** beside Search to see the notices for the current view. For the packs used on your tracks, select the session name under **Current session**, then choose **Credits › Copy credits**. Identical notices appear once. Check imported audio separately. **Copy choir credit** provides the requested line for music that uses the VocalSet vowels.

## What’s in the library

| Instrument | Recorded packs | Preset-only packs | Presets |
| --- | ---: | ---: | ---: |
| Pianos | 10 | 4 | 47 |
| Electric Keys | 7 | 4 | 33 |
| Tonewheel | 3 | 2 | 18 |
| Studio Bass | 3 | 3 | 19 |
| Studio Guitar | 3 | — | 3 |
| Acoustic | 4 | 2 | 14 |
| String Machine | 3 | 2 | 18 |
| Tape Orchestra | 9 | 3 | 36 |
| Chamber | 12 | 3 | 54 |
| Clav | 6 | 2 | 24 |
| Reel | 6 | 2 | 24 |
| Glass | 6 | 4 | 30 |
| Studio Drums | 13 | 3 | 60 |
| Kit 16 | — | 2 | 6 |
| **Total** | **85** | **36** | **386** |

Pianos plays recordings only. Each of its four pianos has a pack of its own and is silent without it.

| Piano | Pack | Download |
| --- | --- | ---: |
| Studio Grand | Steinway D | 1.47 GB |
| Midnight Grand | Salamander C5 | 723 MB |
| The Upright | Meta Upright | 481 MB |
| Old Town | Knight Upright | 166 MB |

Steinway D takes 4.6 GB of memory and needs a Mac with 16 GB.

Electric Keys, Acoustic, Studio Bass and Studio Guitar play recordings only as well.

| Instrument | Model | Pack | Download |
| --- | --- | --- | ---: |
| Studio Guitar | Onyx | Emilyguitar | 48 MB |
| Studio Guitar | Seafoam | Green Guitar | 159 MB |
| Studio Guitar | Club | Black Guitar | 96 MB |
| Acoustic | Steel | Meta Steel | 259 MB |
| Acoustic | Nylon | Meta Nylon | 173 MB |

Studio Drums and Drum Trigger share their recordings. Kit 16 uses the session's own audio files. The optional **Room and Hands** kit is a separate local export. Running `scripts/pads.py` creates it in `one-shots/`. Group the files by their two-digit pad number and drop all three takes for a pad together, softest first. Their final digits 1, 2 and 3 indicate velocity order. `provenance/kit-16.tsv` lists the 48 files and the original source of each. These local WAVs are separate from the 121 catalogue packs.

The original authoring checkout also contains `sessions/Recorded Instruments/Recorded Instruments.talkback`. Open it in Talkback Studio to try all 12 recorded instruments, Drum Trigger and the Room and Hands kit. It starts with no notes or clips. The 48 pad samples travel with this session. The other tracks refer to installed sounds. The session and its credits stay local and are outside the download catalogue.

## Check the prepared library

From a fresh checkout, run these checks with the Python standard library.

```sh
python3 -B -m unittest discover -s tests
python3 -B scripts/credits.py --check
```

After rebuilding the recordings and release, run the audio and packaging checks. The development app looks for `talkback-sounds/release/catalog.json` in the neighbouring checkout. You can also choose this file in **Sound storage › Source…**.

```sh
python3 -B scripts/audit.py
python3 -B scripts/build.py --with-recordings --check
```

A portable app includes a snapshot of the original preset packs. Select **Sound storage › Source › Starter packs** to use those offline. In the app checkout, `python3 Scripts/starter-sounds.py --check` compares that snapshot with the adjacent release. Run it without `--check` to refresh the snapshot. It accepts original Talkback Studio settings only and excludes all recordings.

## Rebuild the recorded banks

The recording recipes run separately from the macOS app. Use Python 3.11 or newer with the versions in `scripts/requirements-author.txt`. The FreePats extraction step uses `bsdtar` with 7z support, available on the authoring Mac. The optional authoring environment and downloaded recordings stay local.

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r scripts/requirements-author.txt
.venv/bin/python scripts/get_archives.py --sources sources --offline
.venv/bin/python scripts/get_recordings.py --sources sources --offline
.venv/bin/python scripts/map_recordings.py --sources sources
.venv/bin/python scripts/meta_upright.py
.venv/bin/python scripts/meta_guitars.py
.venv/bin/python scripts/electric_guitars.py
.venv/bin/python scripts/steinway.py list
.venv/bin/python scripts/steinway.py fetch
.venv/bin/python scripts/steinway.py build
.venv/bin/python scripts/pads.py --sources sources
.venv/bin/python scripts/pads.py --sources sources --check
.venv/bin/python scripts/credits.py
.venv/bin/python scripts/audit.py --sources sources
.venv/bin/python scripts/build.py --with-recordings
.venv/bin/python scripts/build.py --with-recordings --check
```

On a fresh checkout, review [the source list](CREDITS.md) and omit `--offline` on the two retrieval commands for the first run. They fetch only the approved snapshots. `scripts/archives.json` fixes each archive by SHA-256. `scripts/get_recordings.py` pins five Git trees and verifies the selected individual files. If a match fails, keep the current local copy and review the publisher's new revision before updating any expected hashes.

`scripts/meta_upright.py` names the file it needs. It takes key and pedal noises from Upright Y and Knight Upright, so map those first. `scripts/meta_guitars.py` and `scripts/electric_guitars.py` name theirs too. `scripts/steinway.py` goes to archive.org for `list` and `fetch`, and the 2.6 GB it gets can take an hour.

The cache uses `sources/originals` for archives, `sources/meta` for source metadata and `sources/raw` for individual takes. A complete cache occupies about 19 GB. Allow another 7 GB each for the authored recordings, release, installer destination and temporary copies during verification. The local sound library can be used without the original source cache.

To rebuild just a few packs, add their IDs to the mapping command, for example `.venv/bin/python scripts/map_recordings.py --sources sources upright-y reel-bowed`. Each pack gets a `provenance/<id>.tsv` ledger. It ties each range of frames in a FLAC file to the input path and original digest. See [Recording credits](CREDITS.md) for what changed.

`scripts/audit.py` validates complete key and velocity coverage, alternate takes, drum strokes, layered registers, loop bounds, file boundaries and the unpacked memory estimate. Pass `--sources sources` to compare each used original with its SHA-256 entry as well. The app performs a second check when it installs a pack.

## Preparing a release

Pack metadata is the source of each full credit, licence and URL. Review the short maker names and any wording for published music in `recording-credits.json` when a source changes. Run `python3 scripts/credits.py --app ../opentools` to update both copies of `ATTRIBUTION.md` and the app’s offline bylines. Add `--check` to verify them. Omit `--app` when working in this checkout alone. These steps use the checked-in metadata and need no recordings or network.

Keep `packs/`, `scripts/`, `tests/`, `provenance/`, `recording-credits.json` and the documentation in git. The ignored `release/` directory is generated and contains one flat set of assets. Run the check after building. Resolve any stale files before publishing. The builder includes `ATTRIBUTION.md` alongside `catalog.json` when a release contains recordings. Keep them together. The builder never contacts a server.

Upload the contents of one verified `release/` folder as assets of the same GitHub release. The catalogue address should end with `/releases/download/<tag>/catalog.json`. To try another release, open Sound storage, click **Source…**, paste its full HTTPS address and click **Use Address**. The app ships with a copy of the default catalogue for offline browsing. Update the tag and bundled catalogue together when changing that default. Do not mix files from different builds or replace a published tag. A pack ID stays the same when its contents change. Increase its integer version and publish a new release. When using a tagged catalogue address, select the new tag in Sound storage to see its updates. No owner, repository name, tag, access token or remote is required to develop locally.

## Authoring

Copy a source file in `packs/`. Keep its file stem equal to the id, a lowercase slug with digits and dashes. The instrument is the app's key. Variant chooses the artwork and the model to audition in the library. Each preset has a unique name up to 24 characters and a dictionary of panel settings. Melodic controls run from zero to one, with zero-based integers for selectors and steps. Drum and Kit 16 controls can use other units. Leave out settings that should follow the instrument default. Audition each patch before distribution.

The instrument control reference is in `scripts/controls.json`. It includes the minimum, maximum, whole-number requirement and available choice labels for each instrument parameter. The builder checks these before changing any output.

A pack with audio additionally needs the maker's credit, the exact licence, a permanent HTTPS source URL and `"reviewed": true`. Review the original terms for the individual files, redistribution, editing and attribution. Keep the licence evidence, release number, checksums and any required attribution with the source review. Use only material approved for this use. The marker records the review and cannot determine the rights itself.

Put approved files in `recordings/<id>/`. Their names must be lowercase slugs, unique across the release, with a wav, aif, aiff, flac or caf extension. Use mono or stereo recordings, up to 1 GiB per asset. The builder requires `--with-recordings` for both build and check when any zones are present. Never add the recordings or generated release files to git. Kit 16 expansions contain kits only. Its individual pads already take session samples.

Each element of `zones` maps one recording. The example below describes middle C with a soft layer.

```json
{
  "file": "grand-c4-p.wav",
  "root": 60,
  "low": 59,
  "high": 61,
  "soft": 1,
  "loud": 64,
  "layer": 0,
  "gain": -2
}
```

Keys and velocities are inclusive MIDI ranges. Optional values are gain in dB, pan from −1 to 1, cents, tracking from 0 to 1, untuned, start, end, loopStart, loopEnd and crossfade in frames. Ends are exclusive. Model, layer and articulation are optional zero-based selectors. Trigger 0 is attack, 1 release, 2 pedal down and 3 pedal up. For round robins set alternates to the take count and alternate to its zero-based index. Give related microphones the same take number and aligned start points. Map the full playing range that should sound. Reel and Glass use a single source. Studio Drums and Drum Trigger share the drum mappings.

## Mapping a recorded kit

Use `scripts/drums.json` for the key, stroke and model of every drum. The kit and the trigger use the same assignments. The key in a zone stays the same when the player changes the pad mapping. Use the original key for `root`, `low` and `high` on a one-key drum. The secondary keys in the table select different strokes of that piece.

For example, the side stick is usually played on 37. Its recording belongs to snare key 38 with `articulation` 2. A rim uses 1 and the centre uses 0. An open hat uses key 42 and articulation 1. Leave out `model` if a recording works with all three variants of the piece. Drum recordings use an attack trigger.

| Layer | Studio Drums and Trigger | Pianos | Chamber |
| --- | --- | --- | --- |
| 0 | Close | Close | Close |
| 1 | Overhead | Player | Main |
| 2 | Room | Room | Hall |

Keep microphone recordings aligned and give every microphone in a take the same velocity and round-robin settings. A drum recording without a layer uses the kit’s room processing. `Studio Bass` and `Clav` use 0 for the neck pickup and 1 for the bridge. String Machine uses 0 through 5 for violin, viola, cello, bass, horn and trumpet. Tonewheel uses 0 through 8 for drawbars with model 0 for the upper manual and 1 for the lower.

The Mac decodes a pack when it is first needed by a track. Allow four bytes per frame per channel. Per pack, keep the total below 8 GiB and one third of the target Mac’s RAM. Split larger libraries into playable parts. Each source should have one or two channels, 8–384 kHz and at least two frames.

To refresh both reference files from the app checkout, run `Scripts/sound-pack-controls.sh ../talkback-sounds/scripts/controls.json ../talkback-sounds/scripts/drums.json`.

## Format

The app accepts catalogue schema 1. Each row describes the instrument, variant, title, detail, revision, credit and licence, followed by a list of assets with byte counts and SHA-256 digests. The first asset holds the presets and zones. All others are recordings next to the index. Talkback Studio checks the delivered bytes, decodes all recordings and validates their zone and loop boundaries before replacing an installation. The Python builder checks packaging and metadata. Try the release in a separate library folder on a Mac before publishing. Only use catalogues from a source you trust. A digest supplied by a catalogue detects delivery errors and cannot authenticate the publisher.
