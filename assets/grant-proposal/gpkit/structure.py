# -*- coding: utf-8 -*-
"""结构抽取：标题层级、章节字数、图表、引注、字体、空段。

这里只做“机器能确定”的抽取；判定交给 rules.py。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .docxutil import Block, count_chars, count_hanzi, iter_blocks, page_metrics

# ---------------------------------------------------------------- 标题识别
RE_DIGIT = re.compile(r"^(\d+(?:[\.．]\d+){0,3})")
RE_CN_NUM = re.compile(r"^([一二三四五六七八九十]+)、[\s　]*(.+)$")
RE_CN_PAREN = re.compile(r"^（([一二三四五六七八九十]+)）[\s　]*(.+)$")
RE_AR_PAREN = re.compile(r"^[（(](\d{1,2})[）)][\s　]*(.+)$")
RE_CIRCLE = re.compile(r"^([①-⑳])[\s　]*(.+)$")
RE_STYLE_HEAD = re.compile(r"^(?:heading|标题)\s*([1-9])$", re.I)
RE_CHAPTER = re.compile(r"^第[一二三四五六七八九十\d]+[章节部分][\s　]*(.+)$")

BULLET_START = ("·", "•", "-", "*", "—", "–", ">", "|")
SENTENCE_END = ("。", "；", ";", "：", ":", "！", "？", "!", "?")
CAPTION_RE = re.compile(r"^[\s　]*[图表]\s*(\d{1,3})[\s　.、:：]*(.*)$")
CITE_RE = re.compile(r"[\[［]\s*(\d{1,3}(?:\s*[-–~]\s*\d{1,3})?(?:\s*[,，]\s*\d{1,3})*)\s*[\]］]")


@dataclass
class Heading:
    block_index: int
    level: int
    number: str
    title: str
    style: str = ""
    manual: bool = True
    child_count: int = 0
    marker: str = "digit"   # digit | cn | paren | circle | style

    def key(self) -> str:
        return self.number or self.title


@dataclass
class Section:
    heading: Heading
    text: str = ""
    hanzi: int = 0
    chars: int = 0
    figures: int = 0
    tables: int = 0

    def to_dict(self) -> dict:
        return {
            "level": self.heading.level, "number": self.heading.number,
            "title": self.heading.title, "style": self.heading.style,
            "hanzi": self.hanzi, "chars": self.chars,
            "figures": self.figures, "tables": self.tables,
        }


@dataclass
class Facts:
    path: str = ""
    page: dict = field(default_factory=dict)
    sections: list[Section] = field(default_factory=list)
    blocks: list[Block] = field(default_factory=list)
    total_hanzi: int = 0
    total_chars: int = 0
    figures: list[dict] = field(default_factory=list)     # {number, caption, block}
    tables: list[dict] = field(default_factory=list)
    figure_refs: dict[str, list[int]] = field(default_factory=dict)
    table_refs: dict[str, list[int]] = field(default_factory=dict)
    inline_images: list[dict] = field(default_factory=list)
    citations_used: set[int] = field(default_factory=set)
    references: list[dict] = field(default_factory=list)
    empty_paragraphs: list[int] = field(default_factory=list)
    empty_runs: list[list[int]] = field(default_factory=list)
    font_hist: dict[str, int] = field(default_factory=dict)
    size_hist: dict[str, int] = field(default_factory=dict)
    east_asia_hist: dict[str, int] = field(default_factory=dict)
    body_paragraph_count: int = 0
    first_page_text: str = ""

    def to_dict(self) -> dict:
        return {
            "path": self.path, "page": self.page,
            "sections": [s.to_dict() for s in self.sections],
            "total_hanzi": self.total_hanzi, "total_chars": self.total_chars,
            "figures": self.figures, "tables": self.tables,
            "figure_refs": self.figure_refs, "table_refs": self.table_refs,
            "inline_images": self.inline_images,
            "citations_used": sorted(self.citations_used),
            "references": self.references,
            "empty_paragraphs": self.empty_paragraphs,
            "empty_runs": self.empty_runs,
            "font_hist": self.font_hist, "size_hist": self.size_hist,
            "east_asia_hist": self.east_asia_hist,
            "body_paragraph_count": self.body_paragraph_count,
            "first_page_text": self.first_page_text,
        }


def _style_level(style: str) -> int | None:
    m = RE_STYLE_HEAD.match(style or "")
    return int(m.group(1)) if m else None


SEP_CHARS = " \t　.．、:：)）"
RE_YEAR_ONLY = re.compile(r"^\d{4}$")
RE_TITLEISH = re.compile(r"[\u4e00-\u9fffA-Za-z]")

# 这类标题常不带编号、也不是 heading 样式，但语义上是独立章节
SPECIAL_HEADS = {"参考文献", "主要参考文献", "参考文献目录", "参考书目",
                 "致谢", "附录", "摘要", "项目摘要"}


def _norm_head(s: str) -> str:
    return re.sub(r"[\s　：:、.。；;（）()【】\[\]]", "", s or "").lower()


def _titleish(s: str) -> bool:
    """标题至少要有两个中英文实义字符，排除“……”“（1）”这类。"""
    return len(RE_TITLEISH.findall(s or "")) >= 2


def _digit_heading(txt: str, offset: int):
    """解析“1.”“1.1”“1.1.2”式标题；返回 (number, title, level) 或 None。"""
    m = RE_DIGIT.match(txt)
    if not m:
        return None
    num = m.group(1).replace("．", ".")
    rest = txt[m.end():]
    if rest and rest[0] not in SEP_CHARS:
        return None
    if RE_YEAR_ONLY.match(num) or num.split(".")[0].endswith("年"):
        return None
    if rest[:1] in ("年", "月", "日", "%", "％", "倍", "万", "亿"):
        return None
    title = rest.lstrip(SEP_CHARS)
    if len(title) < 2:
        return None
    if len(txt) > 90 and txt.endswith(SENTENCE_END):
        return None
    depth = num.count(".") + 1
    return num, title, depth + offset


def _scan_doc_mode(blocks) -> int:
    """提前判断文档的层级体系，返回数字标题的层级偏移。

    有的模板是“（一）→ 1. → 1.1”，有的直接“1.1 → 1.1.1”。
    只有同时出现中文顶级标题和裸整数标题时，数字标题整体下移一级。
    """
    cn_top = False
    has_int = False
    for b in blocks:
        if b.kind != "p":
            continue
        t = (b.text or "").strip()
        if not t or len(t) > 70:
            continue
        if t.endswith(("。", "；", ";", "！", "？")):
            continue
        if RE_CN_PAREN.match(t) or RE_CN_NUM.match(t) or RE_CHAPTER.match(t):
            cn_top = True
        m = RE_DIGIT.match(t)
        if m:
            num = m.group(1).replace("．", ".")
            if "." not in num and not RE_YEAR_ONLY.match(num):
                rest = t[m.end():]
                if rest and rest[0] in SEP_CHARS and len(rest.lstrip(SEP_CHARS)) >= 2:
                    has_int = True
    return 1 if (cn_top and has_int) else 0


def detect_heading(block: Block, last_digit_level: int,
                   offset: int = 0) -> Heading | None:
    if block.kind != "p":
        return None
    txt = (block.text or "").strip()
    if not txt:
        return None
    style_lv = _style_level(block.style)
    if style_lv:
        m = RE_DIGIT.match(txt)
        num = m.group(1).replace("．", ".") if m else ""
        title = txt[m.end():].lstrip(SEP_CHARS) if m else txt
        return Heading(block.index, style_lv, num, title or txt, block.style,
                       manual=False, marker="style")

    if txt.startswith(BULLET_START) or txt.startswith("。"):
        return None
    if len(txt) <= 12 and _norm_head(txt) in SPECIAL_HEADS:
        return Heading(block.index, 1, "", txt, block.style, marker="cn")
    if len(txt) > 90 and not RE_CN_PAREN.match(txt):
        return None
    # 以句末标点收尾的长句是正文，不是标题（表单填写说明常被误判）
    if len(txt) >= 12 and txt.rstrip().endswith(("。", "；", ";", "！", "？", "!", "?")):
        return None

    m = RE_CN_PAREN.match(txt)
    if m:
        return Heading(block.index, 1, m.group(1), m.group(2).strip(), block.style, marker="cn")
    m = RE_CN_NUM.match(txt)
    if m:
        return Heading(block.index, 1, m.group(1), m.group(2).strip(), block.style, marker="cn")
    m = RE_CHAPTER.match(txt)
    if m:
        return Heading(block.index, 1, txt[:6], m.group(1).strip(), block.style, marker="cn")

    dh = _digit_heading(txt, offset)
    if dh:
        num, title, lv = dh
        return Heading(block.index, lv, num, title, block.style, marker="digit")

    m = RE_AR_PAREN.match(txt)
    if m and not txt.endswith(SENTENCE_END) and len(txt) <= 60:
        base = last_digit_level or (2 + offset)
        return Heading(block.index, base + 1, m.group(1), m.group(2).strip(),
                       block.style, marker="paren")
    m = RE_CIRCLE.match(txt)
    if m and not txt.endswith(SENTENCE_END) and len(txt) <= 60:
        base = last_digit_level or (2 + offset)
        return Heading(block.index, base + 2, m.group(1), m.group(2).strip(),
                       block.style, marker="circle")
    return None


def _run_east_asia(run) -> str:
    try:
        rPr = run._element.find(
            "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}rPr")
        if rPr is None:
            return ""
        rf = rPr.find(
            "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}rFonts")
        if rf is None:
            return ""
        return rf.get(
            "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}eastAsia") or ""
    except Exception:  # noqa: BLE001
        return ""


def _para_has_image(p) -> bool:
    try:
        return bool(p._p.findall(
            ".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}drawing")) or \
            bool(p._p.findall(
                ".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}pict"))
    except Exception:  # noqa: BLE001
        return False


def extract(doc, path: str = "") -> Facts:
    f = Facts(path=path)
    pm = page_metrics(doc)
    f.page = pm.to_dict()
    blocks = iter_blocks(doc)
    f.blocks = blocks

    # ---- 标题 & 章节
    offset = _scan_doc_mode(blocks)
    headings: list[Heading] = []
    last_digit_level = 0
    for b in blocks:
        h = detect_heading(b, last_digit_level, offset)
        if h is not None and not _titleish(h.title):
            h = None
        if h is not None:
            if h.marker == "digit":
                last_digit_level = h.level
            headings.append(h)
            b.heading_level = h.level
            b.number = h.number

    # 子项计数（判断层级是否“空壳”）
    for i, h in enumerate(headings):
        cnt = 0
        for h2 in headings[i + 1:]:
            if h2.level <= h.level:
                break
            if h2.level == h.level + 1:
                cnt += 1
        h.child_count = cnt

    # 章节正文 = 两个标题之间、层级不高于当前标题的内容
    idx_of = {h.block_index: i for i, h in enumerate(headings)}
    for i, h in enumerate(headings):
        nxt = None
        for h2 in headings[i + 1:]:
            if h2.level <= h.level:
                nxt = h2.block_index
                break
        end = nxt if nxt is not None else len(blocks)
        texts = []
        figs = tabs = 0
        for b in blocks[h.block_index + 1:end]:
            if b.kind == "p":
                texts.append(b.text)
            else:
                tabs += 1
        sec_text = "\n".join(texts)
        f.sections.append(Section(
            heading=h, text=sec_text, hanzi=count_hanzi(sec_text),
            chars=count_chars(sec_text), tables=tabs))

    # ---- 全文统计（不含空段）
    body_texts = [b.text for b in blocks if b.kind == "p" and b.text.strip()]
    f.total_hanzi = sum(count_hanzi(t) for t in body_texts)
    f.total_chars = sum(count_chars(t) for t in body_texts)
    f.body_paragraph_count = len(body_texts)
    f.first_page_text = "\n".join(body_texts[:24])

    # ---- 图 / 表题注
    for b in blocks:
        if b.kind != "p":
            continue
        t = (b.text or "").strip()
        m = CAPTION_RE.match(t)
        if m and len(t) <= 120:
            num = m.group(1)
            cap = m.group(2).strip()
            rec = {"number": num, "caption": cap, "block": b.index,
                   "has_image_before": False}
            if t.startswith("图"):
                # 看前 3 个块里有没有图片
                for j in range(b.index - 1, max(-1, b.index - 4), -1):
                    if blocks[j].kind == "p" and _para_has_image(blocks[j].para):
                        rec["has_image_before"] = True
                        break
                f.figures.append(rec)
            else:
                f.tables.append(rec)

    # ---- 正文中的图表引称
    fig_ref = re.compile(r"(?:见|如|参见)?[（(]?\s*图\s*(\d{1,3})\s*[）)]?"
                         r"(?:所示|表明|显示|中|可见|给出|对比)?")
    tab_ref = re.compile(r"(?:见|如|参见)?[（(]?\s*表\s*(\d{1,3})\s*[）)]?"
                         r"(?:所示|表明|显示|中|可见|给出|列出)?")
    caption_blocks = {r["block"] for r in f.figures} | {r["block"] for r in f.tables}
    for b in blocks:
        if b.kind != "p" or b.index in caption_blocks:
            continue
        for m in fig_ref.finditer(b.text or ""):
            f.figure_refs.setdefault(m.group(1), []).append(b.index)
        for m in tab_ref.finditer(b.text or ""):
            f.table_refs.setdefault(m.group(1), []).append(b.index)

    # ---- 内嵌图片尺寸
    for shape in doc.inline_shapes:
        try:
            f.inline_images.append({
                "width_cm": round(shape.width.cm, 2),
                "height_cm": round(shape.height.cm, 2),
            })
        except Exception:  # noqa: BLE001
            pass

    # ---- 引注与参考文献
    ref_start = None
    ref_level = 99
    for i, h in enumerate(headings):
        if _norm_head(h.title) in ("参考文献", "主要参考文献", "参考文献目录", "参考书目"):
            ref_start = h.block_index
            ref_level = h.level
            break
    ref_end = len(blocks)
    if ref_start is not None:
        for b in blocks:
            if b.index > ref_start and b.heading_level is not None and b.heading_level <= ref_level:
                ref_end = b.index
                break
    for b in blocks:
        if b.kind != "p":
            continue
        # 只跳过参考文献条目本身；文献表之后的正文（如第 2、3 部分）仍要统计引注
        if ref_start is not None and ref_start < b.index < ref_end:
            continue
        for m in CITE_RE.finditer(b.text or ""):
            for part in re.split(r"[,，]", m.group(1)):
                part = part.strip()
                if re.match(r"^\d{1,3}\s*[-–~]\s*\d{1,3}$", part):
                    a, z = re.split(r"[-–~]", part)
                    f.citations_used.update(range(int(a), int(z) + 1))
                elif part.isdigit():
                    f.citations_used.add(int(part))
    if ref_start is not None:
        seen_ref: set[int] = set()
        for b in blocks:
            if b.index <= ref_start or b.index >= ref_end or b.kind != "p":
                continue
            t = (b.text or "").strip()
            if not t:
                continue
            m = re.match(r"^[\[［](\d{1,3})[\]］]\s*(.*)$", t) or re.match(r"^(\d{1,3})[\.、]\s*(.+)$", t)
            if m:
                num = int(m.group(1))
                if num in seen_ref:
                    continue
                seen_ref.add(num)
                f.references.append({"number": num,
                                     "text": (m.group(2) or "")[:160]})
        f.references.sort(key=lambda r: r["number"])

    # ---- 空段落 / 连续空段
    run: list[int] = []
    for b in blocks:
        if b.kind == "p" and not (b.text or "").strip():
            f.empty_paragraphs.append(b.index)
            run.append(b.index)
        else:
            if len(run) >= 2:
                f.empty_runs.append(run)
            run = []
    if len(run) >= 2:
        f.empty_runs.append(run)

    # ---- 字体 / 字号统计（正文段落，排除表格）
    for b in blocks:
        if b.kind != "p" or not (b.text or "").strip():
            continue
        if b.heading_level is not None:   # 标题字号单算，避免把正文混排误判
            continue
        for r in b.para.runs:
            sz = r.font.size.pt if (r.font.size is not None) else None
            name = r.font.name or ""
            ea = _run_east_asia(r)
            if sz is not None:
                f.size_hist[f"{sz:g}pt"] = f.size_hist.get(f"{sz:g}pt", 0) + 1
            if name:
                f.font_hist[name] = f.font_hist.get(name, 0) + 1
            if ea:
                f.east_asia_hist[ea] = f.east_asia_hist.get(ea, 0) + 1

    # 章节内图数
    fig_blocks = [r["block"] for r in f.figures]
    for sec in f.sections:
        start = sec.heading.block_index
        end = start + 1
        for b in blocks[start + 1:]:
            if b.heading_level is not None and b.heading_level <= sec.heading.level:
                end = b.index
                break
        else:
            end = len(blocks)
        sec.figures = sum(1 for fb in fig_blocks if start < fb < end)
    return f
