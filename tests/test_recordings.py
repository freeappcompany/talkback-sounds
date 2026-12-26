"""Regression checks that also run on a metadata-only checkout."""
import csv
import json
from pathlib import Path
import tempfile
import unittest

from scripts import audit, credits


def pack(*zones, instrument="pianos"):
    common = dict(file="take.flac", root=60, low=0, high=127, soft=1, loud=127)
    return dict(id="test", instrument=instrument, variant=0, zones=[{**common, **z} for z in zones])


class CreditTests(unittest.TestCase):
    def test_reviewed_packs_and_notices_match_the_checked_in_document(self):
        root = Path(__file__).resolve().parents[1]
        rows = [json.loads(p.read_bytes()) for p in (root / "packs").glob("*.json")]
        recorded = [p for p in rows if p["zones"]]
        sources = credits.reviewed(root, recorded)
        self.assertEqual(set(sources), {p["source"] for p in recorded})
        document = credits.markdown(recorded, sources)
        self.assertEqual(document, (root / credits.NAME).read_bytes())
        self.assertEqual(document, credits.markdown(list(reversed(recorded)), sources))
        text = document.decode()
        for pack in recorded:
            for part in (f'{pack["title"]} v{pack["version"]}', pack["credit"], pack["source"],
                         *pack["license"].split(" · ")):
                self.assertIn(part, text)
        choir = sources["https://github.com/thepok/epic-choir"]
        self.assertEqual(len([p for p in recorded if p["credit"] in choir["credits"]]), 5)
        self.assertEqual(text.count(choir["publication"]), 1)
        self.assertEqual(text.count(choir["credits"][0]), 1)
        self.assertIn(choir["publication"], (root / "CREDITS.md").read_text(encoding="utf-8"))

    def test_byline_review_catches_a_changed_licence_or_incomplete_credit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            address = "https://example.test/voices"
            terms = "CC BY 4.0 · https://creativecommons.org/licenses/by/4.0/"
            entry = dict(license=terms, byline="A singer")
            path = root / credits.BYLINES
            path.write_text(json.dumps({address:entry}))
            with self.assertRaisesRegex(ValueError, "changed licence"):
                credits.reviewed(root, [dict(source=address, license="CC0", credit="Someone else")])
            entry["publication"] = "Missing the licence and the source"
            path.write_text(json.dumps({address:entry}))
            with self.assertRaisesRegex(ValueError, "publication credit"):
                credits.reviewed(root, [])


class CoverageTests(unittest.TestCase):
    def test_velocity_gap_and_release_only(self):
        audit.coverage(pack({"loud": 64}, {"soft": 65}))
        with self.assertRaisesRegex(ValueError, "gap at key 21"):
            audit.coverage(pack({"loud": 63}, {"soft": 65}))
        with self.assertRaisesRegex(ValueError, "gap at key 60"):
            audit.coverage(pack({"high": 59}, {"low": 61}, {"trigger": 1}))

    def test_every_other_key_release_is_not_enough(self):
        good = pack({}, {"trigger": 1, "alternates": 2, "alternate": 0},
                        {"trigger": 1, "alternates": 2, "alternate": 1})
        audit.coverage(good)
        good["zones"].pop(1)
        with self.assertRaisesRegex(ValueError, "incomplete alternates"):
            audit.coverage(good)

    def test_mic_layers_keep_the_same_take_numbers(self):
        zones = [dict(layer=layer, alternate=take, alternates=2)
                 for layer in (0, 1, 2) for take in (0, 1)]
        audit.coverage(pack(*zones))
        with self.assertRaisesRegex(ValueError, "incomplete alternates"):
            audit.coverage(pack(*zones[:-1]))

    def test_both_organ_manuals_have_nine_registers(self):
        zones = [dict(model=manual, layer=stop) for manual in (0, 1) for stop in range(9)]
        audit.coverage(pack(*zones, instrument="tonewheel"))
        with self.assertRaisesRegex(ValueError, "missing register"):
            audit.coverage(pack(*zones[:-1], instrument="tonewheel"))

    def test_snare_style(self):
        zones = [dict(low=d["key"], high=d["key"], root=d["key"], articulation=style)
                 for d in audit.DRUMS for style in range(len(d["articulations"]))]
        audit.coverage(pack(*zones, instrument="drums"))
        no_stick = [z for z in zones if (z["root"], z["articulation"]) != (38, 2)]
        with self.assertRaisesRegex(ValueError, "gap at key 38"):
            audit.coverage(pack(*no_stick, instrument="drums"))

    def test_bad_flac_header(self):
        with tempfile.TemporaryDirectory() as folder:
            f = Path(folder)/"corrupt.flac"
            f.write_bytes(b"fLaC" + bytes(38))
            with self.assertRaises(ValueError):
                audit.flac(f)


class AuthoringTests(unittest.TestCase):
    def test_all_authored_maps_and_credits(self):
        # Even with no audio checkout, an incomplete or unattributed map fails.
        for p in (audit.ROOT/"packs").glob("*.json"):
            data = audit.read(p)
            if not data["zones"]:
                continue
            with self.subTest(pack=p.name):
                self.assertIs(data["reviewed"], True)
                self.assertIn("https://creativecommons.org/", data["license"])
                self.assertTrue(data["credit"] and data["source"].startswith("https://"))
                audit.coverage(data)
                with (audit.ROOT/"provenance"/(p.stem+".tsv")).open(encoding="utf-8") as ledger:
                    assets = {row["asset"] for row in csv.DictReader(ledger, delimiter="\t")}
                self.assertEqual(assets, {z["file"] for z in data["zones"]})

    def test_kit_16_has_three_independent_layers_per_pad(self):
        with (audit.ROOT/"provenance"/"kit-16.tsv").open(encoding="utf-8") as ledger:
            rows = list(csv.DictReader(ledger, delimiter="\t"))
        self.assertEqual([(int(r["pad"]), int(r["layer"])) for r in rows],
                         [(i, j) for i in range(1, 17) for j in (1, 2, 3)])
        self.assertEqual(len({r["originalSHA256"] for r in rows}), 48)
        self.assertEqual(len({r["file"] for r in rows}), 48)


if __name__ == "__main__":
    unittest.main()
