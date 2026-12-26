"""Review ledger, offline HTML and a content-addressed internal evidence package."""

from __future__ import annotations

import html
import importlib.metadata
import platform
import sys
import zipfile
from pathlib import Path

from common import VERSION, digest, need, read, save, walk, within

STATES = {
    "control": "对照结果",
    "signal": "筛查线索",
    "conflict": "条件冲突",
    "record": "原文对照",
    "clear": "已排除",
    "open": "待补证",
}
GROUPS = {
    "page": "原页复读",
    "rounding": "末位范围",
    "vector": "图面反演",
    "replay": "配对实验",
    "image": "图像配准",
    "code": "代码审阅",
    "numbers": "数据来源",
    "split": "数据划分",
    "versions": "版本轨迹",
    "replicate": "独立重训",
}
STATUS = {
    "open": "待补证",
    "excluded": "已排除",
    "difference": "已核实差异",
    "conditional": "限定条件下冲突",
}
CSS = """
:root{--ink:#112f35;--accent:#b3411e;--rule:#c5d5d0;--paper:#faf8f0;--muted:#42605b}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.65 system-ui,sans-serif}
main,header>div{max-width:1090px;margin:0 auto;padding:32px clamp(18px,5vw,62px)}
header{background:var(--ink);color:#fff}header p{color:#bce8d8}h1{font-size:clamp(28px,4vw,45px);line-height:1.24}
aside{padding:14px 18px;background:#e5efe7;border-left:4px solid #168268}a{color:#00685a;text-underline-offset:4px}
h2{margin:2em 0 .6em}h3{margin:0;font-size:21px}p{margin:.6em 0}
article,details{border-top:1px solid var(--rule);padding:22px 0;break-inside:avoid}
article p,td,summary,li,code,span{overflow-wrap:anywhere}b{color:var(--muted)}
small,.meta{color:var(--muted);font:14px/1.7 ui-monospace,monospace}
em{font:bold 14px system-ui;color:var(--accent);margin-right:12px}
code{font:14px/1.6 ui-monospace,monospace}img{width:100%;max-width:920px;margin:12px 0}
table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:9px 8px;border-bottom:1px solid var(--rule)}
summary{cursor:pointer;font-weight:bold}svg{width:100%;height:auto;max-width:860px;display:block}
nav{display:flex;flex-wrap:wrap;gap:1em}nav a{font-weight:650}
@media print{body{font-size:11pt;background:white}header{background:white;color:#112f35}header p{color:#42605b}nav{display:none}}
"""


def esc(s):
    return html.escape(str(s), quote=True)


def paired_chart(data):
    groups = data["conditions"]
    if len(groups) > 12:
        return ""
    limit = max([abs(s["mean"]) for s in groups.values()] + [1e-14])
    height = 52 * (len(groups) + 1) + 45
    out = [
        f'<svg viewBox="0 0 840 {height}" role="img" aria-label="各组配对优势，向右为候选误差更小">',
        '<text x="0" y="26" fill="#45645d" font-size="17">每个种子等权 · 基线误差减候选误差</text>',
        f'<line x1="436" y1="44" x2="436" y2="{height - 39}" stroke="#8b9f99"/>',
    ]
    for i, (key, s) in enumerate(groups.items()):
        y = 70 + 52 * i
        v = s["mean"]
        x = 436 + 218 * v / limit
        color = "#007766" if v >= 0 else "#bd4926"
        out.append(
            f'<text x="0" y="{y + 6}" font-size="17">{esc(key[:17])}</text>'
            f'<rect x="{min(436, x)}" y="{y - 11}" width="{abs(x - 436)}" height="22" fill="{color}"/>'
            f'<text x="680" y="{y + 6}" font-size="17" fill="{color}">{v:+.6g}</text>'
        )
    out.append(f'<text x="430" y="{height - 10}" fill="#45645d" font-size="15">0</text></svg>')
    return "".join(out)


def render(case, review):
    head = case.plan.get("title", "论文证据复核")
    status = "含人工或代理复核记录" if review else "机器初筛 · 待复核"
    pieces = [
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'\">",
        f"<title>{esc(head)}</title><style>{CSS}</style><body><header><div>",
        f"<p>PaperLens　/　{status}　/　内部证据包</p><h1>{esc(head)}</h1>",
        f"<p>登记 {len(case.manifest)} 份原件　·　{len(case.findings)} 条记录　·　"
        f"{len(case.notes) + len(case.skips)} 项覆盖说明</p></div></header><main>",
        '<nav><a href="#evidence">逐项证据</a><a href="#coverage">覆盖情况</a>'
        '<a href="ledger.json">结构化台账</a><a href="inputs.json">输入摘要</a>'
        '<a href="reproduce.txt">复核方法</a></nav>',
        "<p>证据编号用于定位，数量不代表独立问题数。所有结论只约束指定材料与条件，不能据此认定动机或个人责任。</p>",
    ]
    if case.plan.get("context"):
        pieces.append(f"<aside>{esc(case.plan['context'])}</aside>")
    if case.notes or case.skips:
        pieces.append('<p><a href="#coverage">部分材料或检查未覆盖，请先核对文末记录。</a></p>')
    if review:
        pieces.append(f"<h2>复核意见</h2><p>{esc(review['summary'])}</p>")
    pieces.append('<h2 id="evidence">逐项证据</h2>')
    if not case.findings:
        pieces.append("<p>没有生成证据条目。请先核对材料与检查范围，空结果不能证明研究可靠。</p>")
    rank = ["page", "rounding", "vector", "replay", "replicate", "image", "split", "code", "numbers", "versions"]
    for row in sorted(case.findings, key=lambda e: rank.index(e["kind"])):
        ident = row["id"]
        proof = row["proof"]
        pieces.append(
            f'<article id="{ident}"><div class="meta"><em>{STATES[row["state"]]}</em>'
            f"{ident}　/　{GROUPS[row['kind']]}</div><h3>{esc(row['title'])}</h3>"
            f"<p>{esc(row['observation'])}</p>"
        )
        if proof:
            if row["kind"] == "page":
                clip = read(within(case.dest, proof))
                view,detail = clip["renders"]
                pieces.append(
                    f'<p><a href="{esc(view["path"])}">在整页查看框选位置</a></p>'
                    f'<img alt="未叠加批注的框选局部" src="{esc(detail["path"])}">'
                    f'<details><summary>对照文字层（可能漏字或错位）</summary>'
                    f'<p>{esc(clip["text_hint"] or "此处未提取到文字，请看上图。")}</p></details>'
                )
            if proof.endswith(".png"):
                pieces.append(f'<img alt="两处原图与配准叠加结果" src="{esc(proof)}">')
            if row["kind"] == "replay":
                pieces.append(paired_chart(read(within(case.dest, proof))))
        pieces.append(
            f"<p><b>其他解释　</b>{esc(row['alternative'])}</p>"
            f"<p><b>下一项核查　</b>{esc(row['next'])}</p>"
        )
        if review and ident in review["items"]:
            decision = review["items"][ident]
            pieces.append(
                f"<aside><strong>{STATUS[decision['status']]}</strong>　{esc(decision['basis'])}"
                f"<p>反证检验　{esc(decision['countertest'])}</p>"
                f"<p>影响与限制　{esc(decision['limit'])}</p></aside>"
            )
        pieces.append('<p class="meta">' + esc("　·　".join(row["sources"])) + "</p>")
        if proof:
            pieces.append(f'<a href="{esc(proof)}">查验 {esc(proof)}</a>')
        pieces.append("</article>")
    pieces.append('<h2 id="coverage">实际覆盖与缺口</h2><ul>')
    for line in case.notes:
        pieces.append(f"<li>{esc(line)}</li>")
    for item in case.skips:
        pieces.append(f"<li>排除　{esc(item['name'])}　{esc(item['reason'])}</li>")
    pieces.append("</ul><table><tr><th>材料</th><th>执行过的步骤</th></tr>")
    for item in case.manifest:
        actions = [x["action"] for x in case.checks if x["source"] == item["name"]]
        pieces.append(
            f"<tr><td>{esc(item['name'])}</td><td>{esc(' / '.join(actions) or '只登记文件摘要')}</td></tr>"
        )
    pieces.append(
        "</table><h2>复查入口</h2><p>原件另存。台账、图像、片段和文件名仍可能含敏感内容，分享前应逐项授权和脱敏。</p>"
        '<p><a href="plan.json">复核计划</a>　<a href="environment.json">运行环境</a>　'
        '<a href="manifest.json">文件摘要清单</a>　<a href="anchors.json">来源线索</a></p>'
        "</main></body></html>"
    )
    return "\n".join(pieces)


def environment():
    packages = {}
    for package in [
        "numpy",
        "PyMuPDF",
        "openpyxl",
        "Pillow",
        "opencv-python",
        "opencv-python-headless",
        "opencv-contrib-python",
        "defusedxml",
    ]:
        try:
            packages[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            pass
    scripts = {p.name: digest(p) for p in sorted(Path(__file__).parent.glob("*.py"))}
    return {
        "python": platform.python_version(),
        "platform": sys.platform,
        "version": VERSION,
        "packages": packages,
        "scripts_sha256": scripts,
    }


def finish(case, review=None):
    case.stable()
    root = case.dest
    checked = {v["source"] for v in case.checks}
    for row in case.manifest:
        if row["name"] not in checked:
            case.notes.append(f"{row['name']} 只登记摘要，未做内容复核")
    save(root / "inputs.json", {"files": case.manifest, "skips": case.skips})
    save(root / "plan.json", case.plan)
    save(root / "environment.json", environment())
    save(
        root / "ledger.json",
        {
            "findings": case.findings,
            "coverage": case.checks,
            "limits": case.notes,
            "statistics": dict(case.stats),
        },
    )
    template = {
        "ledger_sha256": digest(root / "ledger.json"),
        "inputs_sha256": digest(root / "inputs.json"),
        "plan_sha256": digest(root / "plan.json"),
        "summary": "",
        "items": {
            f["id"]: {"status": "open", "basis": "", "countertest": "", "limit": ""}
            for f in case.findings
        },
    }
    save(root / "review-template.json", template)
    if review is not None:
        need(
            all(
                review.get(key) == template[key]
                for key in ("ledger_sha256", "inputs_sha256", "plan_sha256")
            ),
            "复核意见与本轮输入、计划或台账不同，停止关联",
        )
        need(
            isinstance(review.get("summary"), str) and review["summary"].strip(), "复核意见缺少总体结论"
        )
        need(
            isinstance(review.get("items"), dict)
            and review["items"]
            and set(review["items"]) <= set(template["items"]),
            "复核编号未知或缺失",
        )
        for entry in review["items"].values():
            need(entry["status"] in STATUS, "未知处置状态")
            need(
                all(
                    isinstance(entry[k], str) and entry[k].strip()
                    for k in ("basis", "countertest", "limit")
                ),
                "已复核的项目须写依据、反证检验和影响边界",
            )
        save(root / "review.json", review)
    save(root / "index.html", render(case, review))
    save(
        root / "reproduce.txt",
        "PaperLens " + VERSION + " · 内部复核\n"
        "先对照外部交接的 SHA-256，再执行 python paperlens.py verify 证据目录 --inputs 原件目录\n"
        "将工作目录设为同版 Skill 的 scripts，依照 environment.json 检查脚本摘要与依赖。\n"
        "重新分析用 python paperlens.py audit 原件目录 新目录 --plan 证据目录/plan.json"
        + (" --review 证据目录/review.json" if review else "")
        + "\n逐项比较 ledger.json、各项 proof 与点位。原件需另按 inputs.json 取回。\n"
        "证据包可能含图像、代码片段、相对路径、工作表名称和日志。仅供已获授权的内部复核。\n"
        "完整性校验能检查变化，不能验证作者身份、首次取得时间或研究真实性。",
    )
    files, _ = walk(root, strict=True)
    save(root / "manifest.json", {"format": "paperlens-1", "files": files})


def verify(root, inputs=None):
    need(plain_root(root), "证据目录不可为链接")
    record = read(within(root, "manifest.json"))
    if record["format"] == "paperlens-history-1":
        import timeline

        need(inputs is None, "台账复核请校验包中留存的输入表，不能使用论文原件目录")
        return timeline.verify(root,record)
    need(record["format"] == "paperlens-1", "不支持的清单类型")
    current, _ = walk(root, strict=True)
    current = [r for r in current if r["name"] != "manifest.json"]
    need(current == record["files"], "文件缺失、增添或摘要不一致")
    needed = {
        "inputs.json",
        "ledger.json",
        "index.html",
        "environment.json",
        "plan.json",
        "reproduce.txt",
        "anchors.json",
        "review-template.json",
    }
    need(needed <= {r["name"] for r in current}, "证据包核心文件不完整")
    source = read(within(root, "inputs.json"))
    sources = {f["name"] for f in source["files"]}
    need(bool(sources), "未登记原件")
    ledger = read(within(root, "ledger.json"))
    for item in ledger["findings"]:
        need(item["sources"] and set(item["sources"]) <= sources, "来源缺失")
        if item["proof"]:
            within(root, item["proof"])
    if inputs is not None:
        observed, excluded = walk(inputs)
        need(observed == source["files"] and excluded == source["skips"], "原始输入发生变化")
    return len(current), len(sources)


def plain_root(root):
    from common import plain

    return root.is_dir() and plain(root)


def bundle(root, dest):
    need(not dest.resolve().is_relative_to(root.resolve()), "压缩文件须位于证据目录之外")
    need(dest.suffix.lower() == ".zip", "输出须为 .zip")
    stamp = dest.with_suffix(dest.suffix + ".sha256")
    need(not dest.exists() and not stamp.exists(), "请提供新压缩包名")
    verify(root)
    files, _ = walk(root, strict=True)
    with zipfile.ZipFile(dest, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=7) as z:
        for row in files:
            name = row["name"]
            z.write(within(root, name), "evidence/" + name)
    with zipfile.ZipFile(dest) as z:
        import hashlib

        need(not z.testzip(), "压缩包检查失败")
        for row in files:
            content = z.read("evidence/" + row["name"])
            need(hashlib.sha256(content).hexdigest() == row["sha256"], "封包时内容发生变化")
    verify(root)
    fingerprint = digest(dest)
    save(stamp, fingerprint + "  " + dest.name)
    return fingerprint
