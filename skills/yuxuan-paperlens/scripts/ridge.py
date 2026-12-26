"""Matched leakage sensitivity test for tabular regression. Does not execute user code."""

from __future__ import annotations

import numpy as np
from common import need, finite, save
from experiment import records


def ridge(case, spec, index):
    name = spec["file"]
    group, split, target = spec["entity"], spec["split"], spec["target"]
    features = spec["features"]
    need(isinstance(features, list) and 1 <= len(features) <= 128, "选择 1–128 个可解释数字特征")
    keys = [group, split, target] + features
    need(
        len(keys) == len(set(keys)) and all(isinstance(k, str) and k.strip() for k in keys),
        "字段不可重复，须将标签、划分、实体键排除在特征外",
    )
    penalty = finite(spec["penalty"])
    need(penalty > 0, "正则强度须为正且预先指定")
    rows = list(records(case.path(name), keys, 50000))
    entities = np.array([r[group].strip() for r in rows])
    folds = np.array([r[split].strip() for r in rows])
    need(set(folds) == {"train", "test"}, "只接收已冻结的 train 和 test")
    train, test = folds == "train", folds == "test"
    purge = train & ~np.isin(entities, entities[test])
    need(test.sum() >= 2 and purge.sum() >= 4, "测试集至少 2 行，去重叠后的训练集至少 4 行")
    x = np.array([[finite(r[k]) for k in features] for r in rows])
    y = np.array([finite(r[target]) for r in rows])

    def run(mask, shuffled=None):
        mean, scale = x[mask].mean(0), x[mask].std(0)
        scale[scale < 1e-12] = 1
        a, b = (x[mask] - mean) / scale, (x[test] - mean) / scale
        out = y[mask].copy()
        if shuffled is not None:
            np.random.default_rng(shuffled).shuffle(out)
        w = np.linalg.solve(a.T @ a + penalty * np.eye(a.shape[1]), a.T @ (out - out.mean()))
        pred = b @ w + out.mean()
        score = float(np.sqrt(np.mean((pred - y[test]) ** 2)))
        return pred, score

    raw, before = run(train)
    clean, after = run(purge)
    same_n, null = [], []
    for seed in range(16):
        selection = np.random.default_rng(600 + seed).choice(
            np.flatnonzero(train), size=purge.sum(), replace=False
        )
        same_n.append(run(np.isin(np.arange(len(rows)), selection))[1])
        null.append(run(purge, 900 + seed)[1])
    details = {
        "method": "ridge; training-only standardization and unpenalized intercept",
        "train": int(train.sum()),
        "purged_train": int(purge.sum()),
        "test": int(test.sum()),
        "removed_train_rows": (np.flatnonzero(train & ~purge) + 2).tolist(),
        "test_rows": (np.flatnonzero(test) + 2).tolist(),
        "penalty": penalty,
        "rmse_original": before,
        "rmse_purged": after,
        "control_rng": "numpy.random.default_rng",
        "size_matched_seeds": list(range(600, 616)),
        "label_shuffle_seeds": list(range(900, 916)),
        "rmse_size_matched": same_n,
        "rmse_label_shuffle": null,
        "predictions_original": raw.tolist(),
        "predictions_purged": clean.tolist(),
    }
    proof = f"training/ridge-{index:03d}.json"
    save(case.dest / proof, details)
    case.done(name, "同一测试集的独立岭回归重训、等样本量对照与标签置乱")
    case.stats["ridge_fits"] += 34
    case.add(
        "replicate",
        "control",
        "实体重叠敏感性 · 独立重训",
        [name],
        f"固定 {int(test.sum())} 条测试记录。剔除 {int(train.sum() - purge.sum())} 条实体重叠训练记录前后，"
        f"岭回归 RMSE 为 {before:.6g} 和 {after:.6g}。16 次等量随机缩减中位数 {np.median(same_n):.6g}，"
        f"16 次去重后训练标签置乱中位数 {np.median(null):.6g}。",
        "样本量、群体分布与训练目标都会影响差值。独立替代模型无法证明原模型使用了重叠样本。",
        "核对真实加载清单，并在同一作者模型上冻结参数和种子重试。",
        proof,
    )
