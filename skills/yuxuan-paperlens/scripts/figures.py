"""Review-level image registration. Return geometric support, not a misconduct score."""

from __future__ import annotations

from itertools import combinations
import io
import numpy as np

from common import need, save

MAX_IMAGES = 20
MAX_PIXELS = 24_000_000
EXT = (".png", ".tif", ".tiff", ".jpg", ".jpeg", ".webp", ".bmp")


def read_image(source):
    import cv2
    from PIL import Image, ImageOps

    with Image.open(source) as raw:
        need(raw.width * raw.height <= MAX_PIXELS, "图片超出像素上限")
        im = ImageOps.exif_transpose(raw).convert("RGBA")
        flat = Image.new("RGBA", im.size, "white")
        flat.alpha_composite(im)
        arr = np.asarray(flat.convert("L"))
    need(min(arr.shape) >= 80, "图像短边不足 80 像素")
    height, width = arr.shape
    factor = min(1, 1200 / max(height, width))
    if factor < 1:
        arr = cv2.resize(
            arr, (round(width * factor), round(height * factor)), interpolation=cv2.INTER_AREA
        )
    return arr, (width, height)


def features(arr, flip=False):
    import cv2

    view = np.ascontiguousarray(arr[:, ::-1]) if flip else arr
    pts, desc = cv2.SIFT_create(nfeatures=1400).detectAndCompute(view, None)
    return view, pts, desc


def compare(src, target, flipped=False):
    import cv2

    a, kp, desc = src
    b, kq, other = target
    if desc is None or other is None or min(len(desc), len(other)) < 10:
        return None
    candidates = cv2.BFMatcher(cv2.NORM_L2).knnMatch(desc, other, k=2)
    good = []
    taken = set()
    for m, n in sorted(candidates, key=lambda pair: pair[0].distance):
        if m.distance < 0.72 * n.distance and m.trainIdx not in taken:
            good.append(m)
            taken.add(m.trainIdx)
    if len(good) < 10:
        return None
    p = np.float32([kp[m.queryIdx].pt for m in good])
    q = np.float32([kq[m.trainIdx].pt for m in good])
    M, mask = cv2.estimateAffinePartial2D(
        p,
        q,
        method=cv2.RANSAC,
        ransacReprojThreshold=2.5,
        maxIters=2500,
        confidence=0.995,
        refineIters=10,
    )
    if M is None:
        return None
    inside = mask.ravel().astype(bool)
    if inside.sum() < 10 or inside.mean() < 0.45:
        return None
    p, q = p[inside], q[inside]
    if min(len(np.unique(z.round().astype(int), axis=0)) for z in (p, q)) < 8:
        return None
    if min(cv2.contourArea(cv2.convexHull(z)) for z in (p, q)) < 800:
        return None
    h, w = b.shape
    warped = cv2.warpAffine(a, M, (w, h))
    overlap = cv2.warpAffine(np.full_like(a, 255), M, (w, h)) > 250
    region = cv2.fillConvexPoly(np.zeros_like(b), cv2.convexHull(q).round().astype(np.int32), 1)
    valid = overlap & (region > 0)
    if int(valid.sum()) < 800:
        return None
    x, y = warped[valid].astype(float), b[valid].astype(float)
    if min(x.std(), y.std()) < 7:
        return None
    ncc = float(np.corrcoef(x, y)[0, 1])
    if ncc < 0.8:
        return None
    proj = p @ M[:, :2].T + M[:, 2]
    delta = np.linalg.norm(proj - q, axis=1)
    original = p.copy()
    if flipped:
        original[:, 0] = a.shape[1] - 1 - p[:, 0]
    overlay = np.dstack([b, b, b])
    overlay[overlap, 0] = warped[overlap]
    return (
        {
            "horizontal_flip_before_fit": flipped,
            "matrix_after_flip": M.tolist(),
            "inliers": int(inside.sum()),
            "putative": len(good),
            "r_mapped_gray": round(ncc, 6),
            "tested_pixels": int(valid.sum()),
            "median_error_px": float(np.median(delta)),
            "source_box_xywh": list(cv2.boundingRect(original)),
            "target_box_xywh": list(cv2.boundingRect(q)),
            "source_points": original.round(3).tolist(),
            "target_points": q.round(3).tolist(),
        },
        overlay,
    )


def visual(a, b, overlay, match, path):
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (1552, 588), "#112d36")
    draw = ImageDraw.Draw(image)
    for i, (arr, label, box) in enumerate(
        (
            (a, "A   /   original", match["source_box_xywh"]),
            (b, "B   /   original", match["target_box_xywh"]),
            (overlay, "A mapped to B   /   red vs cyan", None),
        )
    ):
        tile = Image.fromarray(arr).convert("RGB")
        if box:
            x, y, w, h = box
            g = ImageDraw.Draw(tile)
            g.rectangle((x, y, x + w, y + h), outline="#ff7643", width=max(2, int(tile.width / 160)))
        tile.thumbnail((496, 476))
        left = 16 + i * 512
        draw.text((left, 14), label, fill="#e9faf2", font_size=22)
        image.paste(tile, (left + (496 - tile.width) // 2, 48 + (476 - tile.height) // 2))
    draw.text(
        (16, 536),
        f"Inliers {match['inliers']} / {match['putative']}     "
        f"Mirror {match['horizontal_flip_before_fit']}     "
        f"Median error {match['median_error_px']:.2f} px     "
        f"Local r {match['r_mapped_gray']:.4f}     Candidate only",
        fill="#a8ead6",
        font_size=22,
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)


def scan(case, names, embedded):
    import cv2

    cv2.setNumThreads(1)
    cv2.setRNGSeed(937)
    candidates = [(f, f, case.path(f)) for f in names] + embedded
    views = []
    report = {"inputs": [], "matches": [], "skipped": []}
    for name, location, file in candidates:
        if len(views) >= MAX_IMAGES:
            report["skipped"].append([location, "达到图像上限"])
            continue
        try:
            a, size = read_image(io.BytesIO(file) if isinstance(file, bytes) else file)
            normal, mirrored = features(a), features(a, True)
            if normal[2] is None or len(normal[1]) < 10:
                report["skipped"].append([location, "纹理点过少"])
                continue
            views.append((name, location, normal, mirrored))
            report["inputs"].append(
                {
                    "source": location,
                    "original_size": size,
                    "working_wh": [a.shape[1], a.shape[0]],
                    "points": len(normal[1]),
                }
            )
            case.done(name, f"{location} 提取局部特征")
        except Exception as exc:
            report["skipped"].append([location, type(exc).__name__])
    for (fa, la, normal, rev), (fb, lb, target, _) in combinations(views, 2):
        case.stats["image_pairs"] += 1
        matches = [v for v in (compare(normal, target), compare(rev, target, True)) if v is not None]
        if not matches:
            continue
        match, overlay = max(matches, key=lambda m: m[0]["inliers"])
        match.update(source=la, target=lb)
        report["matches"].append(match)
        proof = f"figures/pair-{len(report['matches']):03d}.png"
        visual(normal[0], target[0], overlay, match, case.dest / proof)
        match["overlay"] = proof
        case.add(
            "image",
            "signal",
            "局部图像可配准",
            [fa, fb],
            f"{la} ↔ {lb}。水平镜像 {match['horizontal_flip_before_fit']}，"
            f"几何内点 {match['inliers']}/{match['putative']}，"
            f"中位定位偏差 {match['median_error_px']:.3f} px，局部灰度相关 {match['r_mapped_gray']:.4f}。",
            "先排除同图放大、共享对照、标尺文字、相同底图、重复导出和图例。候选区域经过选择，相关性不等于独立检验。",
            "核对两处图注与原始未裁剪材料，独立查看边界外纹理。坐标及变换见 images.json。",
            proof,
        )
    if report["skipped"]:
        case.notes.append(f"有 {len(report['skipped'])} 张图片未参与匹配，逐项原因见 images.json。")
    case.stats["image_candidates"] = len(report["matches"])
    save(case.dest / "images.json", report)
