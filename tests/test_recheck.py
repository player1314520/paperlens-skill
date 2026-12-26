"""Executable checks for the paper, intervals, revision history and offline reports."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from zipfile import ZipFile

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "yuxuan-paperlens" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import common  # noqa: E402
import packet  # noqa: E402
import paperlens  # noqa: E402
import recheck  # noqa: E402
import timeline  # noqa: E402
import workshop  # noqa: E402


class Math(unittest.TestCase):
    def test_printed_pair(self):
        result = recheck.score(workshop.SAMPLE)
        self.assertEqual(result["value"], "0.0762")
        self.assertEqual(result["possible"], ["0.0711", "0.0815"])
        self.assertEqual(result["printed"], ["0.08595", "0.08605"])
        self.assertFalse(result["overlap"])
        self.assertTrue(recheck.score(dict(workshop.SAMPLE, reported="0.0800"))["overlap"])

    def test_precision_and_endpoints(self):
        s = dict(workshop.SAMPLE, metric="mae", reference=["0"], observed=["1.0"], reported="1.1")
        self.assertTrue(recheck.score(s)["overlap"])
        self.assertFalse(recheck.score(dict(s, observed=["1.00"]))["overlap"])
        s.update(observed=["-0.00"], reported="0.000")
        self.assertEqual(recheck.score(s)["possible"], ["0", "0.005"])

    def test_root_and_average(self):
        spec = dict(
            workshop.SAMPLE,
            reference=["0", "0"],
            observed=["3.000", "4.000"],
            reported="3.5355",
            metric="rmse",
        )
        self.assertTrue(recheck.score(spec)["overlap"])
        self.assertFalse(recheck.score(dict(spec, reported="5.0"))["overlap"])
        self.assertEqual(recheck.score(dict(spec, metric="mse"))["value"], "12.5")
        self.assertEqual(recheck.score(dict(spec, metric="mae"))["value"], "3.5")

    def test_bad_literals_and_different_lengths(self):
        for more in (
            dict(reference=["1"]),
            dict(observed=[]),
            dict(reported=1.0),
            dict(reported="1e-2"),
            dict(reported="-1.3"),
            dict(reported="NaN"),
            dict(metric="abs"),
            dict(reported="003."),
        ):
            with self.assertRaises(ValueError):
                recheck.score(dict(workshop.SAMPLE, **more))


class History(unittest.TestCase):
    def setUp(self):
        self.row = dict(
            paper="paper",
            version="v1",
            group="G",
            evidence="E",
            status="missing",
            where="p1",
            basis="read page",
        )
        self.change = dict(
            paper="paper",
            version="v1",
            group="G",
            revision="1",
            before="missing",
            after="withdrawn",
            where="p1",
            reason="T found",
        )

    def test_keys_group_without_overmerge(self):
        rows = [
            self.row,
            dict(self.row, version="v2"),
            dict(self.row, paper="other"),
            dict(self.row, evidence="A"),
        ]
        c, g = timeline.replay(rows, [self.change])
        self.assertEqual(
            [c[k] for k in ["papers", "versions", "rows", "groups", "active"]], [2, 3, 4, 3, 2]
        )
        self.assertEqual(c["status"]["withdrawn"], 1)
        self.assertEqual(len(next(x for x in g if x["status"] == "withdrawn")["evidence"]), 2)

    def test_no_silent_upgrade(self):
        for row in (
            dict(self.row, group="new"),
            dict(self.row, status="direct", evidence="D"),
            dict(self.row, where=" "),
            dict(self.row, status="withdrawn"),
        ):
            with self.assertRaises(ValueError):
                timeline.replay([self.row, row], [])

    def test_invalid_amendments(self):
        for more in (
            dict(before="conditional"),
            dict(revision="2"),
            dict(version="v2"),
            dict(reason=""),
            dict(after="verdict"),
        ):
            with self.assertRaises(ValueError):
                timeline.replay([self.row], [dict(self.change, **more)])

    def test_reopen_history(self):
        second = dict(
            self.change, revision="2", before="withdrawn", after="conditional", reason="new source"
        )
        c, g = timeline.replay([self.row], [self.change, second])
        self.assertEqual(c["active"], 1)
        self.assertEqual(len(g[0]["changes"]), 2)
        self.assertEqual(g[0]["evidence"][0]["status"], "missing")

    def test_escaped_report(self):
        c, g = timeline.replay([dict(self.row, basis="<img onerror=x>")], [self.change])
        view = timeline.render(c, g)
        self.assertNotIn("<img onerror", view)
        self.assertIn("&lt;img", view)
        self.assertIn("T found", view)


class PageAndWorkflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.output = cls.root / "lab"
        workshop.create(cls.output)
        cls.data = cls.output / "inputs"
        cls.plan = common.read(cls.output / "plan.json")

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_roundtrip(self):
        proof = common.read(self.output / "reviewed/pages/001.json")
        self.assertEqual(proof["sha256"], common.digest(self.data / "sample.pdf"))
        self.assertNotIn("T", proof["text_hint"])
        for v in proof["renders"]:
            self.assertEqual(common.digest(self.output / "reviewed" / v["path"]), v["sha256"])
        view = (self.output / "reviewed/index.html").read_text(encoding="utf-8")
        self.assertIn("已排除", view)
        self.assertIn("限定条件下冲突", view)
        self.assertEqual(packet.verify(self.output / "reviewed", self.data)[1], 1)

    def test_no_missing_page_or_rebound_file(self):
        spec = self.plan["pages"][0]
        for i, bad in enumerate(
            (
                dict(page=0),
                dict(page=3),
                dict(sha256="1" * 64),
                dict(box=[0.5, 0.3, 0.5, 0.9]),
                dict(box=[0, 0, 1, 1.1]),
                dict(box=[0, 0, 1, float("nan")]),
                dict(page=True),
            )
        ):
            with self.assertRaises(ValueError):
                paperlens.audit(self.data, self.root / f"bad-{i}", {"pages": [dict(spec, **bad)]})

    def test_rotated_page(self):
        import pymupdf as pdf

        data = self.root / "rotate"
        data.mkdir()
        with pdf.open() as doc:
            pg = doc.new_page(width=200, height=300)
            pg.insert_text((20, 50), "Probe", fontsize=12)
            pg.set_rotation(90)
            doc.save(data / "test.pdf")
        out = self.root / "rotated"
        paperlens.audit(
            data,
            out,
            {
                "pages": [
                    dict(
                        file="test.pdf",
                        page=1,
                        label="test",
                        question="visible?",
                        box=[0.78, 0, 0.94, 0.5],
                    )
                ]
            },
        )
        target = common.read(out / "pages/001.json")
        self.assertIn("Probe", target["text_hint"])
        from PIL import Image

        with Image.open(out / target["renders"][1]["path"]) as im:
            self.assertLess(im.getextrema()[0][0], 50)

    def test_history_verify_and_archive(self):
        hist = self.output / "history"
        self.assertEqual(packet.verify(hist), (4, 0))
        with self.assertRaises(ValueError):
            packet.verify(hist, self.data)
        dest = self.root / "revisions.zip"
        packet.bundle(hist, dest)
        with ZipFile(dest) as file:
            self.assertIsNone(file.testzip())
            self.assertEqual(json.loads(file.read("evidence/counts.json"))["active"], 1)
        with self.assertRaises(ValueError):
            timeline.collate(self.output / "records.csv", hist)

    def test_recomputed_manifest_does_not_hide_stale_stats(self):
        import shutil

        out = self.root / "invalid"
        shutil.copytree(self.output / "history", out)
        (out / "counts.json").write_text("{}", encoding="utf-8")
        files = [f for f in common.walk(out, strict=True)[0] if f["name"] != "manifest.json"]
        (out / "manifest.json").write_text(
            json.dumps({"format": "paperlens-history-1", "files": files}), encoding="utf-8"
        )
        with self.assertRaisesRegex(ValueError, "回放"):
            packet.verify(out)

    def test_declared_source_only(self):
        with self.assertRaises(ValueError):
            paperlens.audit(
                self.data,
                self.root / "escape",
                {"rounding": [dict(workshop.SAMPLE, file="../sample.pdf")]},
            )

    def test_bom_and_duplicate_headers(self):
        valid = self.root / "records.csv"
        valid.write_text(
            "paper,version,group,evidence,status,where,basis\na,v,x,n,direct,page,difference\n",
            encoding="utf-8-sig",
        )
        self.assertEqual(timeline.collate(valid, self.root / "one")["active"], 1)
        invalid = self.root / "invalid.csv"
        invalid.write_text("paper,version,group,evidence,status,where,basis,basis\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            timeline.collate(invalid, self.root / "two")
