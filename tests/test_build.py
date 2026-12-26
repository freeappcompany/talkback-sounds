"""Run from the root with python3 -m unittest discover -s tests."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import build


class BuilderTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        replacement = patch.object(build, "ROOT", self.root)
        replacement.start()
        self.addCleanup(replacement.stop)
        (self.root / "packs").mkdir()
        self.path = self.root / "packs" / "test.json"
        self.out = self.root / "release"
        self.source = dict(
            id="test", instrument="pianos", variant=0, version=1, title="Test", detail="Fixture",
            credit="Studio", license="Test only", zones=[],
            presets=[dict(name="Grand", values={"model": 0})],
        )

    def save(self):
        self.path.write_text(json.dumps(self.source), encoding="utf-8")

    def build(self, *args):
        with patch("sys.argv", ["build.py", *args]), contextlib.redirect_stdout(io.StringIO()):
            build.main()

    def recording(self):
        self.source.update(source="https://example.test/credits", reviewed=True)
        self.source["zones"] = [dict(file="key.wav", root=60, low=0, high=127, soft=1, loud=127)]
        path = self.root / "recordings" / "test" / "key.wav"
        path.parent.mkdir(parents=True)
        # Packaging checks the bytes. The app checks decodability during installation.
        path.write_bytes(b"fixture payload")
        return path

    def test_build_and_check_are_reproducible(self):
        self.save()
        self.build()
        self.assertFalse((self.out / "ATTRIBUTION.md").exists())
        original = (self.out / "catalog.json").read_bytes()
        self.build()
        self.build("--check")
        self.assertEqual(original, (self.out / "catalog.json").read_bytes())
        row = json.loads(original)["packs"][0]
        self.assertEqual(row["files"][0]["file"], "test-v1.json")
        payload = (self.out / row["files"][0]["file"]).read_bytes()
        self.assertEqual(row["files"][0]["sha256"], hashlib.sha256(payload).hexdigest())
        self.assertEqual(json.loads(payload)["presets"], self.source["presets"])

    def test_stale_release(self):
        self.save()
        self.build()
        extra = self.out / "old.json"
        extra.write_bytes(b"x")
        with self.assertRaisesRegex(ValueError, "unexpected files"):
            self.build("--check")
        extra.unlink()
        (self.out / "test-v1.json").write_bytes(b"wrong index")
        with self.assertRaisesRegex(ValueError, "stale"):
            self.build("--check")

    def test_uses_the_app_control_ranges(self):
        for bad in [{"model": 0.5}, {"model": -1}, {"model": 4}, {"model": True}, {"wrong": 0.5}]:
            self.source["presets"][0]["values"] = bad
            self.save()
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.build()
        self.assertFalse(self.out.exists())

    def test_duplicate_or_unknown_fields(self):
        self.save()
        self.path.write_text(self.path.read_text().replace('{"id":', '{"id":"other","id":'))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.build()
        self.source["unexpected"] = True
        self.save()
        with self.assertRaisesRegex(ValueError, "unknown field"):
            self.build()

    def test_requires_an_explicit_recording_review(self):
        self.recording()
        self.save()
        with self.assertRaisesRegex(ValueError, "with-recordings"):
            self.build()
        self.source["reviewed"] = False
        self.save()
        with self.assertRaisesRegex(ValueError, "review"):
            self.build("--with-recordings")
        self.source.update(reviewed=True, source="http://example.test/credit")
        self.save()
        with self.assertRaisesRegex(ValueError, "URL"):
            self.build("--with-recordings")
        self.assertFalse(self.out.exists())

    def test_shared_recording_hashed_once_for_multiple_zones(self):
        src = self.recording()
        z = self.source["zones"][0]
        self.source["zones"] = [dict(z, loud=55), dict(z, soft=56)]
        self.save()
        self.build("--with-recordings")
        self.build("--check", "--with-recordings")
        files = json.loads((self.out / "catalog.json").read_bytes())["packs"][0]["files"]
        self.assertEqual([x["file"] for x in files], ["test-v1.json", "key.wav"])
        self.assertEqual(files[1], build.fingerprint(src))
        self.assertEqual((self.out / "key.wav").read_bytes(), src.read_bytes())

    def test_recorded_release_keeps_credits_and_checks_stale_notices(self):
        self.recording()
        self.source.update(credit="Sound maker, edited by Studio", license="CC0 1.0 · https://creativecommons.org/publicdomain/zero/1.0/")
        self.save()
        self.build("--with-recordings")
        sheet = self.out / "ATTRIBUTION.md"
        text = sheet.read_text(encoding="utf-8")
        for item in ["Test v1", self.source["credit"], self.source["source"], "CC0 1.0",
                     "https://creativecommons.org/publicdomain/zero/1.0/"]:
            self.assertIn(item, text)
        self.assertNotIn("choir", text)
        sheet.write_text("stale", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "stale release/ATTRIBUTION"):
            self.build("--check", "--with-recordings")
        sheet.unlink()
        with self.assertRaisesRegex(ValueError, "stale release/ATTRIBUTION"):
            self.build("--check", "--with-recordings")

    def test_recorded_drums_use_original_piece_and_stroke(self):
        self.recording()
        self.source.update(instrument="drums", presets=[])
        zone = dict(self.source["zones"][0], root=38, low=38, high=38, model=1, articulation=2, layer=2)
        self.source["zones"] = [zone]
        self.save()
        self.build("--with-recordings")
        self.build("--check", "--with-recordings")
        for bad in [{"model": 3}, {"articulation": 3}, {"layer": 3}, {"trigger": 1},
                    {"low": 37, "high": 37}, {"low": 36, "high": 36}]:
            self.source["zones"] = [dict(zone, **bad)]
            self.save()
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.build("--with-recordings")
        # A remapped floor tom keeps the same recording and mic controls.
        self.assertEqual(len(build.DRUMS), 10)
        self.assertEqual({row["key"] for row in build.DRUMS}, {36, 38, 42, 45, 47, 49, 50, 51, 55, 57})

    def test_bad_zone_or_single_source(self):
        self.recording()
        z = self.source["zones"][0]
        for bad in [{"trigger": 2}, {"low": 128}, {"soft": 0}, {"start": 10, "end": 11},
                    {"loopStart": 100, "loopEnd": 104}, {"alternate": 2, "alternates": 2},
                    {"file": "../key.wav"}, {"unknown": 10}]:
            self.source["zones"] = [dict(z, **bad)]
            self.save()
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.build("--with-recordings")
        for instrument in ("glass", "reel", "kit"):
            self.source.update(instrument=instrument, zones=[z, z], presets=[])
            self.save()
            with self.assertRaises(ValueError):
                self.build("--with-recordings")

    def test_no_links_in_sources_or_release(self):
        src = self.recording()
        self.save()
        self.build("--with-recordings")
        target = self.out / "key.wav"
        target.unlink()
        target.symlink_to(src)
        for args in [[], ["--check"]]:
            with self.assertRaises(ValueError):
                self.build("--with-recordings", *args)
        target.unlink()
        other = self.root / "loose.wav"
        src.rename(other)
        src.symlink_to(other)
        with self.assertRaisesRegex(ValueError, "no links"):
            self.build("--with-recordings")
        self.assertEqual(other.read_bytes(), b"fixture payload")

    def test_bad_metadata_keeps_the_release(self):
        self.save()
        self.build()
        old = (self.out / "catalog.json").read_bytes()
        self.source.update(id="other", version=2)
        self.save()
        with self.assertRaisesRegex(ValueError, "match file"):
            self.build()
        self.assertEqual(old, (self.out / "catalog.json").read_bytes())
        self.assertFalse((self.out / "test-v2.json").exists())
