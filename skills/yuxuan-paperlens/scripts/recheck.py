"""Rendered PDF anchors and interval checks for printed scores. Never infer intent."""

from __future__ import annotations

from decimal import Decimal, localcontext
from math import isfinite
import re

from common import digest, need, save


def text(value, name):
    need(isinstance(value, str) and 0 < len(value.strip()) <= 600, f"{name} 须为 1–600 字文本")
    return value.strip()


def page_anchor(case, spec, index):
    """Use normalized display coordinates so a browser selection survives changes in zoom."""
    import pymupdf as pdf

    name = spec["file"]
    path = case.path(name)
    need(name.lower().endswith(".pdf"), "原页须为 PDF")
    checksum = case.files[name]["sha256"]
    need(spec.get("sha256", checksum) == checksum, "原页摘要不符，请重新选择版本与位置")
    label = text(spec["label"], "位置")
    question = text(spec["question"], "核查问题")
    n, box = spec["page"], spec["box"]
    need(type(n) is int and n > 0, "使用从 1 起算的 PDF 页序号")
    need(
        isinstance(box, list)
        and len(box) == 4
        and all(type(c) in (float, int) and 0 <= c <= 1 and isfinite(c) for c in box),
        "box 需要四个 0–1 的相对页坐标",
    )
    x0, y0, x1, y1 = box
    need(x0 < x1 and y0 < y1, "核查框为空或颠倒")
    with pdf.open(path, filetype="pdf") as doc:
        need(doc.is_pdf and not doc.needs_pass and n <= len(doc), "无法访问指定 PDF 页")
        page = doc[n - 1]
        rect = page.rect
        clip = pdf.Rect(x0 * rect.width, y0 * rect.height, x1 * rect.width, y1 * rect.height)
        need(min(clip.width, clip.height) >= 2, "请框选更完整的内容")
        parts = []
        folder = case.dest / "pages"
        folder.mkdir(exist_ok=True)
        for kind, region, cap, scale in (("context", rect, 950, 1.5), ("detail", clip, 2400, 6)):
            factor = min(scale, cap / max(region.width, region.height))
            pix = page.get_pixmap(
                matrix=pdf.Matrix(factor, factor), clip=region, annots=False, colorspace=pdf.csRGB
            )
            need(pix.width > 0 and pix.height > 0, "原页渲染为空")
            if kind == "context":
                import PIL.Image
                from PIL import ImageDraw

                img = PIL.Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                ImageDraw.Draw(img).rectangle(
                    (x0 * pix.width, y0 * pix.height, x1 * pix.width, y1 * pix.height),
                    outline="#c74424",
                    width=3,
                )
                file = folder / f"{index:03d}-context.png"
                img.save(file)
            else:
                file = folder / f"{index:03d}-detail.png"
                file.write_bytes(pix.tobytes("png"))
            parts.append(
                {"path": file.relative_to(case.dest).as_posix(), "scale": factor, "sha256": digest(file)}
            )
        # Text extraction uses the unrotated coordinate space. It is never authoritative for superscripts.
        raw = page.get_text("text", clip=clip * page.derotation_matrix, sort=True)
        proof = f"pages/{index:03d}.json"
        save(
            case.dest / proof,
            {
                "file": name,
                "sha256": checksum,
                "page": n,
                "rotation": page.rotation,
                "display_box": box,
                "label": label,
                "question": question,
                "renders": parts,
                "text_hint": raw[:3000],
                "text_truncated": len(raw) > 3000,
            },
        )
    case.done(name, f"原页渲染 · PDF 第 {n} 页 / {label}")
    case.add(
        "page",
        "open",
        label,
        [name],
        f"PDF 第 {n} 页。{question} 已保存未叠加批注的原页局部及位置图，等待目视复读。",
        "文本层可能漏上标、把同基线字符读成指数，或混淆负号和连接线。",
        "逐个检查括号、基线和上标。若符号可见，撤回相应疑点，其他独立问题另核。",
        proof,
    )


def decimal(value):
    # Never infer displayed precision from a JSON float.
    need(
        isinstance(value, str) and re.fullmatch(r"-?[0-9]{1,12}(?:\.[0-9]{1,12})?", value),
        "数值请用带原始末位的十进制字符串，整数和小数分别不超过 12 位",
    )
    return Decimal(value)


def interval(s):
    v = decimal(s)
    h = Decimal(5).scaleb(v.as_tuple().exponent - 1)
    return v - h, v + h


def fmt(n):
    s = format(n, "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


def score(spec):
    """Exact endpoints for SSE, squared-domain comparison for RMSE; no binary tolerances."""
    metric = spec["metric"]
    ref, seen = spec["reference"], spec["observed"]
    need(metric in ("sse", "mse", "rmse", "mae"), "未知误差指标")
    need(
        isinstance(ref, list) and isinstance(seen, list) and 0 < len(ref) == len(seen) <= 10000,
        "真值和显示值须逐项配对，限 1–10000 行",
    )
    with localcontext() as ctx:
        ctx.prec = 80
        total = low = high = Decimal(0)
        parts = []
        for r, v in zip(ref, seen):
            base = decimal(r)
            a, b = interval(v)
            d = abs(decimal(v) - base)
            lo = max(Decimal(0), a - base, base - b)
            hi = max(abs(a - base), abs(b - base))
            if metric != "mae":
                d, lo, hi = d * d, lo * lo, hi * hi
            total += d
            low += lo
            high += hi
            parts.append([fmt(d), fmt(lo), fmt(hi)])
        reported = spec["reported"]
        need(decimal(reported) >= 0, "误差指标不可为负")
        left, right = interval(reported)
        left = max(Decimal(0), left)
        k = 1 if metric == "sse" else len(ref)
        power = 2 if metric == "rmse" else 1
        overlap = low <= k * right**power and high >= k * left**power

        def display(v):
            v = v / k
            if power == 2:
                v = v.sqrt()
            return fmt(v) if len(fmt(v)) <= 28 else f"{v:.18g}"

        return {
            "metric": metric,
            "reported": reported,
            "value": display(total),
            "possible": [display(low), display(high)],
            "printed": [fmt(left), fmt(right)],
            "overlap": overlap,
            "contributions": parts,
            "comparison": {
                "sum_range": [fmt(low), fmt(high)],
                "reported_sum_range": [fmt(k * left**power), fmt(k * right**power)],
            },
        }


def rounding(case, spec, index):
    name = spec["file"]
    case.path(name)
    label = text(spec["label"], "位置")
    res = score(spec)
    proof = f"rounding/{index:03d}.json"
    save(
        case.dest / proof,
        {"source_sha256": case.files[name]["sha256"], "label": label, "input": spec, **res},
    )

    def space(key):
        return "[" + ", ".join(res[key]) + "]"

    state = "control" if res["overlap"] else "conflict"
    result = "区间相交，不能排除舍入解释" if res["overlap"] else "区间不交，按所列条件无法仅用舍入解释"
    case.done(name, f"末位精度复算 · {label}")
    case.add(
        "rounding",
        state,
        label,
        [name],
        f"{res['metric'].upper()} 点估计 {res['value']}，允许范围 {space('possible')}，报告值范围 {space('printed')}。{result}。",
        "假定参照值精确、逐项四舍五入、样本和权重一致。临界端点按相容处理，区间相交不表示结果必然正确。",
        "复读表头、单位和小数位，核对未舍入值、指标定义、权重与逐次汇总口径。抄录数字来自计划，需对照原件。",
        proof,
    )
