"""Recover marks from calibrated charts and recompute paired prediction logs."""

from __future__ import annotations

from collections import defaultdict
import csv
import numpy as np

from common import finite, need, save


def records(file, columns, max_rows=200000):
    with file.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        header = reader.fieldnames or []
        need(len(header) == len(set(header)) and set(columns) <= set(header), "缺少或重复 CSV 表头")
        for i, row in enumerate(reader, 1):
            need(
                i <= max_rows and None not in row and all(row[k] and row[k].strip() for k in columns),
                "数据行过多、列数错误或必填值缺失",
            )
            yield row


def calibration(pairs, tolerance):
    need(len(pairs) >= 3, "校准需两处刻度和一个独立验证刻度")
    x, y = np.array(pairs, dtype=float).T
    need(np.isfinite(x).all() and np.isfinite(y).all() and len(set(x)) == len(x), "校准点无效")
    a = (y[1] - y[0]) / (x[1] - x[0])
    b = y[0] - a * x[0]
    delta = float(np.abs(a * x[2:] + b - y[2:]).max())
    need(a != 0 and 0 <= tolerance and delta <= tolerance, "独立刻度回读失败，请检查坐标轴或图版")
    return float(a), float(b), delta


def evaluate_noise(truth, observed, z, sigma, epsilon, model):
    """Check a specified, external candidate sequence. Its provenance is reviewed separately."""
    residual = observed - truth
    cut = len(z) * 2 // 3
    result = {
        "fit_n": cut,
        "holdout_n": len(z) - cut,
        "residual_rmse": float(np.mean(residual**2) ** 0.5),
    }
    for label, ref in (("additive", z), ("multiplicative", z * truth)):
        den = float(ref[:cut] @ ref[:cut])
        if den < 1e-18 or np.std(ref[cut:]) < 1e-10 or np.std(ref[:cut]) < 1e-10:
            result[label] = {"usable": False}
            continue
        scale = float((ref[:cut] @ residual[:cut]) / den)
        diff = abs(residual - scale * ref)
        original = abs(residual - sigma * ref)
        result[label] = dict(
            usable=True,
            scale=scale,
            fit_max=float(max(diff[:cut])),
            holdout_max=float(max(diff[cut:])),
            declared_max=float(max(original)),
            declared_bad_points=int(np.sum(original > epsilon)),
            fitted_within_tolerance=bool(max(diff) <= epsilon),
        )
    need(model in ("additive", "multiplicative") and result[model]["usable"], "模型或候选序列不可辨识")
    return result


def trace(case, spec, index):
    import pymupdf

    name, source = spec["pdf"], spec["reference"]
    page = spec["page"]
    label = spec["label"]
    need(isinstance(label, str) and label.strip(), "需提供面板名称")
    xt, yt = finite(spec["x_tolerance"]), finite(spec["y_tolerance"])
    need(xt > 0 and yt > 0, "请按图面标定精度给出正容差")
    ax, bx, ex = calibration(spec["x_ticks"], xt)
    ay, by, ey = calibration(spec["y_ticks"], yt)
    left, top, right, bottom = map(finite, spec["roi"])
    desired = np.array(spec["fill_rgb"], dtype=float)
    need(desired.shape == (3,) and np.all((0 <= desired) & (desired <= 1)), "颜色为 0 至 1 三通道")
    model = spec.get("model", "additive")
    declared = finite(spec["declared_scale"])
    need(declared >= 0, "声明系数需非负")
    lo, hi = map(finite, spec["diameter_pt"])
    need(0 < lo < hi and left < right and top < bottom, "点径或图框错误")
    points = []
    with pymupdf.open(case.path(name)) as doc:
        need(type(page) is int and 1 <= page <= len(doc), "页码越界")
        for k, drawing in enumerate(doc[page - 1].get_drawings()):
            box = drawing["rect"]
            color = drawing.get("fill")
            if not color or len(color) != 3 or np.max(abs(np.array(color) - desired)) > 0.025:
                continue
            if not (lo <= box.width <= hi and lo <= box.height <= hi):
                continue
            px, py = (box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2
            if left <= px <= right and top <= py <= bottom:
                points.append((ax * px + bx, ay * py + by, px, py, k))
    rows = list(records(case.path(source), ["x", "truth", "z"], 10000))
    need(
        len(points) == len(rows) >= 12,
        f"{label} 标记数 {len(points)} 和参照行数 {len(rows)} 须一致且至少 12",
    )
    ordered = sorted(rows, key=lambda r: finite(r["x"]))
    x = np.array([finite(r["x"]) for r in ordered])
    need(np.min(np.diff(x)) > 2 * xt, "横坐标有重复或匹配窗口重叠")
    truth = np.array([finite(r["truth"]) for r in ordered])
    z = np.array([finite(r["z"]) for r in ordered])
    points.sort()
    dx = abs(np.array([p[0] for p in points]) - x)
    need(max(dx) <= xt, "图面位置与参照不匹配，不能强行吸附")
    observed = np.array([p[1] for p in points])
    result = evaluate_noise(truth, observed, z, declared, yt, model)
    result["calibration"] = dict(
        x_scale=ax,
        x_offset=bx,
        y_scale=ay,
        y_offset=by,
        x_tick_error=ex,
        y_tick_error=ey,
        max_snap_error=float(max(dx)),
    )
    result["spec"] = spec
    result["points"] = [
        dict(
            object_index=k,
            pdf_x=px,
            pdf_y=py,
            x_mapped=xx,
            x_reference=x[i],
            y_mapped=yy,
            truth=truth[i],
            z=z[i],
            residual=yy - truth[i],
            stage="fit" if i < result["fit_n"] else "holdout",
        )
        for i, (xx, yy, px, py, k) in enumerate(points)
    ]
    evidence = f"vectors/panel-{index:03d}.json"
    save(case.dest / evidence, result)
    condition = result[model]
    alt = result["multiplicative" if model == "additive" else "additive"]
    alternative = (
        f"另一模型留出最大误差 {alt['holdout_max']:.3g}。" if alt.get("usable") else "另一模型不可辨识。"
    )
    state = (
        "control"
        if condition["declared_bad_points"] == 0
        else "conflict"
        if condition["fitted_within_tolerance"]
        else "open"
    )
    case.add(
        "vector",
        state,
        f"图面条件 · {label}",
        [name, source],
        f"PDF 第 {page} 页，{len(points)} 个点。给定参照序列和 {model} 模型，"
        f"声明系数 {declared:g}，前 {result['fit_n']} 点拟合 {condition['scale']:.6g}。"
        f"留出 {result['holdout_n']} 点最大偏差 {condition['holdout_max']:.3g}。"
        f"按声明值有 {condition['declared_bad_points']} 点越过误差限 {yt:g}。",
        alternative + "候选序列可能选错，或导图使用了另一轮输入。图上标记无法证明模型读取了这些数。",
        "核对绘图数据版本、预处理、推理前实际张量和逐样本预测。",
        evidence,
    )
    case.done(name, f"第 {page} 页 {label} 矢量点校准与留出复核")
    case.done(source, f"参照序列 · {label}")
    case.stats["vector_points"] += len(points)


def grouped_predictions(file):
    data = defaultdict(dict)
    truth = {}
    for row in records(file, ["condition", "seed", "id", "y", "baseline", "candidate"]):
        cond, seed, item = [row[k].strip() for k in ("condition", "seed", "id")]
        key = (seed, item)
        need(key not in data[cond], "同一条件内种子与样本键重复")
        y = finite(row["y"])
        need(truth.setdefault(key, y) == y, "跨条件真实标签不同，不可配对")
        data[cond][key] = (y, finite(row["baseline"]), finite(row["candidate"]))
    need(bool(data), "没有预测记录")
    need(all(set(v) == set(truth) for v in data.values()), "某条件缺种子或样本，不允许截取交集")
    return data


def summary(delta):
    result = dict(
        mean=float(np.mean(delta)),
        median=float(np.median(delta)),
        count=len(delta),
        positive=sum(int(d > 0) for d in delta),
        negative=sum(int(d < 0) for d in delta),
        zero=sum(int(d == 0) for d in delta),
    )
    if len(delta) >= 8:
        rng = np.random.default_rng(318)
        samples = [rng.choice(delta, len(delta), replace=True).mean() for _ in range(2000)]
        result["seed_bootstrap_95"] = np.percentile(samples, [2.5, 97.5]).tolist()
    return result


def replay(case, spec, index):
    name = spec["file"]
    data = grouped_predictions(case.path(name))
    metric = spec.get("metric", "rmse")
    need(metric in ("rmse", "mae", "error_rate"), "未知误差指标")
    report = {
        "metric": metric,
        "conditions": {},
        "paired": [],
        "bootstrap": {"rng": "numpy.random.default_rng", "seed": 318, "draws": 2000, "minimum_seeds": 8},
    }
    deltas = {}
    for cond, values in sorted(data.items()):
        seeds = defaultdict(list)
        for key, v in sorted(values.items()):
            seeds[key[0]].append(v)
        need(len(seeds) <= 1000, "超过 1000 个种子，须分批")
        delta = []
        for seed, rows in seeds.items():
            raw = np.asarray(rows)
            errors = raw[:, 1:] - raw[:, :1]
            if metric == "rmse":
                a, b = np.sqrt(np.mean(errors**2, axis=0))
            elif metric == "mae":
                a, b = np.abs(errors).mean(axis=0)
            else:
                a, b = (errors != 0).mean(axis=0)
            delta.append(float(a - b))
            report["paired"].append(
                dict(
                    condition=cond,
                    seed=seed,
                    n=len(rows),
                    baseline=float(a),
                    candidate=float(b),
                    advantage=float(a - b),
                )
            )
        deltas[cond] = delta
        report["conditions"][cond] = summary(delta)
    obs = []
    for key, s in report["conditions"].items():
        obs.append(f"{key} 平均优势 {s['mean']:+.6g}，{s['positive']}/{s['count']} 组为正")
    if "contrast" in spec:
        a, b = spec["contrast"]
        need(a != b and a in deltas and b in deltas, "须指明两个不同的已有条件")
        report["contrast"] = {"a": a, "b": b, "difference": summary(np.subtract(deltas[a], deltas[b]))}
        s = report["contrast"]["difference"]
        obs.append(f"{a} 减 {b} 的配对优势差 {s['mean']:+.6g}")
    proof = f"replay/pairs-{index:03d}.json"
    save(case.dest / proof, report)
    case.stats["paired_groups"] += len(report["paired"])
    case.add(
        "replay",
        "control",
        "配对重算 · " + metric.upper(),
        [name],
        "基线误差减候选误差，正值为候选占优。" + "。".join(obs) + "。",
        "这里只独立重算预测文件。条件名不保证实验真的只改变一个因素，重复种子也不代表独立样本。",
        "核对每组输入、模型摘要、数据切分、初始参数和评测命令。区间仅反映给定种子的波动。",
        proof,
    )
    case.done(name, "逐样本配对、真值一致性与逐种子指标重算")
