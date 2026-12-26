"""All material is generated locally. No network, pretrained weights or third-party articles."""

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "yuxuan-paperlens" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import common  # noqa: E402
import demo  # noqa: E402
import experiment  # noqa: E402
import packet  # noqa: E402
import paperlens  # noqa: E402
import ridge  # noqa: E402
import sources  # noqa: E402
import tables  # noqa: E402


class Workflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.home = Path(cls.temp.name)
        cls.data, cls.plan = demo.create(cls.home / "case")
        cls.out = cls.home / "pack"
        cls.case = paperlens.audit(cls.data, cls.out, cls.plan)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_inventory(self):
        self.assertEqual(len(self.case.manifest), 11)
        self.assertFalse(self.case.notes)
        self.assertEqual(packet.verify(self.out, self.data)[1], 11)

    def test_vector_positive_and_negative(self):
        a = common.read(self.out / "vectors/panel-001.json")
        b = common.read(self.out / "vectors/panel-002.json")
        self.assertEqual(a["additive"]["declared_bad_points"], 0)
        self.assertEqual(b["additive"]["declared_bad_points"], 24)
        self.assertAlmostEqual(b["additive"]["scale"], 0.03, places=5)
        self.assertLess(b["additive"]["holdout_max"], 2e-5)
        self.assertGreater(b["multiplicative"]["holdout_max"], 2e-5)
        self.assertEqual(sum(p["stage"] == "holdout" for p in b["points"]), 8)

    def test_rank_reversal_and_placebo(self):
        r = common.read(self.out / "replay/pairs-001.json")
        self.assertEqual(len(r["paired"]), 128)
        self.assertEqual(r["conditions"]["shown"]["positive"], 32)
        self.assertEqual(r["conditions"]["equal"]["negative"], 32)
        self.assertEqual(r["conditions"]["swapped"]["negative"], 32)
        self.assertEqual(r["conditions"]["placebo"]["zero"], 32)
        self.assertGreater(r["contrast"]["difference"]["seed_bootstrap_95"][0], 0)

    def test_crop_flip_and_nonmatch(self):
        images = common.read(self.out / "images.json")
        self.assertEqual(len(images["matches"]), 1)
        hit = images["matches"][0]
        self.assertEqual({hit["source"], hit["target"]}, {"panel-a.png", "panel-b.png"})
        self.assertTrue(hit["horizontal_flip_before_fit"])
        self.assertLess(hit["median_error_px"], 1.0)
        self.assertGreater(hit["r_mapped_gray"], 0.94)
        self.assertGreater((self.out / hit["overlay"]).stat().st_size, 1000)

    def test_workbook_and_dependent_matches(self):
        r = common.read(self.out / "tables.json")
        wb = r["workbooks"]["data.xlsx"]
        self.assertEqual(wb["tabs"][0]["formula_count"], 18)
        self.assertEqual(wb["tabs"][0]["no_cache"], 18)
        self.assertTrue(wb["tabs"][0]["style_switches_first_200"])
        self.assertEqual(wb["tabs"][1]["visibility"], "hidden")
        self.assertEqual(len(r["groups_zero_based"]), 1)
        self.assertEqual(len(r["hits"]), 3)
        self.assertEqual(r["hits"][0]["seed"], 1234)
        self.assertNotIn("!E2", json.dumps(r["hits"]))

    def test_source_code_and_splits(self):
        r = common.read(self.out / "splits/intersections-001.json")
        self.assertEqual(r["overlap_count"], 1)
        self.assertEqual(r["overlap_locations"][0]["rows"], {"train": [3], "test": [4]})
        self.assertIn("selection", str(common.read(self.out / "code.json")))
        self.assertIn("same noise", (self.out / "versions/change-001.txt").read_text(encoding="utf-8"))

    def test_archive_omits_inputs(self):
        zpath = self.home / "case.zip"
        fingerprint = packet.bundle(self.out, zpath)
        self.assertEqual(common.digest(zpath), fingerprint)
        with ZipFile(zpath) as z:
            self.assertNotIn("evidence/figure.pdf", z.namelist())
            self.assertTrue(all(n.startswith("evidence/") for n in z.namelist()))
            self.assertFalse(any(n.endswith(".py") for n in z.namelist()))
        with self.assertRaises(ValueError):
            packet.bundle(self.out, zpath)

    def test_no_overwrite(self):
        with self.assertRaises(ValueError):
            paperlens.audit(self.data, self.out)
        with self.assertRaises(ValueError):
            paperlens.audit(self.data, self.data / "nested")

    def test_unknown_plan_item(self):
        with self.assertRaises(ValueError):
            paperlens.plan_check({"versions": [{"a": "one", "b": "two", "quiet": True}]})

    def test_external_review_binding(self):
        decision = common.read(self.out / "review-template.json")
        decision.update(
            summary="tests",
            items={
                "E004": {
                    "status": "conditional",
                    "basis": "p.1 B",
                    "countertest": "checked third tick",
                    "limit": "plot only",
                }
            },
        )
        path = self.home / "review"
        paperlens.audit(self.data, path, self.plan, decision)
        self.assertIn("checked third tick", (path / "index.html").read_text(encoding="utf-8"))


class LocalCases(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.data = self.home / "data"
        self.data.mkdir()
        self.out = self.home / "audit"
        self.src = self.data / "note.md"
        self.src.write_text("See https://doi.org/10.1234/abc <script>throw 3</script>", encoding="utf-8")

    def test_html_and_static_code(self):
        (self.data / "probe.py").write_text('raise SystemExit("Never execute this")', encoding="utf-8")
        case = paperlens.audit(self.data, self.out, {"title": "<script>alert(1)</script>"})
        self.assertEqual(case.stats["source_anchors"], 1)
        doc = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertIn("&lt;script&gt;", doc)
        self.assertNotIn("<script>", doc)

    def test_missing_and_changed_inputs(self):
        paperlens.audit(self.data, self.out)
        self.src.write_text("changed", encoding="utf-8")
        with self.assertRaises(ValueError):
            packet.verify(self.out, self.data)
        self.src.unlink()
        with self.assertRaises(ValueError):
            packet.verify(self.out, self.data)

    def test_tamper_and_extra(self):
        paperlens.audit(self.data, self.out)
        extra = self.out / "extra.log"
        extra.write_text("more", encoding="utf-8")
        with self.assertRaises(ValueError):
            packet.verify(self.out)
        extra.unlink()
        (self.out / "ledger.json").write_text("{}", encoding="utf-8")
        with self.assertRaises(ValueError):
            packet.bundle(self.out, self.home / "bad.zip")

    def test_stale_reviews(self):
        paperlens.audit(self.data, self.out)
        review = common.read(self.out / "review-template.json")
        self.src.write_text("new", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "停止关联"):
            paperlens.audit(self.data, self.home / "attempt", {}, review)

    def test_suspicious_paths(self):
        for name in ("../a", "./b", "/etc/passwd", "a\\b", "D:/data", "a//b", "nul.txt", "evil\nx"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                common.rel(name)
        with self.assertRaises(ValueError):
            common.unique([("x", 1), ("x", 2)])

    def test_nonfiles_are_not_read(self):
        (self.data / ".env").write_text("private", encoding="utf-8")
        (self.data / "input.key").write_text("private", encoding="utf-8")
        case = paperlens.audit(self.data, self.out)
        self.assertEqual(len(case.skips), 2)
        self.assertEqual(case.paths, {"note.md"})

    def test_lookup_fallback_and_doi_match(self):
        with patch.object(
            sources,
            "request_record",
            side_effect=[
                {"message": {"DOI": "10.1234/other"}},
                OSError(),
                {"doi": "https://doi.org/10.1234/abc"},
            ],
        ):
            self.assertTrue(sources.lookup("10.1234/ABC", self.home / "meta.json"))
        r = common.read(self.home / "meta.json")["records"]
        self.assertIn("unverified", r["crossref"])
        self.assertIn("unverified", r["datacite"])
        self.assertIn("record", r["openalex"])

    def test_leakage_sensitivity(self):
        table = self.data / "data.csv"
        with table.open("w", encoding="utf-8", newline="") as fp:
            w = csv.writer(fp)
            w.writerow(["id", "split", "feature", "target"])
            for i in range(20):
                w.writerow([i, "train", i, 2 * i + 1])
            for i in range(15, 25):
                w.writerow([i, "test", i, 2 * i + 1])
        spec = dict(
            entity="id",
            split="split",
            features=["feature"],
            target="target",
            penalty=0.1,
            file="data.csv",
        )
        c = common.Case(self.data, self.out, {})
        ridge.ridge(c, spec, 1)
        r = common.read(self.out / "training/ridge-001.json")
        self.assertEqual((r["train"], r["purged_train"], r["test"]), (20, 15, 10))
        self.assertEqual(len(r["rmse_size_matched"]), 16)
        self.assertEqual(r["size_matched_seeds"], list(range(600, 616)))
        self.assertEqual(r["label_shuffle_seeds"], list(range(900, 916)))
        self.assertLess(r["rmse_purged"], np.median(r["rmse_label_shuffle"]))
        with self.assertRaises(ValueError):
            ridge.ridge(c, {**spec, "features": ["target"]}, 2)

    def test_incomplete_pairs(self):
        h = "condition,seed,id,y,baseline,candidate\n"
        a = "A,0,i0,1,1,1\nB,0,i0,1,1,1\n"
        p = self.data / "pred.csv"
        for extra in (
            "A,0,i0,1,1,1\n",
            "A,0,i1,1,1,1\n",
            "A,0,i1,1,1,1\nB,0,i1,2,1,1\n",
            "A,0,i1,nan,1,1\n",
            "A,0,i1,1,1,\n",
        ):
            p.write_text(h + a + extra, encoding="utf-8")
            with self.assertRaises(ValueError):
                experiment.grouped_predictions(p)

    def test_nonconforming_cases(self):
        x = np.arange(18, dtype=float)
        y = 2 * x + 1
        y[-1] += 0.05
        self.assertIsNone(tables.fit(x, y))
        self.assertIsNone(tables.fit(np.ones(18), y))
        with self.assertRaises(ValueError):
            experiment.calibration([[0, 1], [1, 2], [2, 4]], 0.001)
        self.assertEqual(experiment.calibration([[0, 1], [1, 2], [2, 3]], 0.001), (1, 1, 0))

    def test_multiplicative_alternative(self):
        truth = np.linspace(-2, 3, 24)
        z = np.random.default_rng(54).standard_normal(24)
        obs = truth + 0.22 * truth * z
        r = experiment.evaluate_noise(truth, obs, z, 0.22, 1e-7, "multiplicative")
        self.assertEqual(r["multiplicative"]["declared_bad_points"], 0)
        self.assertFalse(r["additive"]["fitted_within_tolerance"])


if __name__ == "__main__":
    unittest.main()
