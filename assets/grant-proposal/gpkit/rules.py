# -*- coding: utf-8 -*-
"""交付前结构化自查：把“评审最容易打回”的问题做成可执行规则。

规则分三档：
  P0 阻断：可能直接退回 / 文件打不开 / 关键章节缺失
  P1 要求未落实：模板明确要求但没做到
  P2 体例与文字：影响观感、逐条可改

每条规则都输出：标题、证据（定位）、怎么改。不判研究内容好坏。
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field

RULES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rules")

DEFAULT_CFG = {
    "placeholders": [
        "摘要一般包括", "【工具名称", "（建议", "建议\\s*\\d+\\s*字", "限\\s*\\d+\\s*字",
        "此处填写", "请填写", "待补充", "待完善", "未填写", "XXXX", "（可选）",
        "注：请", "说明：请",
    ],
    "markdown": ["\\*\\*", "^#{1,6}\\s", "var\\(--", "\\]\\([^)]{1,200}\\)", "`[^`\\n]{1,60}`"],
    "thresholds": {
        "min_ref_figures": 0,
        "max_path_cm": 15.0,
        "max_fig_height_ratio": 0.55,
        "empty_paragraph_warn": 3,
        "distinct_fonts_warn": 3,
        "distinct_sizes_warn": 4,
    },
    "halfwidth_chars": [",", ";", ":", "?", "!"],
    "source_markers": ["注：", "注:", "来源", "资料来源", "数据来源"],
}


def load_cfg() -> dict:
    path = os.path.join(RULES_DIR, "review_rules.json")
    cfg = json.loads(json.dumps(DEFAULT_CFG))
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                user = json.load(f)
            for k, v in user.items():
                if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                    cfg[k].update(v)
                else:
                    cfg[k] = v
        except Exception:  # noqa: BLE001
            pass
    return cfg


CITE_RE = re.compile(r"[\[［]\s*\d{1,3}(?:\s*[-–~,，]\s*\d{1,3})*\s*[\]］]")


@dataclass
class Issue:
    severity: str
    rule: str
    title: str
    detail: str = ""
    fix: str = ""
    evidence: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"severity": self.severity, "rule": self.rule, "title": self.title,
                "detail": self.detail, "fix": self.fix, "evidence": self.evidence[:8]}


def _frag(text: str, i: int, width: int = 26) -> str:
    a = max(0, i - width // 2)
    return "…" + text[a:a + width].replace("\n", " ") + "…"


def _norm(s: str) -> str:
    return re.sub(r"[\s　，。；：、,.．;:（）()【】\[\]“”\"'·—\-]+", "", s or "")


# ---------------------------------------------------------------- 规则
def rule_health(facts, health):
    out = []
    if health and health.broken_rels:
        out.append(Issue("P0", "docx_broken_rel", "docx 包内有损坏的图片关系",
                         "关系指向不存在的部件（常见为 ../NULL），python-docx 会直接打不开，"
                         "Word 可能提示“文档已损坏”。",
                         "运行 `gp doctor --fix` 用占位图替换坏关系，或手动删除该图。",
                         [f"{r.get('id')} → {r.get('target')}" for r in health.broken_rels[:5]]))
    if health and health.bad_mime:
        out.append(Issue("P1", "docx_bad_mime", "图片 MIME 类型不合法",
                         "Content_Types.xml 中的图片扩展名映射错误，部分解析器/查重系统会失败。",
                         "`gp doctor --fix` 自动修正，或改为 image/jpeg、image/png。",
                         [f"{b['extension']}: {b['content_type']}（应为 {b['expected']}）"
                          for b in health.bad_mime[:5]]))
    if health and health.external_images:
        out.append(Issue("P1", "external_image", "存在外部链接图片",
                         "图片指向本地路径而非嵌入文档，换机器/发给评审后会变成红叉。",
                         "在 Word 中“另存为”时选择嵌入，或插入图片时不要用“链接到文件”。",
                         [f"{r.get('id')} → {r.get('target')}" for r in health.external_images[:5]]))
    if health and health.tracked_changes:
        out.append(Issue("P1", "tracked_changes", "文档残留修订痕迹",
                         f"检测到 {health.tracked_changes} 处插入/删除标记，评审可能看到修改痕迹。",
                         "接受所有修订；或另存为“最终版”后再交付。"))
    if health and health.comments:
        out.append(Issue("P1", "docx_comments", "文档残留批注",
                         f"检测到 {health.comments} 条批注。",
                         "删除批注（审阅 → 删除 → 删除文档中的所有批注）。"))
    return out


def rule_figures(facts, cfg):
    out = []
    th = cfg["thresholds"]
    figs = facts.figures
    tabs = facts.tables
    fig_nums = sorted({int(f["number"]) for f in figs})
    tab_nums = sorted({int(t["number"]) for t in tabs})

    # 编号连续性
    for name, nums, kind in (("图", fig_nums, "图"), ("表", tab_nums, "表")):
        if nums:
            expect = list(range(1, max(nums) + 1))
            miss = [n for n in expect if n not in nums]
            if miss:
                out.append(Issue("P1", "number_gap", f"{kind}编号不连续",
                                 f"缺 {kind}{'、'.join(map(str, miss))}，编号跳号会让评审认为删改过。",
                                 "重新按出现顺序编号，并同步正文引称。"))

    # 图未在正文引称
    for f in figs:
        n = str(f["number"])
        if n not in facts.figure_refs:
            out.append(Issue("P1", "figure_not_referenced",
                             f"图 {n} 未在正文引称",
                             "正文没有“（图N）”或“如图N所示”之类的引用，评审会认为图是贴上去的。",
                             "在首次提到该图的段落补“（图N）”，并解释它支撑什么结论。",
                             [f["caption"][:40]]))
    for t in tabs:
        n = str(t["number"])
        if n not in facts.table_refs:
            out.append(Issue("P2", "table_not_referenced",
                             f"表 {n} 未在正文引称",
                             "正文没有“如表N所示”之类的引用。",
                             "在首次提到该表的段落补“（表N）”。",
                             [t["caption"][:40]]))

    # 有图无题注 / 有题注无图
    n_img = len(facts.inline_images)
    if n_img > len(figs):
        out.append(Issue("P1", "figure_no_caption",
                         "存在没有图号的图片",
                         f"文档内嵌 {n_img} 张图，但只识别到 {len(figs)} 个“图N”题注。",
                         "每张图补“图N　标题”，并确保图题在图下方、居中、不与正文同字号。"))

    # 图片尺寸越界
    if facts.page:
        cw = facts.page.get("content_cm", [14.66, 24.7])[0]
        ch = facts.page.get("content_cm", [14.66, 24.7])[1]
        over = [im for im in facts.inline_images if im["width_cm"] > cw + 0.05]
        if over:
            out.append(Issue("P1", "figure_width_overflow",
                             "图片宽度超出页面版心",
                             f"版心宽 {cw}cm，有 {len(over)} 张图更宽（最大 {max(i['width_cm'] for i in over)}cm），会被裁切或自动缩放。",
                             f"把图宽统一改到 ≤{cw - 0.2:.1f}cm（在 Word 中锁定纵横比后改宽度）。",
                             [f"{i['width_cm']}×{i['height_cm']}cm" for i in over[:5]]))
        tall = [im for im in facts.inline_images if im["height_cm"] > ch * th["max_fig_height_ratio"]]
        if tall:
            out.append(Issue("P2", "figure_too_tall",
                             "图片过高，容易跨页留白",
                             f"版心高 {ch}cm，有 {len(tall)} 张图超过 {th['max_fig_height_ratio']:.0%} 版心高。",
                             "压缩高度；或在正文中允许该图单独占一页并置于页首。",
                             [f"{i['width_cm']}×{i['height_cm']}cm" for i in tall[:5]]))

    # 图缺来源/注
    if figs:
        missing = []
        for f in figs[:40]:
            bi = f["block"]
            window = []
            for j in range(bi, min(len(facts.blocks), bi + 3)):
                b = facts.blocks[j]
                if b.kind == "p":
                    window.append(b.text or "")
            joined = "\n".join(window)
            if not any(m in joined for m in cfg["source_markers"]):
                missing.append(f"图{f['number']}")
        if missing:
            out.append(Issue("P2", "caption_source_missing", "部分图缺少“注/来源”",
                             "政策、市场、调查类数据图尤其需要标注来源，否则数据无法核验。",
                             "在图题下补一行小字：资料来源：××。",
                             ["、".join(missing[:8])]))
    return out


def rule_text(facts, cfg):
    out = []
    texts = [(b.index, b.text or "") for b in facts.blocks if b.kind == "p" and (b.text or "").strip()]
    all_text = "\n".join(t for _, t in texts)

    # 占位符残留
    hits = []
    for pat in cfg["placeholders"]:
        try:
            for m in re.finditer(pat, all_text, re.I):
                hits.append(_frag(all_text, m.start()))
        except re.error:
            continue
    if hits:
        out.append(Issue("P0", "placeholder_left", "模板提示语 / 占位符未替换",
                         f"检测到 {len(hits)} 处模板文字或未填项，提交前必须清零。",
                         "逐处替换为实际内容；没有的写“无”。",
                         hits[:8]))

    # Markdown 残留
    md = []
    for pat in cfg["markdown"]:
        try:
            for m in re.finditer(pat, all_text, re.M):
                md.append(_frag(all_text, m.start()))
        except re.error:
            continue
    if md:
        out.append(Issue("P1", "markdown_residue", "Markdown 语法残留",
                         f"检测到 {len(md)} 处 Markdown 标记，会原样打印成符号。",
                         "删掉 **、#、反引号；需要强调就用 Word 的加粗格式。",
                         md[:8]))

    # 空段落（只算正文，不算表格单元格里的空段——表格里空格子是正常的）
    body_blocks = [b for b in facts.blocks if b.kind == "p" and not b.in_table]
    empties = [b.index for b in body_blocks if not (b.text or "").strip()]
    runs = 0
    i = 0
    while i < len(empties):
        j = i
        while j + 1 < len(empties) and empties[j + 1] == empties[j] + 1:
            j += 1
        if j > i:
            runs += 1
        i = j + 1
    n_empty = len(empties)
    if n_empty > cfg["thresholds"]["empty_paragraph_warn"]:
        out.append(Issue("P2", "empty_paragraph", "空段落过多",
                         f"正文共 {n_empty} 个空段落，其中连续空段 {runs} 组。",
                         "删除空段，改用“段前/段后距”控制间距；否则转 PDF 后分页会异常。"))

    # 字体 / 字号混排（单个 run 不计，≥2 次才算“混排”）
    fonts = {k: v for k, v in facts.east_asia_hist.items() if v >= 2}
    sizes = {k: v for k, v in facts.size_hist.items() if v >= 2}
    if len(fonts) > cfg["thresholds"]["distinct_fonts_warn"]:
        out.append(Issue("P1", "font_mixed", "正文字体混排",
                         f"正文出现 {len(fonts)} 种中文字体："
                         + "、".join(f"{k}({v})" for k, v in sorted(fonts.items(), key=lambda x: -x[1])[:6]),
                         "正文统一宋体小四；标题统一黑体；代码/命令单独建样式。"))
    if len(sizes) > cfg["thresholds"]["distinct_sizes_warn"]:
        out.append(Issue("P1", "size_mixed", "正文字号混排",
                         f"正文出现 {len(sizes)} 种字号："
                         + "、".join(f"{k}({v})" for k, v in sorted(sizes.items(), key=lambda x: -x[1])[:8]),
                         "正文统一小四（12pt）；图题五号（10.5pt）；脚注/来源小五（9pt）。"))

    # 半角标点（参考文献条目按 GB/T 7714 用半角逗号，不在此列）
    hw = 0
    samples = []
    ref_like = re.compile(r"^[\[［]\d{1,3}[\]］]")
    body_for_punct = [t for _, t in texts if not ref_like.match(t.strip())]
    punct_text = "\n".join(body_for_punct)
    for ch in cfg["halfwidth_chars"]:
        for m in re.finditer(rf"[\u4e00-\u9fff]{re.escape(ch)}|{re.escape(ch)}[\u4e00-\u9fff]",
                             punct_text):
            hw += 1
            if len(samples) < 6:
                samples.append(_frag(punct_text, m.start()))
    if hw:
        out.append(Issue("P2", "halfwidth_punct", "中文语境中的半角标点",
                         f"检测到约 {hw} 处（中文与 , ; : ? ! 直接相邻）。",
                         "统一改为全角，；：？！；数字与英文内部保留半角。", samples))

    # 重复段落
    seen: dict[str, int] = {}
    dups = []
    for idx, t in texts:
        key = _norm(t)
        if len(key) < 40:
            continue
        if key in seen:
            dups.append(_frag(t, 0, 50))
        else:
            seen[key] = idx
    if dups:
        out.append(Issue("P2", "duplicate_paragraph", "存在大段重复表述",
                         f"至少 {len(dups)} 段与前面内容高度重复，评审容易读成“凑字数”。",
                         "合并重复段落：案例讲一次、缺口讲一次、意义讲一次。", dups[:6]))

    # 数据无引注
    no_cite = []
    for idx, t in texts:
        if re.search(r"\d+(?:\.\d+)?\s*[%％]", t) or re.search(r"\d+\s*[亿万]\s*元?", t):
            if not CITE_RE.search(t) and not re.match(r"^[图表]", t.strip()):
                no_cite.append(_frag(t, 0, 46))
    if len(no_cite) >= 3:
        out.append(Issue("P2", "number_without_citation", "数据未标出处",
                         f"有 {len(no_cite)} 段含百分比/金额但没有 [n] 引注。",
                         "每个关键数据补文号、发布日期、链接或参考文献编号；核不到原文的宁可删。",
                         no_cite[:6]))

    # 年份冲突
    if facts.first_page_text and facts.blocks:
        cover_years = [int(y) for y in re.findall(r"(20\d{2})", facts.first_page_text)]
        all_years = [int(y) for y in re.findall(r"(20\d{2})", all_text)]
        if cover_years and all_years and max(cover_years) < max(all_years):
            out.append(Issue("P1", "date_conflict", "封面起止年份早于正文引用的最新年份",
                             f"封面出现 {min(cover_years)}—{max(cover_years)}，正文引用到 {max(all_years)}。",
                             "统一项目起止时间与正文口径；封面、首页表、正文三处同步。"))
    return out


def rule_citations(facts):
    out = []
    used = set(facts.citations_used)
    refs = {r["number"] for r in facts.references}
    if not refs and not used:
        return out
    if refs and used:
        ghost = sorted(n for n in used if n > max(refs))
        if ghost:
            out.append(Issue("P1", "citation_ghost", "正文引注没有对应文献",
                             f"正文引用了 [{ghost[0]}] 等编号，但参考文献只有 {len(refs)} 条。",
                             "补齐文献，或把正文引注改到实际编号。"))
        uncited = sorted(refs - used)
        if uncited:
            out.append(Issue("P2", "reference_uncited", "参考文献未被正文引用",
                             f"有 {len(uncited)} 条文献在正文中找不到引注：{uncited[:10]}",
                             "正文补引，或删除凑数的文献。"))
    if refs and not used:
        out.append(Issue("P1", "no_citation_in_text", "正文没有任何 [n] 引注",
                         "文献列表存在，但正文没有引用标记，评审会认为文献是摆设。",
                         "在关键论断后补 [n]。"))
    return out


def run(facts, health=None, cfg=None) -> list[dict]:
    cfg = cfg or load_cfg()
    issues: list[Issue] = []
    issues += rule_health(facts, health)
    issues += rule_figures(facts, cfg)
    issues += rule_text(facts, cfg)
    issues += rule_citations(facts)
    order = {"P0": 0, "P1": 1, "P2": 2}
    issues.sort(key=lambda i: (order.get(i.severity, 9), i.rule))
    return [i.to_dict() for i in issues]
