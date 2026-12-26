"""Read-only document, source-code, version and split checks."""

from __future__ import annotations

import ast
from collections import defaultdict
import difflib
import re
from urllib.request import Request, urlopen
from urllib.parse import quote
import json

from common import need, save
from experiment import records

TEXT = (".txt", ".md", ".tex", ".r", ".py", ".m", ".bib", ".json", ".yaml", ".yml")
DOI = re.compile(r"10\.\d{4,9}/[-._;()/:\w]+", re.I)
LINK = re.compile(
    r"https?://(?:github\.com|zenodo\.org|osf\.io|doi\.org|[\w.]*figshare\.com)/[^\s<>?]+", re.I
)
ANCHOR = re.compile(
    r"data availability|code availability|supplement(?:al|ary)|retract(?:ion|ed)|"
    r"correction|erratum|repository|data access|原始数据|补充材料|更正|撤稿|勘误|代码可用",
    re.I,
)


def paper(case, name, embedded, anchors):
    import pymupdf

    path = case.path(name)
    locations = []
    with pymupdf.open(path) as doc:
        need(not doc.needs_pass, "PDF 受保护")
        if len(doc) > 160:
            case.notes.append(f"{name} 只处理前 160 页")
        for p in range(min(160, len(doc))):
            page = doc[p]
            raw = page.get_text("text", sort=True)
            if not raw.strip():
                case.notes.append(f"{name} 第 {p + 1} 页未提取文字，需看原图或 OCR。")
            cite(name, f"p.{p + 1} ", raw, anchors)
            for entry in page.get_images(full=True):
                xref, _, w, h = entry[:4]
                if xref <= 0 or min(w, h) < 80 or w * h > 24_000_000:
                    case.stats["pdf_image_objects_skipped"] += 1
                    continue
                where = f"{name} p.{p + 1} xref={xref}"
                if any(e[0] == name and e[1].endswith(f" xref={xref}") for e in embedded):
                    case.stats["pdf_same_object_references"] += 1
                    locations.append([where, "共享同一 PDF 对象，未重复计为独立图片"])
                    continue
                if len(embedded) >= 20 or sum(len(row[-1]) for row in embedded) >= 64_000_000:
                    case.stats["pdf_image_objects_skipped"] += 1
                    continue
                pixels = doc.extract_image(xref)
                if not pixels:
                    case.notes.append(f"{where} 图像编码未解出。")
                    continue
                embedded.append((name, where, pixels["image"]))
                locations.append([where, [w, h]])
        case.done(name, f"PDF 文字和图像索引 {min(160, len(doc))}/{len(doc)} 页")
    anchors["pdf_images"].extend(locations)


def cite(name, prefix, body, anchors):
    for i, line in enumerate(body.splitlines(), 1):
        found = DOI.findall(line) + LINK.findall(line)
        if not found and not ANCHOR.search(line):
            continue
        if len(anchors["lines"]) >= 2000:
            anchors["truncated"] = True
            break
        anchors["lines"].append(
            {
                "file": name,
                "where": f"{prefix}L{i}",
                "excerpt": line[:400],
                "candidates": [v.rstrip(".,;。") for v in found[:8]],
            }
        )


def inspect_code(case, name, body):
    tree = ast.parse(body, filename="source.py")
    locations = []
    lines = body.splitlines()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Call, ast.If, ast.Assign, ast.AugAssign, ast.Compare)):
            continue
        text = ast.get_source_segment(body, node) if len(body) < 8000 else None
        snippet = text[:500] if text else lines[node.lineno - 1][:500]
        if isinstance(node, ast.If):
            snippet = ast.unparse(node.test)[:500]
        if isinstance(node, ast.Call):
            fun = ast.unparse(node.func).lower()
            if fun.endswith(
                ("rand", "randn", "normal", "uniform", "seed", "random", "randint", "choice")
            ):
                locations.append([node.lineno, "random", snippet])
        if re.search(r"test|holdout|评测集|测试集", snippet, re.I) and re.search(
            r"max\(|min\(|sort|best|early.stop|checkpoint|save\(|argmax|argmin|\.fit\(|fit_transform",
            snippet,
            re.I,
        ):
            locations.append([node.lineno, "selection", snippet])
        if len(locations) >= 300:
            case.notes.append(f"{name} 静态位置只保留前 300 处")
            break
    case.done(name, "Python AST 仅读取，不执行")
    selected = sorted({str(x[0]) for x in locations if x[1] == "selection"}, key=int)
    if selected:
        case.add(
            "code",
            "signal",
            "测试指标与选择逻辑相邻",
            [name],
            f"{name} 第 {', '.join(selected[:15])} 行附近出现测试集标识和选择或拟合操作。",
            "命名可能指验证集、未使用的函数或展示排序，文本共现不能证明实际选模。",
            "沿变量从划分索引追到评测调用和保存条件，核对真实命令与检查点记录。",
            None,
        )
    return locations


def collect(case):
    anchors = {"lines": [], "pdf_images": [], "truncated": False}
    embedded, code = [], {}
    for name in sorted(case.paths):
        path = case.path(name)
        try:
            if name.lower().endswith(".pdf"):
                paper(case, name, embedded, anchors)
            elif name.lower().endswith(TEXT):
                need(path.stat().st_size <= 4_000_000, "文本超出静态上限")
                body = path.read_text(encoding="utf-8-sig")
                cite(name, "", body, anchors)
                case.done(name, "DOI、数据声明与公开附件位置")
                if name.lower().endswith(".py"):
                    need(len(body) <= 1_000_000, "代码超出静态上限")
                    code[name] = inspect_code(case, name, body)
        except Exception as e:
            case.notes.append(f"{name} 文档或源码读取不完整（{type(e).__name__}）")
    if anchors["truncated"]:
        case.notes.append("来源定位只记录前 2000 行命中。")
    case.stats["source_anchors"] = len(anchors["lines"])
    save(case.dest / "anchors.json", anchors)
    save(case.dest / "code.json", code)
    for finding in case.findings:
        if finding["kind"] == "code":
            finding["proof"] = "code.json"
    return embedded


def versions(case, spec, i):
    files = [spec["a"], spec["b"]]
    texts = []
    for name in files:
        f = case.path(name)
        if name.lower().endswith(".pdf"):
            import pymupdf

            with pymupdf.open(f) as doc:
                need(len(doc) <= 160 and not doc.needs_pass, "版本对照超限或不可读")
                lines = []
                for page in doc:
                    raw = page.get_text("text", sort=True)
                    need(raw.strip(), "版本对照含无文字层页面，请先核查原页")
                    lines.extend(f"p.{page.number + 1} {x}" for x in raw.splitlines())
        else:
            need(name.lower().endswith(TEXT) and f.stat().st_size < 4_000_000, "版本格式不支持")
            lines = f.read_text(encoding="utf-8-sig").splitlines()
        need(len(lines) < 50000, "版本行数超限")
        texts.append(lines)
        case.done(name, "版本逐行差异")
    patch = list(difflib.unified_diff(*texts, fromfile=files[0], tofile=files[1], lineterm=""))
    proof = f"versions/change-{i:03d}.txt"
    save(case.dest / proof, "\n".join(patch) if patch else "未发现文本行差异。")
    case.add(
        "versions",
        "record",
        "版本原文对照",
        files,
        f"按计划顺序 {files[0]} → {files[1]}，差异块 {sum(s.startswith('@@') for s in patch)} 个。",
        "分页、排版与文字提取也能改变差异行，同名文件未必有先后关系。",
        "核对投稿日、正式版、勘误和各版图注，再定位第一次实质变化。",
        proof,
    )


def splits(case, spec, index):
    name, key, group = spec["file"], spec["key"], spec["group"]
    need(key != group, "样本列和划分列不能相同")
    groups = defaultdict(lambda: defaultdict(list))
    for i, row in enumerate(records(case.path(name), [key, group]), 2):
        groups[row[key].strip()][row[group].strip()].append(i)
    all_groups = sorted({g for v in groups.values() for g in v})
    need(2 <= len(all_groups) <= 200, "需有两组及以上有效划分，最多 200 组")
    conflicts = [dict(rows=dict(by)) for by in groups.values() if len(by) > 1]
    proof = f"splits/intersections-{index:03d}.json"
    save(
        case.dest / proof,
        {
            "source": name,
            "key": key,
            "groups": all_groups,
            "distinct": len(groups),
            "overlap_count": len(conflicts),
            "overlap_locations": conflicts,
        },
    )
    case.add(
        "split",
        "signal" if conflicts else "control",
        "跨集合样本键交集",
        [name],
        f"{name} 按 {key} 对 {group} 分组，共 {len(groups)} 个唯一键，{len(conflicts)} 个跨组出现。",
        "有可能是合法重复测量、折号复用或同名异物。键不重叠也无法排除近重复与预处理泄漏。",
        "核对同一轮划分、实体层标识及实际加载清单，再做按实体重划分试验。",
        proof,
    )
    case.done(name, "划分键交叉复核")


def request_record(url):
    req = Request(
        url,
        headers={
            "User-Agent": "PaperLens/1.0 (public DOI metadata review)",
            "Accept": "application/json",
        },
    )
    with urlopen(req, timeout=20) as f:
        raw = f.read(6_000_001)
        need(len(raw) <= 6_000_000, "元数据过大")
    return json.loads(raw)


def lookup(doi, out):
    doi = doi.strip().lower().removeprefix("https://doi.org/")
    need(DOI.fullmatch(doi) and len(doi) <= 255, "只接受单条公开 DOI")
    key = quote(doi, safe="/")
    report = {"doi": doi, "publisher": "https://doi.org/" + doi, "records": {}}
    for service, url in (
        ("crossref", "https://api.crossref.org/works/" + key),
        ("datacite", "https://api.datacite.org/dois/" + key),
        ("openalex", "https://api.openalex.org/works/https://doi.org/" + key),
    ):
        try:
            data = request_record(url)
            if service == "crossref":
                obj = data["message"]
                fields = (
                    "DOI",
                    "title",
                    "URL",
                    "link",
                    "relation",
                    "update-to",
                    "updated-by",
                    "published",
                    "resource",
                )
            elif service == "datacite":
                obj = data["data"]["attributes"]
                fields = (
                    "doi",
                    "titles",
                    "url",
                    "relatedIdentifiers",
                    "rightsList",
                    "version",
                    "published",
                )
            else:
                obj = data
                fields = (
                    "doi",
                    "title",
                    "open_access",
                    "is_retracted",
                    "primary_location",
                    "best_oa_location",
                )
            got = str(obj.get("DOI", obj.get("doi", ""))).lower().removeprefix("https://doi.org/")
            need(got == doi, "返回标识不一致")
            report["records"][service] = {"endpoint": url, "record": {k: obj.get(k) for k in fields}}
        except Exception as e:
            report["records"][service] = {
                "endpoint": url,
                "unverified": type(e).__name__,
                "http_status": getattr(e, "code", None),
            }
    save(out, report)
    return any("record" in entry for entry in report["records"].values())
