#!/usr/bin/env python3
"""PaperLens — trace a claim, challenge it, preserve the record."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from common import VERSION, Case, need, read
import packet


def plan_check(plan):
    need(isinstance(plan, dict), "计划须为 JSON 对象")
    allowed = {"title", "context", "sources", "vectors", "replays", "splits", "versions", "ridge", "pages", "rounding"}
    need(set(plan) <= allowed, "未知计划字段")
    for key in ("title", "context"):
        if key in plan:
            need(isinstance(plan[key], str), "标题与背景须为文本")
    schema = {
        "pages": {"file", "page", "box", "label", "question"},
        "rounding": {"file", "label", "metric", "reference", "observed", "reported"},
        "vectors": {
            "pdf",
            "page",
            "label",
            "reference",
            "x_ticks",
            "y_ticks",
            "x_tolerance",
            "y_tolerance",
            "roi",
            "diameter_pt",
            "fill_rgb",
            "declared_scale",
        },
        "sources": {"file", "origin", "version"},
        "versions": {"a", "b"},
        "replays": {"file"},
        "splits": {"file", "group", "key"},
        "ridge": {"file", "entity", "split", "features", "target", "penalty"},
    }
    optional = {"vectors": {"model"}, "replays": {"metric", "contrast"}, "pages": {"sha256"}}
    need(isinstance(plan.get("pages", []), list) and len(plan.get("pages", [])) <= 60, "每轮最多复读 60 处原页")
    for key, required in schema.items():
        rows = plan.get(key, [])
        need(isinstance(rows, list) and len(rows) <= 1000, f"{key} 应为数组，至多 1000 条")
        for i, item in enumerate(rows, 1):
            need(
                isinstance(item, dict) and required <= set(item) <= required | optional.get(key, set()),
                f"{key} 第 {i} 项字段错误",
            )
    return plan


def audit(root, dest, plan=None, review=None):
    import experiment
    import figures
    import recheck
    import ridge
    import sources
    import tables

    case = Case(root, dest, plan_check({} if plan is None else plan))
    plan = case.plan
    for source in plan.get("sources", []):
        case.path(source["file"])
        need(all(isinstance(v, str) and v.strip() for v in source.values()), "来源说明不能为空")
    embedded = sources.collect(case)
    for key, action in (
        ("pages", recheck.page_anchor),
        ("rounding", recheck.rounding),
        ("versions", sources.versions),
        ("vectors", experiment.trace),
        ("splits", sources.splits),
        ("replays", experiment.replay),
        ("ridge", ridge.ridge),
    ):
        for i, spec in enumerate(plan.get(key, []), 1):
            action(case, spec, i)
    reserved = {r["file"] for key in ("replays", "splits", "ridge") for r in plan.get(key, [])}
    reserved |= {r["reference"] for r in plan.get("vectors", [])}
    names = sorted(case.paths)
    tables.screen(
        case,
        [
            p
            for p in names
            if p not in reserved and p.lower().endswith((".xlsx", ".xlsm", ".csv", ".tsv"))
        ],
    )
    pictures = [n for n in names if n.lower().endswith(figures.EXT)]
    if pictures or embedded:
        try:
            figures.scan(case, pictures, embedded)
        except ImportError as e:
            case.notes.append(f"图像依赖未安装，未完成配准（{e.name}）。")
    if case.stats["pdf_image_objects_skipped"]:
        case.notes.append("部分 PDF 对象因尺寸、编码或数量限制未提取，见 ledger.json 计数。")
    packet.finish(case, review)
    packet.verify(dest, root)
    return case


def describe(case):
    print(
        f"登记 {len(case.manifest)} 份材料，{len(case.findings)} 条记录，"
        f"{len(case.notes) + len(case.skips)} 项覆盖说明。"
    )
    print(case.dest / "index.html")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    subs = parser.add_subparsers(dest="action", required=True)
    ex = subs.add_parser("demo", help="生成合成材料并重训、取证和封包")
    ex.add_argument("output", type=Path)
    lab = subs.add_parser("recheck-demo", help="生成原页、末位复算和更正台账演练")
    lab.add_argument("output", type=Path)
    merge = subs.add_parser("collate", help="按论文、版本和问题归组并依次回放更正")
    merge.add_argument("records", type=Path)
    merge.add_argument("output", type=Path)
    merge.add_argument("--changes", type=Path)
    search = subs.add_parser("lookup", help="联网查一个公开 DOI，写入新 JSON 文件")
    search.add_argument("doi")
    search.add_argument("output", type=Path)
    run = subs.add_parser("audit", help="只读输入目录，离线生成新证据目录")
    run.add_argument("inputs", type=Path)
    run.add_argument("output", type=Path)
    run.add_argument("--plan", type=Path)
    run.add_argument("--review", type=Path)
    verify = subs.add_parser("verify", help="验证证据目录，按需重查原件")
    verify.add_argument("evidence", type=Path)
    verify.add_argument("--inputs", type=Path)
    pack = subs.add_parser("bundle", help="只压缩派生证据，另记 SHA-256")
    pack.add_argument("evidence", type=Path)
    pack.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "lookup":
            import sources

            need(not args.output.exists(), "元数据目标已存在")
            need(sources.lookup(args.doi, args.output), "来源均未返回相符记录，见失败日志")
            print(args.output)
        elif args.action == "collate":
            import timeline

            summary = timeline.collate(args.records, args.output, args.changes)
            print(f"归组前 {summary['rows']} 条，归组后 {summary['groups']} 组，当前 {summary['active']} 组。")
            print(args.output / "index.html")
        elif args.action == "recheck-demo":
            import workshop

            workshop.create(args.output)
            print(args.output / "evidence" / "index.html")
            print(args.output / "history" / "index.html")
        elif args.action == "demo":
            import demo

            root, plan = demo.create(args.output)
            case = audit(root, args.output / "evidence", plan)
            describe(case)
            print(packet.bundle(case.dest, args.output / "evidence.zip"))
        elif args.action == "audit":
            plan = read(args.plan) if args.plan else None
            review = read(args.review) if args.review else None
            case = audit(args.inputs, args.output, plan, review)
            describe(case)
        elif args.action == "bundle":
            print(packet.bundle(args.evidence, args.output))
        else:
            n, m = packet.verify(args.evidence, args.inputs)
            print(
                f"已核对 {n} 个派生文件。"
                + (f"已核对 {m} 份原件。" if args.inputs else "未提供原件，未核输入。")
            )
    except (ValueError, OSError, KeyError, TypeError, IndexError, ImportError, RuntimeError) as e:
        parser.error(f"{type(e).__name__} · {e}。未完成时不要使用残留目录，修正后换新目录重跑。")


if __name__ == "__main__":
    for output in (sys.stdout, sys.stderr):
        if hasattr(output, "reconfigure"):
            output.reconfigure(encoding="utf-8")
    main()
