"""File ownership and provenance for one local review. Only accept ordinary files."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import stat
from collections import Counter
from pathlib import Path, PurePosixPath

VERSION = "1.1.0"
LIMIT = 128 * 1024 * 1024


def need(condition, message):
    if not condition:
        raise ValueError(message)


def plain(path):
    info = path.lstat()
    return not (stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400)


def rel(name):
    need(
        isinstance(name, str) and name.isprintable() and 0 < len(name) < 600,
        "文件名为空、过长或包含控制字符",
    )
    need(not any(s in name for s in ("\\", ":", "\x00")), "使用相对路径和正斜线")
    need(
        all(
            part not in ("", ".", "..")
            and not part.endswith((" ", "."))
            and not re.fullmatch(r"(?:CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])(?:\..*)?", part, re.I)
            for part in name.split("/")
        ),
        "文件名不能越出材料目录或引用保留设备",
    )
    return PurePosixPath(name)


def within(root, name):
    root = Path(root).resolve()
    file = root
    for part in rel(name).parts:
        file = file / part
        need(plain(file), "拒绝符号链接和目录联接")
    need(file.is_file() and file.resolve().is_relative_to(root), "须为材料目录内的普通文件")
    return file


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as fp:
        for block in iter(lambda: fp.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as fp:
        if isinstance(data, str):
            fp.write(data.rstrip() + "\n")
        else:
            json.dump(data, fp, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False)
            fp.write("\n")


def unique(pairs):
    obj = dict(pairs)
    need(len(pairs) == len(obj), "JSON 字段重复")
    return obj


def read(path, limit=12_000_000):
    need(path.is_file() and path.stat().st_size <= limit, "JSON 文件不可用或过大")
    return json.loads(
        path.read_text(encoding="utf-8-sig"),
        object_pairs_hook=unique,
        parse_constant=lambda s: need(False, "不接受非有限值"),
    )


def finite(value):
    value = float(value)
    need(math.isfinite(value), "数据含非有限值")
    return value


def walk(root, *, strict=False):
    root = Path(root).resolve(strict=True)
    need(root.is_dir(), "输入必须是目录")
    blocked = {".git", ".venv", "__pycache__", "node_modules", ".ssh", ".env"}
    result, skipped, seen = [], [], set()

    def failure(e):
        if strict:
            raise e
        skipped.append({"name": "目录不可读", "reason": type(e).__name__})

    for folder, dirs, files in os.walk(root, topdown=True, onerror=failure, followlinks=False):
        here = Path(folder)
        for name in sorted(dirs + files):
            path = here / name
            local = path.relative_to(root).as_posix()
            try:
                rel(local)
                need(plain(path), "链接或目录联接")
                need(local.casefold() not in seen, "大小写重名")
                seen.add(local.casefold())
                if not strict:
                    need(
                        name.lower() not in blocked
                        and not name.startswith(".env")
                        and not name.lower().endswith((".pem", ".key", ".p12", ".pfx")),
                        "排除配置、密钥或环境目录",
                    )
                if name in dirs:
                    continue
                need(path.is_file(), "非常规文件")
                size = path.stat().st_size
                if not strict:
                    need(size <= LIMIT, "大于 128 MiB，须单独复核")
                result.append({"name": local, "bytes": size, "sha256": digest(path)})
            except (OSError, ValueError) as e:
                if strict:
                    raise
                if name in dirs:
                    dirs.remove(name)
                skipped.append(
                    {"name": local, "reason": str(e) if isinstance(e, ValueError) else type(e).__name__}
                )
    return sorted(result, key=lambda x: x["name"]), sorted(skipped, key=lambda x: x["name"])


class Case:
    def __init__(self, root, dest, plan):
        self.root = root.resolve(strict=True)
        self.dest = dest.resolve()
        need(not self.dest.is_relative_to(self.root), "输出目录须在输入之外")
        need(not self.dest.exists(), "请使用全新的输出目录")
        self.plan = plan
        self.manifest, self.skips = walk(self.root)
        need(self.manifest, "没有可读的普通文件")
        self.paths = {r["name"] for r in self.manifest}
        self.files = {r["name"]: r for r in self.manifest}
        self.stats = Counter()
        self.notes, self.findings, self.checks = [], [], []
        self.dest.mkdir(parents=True, exist_ok=False)

    def path(self, name):
        need(name in self.paths, "材料未登记或被排除")
        return within(self.root, name)

    def done(self, name, action):
        self.checks.append({"source": name, "action": action})

    def add(self, kind, state, title, sources, observation, alternative, next_step, proof=None):
        need(state in ("signal", "conflict", "control", "clear", "open", "record"), "未知状态")
        need(sources and all(n in self.paths for n in sources), "发现必须指向已记录的原件")
        if proof:
            within(self.dest, proof)
        uid = f"E{len(self.findings) + 1:03d}"
        self.findings.append(
            {
                "id": uid,
                "kind": kind,
                "state": state,
                "title": title,
                "sources": sorted(set(sources)),
                "observation": observation,
                "alternative": alternative,
                "next": next_step,
                "proof": proof,
            }
        )
        return uid

    def stable(self):
        now, skipped = walk(self.root)
        need(now == self.manifest and skipped == self.skips, "运行期间原件发生变化，本轮不能封包")
