# -*- coding: utf-8 -*-
"""统一图表样式：字体、配色、尺寸、保存规范。

设计目标：把“反复复制画图代码”收敛成一次配置。所有 recipe 共用这里的
rcParams、调色板与 save()，图与图之间的字体/配色/留白才不会漂移。
"""
from __future__ import annotations

import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

# 中文优先字体栈；缺字时自动降级，不报错。
FONT_STACK = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC",
              "Source Han Sans SC", "WenQuanYi Zen Hei", "DejaVu Sans"]
FONT_FAMILY = "sans-serif"

# 与作者既有申报书图一致的配色（低饱和、印刷友好）
INK = "#1A2B33"
MUTED = "#6B7A82"
TEAL = "#2A6F7F"
TEAL_L = "#9DC0C9"
TEAL_LL = "#D7E5E9"
ORANGE = "#C4603C"
ORANGE_L = "#E7B39D"
ORANGE_LL = "#F7E4DC"
GRID = "#DCD8CC"
PAPER = "#FAF8F2"
WHITE = "#FFFFFF"

PALETTE = [TEAL, ORANGE, TEAL_L, ORANGE_L, "#4E8E9C", "#8FA9A0",
           "#B9B3A4", "#6B7A82"]

STYLE_VERSION = "1.0.0"
DEFAULT_DPI = 300
DEFAULT_SIZE_CM = (15.0, 9.0)


def cm(v: float) -> float:
    """厘米 → 英寸。"""
    return v / 2.54


def apply(dpi: int = DEFAULT_DPI) -> None:
    plt.rcParams.update({
        "font.sans-serif": FONT_STACK,
        "font.family": FONT_FAMILY,
        "axes.unicode_minus": False,
        "figure.facecolor": WHITE,
        "axes.facecolor": WHITE,
        "savefig.facecolor": WHITE,
        "savefig.dpi": dpi,
        "figure.dpi": 100,
        "font.size": 9,
        "axes.titlesize": 10,
        "axes.labelsize": 8.5,
        "xtick.labelsize": 8.5,
        "ytick.labelsize": 8.5,
        "legend.fontsize": 7.6,
        "axes.edgecolor": GRID,
        "axes.linewidth": 0.8,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "text.color": INK,
        "axes.labelcolor": MUTED,
        "lines.linewidth": 1.4,
        "patch.linewidth": 0.8,
    })


def style_ax(ax, grid_axis: str | None = "x") -> None:
    """去掉上/右边框，弱化网格。"""
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=8.5, length=3)
    if grid_axis:
        ax.grid(axis=grid_axis, color=GRID, linewidth=0.7, alpha=0.75)
        ax.set_axisbelow(True)
    else:
        ax.grid(False)


def source_note(fig, text: str, y: float = 0.012) -> None:
    """左下角“资料来源”。"""
    if not text:
        return
    fig.text(0.012, y, text, fontsize=7.2, color="#7C848C", ha="left", va="bottom")


def save(fig, path: str, dpi: int = DEFAULT_DPI, fit_cm=None) -> dict:
    """保存 PNG：白底、300dpi、RGB；超出 fit_cm 时等比缩到框内。

    bbox_inches="tight" 会改变最终物理尺寸，所以这里再做一次“收口”：
    只会缩小、不会放大，保证成品不超过给定的宽高（通常取 size_cm）。
    """
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.savefig(path, dpi=dpi, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)
    from PIL import Image
    with Image.open(path) as im:
        im = im.convert("RGB")
        w, h = im.size
        if fit_cm:
            fit_w = float(fit_cm[0]) / 2.54 * dpi
            fit_h = float(fit_cm[1]) / 2.54 * dpi
            scale = min(1.0, fit_w / max(w, 1), fit_h / max(h, 1))
            if scale < 0.998:
                w2 = max(1, int(round(w * scale)))
                h2 = max(1, int(round(h * scale)))
                im = im.resize((w2, h2), Image.LANCZOS)
                w, h = w2, h2
        im.save(path, optimize=True, dpi=(dpi, dpi))
    return {
        "path": os.path.abspath(path),
        "width_px": w, "height_px": h, "dpi": dpi,
        "width_cm": round(w / dpi * 2.54, 2),
        "height_cm": round(h / dpi * 2.54, 2),
    }


def new_figure(size_cm=DEFAULT_SIZE_CM):
    w, h = size_cm
    return plt.figure(figsize=(cm(w), cm(h)))
