"""A local, replayable record of human grouping and amendments. Never rate a person."""

from __future__ import annotations

from collections import Counter
import csv
import io

from common import digest, need, read, save, walk, within
from packet import CSS, esc

KEY = ("paper", "version", "group")
FIELDS = (*KEY, "evidence", "status", "where", "basis")
CHANGE = (*KEY, "revision", "before", "after", "where", "reason")
LABEL = {"direct": "原文可核", "conditional": "有条件", "missing": "缺材料", "withdrawn": "已撤回"}
MAX_BYTES = 9_000_000


def load(path, keys):
    need(path.is_file() and path.stat().st_size <= MAX_BYTES, "表格不可读或过大")
    data = path.read_bytes()
    parser = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    need(parser.fieldnames and sorted(parser.fieldnames) == sorted(keys), f"列名必须为 {', '.join(keys)}")
    try:
        rows = []
        for row in parser:
            need(len(rows) < 20_000, "每张表最多 20000 条")
            rows.append(row)
        return rows
    except csv.Error as err:
        raise ValueError(f"CSV 第 {parser.line_num} 行格式错误") from err


def identity(row, keys):
    need(isinstance(row, dict) and set(row) == set(keys), "CSV 字段数量不匹配")
    for key in keys:
        v = row[key]
        need(
            isinstance(v, str)
            and 0 < len(v) <= (2000 if key in ("basis", "where", "reason") else 160)
            and v == v.strip()
            and v.isprintable(),
            f"{key} 为空、过长、带控制字符或首尾空格",
        )
    return tuple(row[k] for k in KEY)


def replay(rows, changes):
    need(
        isinstance(rows, list)
        and 0 < len(rows) <= 20_000
        and isinstance(changes, list)
        and len(changes) <= 20_000,
        "记录数量不合法",
    )
    groups = {}
    ids = set()
    for r in rows:
        key = identity(r, FIELDS)
        unique = (*key[:2], r["evidence"])
        need(unique not in ids, "同一论文同一版本的证据号重复")
        ids.add(unique)
        need(
            r["status"] in LABEL and r["status"] != "withdrawn",
            "初始状态应为 direct、conditional 或 missing",
        )
        item = groups.setdefault(
            key,
            {
                "paper": key[0],
                "version": key[1],
                "group": key[2],
                "status": r["status"],
                "evidence": [],
                "changes": [],
            },
        )
        need(
            item["status"] == r["status"],
            "同组须给出一致的组级状态。证据强度不一时先人工拆组或确认组级条件",
        )
        item["evidence"].append(r)
    for r in changes:
        key = identity(r, CHANGE)
        need(key in groups, "更正项与原论文、版本或问题组不匹配")
        item = groups[key]
        need(r["revision"] == str(len(item["changes"]) + 1), "每组更正序号从 1 连续递增，禁止覆盖或跳号")
        need(r["before"] == item["status"] and r["after"] in LABEL, "更正状态过期或目标状态无效")
        item["changes"].append(r)
        item["status"] = r["after"]
    ordered = [groups[k] for k in sorted(groups)]
    levels = Counter(i["status"] for i in ordered)
    counts = {
        "papers": len({k[0] for k in groups}),
        "versions": len({k[:2] for k in groups}),
        "rows": len(rows),
        "groups": len(groups),
        "active": len(groups) - levels["withdrawn"],
        "revisions": len(changes),
        "status": {s: levels[s] for s in LABEL},
    }
    return counts, ordered


def render(c, items):
    lines = [
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">',
        """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">""",
        f"<title>PaperLens · 更正台账</title><style>{CSS}</style><body><header><div><p>PaperLens　/　内部复核</p>",
        f"<h1>{c['papers']} 篇 · 当前 {c['active']} 组</h1>",
        f"<p>{c['versions']} 份版本　/　{c['rows']} 条记录　/　{c['groups']} 组　/　{c['revisions']} 次更正</p></div></header><main>",
        "<p>按论文、版本和人工指定的问题号归组。数量用于安排复核，不能据此认定研究失实或个人责任。原记录仅供追溯，同组以后续最新更正为准。</p>",
        "<nav>"
        + "".join(
            f'<a href="#{s}">{label} {c["status"][s]}</a>' for s, label in LABEL.items() if c["status"][s]
        )
        + "</nav>",
        '<p><a href="counts.json">仅计数的 JSON</a>　<a href="groups.json">含证据的完整台账</a></p>',
    ]
    for key, label in LABEL.items():
        if not c["status"][key]:
            continue
        lines.append(f'<h2 id="{key}">{label} {c["status"][key]}</h2>')
        for item in items:
            if item["status"] != key:
                continue
            lines.append("<article><h3>" + " · ".join(esc(item[k]) for k in KEY) + "</h3>")
            for rev in reversed(item["changes"]):
                lines.append(
                    f"<aside>第 {esc(rev['revision'])} 次 · {LABEL[rev['before']]} → {LABEL[rev['after']]} · {esc(rev['where'])}<p>{esc(rev['reason'])}</p></aside>"
                )
            if item["changes"]:
                lines.append("<details><summary>原记录，已被更正</summary>")
            for e in item["evidence"]:
                lines.append(f"<p><b>{esc(e['evidence'])}　{esc(e['where'])}</b><br>{esc(e['basis'])}</p>")
            if item["changes"]:
                lines.append("</details>")
            lines.append("</article>")
    return "\n".join(lines + ["</main></body></html>"]) + "\n"


def collate(records, dest, changes=None):
    need(not dest.exists(), "请用新目录保留各轮快照")
    source = {"records": digest(records)}
    if changes:
        source["changes"] = digest(changes)
    r = load(records, FIELDS)
    a = load(changes, CHANGE) if changes else []
    counts, groups = replay(r, a)
    need(
        source["records"] == digest(records) and (not changes or source["changes"] == digest(changes)),
        "读取时来源表改变",
    )
    dest.mkdir(parents=True, exist_ok=False)
    save(dest / "events.json", {"input_sha256": source, "records": r, "changes": a})
    save(dest / "groups.json", groups)
    save(dest / "counts.json", counts)
    save(dest / "index.html", render(counts, groups))
    save(dest / "manifest.json", {"format": "paperlens-history-1", "files": walk(dest, strict=True)[0]})
    verify(dest, read(dest / "manifest.json"))
    return counts


def verify(root, record):
    files = [f for f in walk(root, strict=True)[0] if f["name"] != "manifest.json"]
    need(
        files == record["files"]
        and {f["name"] for f in files} == {"events.json", "groups.json", "counts.json", "index.html"},
        "更正台账文件变动",
    )
    data = read(within(root, "events.json"), 64_000_000)
    counts, groups = replay(data["records"], data["changes"])
    need(
        counts == read(within(root, "counts.json"))
        and groups == read(within(root, "groups.json"), 80_000_000),
        "更正回放结果不同",
    )
    need(
        render(counts, groups) == within(root, "index.html").read_bytes().decode("utf-8"), "页面与台账不符"
    )
    return len(files), 0
