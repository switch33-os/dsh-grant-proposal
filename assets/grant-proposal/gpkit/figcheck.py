# -*- coding: utf-8 -*-
"""生成图的合规检查：dpi、物理尺寸、色彩模式、透明底。"""
from __future__ import annotations

import os

DEFAULT_DPI = 300


def _cm(px: int, dpi: float) -> float:
    return round(px / dpi * 2.54, 2) if dpi else 0.0


def check_png(path: str, max_width_cm: float = 15.0,
              max_height_cm: float = 15.0) -> dict:
    from PIL import Image
    rec = {"path": os.path.abspath(path), "name": os.path.basename(path),
           "issues": [], "ok": True}
    try:
        with Image.open(path) as im:
            w, h = im.size
            mode = im.mode
            dpi_info = im.info.get("dpi")
            if isinstance(dpi_info, (tuple, list)) and dpi_info:
                dpi = float(dpi_info[0])
                if dpi < 1:
                    dpi = DEFAULT_DPI
            else:
                dpi = None
            has_alpha = mode in ("RGBA", "LA") or (mode == "P" and "transparency" in im.info)
            corner_alpha = None
            if has_alpha and mode == "RGBA":
                corner_alpha = im.getpixel((0, 0))[3]
    except Exception as e:  # noqa: BLE001
        rec["ok"] = False
        rec["issues"].append(f"无法读取：{type(e).__name__}: {e}")
        return rec

    eff_dpi = dpi or DEFAULT_DPI
    rec.update({"width_px": w, "height_px": h, "mode": mode,
                "dpi": dpi, "width_cm": _cm(w, eff_dpi),
                "height_cm": _cm(h, eff_dpi)})
    if dpi is None:
        rec["issues"].append("PNG 未写入 dpi 元数据；打印时可能被默认按 96dpi 放大")
    elif dpi < 299:  # PNG 里 300dpi 常写成 299.9994，留 1dpi 容差
        rec["issues"].append(f"dpi={dpi:.0f} < 300，印刷版会偏糊")
    if rec["width_cm"] > max_width_cm + 0.05:
        rec["issues"].append(
            f"图宽 {rec['width_cm']}cm > 版心 {max_width_cm}cm，插入 Word 后必须手动缩放")
    if rec["height_cm"] > max_height_cm:
        rec["issues"].append(
            f"图高 {rec['height_cm']}cm > 建议上限 {max_height_cm}cm，易跨页")
    if mode not in ("RGB", "RGBA", "P"):
        rec["issues"].append(f"色彩模式 {mode} 不适合印刷，建议 RGB")
    if corner_alpha == 0:
        rec["issues"].append("背景透明，Word/PDF 中会透出底色；建议白底")
    rec["ok"] = not rec["issues"]
    return rec


def check_paths(paths, max_width_cm: float = 15.0, max_height_cm: float = 15.0) -> list[dict]:
    out = []
    for p in paths:
        if os.path.isdir(p):
            out.extend(check_paths([os.path.join(p, f) for f in sorted(os.listdir(p))
                                    if f.lower().endswith((".png", ".jpg", ".jpeg"))],
                                   max_width_cm, max_height_cm))
        elif os.path.isfile(p) and p.lower().endswith((".png", ".jpg", ".jpeg")):
            out.append(check_png(p, max_width_cm, max_height_cm))
    return out
