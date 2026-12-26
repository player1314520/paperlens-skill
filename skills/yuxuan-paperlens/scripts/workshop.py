"""Build the public, synthetic two-page exercise. No private or third-party inputs."""

from __future__ import annotations

import csv
from common import digest, need, read, save
import timeline

FIRST = "sample.pdf"
BOX = [0.21, 0.375, 0.73, 0.535]
SAMPLE = {
    "file": FIRST,
    "label": "表 1 · 误差平方和",
    "metric": "sse",
    "reference": ["2", "4", "-1", "3"],
    "observed": ["2.14", "3.81", "-0.94", "3.13"],
    "reported": "0.0860",
}


def paper(dest):
    import pymupdf as pdf

    def write(x, y, t, size=14, font="tiro", color=(0.10, 0.14, 0.18)):
        page.insert_text((x, y), t, fontsize=size, fontname=font, color=color)

    def line(y):
        page.draw_line((38, y), (546, y), width=0.6, color=(0.24, 0.31, 0.33))

    with pdf.open() as doc:
        for i in range(2):
            page = doc.new_page(width=584, height=402)
            write(38, 30, "PaperLens    /    Methods note", 10, "hebo")
            write(425, 30, "Synthetic example    /    " + str(i + 1), 10, "helv")
            line(42)
            if i == 0:
                write(38, 84, "2.3   Weighted residuals", 26, "tibo")
                write(
                    38,
                    119,
                    "For a column vector of residuals, define the weighted loss with a diagonal",
                    15,
                )
                write(38, 140, "matrix W. The same loss is used for each observation in this example.", 15)
                # Intentionally draw the T as vector strokes. Plain text extraction loses it.
                left = "L  =  ( y - A x )"
                write(139, 196, left, 23, "tiit")
                x = 139 + pdf.get_text_length(left, fontsize=23, fontname="tiit") + 3
                shape = page.new_shape()
                for a, b, c, d, w in [
                    (x, 172, x + 7, 172, 0.85),
                    (x + 3.5, 172, x + 3.5, 180, 1.32),
                    (x + 1.5, 180, x + 5.5, 180, 0.7),
                    (x, 172, x, 173.5, 0.6),
                    (x + 7, 172, x + 7, 173.5, 0.6),
                ]:
                    shape.draw_line((a, b), (c, d))
                    shape.finish(color=(0.10, 0.14, 0.18), width=w)
                shape.commit()
                write(x + 14, 196, "W ( y - A x )", 23, "tiit")
                write(520, 193, "(7)", 15)
                write(
                    38, 242, "Here y is the reference vector and A x denotes the fitted values. We set", 15
                )
                write(38, 264, "all diagonal weights to one. The resulting sum of squared errors is", 15)
                write(38, 286, "reported in Table 1 using the four cases on the following page.", 15)
                write(38, 330, "Display precision", 16, "tibo")
                write(38, 352, "Predictions are rounded to two decimals and the score to four.", 14)
            else:
                write(38, 84, "3.1   Prediction errors", 26, "tibo")
                write(
                    38,
                    117,
                    "Table 1.   Fixed references and fitted values for four observations.",
                    15,
                    "tibo",
                )
                line(135)
                for x, t in [(50, "Case"), (186, "Reference"), (349, "Fitted value")]:
                    write(x, 154, t, 12, "hebo")
                line(164)
                for num, (ref, val) in enumerate(zip(SAMPLE["reference"], SAMPLE["observed"])):
                    for x, t in [(50, str(num + 1)), (195, ref), (357, val)]:
                        write(x, 185 + num * 24, t, 15)
                line(272)
                write(50, 300, "Reported SSE", 16, "tibo")
                write(357, 300, SAMPLE["reported"], 16, "tibo")
                write(
                    38, 339, "References are exact. Each fitted value is rounded to the nearest 0.01.", 14
                )
                write(38, 358, "No observations are omitted. All observations carry equal weight.", 14)
            line(373)
            write(38, 390, "Numerical methods    /    Teaching material only", 9, "helv")
        doc.set_metadata({"title": "PaperLens | Synthetic methods note", "author": "PaperLens"})
        doc.save(dest, garbage=4, deflate=True, no_new_id=True)


def create(root):
    import paperlens

    need(not root.exists(), "请提供新演练目录")
    data = root / "inputs"
    data.mkdir(parents=True)
    paper(data / FIRST)
    plan = {
        "title": "PaperLens · 一个上标和一行数据",
        "context": "完全合成的练习。上标用矢量笔画绘制，故意让文本提取漏掉。请分别核对两条疑点。",
        "sources": [{"file": FIRST, "origin": "workshop.py 内置合成材料", "version": "1.1"}],
        "pages": [
            {
                "file": FIRST,
                "page": 1,
                "box": BOX,
                "label": "式 (7) · 转置上标",
                "question": "第一个右括号之后是否有转置上标？",
                "sha256": digest(data / FIRST),
            }
        ],
        "rounding": [SAMPLE],
    }
    save(root / "plan.json", plan)
    paperlens.audit(data, root / "evidence", plan)
    raw = read(root / "evidence" / "review-template.json")
    raw["summary"] = "演练参考答案。图上可见转置 T，该疑点排除。表格只在给定计算条件下不相容。"
    raw["items"] = {
        "E001": {
            "status": "excluded",
            "basis": "PDF 第 1 页式 (7)，右括号上方有 T。",
            "countertest": "文字层漏了上标。原页局部可见 T，由绘图命令组成。",
            "limit": "只撤回漏印上标这一项。",
        },
        "E002": {
            "status": "conditional",
            "basis": "第 2 页表 1。印出的四个预测值复算 SSE 为 0.0762。",
            "countertest": "每个预测值允许偏移 0.005，SSE 的最高值仍低于 0.08595。",
            "limit": "给定相同样本和等权计算时，末位舍入不足以解释。仍需核查原计算定义。",
        },
    }
    save(root / "review.json", raw)
    paperlens.audit(data, root / "reviewed", plan, raw)

    def write(name, fields, values):
        with (root / name).open("x", encoding="utf-8", newline="") as stream:
            out = csv.writer(stream, lineterminator="\n")
            out.writerow(fields)
            out.writerows(values)

    write(
        "records.csv",
        timeline.FIELDS,
        [
            ("sample", "v1", "G1", "text", "missing", "p.1 (7)", "文字层没有转置，需复读"),
            ("sample", "v1", "G1", "shape", "missing", "p.1 (7)", "首个右括号后有矢量笔画，需放大"),
            (
                "sample",
                "v1",
                "G2",
                "score",
                "conditional",
                "p.2 Table 1",
                "给定等权条件下，舍入区间不相交",
            ),
        ],
    )
    write(
        "changes.csv",
        timeline.CHANGE,
        [("sample", "v1", "G1", "1", "missing", "withdrawn", "p.1 (7)", "放大后可见转置上标 T，撤回疑点")],
    )
    timeline.collate(root / "records.csv", root / "history", root / "changes.csv")
    save(
        root / "README.txt",
        """PaperLens 1.1 · 合成演练。先看 inputs/sample.pdf，再看 evidence/index.html 的原页与区间。
reviewed/index.html 是带答案的复读版，history/index.html 展示如何归组和撤回。
在本目录指定同版 Skill 的 paperlens.py 路径，输出须用新目录。
python <paperlens.py> audit inputs retry --plan plan.json
python <paperlens.py> verify retry --inputs inputs
python <paperlens.py> collate records.csv round2 --changes changes.csv
python <paperlens.py> verify round2
只使用合成文件，练习不对应具体论文、人员或单位。""",
    )
