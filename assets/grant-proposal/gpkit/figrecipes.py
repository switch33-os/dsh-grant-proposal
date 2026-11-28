# -*- coding: utf-8 -*-
"""声明式图表 recipe：给 JSON，出图；不再复制粘贴 matplotlib 代码。

支持 recipe：
  bars       纵向柱状（带数值标签）
  barh       横向排名柱状（右侧可带来源列）
  grouped    分组柱状（多系列）
  line       多系列折线
  donut_pair 双环形图（左右对照）
  flow       纵向流程链（右侧标注）
  layers     分层架构条（含高亮层）
  timeline   时间轴
  matrix     表格矩阵（政策对照等）

所有 recipe 共用 figstyle 的字体/配色/保存规范。
"""
from __future__ import annotations

import hashlib
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Patch, Rectangle  # noqa: E402

from . import figstyle as S  # noqa: E402

RECIPES = ("bars", "barh", "grouped", "line", "donut_pair",
           "flow", "layers", "timeline", "matrix")


# ---------------------------------------------------------------- helpers
def _wrap(s: str, n: int) -> str:
    s = str(s or "")
    if n <= 0 or len(s) <= n:
        return s
    lines = [s[i:i + n] for i in range(0, len(s), n)]
    return "\n".join(lines)


def _fmt(v, suffix=""):
    if isinstance(v, float):
        s = f"{v:g}"
    else:
        s = str(v)
    return f"{s}{suffix}"


def _title(ax, text, **kw):
    if text:
        ax.set_title(text, loc="left", fontsize=9.6, color=S.INK, pad=8, **kw)


# ---------------------------------------------------------------- recipes
def r_bars(spec, path, dpi):
    d = spec.get("data", {})
    o = spec.get("options", {})
    labels = d.get("labels") or [str(i + 1) for i in range(len(d.get("values", [])))]
    values = [float(v) for v in d.get("values", [])]
    colors = d.get("colors") or o.get("colors") or [S.TEAL] * len(values)
    if len(colors) < len(values):
        colors = list(colors) + [S.TEAL] * (len(values) - len(colors))
    fig = S.new_figure(spec.get("size_cm", S.DEFAULT_SIZE_CM))
    fig.subplots_adjust(left=0.10, right=0.97, top=0.88, bottom=0.18)
    ax = fig.add_subplot(111)
    S.style_ax(ax, grid_axis=o.get("grid_axis", "y"))
    x = np.arange(len(values))
    bars = ax.bar(x, values, width=o.get("bar_width", 0.5), color=colors, zorder=3)
    suffix = o.get("value_suffix", "")
    for b, v in zip(bars, values):
        ax.text(b.get_x() + b.get_width() / 2, v, _fmt(v, suffix),
                ha="center", va="bottom", fontsize=o.get("label_fontsize", 10),
                color=S.INK, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels([_wrap(l, o.get("label_wrap", 0)) or l for l in labels],
                       fontsize=o.get("xtick_fontsize", 8.5), color=S.INK)
    if o.get("ylim"):
        ax.set_ylim(*o["ylim"])
    if o.get("ymax") is not None:
        ax.set_ylim(0, o["ymax"])
    if o.get("hide_yticks"):
        ax.set_yticks([])
        ax.spines["left"].set_visible(False)
    _title(ax, o.get("title", ""))
    S.source_note(fig, spec.get("source", ""))
    return S.save(fig, path, dpi, spec.get("size_cm"))


def r_barh(spec, path, dpi):
    d = spec.get("data", {})
    o = spec.get("options", {})
    items = d.get("items", [])
    if not items:
        raise ValueError("barh 需要 data.items")
    suffix = o.get("value_suffix", "%")
    fig = S.new_figure(spec.get("size_cm", (15.0, 8.5)))
    fig.subplots_adjust(left=o.get("left", 0.30), right=0.97, top=0.90, bottom=0.22)
    ax = fig.add_subplot(111)
    S.style_ax(ax, grid_axis="y")
    ys = np.arange(len(items))[::-1]
    threshold = o.get("threshold")
    c_hi, c_lo = o.get("color_high", S.ORANGE), o.get("color_low", S.ORANGE_L)
    note_x = o.get("note_x")
    for yy, it in zip(ys, items):
        v = float(it.get("value", 0))
        col = it.get("color") or (c_hi if (threshold is not None and v >= threshold) else c_lo)
        ax.barh(yy, v, height=o.get("bar_height", 0.5), color=col, zorder=3)
        ax.text(v + o.get("label_pad", 1.8), yy, _fmt(v, suffix), va="center",
                ha="left", fontsize=o.get("label_fontsize", 10),
                color=S.INK, fontweight="bold")
        note = it.get("note")
        if note and note_x is not None:
            ax.text(note_x, yy, str(note), va="center", ha="left",
                    fontsize=7.4, color=S.MUTED)
    ax.set_yticks(ys)
    ax.set_yticklabels([_wrap(it.get("label", ""), o.get("label_wrap", 18))
                        for it in items], fontsize=o.get("ytick_fontsize", 8.6), color=S.INK)
    ax.set_xlim(0, o.get("xmax", max(float(i.get("value", 0)) for i in items) * 1.45))
    if o.get("xticks"):
        ax.set_xticks(o["xticks"])
    if o.get("xlabel"):
        ax.set_xlabel(o["xlabel"], fontsize=8, color=S.MUTED, labelpad=4)
    ax.grid(axis="y", visible=False)
    _title(ax, o.get("title", ""))
    S.source_note(fig, spec.get("source", ""))
    return S.save(fig, path, dpi, spec.get("size_cm"))


def r_grouped(spec, path, dpi):
    d = spec.get("data", {})
    o = spec.get("options", {})
    labels = d.get("labels", [])
    series = d.get("series", [])
    if not series:
        raise ValueError("grouped 需要 data.series")
    n = len(series)
    fig = S.new_figure(spec.get("size_cm", (15.0, 9.0)))
    fig.subplots_adjust(left=0.10, right=0.97, top=0.88, bottom=0.20)
    ax = fig.add_subplot(111)
    S.style_ax(ax, grid_axis="y")
    x = np.arange(len(labels))
    total_w = 0.72
    bw = total_w / n
    colors = o.get("colors") or S.PALETTE
    for i, s in enumerate(series):
        vals = [float(v) for v in s.get("values", [])]
        off = (i - (n - 1) / 2) * bw
        bars = ax.bar(x + off, vals, width=bw * 0.92,
                      color=s.get("color", colors[i % len(colors)]),
                      label=s.get("name", f"系列{i + 1}"), zorder=3)
        if o.get("show_values"):
            for b, v in zip(bars, vals):
                ax.text(b.get_x() + b.get_width() / 2, v, _fmt(v, o.get("value_suffix", "")),
                        ha="center", va="bottom", fontsize=7.2, color=S.INK)
    ax.set_xticks(x)
    ax.set_xticklabels([_wrap(l, o.get("label_wrap", 0)) or l for l in labels],
                       fontsize=8.5, color=S.INK)
    if o.get("ymax") is not None:
        ax.set_ylim(0, o["ymax"])
    if o.get("ylabel"):
        ax.set_ylabel(o["ylabel"], fontsize=8, color=S.MUTED)
    ax.legend(frameon=False, fontsize=7.6, ncol=o.get("legend_cols", n))
    _title(ax, o.get("title", ""))
    S.source_note(fig, spec.get("source", ""))
    return S.save(fig, path, dpi, spec.get("size_cm"))


def r_line(spec, path, dpi):
    d = spec.get("data", {})
    o = spec.get("options", {})
    xs = d.get("x", [])
    series = d.get("series", [])
    if not series:
        raise ValueError("line 需要 data.series")
    fig = S.new_figure(spec.get("size_cm", (15.0, 8.5)))
    fig.subplots_adjust(left=0.10, right=0.97, top=0.88, bottom=0.20)
    ax = fig.add_subplot(111)
    S.style_ax(ax, grid_axis="y")
    colors = o.get("colors") or S.PALETTE
    for i, s in enumerate(series):
        ys = [float(v) for v in s.get("values", [])]
        ax.plot(range(len(ys)) if not xs else xs[:len(ys)], ys, marker=o.get("marker", "o"),
                markersize=4, linewidth=1.6,
                color=s.get("color", colors[i % len(colors)]),
                label=s.get("name", f"系列{i + 1}"))
    if xs:
        ax.set_xticks(xs if len(xs) <= 12 else xs[::max(1, len(xs) // 10)])
        ax.set_xticklabels([str(v) for v in (xs if len(xs) <= 12 else xs[::max(1, len(xs) // 10)])],
                           fontsize=8.2)
    if o.get("xlabel"):
        ax.set_xlabel(o["xlabel"], fontsize=8, color=S.MUTED)
    if o.get("ylabel"):
        ax.set_ylabel(o["ylabel"], fontsize=8, color=S.MUTED)
    if o.get("ymax") is not None:
        ax.set_ylim(0, o["ymax"])
    ax.legend(frameon=False, fontsize=7.6, ncol=o.get("legend_cols", len(series)))
    _title(ax, o.get("title", ""))
    S.source_note(fig, spec.get("source", ""))
    return S.save(fig, path, dpi, spec.get("size_cm"))


def r_donut_pair(spec, path, dpi):
    d = spec.get("data", {})
    o = spec.get("options", {})
    panels = d.get("panels", [])
    if not panels:
        raise ValueError("donut_pair 需要 data.panels")
    fig = S.new_figure(spec.get("size_cm", (15.0, 7.8)))
    axes = fig.subplots(1, len(panels))
    if len(panels) == 1:
        axes = [axes]
    fig.subplots_adjust(top=0.86, bottom=0.36, wspace=0.25, left=0.04, right=0.96)
    for ax, p in zip(axes, panels):
        items = p.get("items", [])
        vals = [float(i.get("value", 0)) for i in items]
        colors = p.get("colors") or o.get("colors") or S.PALETTE[:len(vals)]
        ax.pie(vals, colors=colors, startangle=90, counterclock=False,
               wedgeprops=dict(width=0.40, edgecolor="white", linewidth=2))
        ax.text(0, 0.08, str(p.get("center_top", "")), ha="center", va="center",
                fontsize=13, color=S.INK, fontweight="bold")
        ax.text(0, -0.17, str(p.get("center_bottom", "")), ha="center", va="center",
                fontsize=7.6, color=S.MUTED)
        ax.set_title(p.get("title", ""), fontsize=9.5, color=S.INK, pad=10)
        ax.legend([f"{i.get('label', '')}  {_fmt(i.get('value', ''), o.get('value_suffix', '%'))}"
                   for i in items], loc="upper center", bbox_to_anchor=(0.5, -0.02),
                  ncol=1, frameon=False, fontsize=7.8, handlelength=0.9, labelspacing=0.45)
    S.source_note(fig, spec.get("source", ""))
    return S.save(fig, path, dpi, spec.get("size_cm"))


def r_flow(spec, path, dpi):
    d = spec.get("data", {})
    o = spec.get("options", {})
    stages = d.get("stages", [])
    if not stages:
        raise ValueError("flow 需要 data.stages")
    callouts = d.get("callouts", [])
    footer = d.get("footer")
    fig = S.new_figure(spec.get("size_cm", (15.0, 12.0)))
    ax = fig.add_subplot(111)
    fig.subplots_adjust(left=0.015, right=0.985, top=0.985, bottom=0.015)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    n = len(stages)
    top = 98.0
    gap = o.get("gap", 3.4)
    h = min(o.get("box_height", 9.0), (92.0 - gap * (n - 1)) / n)
    xs, w = o.get("box_x", 2.0), o.get("box_w", 54.0)
    centers = []
    for i, st in enumerate(stages):
        y = top - i * (h + gap)
        ax.add_patch(FancyBboxPatch((xs, y - h), w, h,
                                    boxstyle="round,pad=0.35,rounding_size=0.9",
                                    linewidth=1.0, edgecolor=S.TEAL,
                                    facecolor="#EAF1F2", zorder=3))
        ax.text(xs + 2.4, y - h * 0.36, st.get("title", ""), fontsize=o.get("title_fontsize", 9.6),
                color=S.INK, fontweight="bold", va="center")
        if st.get("desc"):
            ax.text(xs + 2.4, y - h * 0.74, st["desc"], fontsize=o.get("desc_fontsize", 7.6),
                    color=S.MUTED, va="center")
        centers.append(y - h / 2)
        if i < n - 1:
            ax.annotate("", xy=(xs + w / 2, y - h - gap + 0.5),
                        xytext=(xs + w / 2, y - h - 0.5),
                        arrowprops=dict(arrowstyle="-|>", color=S.TEAL, lw=1.1))
    for c in callouts:
        idx = int(c.get("index", 0))
        if idx >= len(centers):
            continue
        y = centers[idx]
        bx = xs + w + 5
        bw = 100 - bx - 2
        bh = max(h * 0.9, 5.5)
        ax.add_patch(FancyBboxPatch((bx, y - bh / 2), bw, bh,
                                    boxstyle="round,pad=0.3,rounding_size=0.8",
                                    linewidth=0.8, edgecolor="#D9D4C7",
                                    facecolor=S.PAPER, zorder=2))
        ax.text(bx + 2.0, y + bh * 0.16, c.get("title", ""), fontsize=7.6,
                color=S.ORANGE, fontweight="bold", va="center")
        ax.text(bx + 2.0, y - bh * 0.16, _wrap(c.get("desc", ""), o.get("callout_wrap", 16)),
                fontsize=7.0, color="#4A555C", va="center", linespacing=1.45)
        ax.annotate("", xy=(bx - 0.4, y), xytext=(xs + w + 0.6, y),
                    arrowprops=dict(arrowstyle="-", color="#B9B3A4", lw=0.7,
                                    ls=(0, (2, 2))))
    if footer:
        bh = 10.0
        ax.add_patch(FancyBboxPatch((xs, 2.0), 96, bh,
                                    boxstyle="round,pad=0.3,rounding_size=0.8",
                                    linewidth=0.9, edgecolor="#B9B3A4",
                                    facecolor="#F1EEE6", zorder=2))
        ax.text(50, 2.0 + bh * 0.66, footer.get("title", ""), fontsize=8.4,
                color=S.INK, fontweight="bold", ha="center", va="center")
        ax.text(50, 2.0 + bh * 0.28, _wrap(footer.get("text", ""), o.get("footer_wrap", 46)),
                fontsize=7.2, color=S.MUTED, ha="center", va="center")
    S.source_note(fig, spec.get("source", ""), y=0.002)
    return S.save(fig, path, dpi, spec.get("size_cm"))


def r_layers(spec, path, dpi):
    d = spec.get("data", {})
    o = spec.get("options", {})
    rows = d.get("rows", [])
    if not rows:
        raise ValueError("layers 需要 data.rows")
    fig = S.new_figure(spec.get("size_cm", (15.0, 11.0)))
    ax = fig.add_subplot(111)
    fig.subplots_adjust(left=0.015, right=0.985, top=0.985, bottom=0.015)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")
    n = len(rows)
    gap = o.get("gap", 2.2)
    h = min(o.get("box_height", 15.0), (92.0 - gap * (n - 1)) / n)
    y = 95.0
    for r in rows:
        hi = bool(r.get("highlight"))
        fill = S.ORANGE_LL if hi else "#F3F6F6"
        edge = S.ORANGE if hi else "#D9D4C7"
        ax.add_patch(FancyBboxPatch((2, y - h), 96, h,
                                    boxstyle="round,pad=0.3,rounding_size=0.9",
                                    linewidth=1.5 if hi else 0.9,
                                    edgecolor=edge, facecolor=fill, zorder=2))
        accent = S.ORANGE if hi else S.TEAL
        ax.add_patch(Rectangle((2.6, y - h + 1.4), 0.9, h - 2.8,
                               linewidth=0, facecolor=accent, zorder=3))
        ax.text(5.2, y - h / 2, _wrap(r.get("name", ""), o.get("name_wrap", 8)),
                fontsize=9.2, color=S.INK, fontweight="bold", va="center")
        lines = []
        if r.get("tech"):
            lines.append((r["tech"], 7.6, "#3A4A52", False))
        if r.get("risk"):
            lines.append((r["risk"], 6.9, S.MUTED, False))
        if r.get("extra"):
            lines.append((r["extra"], 7.2, S.ORANGE, True))
        n = len(lines)
        step = min(3.4, (h - 3.0) / max(n, 1))
        start = y - h / 2 + (n - 1) * step / 2
        for k, (txt, fs, col, bold) in enumerate(lines):
            ax.text(25.0, start - k * step, _wrap(txt, o.get("tech_wrap", 34)),
                    fontsize=fs, color=col, va="center",
                    fontweight="bold" if bold else "normal")
        y -= h + gap
    if d.get("note"):
        ax.text(3, 1.6, _wrap(d["note"], o.get("note_wrap", 60)), fontsize=6.8,
                color=S.MUTED, va="bottom")
    S.source_note(fig, spec.get("source", ""), y=0.002)
    return S.save(fig, path, dpi, spec.get("size_cm"))


def r_timeline(spec, path, dpi):
    d = spec.get("data", {})
    o = spec.get("options", {})
    points = d.get("points", [])
    if not points:
        raise ValueError("timeline 需要 data.points")
    fig = S.new_figure(spec.get("size_cm", (15.0, 6.0)))
    ax = fig.add_subplot(111)
    fig.subplots_adjust(left=0.02, right=0.98, top=0.90, bottom=0.10)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")
    yy = o.get("axis_y", 45)
    ax.annotate("", xy=(98, yy), xytext=(2, yy),
                arrowprops=dict(arrowstyle="-|>", color=S.MUTED, lw=1.2))
    n = len(points)
    step = 94.0 / max(1, n)
    for i, p in enumerate(points):
        x = 3 + step * (i + 0.5)
        hi = bool(p.get("highlight"))
        col = S.ORANGE if hi else S.TEAL
        ax.plot([x], [yy], marker="o", markersize=7.5 if hi else 6,
                color=col, zorder=4, markeredgecolor="white", markeredgewidth=1.2)
        up = i % 2 == 0
        ty = yy + 16 if up else yy - 16
        ax.plot([x, x], [yy + (1.8 if up else -1.8), ty - (3 if up else -3)],
                color=col, lw=0.8, ls=(0, (2, 2)))
        ax.text(x, ty, _wrap(p.get("label", ""), o.get("label_wrap", 10)),
                ha="center", va="center", fontsize=o.get("label_fontsize", 8.2),
                color=S.INK, fontweight="bold" if hi else "normal", linespacing=1.4)
        if p.get("note"):
            ax.text(x, ty + (10 if up else -10), _wrap(p["note"], o.get("note_wrap", 12)),
                    ha="center", va="center", fontsize=6.8, color=S.MUTED, linespacing=1.35)
    if o.get("title"):
        ax.text(2, 96, o["title"], fontsize=9.6, color=S.INK, fontweight="bold", va="top")
    S.source_note(fig, spec.get("source", ""), y=0.01)
    return S.save(fig, path, dpi, spec.get("size_cm"))


def r_matrix(spec, path, dpi):
    d = spec.get("data", {})
    o = spec.get("options", {})
    cols = d.get("cols", [])
    rows = d.get("rows", [])
    if not cols or not rows:
        raise ValueError("matrix 需要 data.cols 与 data.rows")
    widths = o.get("col_widths") or [1.0 / len(cols)] * len(cols)
    total = sum(widths)
    widths = [w / total for w in widths]
    fig = S.new_figure(spec.get("size_cm", (15.0, 9.0)))
    ax = fig.add_subplot(111)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.94, bottom=0.02)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    nrow = len(rows) + 1
    rh = 1.0 / nrow
    # 表头
    x = 0.0
    for j, c in enumerate(cols):
        ax.add_patch(Rectangle((x, 1 - rh), widths[j], rh, facecolor=S.TEAL,
                               edgecolor="white", linewidth=1.0))
        ax.text(x + widths[j] / 2, 1 - rh / 2, str(c), ha="center", va="center",
                fontsize=o.get("header_fontsize", 8.6), color="white", fontweight="bold")
        x += widths[j]
    for i, row in enumerate(rows):
        y = 1 - rh * (i + 2)
        x = 0.0
        bg = "#F7F5EF" if i % 2 else "white"
        for j, cell in enumerate(row[:len(cols)]):
            ax.add_patch(Rectangle((x, y), widths[j], rh, facecolor=bg,
                                   edgecolor="#E4DFD2", linewidth=0.8))
            fs = o.get("cell_fontsize", 7.4)
            ax.text(x + widths[j] / 2, y + rh / 2, _wrap(cell, o.get("cell_wrap", 8)),
                    ha="center", va="center", fontsize=fs, color=S.INK, linespacing=1.35)
            x += widths[j]
    if o.get("title"):
        ax.text(0.0, 1.02, o["title"], fontsize=9.6, color=S.INK, fontweight="bold", va="bottom")
    S.source_note(fig, spec.get("source", ""), y=0.005)
    return S.save(fig, path, dpi, spec.get("size_cm"))


_DISPATCH = {
    "bars": r_bars, "barh": r_barh, "grouped": r_grouped, "line": r_line,
    "donut_pair": r_donut_pair, "flow": r_flow, "layers": r_layers,
    "timeline": r_timeline, "matrix": r_matrix,
}


# ---------------------------------------------------------------- 校验 / 渲染
REQUIRED_KEYS = {"bars": ["data.values"], "barh": ["data.items"],
                 "grouped": ["data.series"], "line": ["data.series"],
                 "donut_pair": ["data.panels"], "flow": ["data.stages"],
                 "layers": ["data.rows"], "timeline": ["data.points"],
                 "matrix": ["data.cols", "data.rows"]}


def validate(spec: dict) -> list[str]:
    errs = []
    if not isinstance(spec, dict):
        return ["spec 必须是 JSON 对象"]
    r = spec.get("recipe")
    if r not in RECIPES:
        errs.append(f"recipe 必须是 {', '.join(RECIPES)} 之一，当前为 {r!r}")
        return errs
    for path in REQUIRED_KEYS.get(r, []):
        cur = spec
        for k in path.split("."):
            if not isinstance(cur, dict) or k not in cur:
                errs.append(f"{r} 缺少必填字段 {path}")
                break
            cur = cur[k]
    size = spec.get("size_cm")
    if size is not None and (not isinstance(size, (list, tuple)) or len(size) != 2):
        errs.append("size_cm 必须是 [宽, 高]（厘米）")
    else:
        w, h = size or S.DEFAULT_SIZE_CM
        if not (4 <= w <= 17):
            errs.append(f"图宽 {w}cm 超出常规范围（4—17cm），版心通常 14.5—15cm")
        if not (2 <= h <= 24):
            errs.append(f"图高 {h}cm 超出常规范围（2—24cm）")
    return errs


def spec_hash(spec: dict) -> str:
    payload = json.dumps(spec, ensure_ascii=False, sort_keys=True) + "|" + S.STYLE_VERSION
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def render(spec: dict, outdir: str, dpi: int = S.DEFAULT_DPI,
           force: bool = False) -> dict:
    """渲染单张图。返回 {status: rendered|cached|error, ...}。"""
    errs = validate(spec)
    if errs:
        return {"status": "error", "id": spec.get("id"), "errors": errs}
    out = spec.get("out")
    if not out:
        out = f"{spec.get('id', 'fig')}.png"
    if not os.path.splitext(out)[1]:
        out += ".png"
    path = out if os.path.isabs(out) else os.path.join(outdir, out)
    h = spec_hash(spec)
    meta_path = os.path.splitext(path)[0] + ".meta.json"
    if (not force) and os.path.exists(path) and os.path.exists(meta_path):
        try:
            with open(meta_path, encoding="utf-8") as f:
                old = json.load(f)
            if old.get("spec_hash") == h:
                return {**old, "status": "cached"}
        except Exception:  # noqa: BLE001
            pass
    S.apply(dpi)
    try:
        meta = _DISPATCH[spec["recipe"]](spec, path, dpi)
    except Exception as e:  # noqa: BLE001
        return {"status": "error", "id": spec.get("id"), "errors": [f"{type(e).__name__}: {e}"]}
    meta.update({
        "spec_hash": h, "id": spec.get("id"), "recipe": spec["recipe"],
        "caption": spec.get("caption", ""), "source": spec.get("source", ""),
        "status": "rendered",
    })
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    return meta


def render_manifest(manifest_path: str, outdir: str | None = None,
                    dpi: int = S.DEFAULT_DPI, force: bool = False) -> list[dict]:
    with open(manifest_path, encoding="utf-8") as f:
        man = json.load(f)
    base = os.path.dirname(os.path.abspath(manifest_path))
    outdir = outdir or os.path.join(base, man.get("outdir", "figs"))
    os.makedirs(outdir, exist_ok=True)
    max_w = man.get("max_width_cm")
    results = []
    for spec in man.get("figs", []):
        spec = dict(spec)
        size = list(spec.get("size_cm") or man.get("size_cm") or S.DEFAULT_SIZE_CM)
        # 版心比声明宽度窄时，直接收窄，避免“图出完了才发现超宽”
        if max_w and size[0] > float(max_w):
            size[0] = float(max_w)
        spec["size_cm"] = size
        results.append(render(spec, outdir, dpi, force))
    return results
