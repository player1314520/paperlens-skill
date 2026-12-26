"""Synthetic benchmark only. Never imports the reviewed paper's code."""

from __future__ import annotations

import csv
from pathlib import Path
import numpy as np

from common import save, need

X = np.linspace(-0.97, 0.97, 24)
GRID = np.linspace(-1, 1, 151)
SEED = 9047


def features(x, wide):
    base = [np.ones_like(x), x, np.sin(np.pi * x), np.cos(2 * np.pi * x)]
    if wide:
        base += [np.sin(3 * np.pi * x), np.cos(4 * np.pi * x)]
    return np.column_stack(base)


def truth(x):
    return features(x, False) @ np.array([0.1, 0.14, 0.72, 0.22])


def estimate(x, y, wide):
    a = features(x, wide)
    beta = np.linalg.solve(a.T @ a + 0.005 * np.eye(a.shape[1]), a.T @ y)
    return features(GRID, wide) @ beta


def predictions(path):
    """Refit on every draw. Vary input noise or the prespecified feature set."""
    with path.open("x", newline="", encoding="utf-8") as fp:
        w = csv.writer(fp, lineterminator="\n")
        w.writerow(["condition", "seed", "id", "y", "baseline", "candidate"])
        for seed in range(32):
            z = np.random.default_rng(700 + seed).standard_normal(len(X))
            for cond, sa, sb, wide in (
                ("shown", 0.12, 0.03, True),
                ("equal", 0.12, 0.12, True),
                ("swapped", 0.03, 0.12, True),
                ("placebo", 0.12, 0.12, False),
            ):
                a = estimate(X, truth(X) + sa * z, False)
                b = estimate(X, truth(X) + sb * z, wide)
                for i, (y, pred_a, pred_b) in enumerate(zip(truth(GRID), a, b)):
                    w.writerow([cond, seed, f"t{i:03}", f"{y:.12f}", f"{pred_a:.12f}", f"{pred_b:.12f}"])


def vector_paper(out):
    import pymupdf as pdf

    z = np.random.default_rng(SEED).standard_normal(len(X))
    with (out / "reference.csv").open("x", newline="", encoding="utf-8") as fp:
        w = csv.writer(fp, lineterminator="\n")
        w.writerow(["x", "truth", "z"])
        for row in zip(X, truth(X), z):
            w.writerow([f"{v:.14f}" for v in row])
    specs = []
    with pdf.open() as doc:
        page = doc.new_page(width=790, height=502)
        dark, accent, light = (0.05, 0.2, 0.23), (0.87, 0.28, 0.14), (0.88, 0.9, 0.91)

        def text(x, y, message, size=11, bold=False, color=dark):
            page.insert_text(
                (x, y), message, fontsize=size, fontname="hebo" if bold else "helv", color=color
            )

        text(44, 42, "PAPERLENS   /   SIMULATED STUDY    01", 12, True, accent)
        text(44, 84, "Two estimators under equal observation noise", 24, True)
        text(
            44,
            112,
            "Methods. Each panel uses the same grid and the provided standardized perturbation vector.",
            12,
        )
        text(
            44,
            131,
            "The observation is the clean signal plus 0.12 times this vector for both methods.",
            12,
        )
        for j, (label, sigma) in enumerate((("A", 0.12), ("B", 0.03))):
            x0, y0 = 70 + 370 * j, 190
            x1, y1 = x0 + 300, y0 + 180
            txt = f"{label}   |   noise = 0.12"
            text(x0, 176, txt, 13, True)
            xs = [[x0, -1], [x1, 1], [x0 + 150, 0]]
            ys = [[y0, 1.5], [y1, -1.5], [y0 + 90, 0]]
            for t, v in xs:
                page.draw_line((t, y0), (t, y1), color=light, width=0.65)
                text(t - 6, y1 + 17, str(v), 10)
            for t, v in ys:
                page.draw_line((x0, t), (x1, t), color=light, width=0.65)
                text(x0 - 26, t + 3, str(v), 10)
            page.draw_rect((x0, y0, x1, y1), color=dark, width=0.8)

            def xy(x, y):
                return (float(x0 + (x + 1) * 150), float(y0 + 90 - 60 * y))

            page.draw_polyline([xy(a, b) for a, b in zip(GRID, truth(GRID))], color=dark, width=1.2)
            for x, y in zip(X, truth(X) + sigma * z):
                page.draw_circle(xy(x, y), 2.6, color=accent, fill=accent, width=0.2)
            specs.append(
                dict(
                    pdf="figure.pdf",
                    page=1,
                    label=label,
                    reference="reference.csv",
                    x_ticks=xs,
                    y_ticks=ys,
                    x_tolerance=0.00002,
                    y_tolerance=0.00002,
                    fill_rgb=list(accent),
                    roi=[x0, y0, x1, y1],
                    diameter_pt=[4.5, 6.2],
                    model="additive",
                    declared_scale=0.12,
                )
            )
        text(44, 424, "Figure 1. Observations (orange) and the ground truth (dark line).", 12, True)
        text(
            44,
            451,
            "Synthetic example for forensic training. Results do not describe any real study or author.",
            11,
        )
        text(
            44,
            473,
            "Source coordinates and reference.csv are supplied. The recorded points are not predictions.",
            10,
        )
        doc.set_metadata({"title": "PaperLens | Synthetic audit fixture", "author": "PaperLens"})
        doc.save(out / "figure.pdf", no_new_id=True, deflate=True, garbage=4)
    return specs


def image_case(out):
    from PIL import Image, ImageDraw, ImageFilter

    def texture(seed):
        rng = np.random.default_rng(seed)
        a = rng.normal(106, 33, (390, 510))
        im = Image.fromarray(np.uint8(np.clip(a, 0, 255)))
        d = ImageDraw.Draw(im)
        for i in range(205):
            x, y = rng.integers(0, 510), rng.integers(0, 390)
            r = int(rng.integers(3, 23))
            d.ellipse(
                (x - r, y - r, x + r, y + r),
                outline=int(rng.integers(40, 225)),
                width=int(rng.integers(1, 5)),
            )
        return im.filter(ImageFilter.GaussianBlur(0.9))

    a = texture(11221)
    a.save(out / "panel-a.png")
    b = texture(22551)
    patch = a.crop((89, 61, 385, 289)).transpose(Image.Transpose.FLIP_LEFT_RIGHT).resize((255, 196))
    b.paste(patch, (125, 92))
    b.save(out / "panel-b.png")
    texture(33119).save(out / "panel-control.png")


def workbook(out):
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from datetime import datetime

    book = Workbook()
    book.properties.creator = "PaperLens"
    book.properties.created = datetime(2020, 1, 1)
    ws = book.active
    ws.title = "Instrument"
    ws.append(["run", "reading", "rescaled", "display", "independent"])
    rng = np.random.RandomState(1234)
    v = 7.3 + 0.42 * rng.standard_normal(18)
    control = np.random.default_rng(92111).normal(7.3, 0.42, len(v))
    for i, (x, y) in enumerate(zip(v, control), 2):
        ws.append([i - 1, float(x), float(2.4 * x - 1.25), f"=B{i}*2.4-1.25", float(y)])
        if i > 10:
            ws.cell(i, 2).font = Font(name="Arial", size=11)
    meta = book.create_sheet("Notes")
    meta.append(["Synthetic instrument simulator. Rescaled and display are derived from reading."])
    meta.sheet_state = "hidden"
    book.save(out / "data.xlsx")


def create(path):
    path = Path(path).resolve()
    need(not path.exists(), "示例目标已存在，请换一个目录")
    path.mkdir(parents=True)
    data = path / "inputs"
    data.mkdir()
    panels = vector_paper(data)
    image_case(data)
    workbook(data)
    predictions(data / "predictions.csv")
    save(
        data / "draft.txt",
        "Methods. We fit two estimators under different noise levels.\n"
        "Validation was performed on a held-out split.\n",
    )
    save(
        data / "final.txt",
        "Methods. We fit two estimators under the same noise level (0.12).\n"
        "Validation was performed on a held-out split.\n",
    )
    save(
        data / "author_excerpt.py",
        "# Synthetic excerpt for static analysis. Never execute.\n"
        'def choose(results):\n    return max(results, key=lambda row: row["test_score"])\n',
    )
    save(data / "splits.csv", "id,split\ntrain-01,train\ntrain-02,train\ntrain-02,test\nother-01,test\n")
    plan = {
        "title": "PaperLens 演练 · 图注中的等噪声条件能复现吗？",
        "vectors": panels,
        "replays": [{"file": "predictions.csv", "metric": "rmse", "contrast": ["shown", "equal"]}],
        "splits": [{"file": "splits.csv", "key": "id", "group": "split"}],
        "versions": [{"a": "draft.txt", "b": "final.txt"}],
        "sources": [
            {"file": "figure.pdf", "origin": "合成示例，图 1，A / B", "version": "演练版"},
            {
                "file": "predictions.csv",
                "origin": "独立岭回归对照，demo.py / predictions",
                "version": "32 个配对种子",
            },
        ],
        "context": "本目录由独立教学程序生成。图面取证与岭回归对照是两条不同实验。没有执行假想论文的作者代码。"
        "工作簿与纹理图为额外正负对照，不能用来指控任何人。",
    }
    save(path / "plan.json", plan)
    return data, plan
