# -*- coding: utf-8 -*-
"""申报书 schema：章节骨架、字数预算、图表硬要求。

schema 是纯 JSON，不依赖第三方库，方便手改。
匹配采用“关键词包含 + 层级校验”，不要求标题逐字一致。
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field

SCHEMA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "schemas")

PUNCT = " \t\r\n　（）()【】[]：:，,。.；;、—-_·…"


def normalize_title(s: str) -> str:
    """去掉编号、括号补注、常见主语前缀，只留可比较的标题骨架。"""
    s = s or ""
    s = re.sub(r"[（(【\[][^）)】\]]{0,60}[）)】\]]", "", s)
    s = re.sub(r"^\s*(?:第?[一二三四五六七八九十]+[、.]?|"
               r"\d+(?:\.\d+)*[.、]?|[①-⑳])[\s　]*", "", s)
    s = re.sub(r"^(?:本项目的|本项目|项目的|本课题的|本课题|课题的)", "", s)
    return "".join(ch for ch in s if ch not in PUNCT).lower()


@dataclass
class Node:
    id: str
    title: str
    level: int = 1
    required: bool = True
    match: list[str] = field(default_factory=list)
    hanzi: dict | None = None
    expect_children: int = 0
    require_figures: int = 0
    require_tables: int = 0
    require_references: bool = False
    hint: str = ""
    front: bool = False          # 封面/首页类栏目，不参与章节顺序检查
    children: list["Node"] = field(default_factory=list)

    @property
    def keywords(self) -> list[str]:
        if self.match:
            return [normalize_title(m) for m in self.match]
        return [normalize_title(self.title)]

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()


@dataclass
class Schema:
    id: str
    name: str
    aliases: list[str]
    notes: str
    limits: dict
    roots: list[Node]
    raw: dict

    def walk(self):
        for n in self.roots:
            yield from n.walk()

    def by_id(self, sid: str) -> Node | None:
        for n in self.walk():
            if n.id == sid:
                return n
        return None


def _node(d: dict, level: int = 1) -> Node:
    return Node(
        id=str(d.get("id", "")),
        title=d.get("title", ""),
        level=int(d.get("level", level)),
        required=bool(d.get("required", True)),
        match=list(d.get("match", []) or []),
        hanzi=d.get("hanzi"),
        expect_children=int(d.get("expect_children", 0) or 0),
        require_figures=int(d.get("require_figures", 0) or 0),
        require_tables=int(d.get("require_tables", 0) or 0),
        require_references=bool(d.get("require_references", False)),
        hint=d.get("hint", ""),
        front=bool(d.get("front", False)),
        children=[_node(c, level + 1) for c in (d.get("children") or [])],
    )


def load(name_or_path: str) -> Schema:
    path = name_or_path
    if not os.path.exists(path):
        path = os.path.join(SCHEMA_DIR, f"{name_or_path}.json")
    if not os.path.exists(path):
        avail = list_schemas()
        raise FileNotFoundError(
            f"找不到 schema: {name_or_path}；可用: {', '.join(s['id'] for s in avail)}")
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    return Schema(
        id=d.get("id", os.path.basename(path).replace(".json", "")),
        name=d.get("name", ""),
        aliases=list(d.get("aliases", []) or []),
        notes=d.get("notes", ""),
        limits=dict(d.get("limits", {}) or {}),
        roots=[_node(s) for s in (d.get("sections") or [])],
        raw=d,
    )


def list_schemas() -> list[dict]:
    out = []
    if not os.path.isdir(SCHEMA_DIR):
        return out
    for fn in sorted(os.listdir(SCHEMA_DIR)):
        if not fn.endswith(".json"):
            continue
        try:
            with open(os.path.join(SCHEMA_DIR, fn), encoding="utf-8") as f:
                d = json.load(f)
            out.append({"id": d.get("id", fn[:-5]), "name": d.get("name", ""),
                        "aliases": d.get("aliases", []),
                        "sections": sum(1 for _ in _count(d.get("sections", []))),
                        "file": fn})
        except Exception:  # noqa: BLE001
            out.append({"id": fn[:-5], "name": "(解析失败)", "aliases": [], "sections": 0, "file": fn})
    return out


def _count(children):
    for c in children:
        yield c
        yield from _count(c.get("children") or [])


def _score(heading_title: str, keywords: list[str], min_hits: int = 1) -> int:
    """标题与关键词的贴合度。

    - 开头命中 > 完全相等 > 中间命中，长句里的偶然命中几乎不计分；
    - 带子章节的父节点要求命中多个关键词，避免把某个子章节标题当成父章节。
    """
    t = normalize_title(heading_title)
    if not t:
        return 0
    per: list[int] = []
    for k in keywords:
        if not k:
            continue
        if t == k:
            s = 100
        elif t.startswith(k):
            s = 60 + len(k)
        elif k in t:
            s = (30 + 2 * len(k)) if len(t) <= len(k) * 2 + 8 else (5 + len(k))
        else:
            s = 0
        per.append(s)
    strong = [s for s in per if s >= 8]
    if len(strong) < min_hits:
        return 0
    return max(per) + (sum(per) if min_hits > 1 else 0)


@dataclass
class Match:
    node: Node
    heading: object | None = None
    section: object | None = None
    score: int = 0

    @property
    def found(self) -> bool:
        return self.heading is not None


def _label_candidates(schema: Schema, facts) -> list:
    """把“封面/首页里的短标签”也当成候选章节。

    很多模板把“项目摘要”“特色创新点”放在表格单元格里，没有编号也不是 heading 样式，
    单靠标题识别会漏掉。这里按关键词精确匹配短段落，补成候选。
    """
    from .docxutil import count_hanzi
    from .structure import Heading, Section

    used = {s.heading.block_index for s in facts.sections}
    all_kw = set()
    for n in schema.walk():
        all_kw.update(k for k in n.keywords if k)
    out = []
    for b in facts.blocks:
        if b.kind != "p" or b.index in used:
            continue
        t = (b.text or "").strip()
        if not t or len(t) > 40:
            continue
        nt = normalize_title(t)
        if len(nt) < 2:
            continue
        if not (nt in all_kw or any(len(k) >= 2 and nt.endswith(k) for k in all_kw)):
            continue
        txts = [t]
        for nb in facts.blocks[b.index + 1: b.index + 4]:
            if nb.kind == "p" and (nb.text or "").strip():
                if nb.heading_level is not None:
                    break
                txts.append(nb.text)
            if len(txts) >= 2:
                break
        body = "\n".join(txts)
        h = Heading(block_index=b.index, level=1, number="", title=t[:40], marker="label")
        out.append(Section(heading=h, text=body, hanzi=count_hanzi(body),
                           chars=len(body)))
    return out


def match_sections(schema: Schema, facts) -> list[Match]:
    cands = list(facts.sections) + _label_candidates(schema, facts)
    cands.sort(key=lambda s: s.heading.block_index)
    used: set[int] = set()
    out: list[Match] = []
    MIN_SCORE = 8
    for node in schema.walk():
        best = None
        best_score = 0.0
        fallback = None
        fb_score = 0.0
        kws = [k for k in node.keywords if k]
        min_hits = 2 if (node.children and len(kws) >= 2) else 1
        for i, sec in enumerate(cands):
            if i in used:
                continue
            h = sec.heading
            sc = _score(h.title or "", node.keywords, min_hits)
            if sc < MIN_SCORE:
                continue
            # 表单里的“标题标签”和正文里的“同名章节”常同时存在，优先取有正文的那个
            tie = min((sec.hanzi or 0) / 150.0, 20.0)
            if abs((h.level or 0) - node.level) <= 2 or h.marker == "label":
                if sc + tie > best_score:
                    best, best_score = i, sc + tie
            elif sc >= MIN_SCORE * 2 and sc + tie > fb_score:
                fallback, fb_score = i, sc + tie
        if best is None and fallback is not None and fb_score >= 60:
            best, best_score = fallback, fb_score
        if best is not None:
            used.add(best)
            sec = cands[best]
            out.append(Match(node=node, heading=sec.heading, section=sec, score=int(best_score)))
        else:
            out.append(Match(node=node))
    return out


def check_structure(schema: Schema, facts) -> dict:
    """结构合规检查。返回可直接进报告的 dict。"""
    matches = match_sections(schema, facts)
    issues: list[dict] = []
    missing: list[dict] = []
    missing_ids: set[str] = set()
    order_bad = []
    last_block = -1

    parent_of: dict[str, str] = {}

    def _index_parents(nodes, parent=None):
        for c in nodes:
            parent_of[c.id] = parent or c.id
            _index_parents(c.children, c.id)
    for root in schema.roots:
        parent_of[root.id] = root.id
        _index_parents(root.children, root.id)

    def _ancestor_missing(node) -> bool:
        anc = parent_of.get(node.id)
        seen = set()
        while anc and anc not in seen:
            seen.add(anc)
            if anc != node.id and anc in missing_ids:
                return True
            anc = parent_of.get(anc)
        return False

    for m in matches:
        if not m.found:
            if m.node.required:
                missing.append({"id": m.node.id, "title": m.node.title, "level": m.node.level})
                missing_ids.add(m.node.id)
                # 上级章节整块缺失时，不再逐个报子章节，避免刷屏
                if not _ancestor_missing(m.node):
                    issues.append({
                        "severity": "P0", "rule": "missing_section",
                        "title": f"缺少必要章节：{m.node.title}",
                        "detail": m.node.hint or f"schema 要求存在「{m.node.title}」（层级 {m.node.level}）",
                        "section": m.node.title,
                    })
            continue
        if (m.heading.marker != "label" and not m.node.front
                and m.node.level <= 2 and m.heading.block_index < last_block):
            order_bad.append({"id": m.node.id, "title": m.node.title})
            issues.append({
                "severity": "P1", "rule": "section_order",
                "title": f"章节顺序与规范不一致：{m.node.title}",
                "detail": "该章节出现在规范位置之前，评审按目录阅读时会产生逻辑倒置。",
                "section": m.node.title,
            })
        if m.heading.marker != "label":
            last_block = max(last_block, m.heading.block_index)

        h = m.heading
        if m.node.expect_children and (h.child_count or 0) < m.node.expect_children:
            issues.append({
                "severity": "P1", "rule": "empty_shell_section",
                "title": f"章节层级可能“空壳”：{m.node.title}",
                "detail": f"该节下只识别到 {h.child_count or 0} 个子标题，规范建议至少 "
                          f"{m.node.expect_children} 个。常见原因是子标题被提升为同级章节。",
                "section": m.node.title,
            })
        if m.node.require_figures and (m.section.figures or 0) < m.node.require_figures:
            issues.append({
                "severity": "P1", "rule": "missing_required_figure",
                "title": f"「{m.node.title}」配图不足",
                "detail": f"规范要求 ≥{m.node.require_figures} 张图，本节识别到 {m.section.figures or 0} 张。",
                "section": m.node.title,
            })
        if m.node.hanzi:
            lo, hi = m.node.hanzi.get("min"), m.node.hanzi.get("max")
            n = m.section.hanzi
            if hi and n > hi:
                issues.append({
                    "severity": "P1", "rule": "section_over_budget",
                    "title": f"「{m.node.title}」超字数预算",
                    "detail": f"本节 {n} 字，预算上限 {hi} 字，超出 {n - hi} 字。",
                    "section": m.node.title,
                })
            elif lo and n < lo:
                issues.append({
                    "severity": "P2", "rule": "section_under_budget",
                    "title": f"「{m.node.title}」篇幅偏少",
                    "detail": f"本节 {n} 字，建议下限 {lo} 字。",
                    "section": m.node.title,
                })

    # 全文总字数
    lim = schema.limits.get("total_hanzi")
    if lim and isinstance(lim, dict) and lim.get("max"):
        count_ids = lim.get("count_ids")
        if count_ids:
            n = sum(m.section.hanzi for m in matches
                    if m.found and m.node.id in count_ids)
        else:
            n = facts.total_hanzi
        if n > lim["max"]:
            issues.append({
                "severity": "P0" if n > lim["max"] * 1.15 else "P1",
                "rule": "total_over_words",
                "title": "全文超出字数上限",
                "detail": f"实测正文 {n} 汉字（{facts.total_chars} 字符），上限 "
                          f"{lim['max']} 字，超出 {n - lim['max']} 字"
                          f"（{100.0 * (n - lim['max']) / lim['max']:.1f}%）。"
                          + (f" 口径：{lim.get('scope')}" if lim.get("scope") else ""),
            })

    # 未匹配到的文档标题（只看 1—2 级，避免噪音）
    matched_blocks = {m.heading.block_index for m in matches if m.found}
    extra = []
    seen_extra = set()
    for s in facts.sections:
        h = s.heading
        if h.block_index in matched_blocks:
            continue
        if h.level > 2 or not h.title:
            continue
        t = h.title.strip()
        if len(t) > 32 or t.endswith(("。", "；", ";", "！", "？", "!", "?")):
            continue
        if len(re.findall(r"[\u4e00-\u9fffA-Za-z]", t)) < 2:
            continue
        key = (h.number, t)
        if key in seen_extra:
            continue
        seen_extra.add(key)
        extra.append({"number": h.number, "title": t, "level": h.level,
                      "hanzi": s.hanzi})
    return {
        "schema": schema.id, "schema_name": schema.name,
        "matched": [
            {"id": m.node.id, "title": m.node.title, "found": m.found,
             "required": m.node.required,
             **({"number": m.heading.number, "doc_title": m.heading.title,
                 "level": m.heading.level, "hanzi": m.section.hanzi,
                 "figures": m.section.figures}
                if m.found else {})}
            for m in matches
        ],
        "missing": missing, "order_issues": order_bad, "extra_headings": extra,
        "issues": issues,
    }


def build_plan(schema: Schema, facts) -> dict:
    """把 schema 变成一份可执行的写作工单。"""
    chk = check_structure(schema, facts)
    found = {m["id"]: m for m in chk["matched"]}
    rows = []
    for node in schema.walk():
        m = found.get(node.id, {})
        bud = node.hanzi or {}
        rows.append({
            "id": node.id, "level": node.level, "title": node.title,
            "required": node.required,
            "status": "已有" if m.get("found") else ("缺失" if node.required else "可选"),
            "hanzi": m.get("hanzi", 0),
            "budget": (f"{bud.get('min', '')}~{bud.get('max', '')}".strip("~") or "-"),
            "figures_required": node.require_figures,
            "figures_found": m.get("figures", 0),
            "hint": node.hint,
        })
    return {"schema": schema.id, "schema_name": schema.name,
            "limits": schema.limits, "rows": rows,
            "issues": chk["issues"], "extra_headings": chk["extra_headings"]}


def render_plan_md(plan: dict) -> str:
    lines = [f"# 写作工单 · {plan['schema_name']}", ""]
    lim = plan.get("limits") or {}
    if lim:
        lines.append("**字数/篇幅预算**")
        for k, v in lim.items():
            if isinstance(v, dict):
                bits = []
                if v.get("min") is not None:
                    bits.append(f"≥{v['min']}")
                if v.get("max") is not None:
                    bits.append(f"≤{v['max']}")
                if v.get("scope"):
                    bits.append(str(v["scope"]))
                lines.append(f"- `{k}`: {'，'.join(bits) or '—'}")
            else:
                lines.append(f"- `{k}`: {v}")
        lines.append("")
    lines.append("| 状态 | 层级 | 章节 | 已写字数 | 预算 | 配图(已有/需) |")
    lines.append("|---|---|---|---|---|---|")
    for r in plan["rows"]:
        pad = "　" * (r["level"] - 1)
        fig = f"{r['figures_found']}/{r['figures_required']}" if r["figures_required"] else ""
        lines.append(f"| {r['status']} | {r['level']} | {pad}{r['title']} | "
                     f"{r['hanzi']} | {r['budget']} | {fig} |")
    if plan.get("issues"):
        lines += ["", "## 结构问题", ""]
        for i in plan["issues"]:
            lines.append(f"- [{i['severity']}] {i['title']} — {i['detail']}")
    if plan.get("extra_headings"):
        lines += ["", "## schema 未收录的文档标题（确认是否需要）", ""]
        for h in plan["extra_headings"]:
            lines.append(f"- {h['number'] or ''} {h['title']}（{h['hanzi']} 字）")
    return "\n".join(lines) + "\n"
