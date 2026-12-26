"""Cross-workbook screening. No macros, recalc, workbook writes or linked sheets."""

from __future__ import annotations

import csv
import itertools
import math
import zipfile
import numpy as np

from common import need, save

MAX_SERIES, MAX_LEN, MAX_ROWS, MAX_COLS = 96, 512, 5000, 96
SEEDS = [
    0,
    1,
    2,
    3,
    5,
    7,
    10,
    11,
    13,
    17,
    19,
    21,
    24,
    34,
    42,
    99,
    100,
    123,
    321,
    456,
    789,
    1234,
    2020,
    2021,
    2022,
    2023,
    2024,
    2025,
    2026,
    12345,
]


def col(i):
    name = ""
    while i:
        i, n = divmod(i - 1, 26)
        name = chr(65 + n) + name
    return name


def numeric(x):
    if isinstance(x, bool):
        return None
    try:
        a = float(x)
    except (TypeError, ValueError, OverflowError):
        return None
    return a if math.isfinite(a) and abs(a) < 1e50 else None


def excel(path, summary):
    import openpyxl
    from defusedxml import ElementTree as ET

    with zipfile.ZipFile(path) as z:
        items = z.infolist()
        need(
            len(items) <= 5000 and sum(i.file_size for i in items) <= 96_000_000, "工作簿过大，跳过解压"
        )
        need(len({i.filename for i in items}) == len(items), "工作簿有重名部件")
        chain = "xl/calcChain.xml"
        summary["chain_present"] = chain in z.namelist()
        if summary["chain_present"]:
            root = ET.fromstring(z.read(chain))
            summary["chain_first_300"] = [
                {"ref": x.get("r"), "sheet_change": x.get("i")} for x in root if x.tag.endswith("}c")
            ][:300]
        summary["external_link_parts"] = sum(i.filename.startswith("xl/externalLinks/") for i in items)
        summary["contains_macros"] = any(i.filename.lower().endswith("vbaproject.bin") for i in items)
    formulas = openpyxl.load_workbook(path, read_only=True, data_only=False, keep_links=False)
    cached = openpyxl.load_workbook(path, read_only=True, data_only=True, keep_links=False)
    try:
        for source, values in zip(formulas.worksheets, cached.worksheets):
            meta = {
                "sheet": source.title,
                "visibility": source.sheet_state,
                "formula_count": 0,
                "no_cache": 0,
                "formulas_first_100": [],
                "style_switches_first_200": [],
            }
            summary["tabs"].append(meta)
            styles = {}
            rows = []
            if source.max_column and source.max_column > MAX_COLS:
                meta["column_limit"] = MAX_COLS
            # Do not trust a stale worksheet dimension as proof of an empty sheet.
            source.reset_dimensions()
            values.reset_dimensions()
            for i, (a, b) in enumerate(zip(source.rows, values.rows), 1):
                if i > MAX_ROWS:
                    meta["row_limit"] = MAX_ROWS
                    break
                if len(a) > MAX_COLS:
                    meta["column_limit"] = MAX_COLS
                cells = []
                for j, c in enumerate(a[:MAX_COLS], 1):
                    val = b[j - 1].value if len(b) >= j else None
                    addr = f"{col(j)}{i}"
                    if c.data_type == "f":
                        meta["formula_count"] += 1
                        meta["no_cache"] += int(val is None)
                        if len(meta["formulas_first_100"]) < 100:
                            meta["formulas_first_100"].append(
                                [addr, str(c.value)[:180], val is not None]
                            )
                    if c.value is not None:
                        style = getattr(c, "_style_id", None)
                        if (
                            j in styles
                            and styles[j] != style
                            and len(meta["style_switches_first_200"]) < 200
                        ):
                            meta["style_switches_first_200"].append([addr, styles[j], style])
                        styles[j] = style
                    cells.append(val)
                rows.append(cells)
            yield source.title, rows
    finally:
        formulas.close()
        cached.close()


def sheets(path, summary):
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        yield from excel(path, summary)
        return
    rows, meta = [], {"sheet": "text"}
    summary["tabs"].append(meta)
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, delimiter="\t" if path.suffix.lower() == ".tsv" else ",", strict=True)
        for i, row in enumerate(reader):
            if i == MAX_ROWS:
                meta["row_limit"] = MAX_ROWS
                break
            if len(row) > MAX_COLS:
                meta["column_limit"] = MAX_COLS
            rows.append(row[:MAX_COLS])
    yield "text", rows


def ranges(name, tab, rows):
    width = max(map(len, rows), default=0)
    for j in range(width):
        run = []
        for i in range(len(rows) + 1):
            v = numeric(rows[i][j]) if i < len(rows) and j < len(rows[i]) else None
            if v is not None:
                run.append(v)
                continue
            if len(run) >= 12:
                a = np.asarray(run[:MAX_LEN], dtype=np.float64)
                if len(set(a)) >= 6 and np.ptp(a) > 0:
                    yield (
                        {
                            "file": name,
                            "sheet": tab,
                            "col": col(j + 1),
                            "first": i + 1 - len(run),
                            "n": len(a),
                            "truncated": len(run) > len(a),
                        },
                        a,
                    )
            run = []


def addr(m, offset, n):
    c = m["col"]
    start = m["first"] + offset
    return f"{m['file']} · {m['sheet']}!{c}{start}:{c}{start + n - 1}"


def fit(x, y, tol=1e-8):
    """Fit on a prefix, test untouched tail. No post hoc tolerance fitting."""
    if len(x) != len(y) or len(x) < 12:
        return None
    cut = len(x) * 2 // 3
    a, b = x[:cut], y[:cut]
    u, v = a - a.mean(), b - b.mean()
    if np.ptp(a) <= 1e-15 or np.ptp(b) <= 1e-15 or len(set(x[cut:])) < 3:
        return None
    scale = float(u @ v / (u @ u))
    offset = float(b.mean() - scale * a.mean())
    threshold = tol * float(np.ptp(b))
    train_error = float(np.max(np.abs(scale * a + offset - b)))
    if train_error > threshold:
        return None
    test_error = float(np.max(np.abs(scale * x[cut:] + offset - y[cut:])))
    if test_error > threshold:
        return None
    return dict(
        scale=scale,
        offset=offset,
        fit_n=cut,
        holdout_n=len(x) - cut,
        fit_max_error=train_error,
        holdout_max_error=test_error,
        tolerance=threshold,
    )


def streams(seeds):
    for seed in seeds:
        for family, rng in (
            ("RandomState", np.random.RandomState),
            ("default_rng", np.random.default_rng),
        ):
            g = rng(seed)
            yield family, seed, "normal", g.standard_normal(MAX_LEN + 2)
            g = rng(seed)
            yield family, seed, "uniform", g.uniform(size=MAX_LEN + 2)


def families(hits):
    """Collapse findings sharing a column or the same candidate stream."""
    parent = {}

    def root(x):
        parent.setdefault(x, x)
        while x != parent[x]:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def column(address):
        import re

        return re.sub(r"\d+:[A-Z]+\d+$", "", address)

    for h in hits:
        base = (
            column(h["origin"])
            if h["type"] == "affine"
            else (h["family"], h["seed"], h["distribution"], h["skip"])
        )
        parent[root(column(h["target"]))] = root(base)
    groups = {}
    for i, h in enumerate(hits):
        groups.setdefault(root(column(h["target"])), []).append(i)
    return list(groups.values())


def screen(case, names):
    series, workbooks = [], {}
    for name in names:
        book = {"tabs": []}
        workbooks[name] = book
        try:
            for tab, rows in sheets(case.path(name), book):
                for spec, values in ranges(name, tab, rows):
                    if len(series) < MAX_SERIES:
                        series.append((spec, values))
                    else:
                        case.stats["series_not_scanned"] += 1
            case.done(name, "连续数值列与工作表结构")
            if any("column_limit" in t or "row_limit" in t for t in book["tabs"]):
                case.notes.append(f"{name} 超过行列上限，见 tables.json")
        except Exception as e:
            book["error"] = type(e).__name__
            case.notes.append(f"{name} 表格读取未完成（{type(e).__name__}）")
    if not workbooks:
        return
    hits = []
    candidate_streams = list(streams(SEEDS))
    total_rng, total_pair, suppressed = 0, 0, 0
    for spec, y in series:
        for family, seed, law, z in candidate_streams:
            for skip in (0, 1, 2):
                total_rng += 1
                result = fit(z[skip : skip + len(y)], y)
                if result:
                    hits.append(
                        {
                            "type": "rng",
                            "target": addr(spec, 0, len(y)),
                            "files": [spec["file"]],
                            "family": family,
                            "distribution": law,
                            "seed": seed,
                            "skip": skip,
                            **result,
                        }
                    )
    for (left, x), (right, y) in itertools.combinations(series, 2):
        # Regular grids often describe time, row numbers or plotting axes.
        if any(np.allclose(np.diff(v), np.diff(v)[0], rtol=1e-9, atol=1e-14) for v in (x, y)):
            suppressed += 1
            continue
        for lag in (0, -1, 1, -2, 2):
            i, j = max(0, lag), max(0, -lag)
            n = min(len(x) - i, len(y) - j)
            if n < 12:
                continue
            total_pair += 1
            result = fit(x[i : i + n], y[j : j + n])
            if result:
                hits.append(
                    {
                        "type": "affine",
                        "origin": addr(left, i, n),
                        "target": addr(right, j, n),
                        "files": [left["file"], right["file"]],
                        "lag": lag,
                        **result,
                    }
                )
                break
    case.stats.update(
        {
            "series_examined": len(series),
            "rng_comparisons": total_rng,
            "column_comparisons": total_pair,
            "regular_grid_pairs_skipped": suppressed,
            "numeric_candidates": len(hits),
        }
    )
    if any(x["truncated"] for x, _ in series) or case.stats["series_not_scanned"]:
        case.notes.append("数值列超出容量，仅检查前 96 段及每段前 512 项。")
    clusters = families(hits)
    case.stats["numeric_groups"] = len(clusters)
    save(
        case.dest / "tables.json",
        {
            "workbooks": workbooks,
            "series": [s for s, _ in series],
            "seeds": SEEDS,
            "offsets": [0, 1, 2],
            "families": ["RandomState", "default_rng"],
            "distributions": ["normal", "uniform"],
            "hits": hits,
            "groups_zero_based": clusters,
        },
    )
    for group in clusters[:40]:
        h = hits[group[0]]
        where = h["target"]
        if h["type"] == "rng":
            left = f"{h['family']}({h['seed']}) / {h['distribution']} / 跳过 {h['skip']} 项"
            title = "随机序列重合"
            alt = (
                "可能来自已披露模拟、缺失值填补、作图抖动或教学数据。多次搜索中的留出段仍属探索性证据。"
            )
        else:
            left, title = h["origin"], "跨列线性关系"
            alt = "先查共同对照、单位转换、同一源列、公式、导出顺序与绘图辅助列。"
        case.add(
            "numbers",
            "signal",
            title,
            [f for k in group for f in hits[k]["files"]],
            f"同列或同一候选序列关联 {len(group)} 次，示例为 {left} → {where}。"
            f"前 {h['fit_n']} 项拟合 y = {h['scale']:.10g}x + "
            f"({h['offset']:.10g})，后 {h['holdout_n']} 项最大偏差 {h['holdout_max_error']:.3g}。",
            alt,
            "对回原图与数据生成说明，再用未参与搜索的原始记录验证。",
            "tables.json",
        )
    if len(clusters) > 40:
        case.notes.append("正文只展示前 40 组数列匹配，全部候选见 tables.json。")
