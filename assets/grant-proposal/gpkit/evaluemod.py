# -*- coding: utf-8 -*-
"""技能自评估：种子缺陷注入 + 历史评审对照 + 耗时。

思路（为什么可信）：
1. 先造一份“干净”的申报书，跑一遍拿到基线；
2. 每次只注入一个已知缺陷，看对应规则是否“新出现”——这就是有真值（ground truth）的召回率；
3. 用你 2026-10-21 那份人工评审意见当外部真值，算“工具 vs 人”的召回；
4. 顺便测冷启动、缓存命中、改一处重跑的耗时。

注意：这是“检查器”的评测，评的是能不能稳定发现可机械判定的问题，
不评研究内容质量。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import time
import zipfile

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from . import selfcheck

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

# ---------------------------------------------------------------- 造干净样本
_BODY = {
    "1.1 研究意义":
        "智能体正在把大语言模型从内容生成器变成任务执行器。当模型能够自主规划、调用工具并读写数据时，"
        "安全的矛盾就从输出内容是否合规，转向执行行为是否越界。本项目从任务与授权的一致性入手，"
        "研究字段级越权判定与最小修复方法，具有明确的科学价值与应用前景。",
    "1.2 国内外研究现状及发展动态":
        "现有工作大致分为三类。静态扫描类方法检查工具描述与依赖，成本低但看不到运行时行为；"
        "网关与护栏类方法在执行前拦截调用，但对字段级粒度缺乏表达；学术方法尝试把授权与任务绑定，"
        "尚未给出可验证的修复路径。三类工作在任务条件化这一点上都有空白，相关工作见文献[1][2]，"
        "这正是本项目的切入点。",
    "2.1 拟解决的关键科学问题":
        "如何把任务意图表示成可判定的授权约束，并在字段级别定位越权字段。",
    "2.2 研究内容":
        "研究内容包括任务条件化的授权建模、字段级越权检测、可验证的最小修复，以及原型系统与评测。",
    "2.3 总体框架":
        "系统分为任务解析、授权建模、检测、修复、验证五个模块，模块之间以统一安全事件格式衔接。",
    "2.4 重点难点":
        "难点在于任务语义与字段集合之间的映射不稳定，以及修复后行为一致性的验证成本较高。",
    "2.5 主要目标":
        "形成一套可复现的检测方法与原型系统，在公开基准上给出检测率、误报率与修复成功率。",
    "3.1 研究方法":
        "采用实证研究法，先构造标注数据集，再训练检测模型，最后在真实场景中验证修复效果。",
    "3.2 技术路线":
        "技术路线分为数据段、模型段、判定段与验证段，四段依次推进并相互校验（图1）。",
    "3.3 实验手段":
        "实验在隔离环境中进行，使用公开基准与自建数据集，评测指标包括检测率、误报率与修复成功率。"
        "研究进度安排如表1所示（表1）。",
    "3.4 关键技术":
        "关键技术包括字段级对齐、反事实生成与最小修复搜索[3]。",
    "3.5 可行性分析":
        "团队已有相关研究基础与数据积累，实验条件完备，技术路线分阶段可验证，整体可行。",
    "4 特色与创新点":
        "第一，把任务作为判定变量而非背景信息；第二，给出字段级定位而不是整条调用放行或拒绝；"
        "第三，修复结果可被独立验证，避免黑箱修补。三点共享同一判据，构成完整闭环。",
    "5.1 项目负责人研究基础":
        "负责人长期从事智能体安全研究，参与过相关项目并在该方向发表论文。",
    "5.2 指导教师研究基础":
        "指导教师在该领域有多年积累，主持过相关课题，能够提供方法与实验条件支持。",
    "5.3 工作条件":
        "实验室具备算力与数据条件，可满足本项目实验需求。",
    "6 承担的与本项目相关的科研项目情况":
        "目前无在研的同类项目。",
    "7 完成大创项目情况":
        "无。",
    "8 申请人成果和奖励情况":
        "申请人参与过相关竞赛并获奖，具备完成本项目的知识基础。",
    "9 预期成果形式":
        "预期成果包括标注样本集一套、检测方法一套、原型系统一套与研究报告一份。",
    "10 项目经费概要":
        "经费主要用于设备费、材料费、测试加工费与差旅费，预算总额符合申报要求。",
}

_ORDER = [
    ("项目摘要", "本项目研究任务条件化的字段级越权检测方法，目标是降低智能体工具调用的越权风险。"),
    ("特色创新点", "任务作为判定变量；字段级定位；修复可验证。"),
    ("1 项目的立项依据", None),
    ("1.1 研究意义", "1.1 研究意义"),
    ("1.2 国内外研究现状及发展动态", "1.2 国内外研究现状及发展动态"),
    ("1.3 参考文献", None),
    ("2 拟解决的关键科学问题、研究内容、总体框架、重点难点、主要目标", None),
    ("2.1 拟解决的关键科学问题", "2.1 拟解决的关键科学问题"),
    ("2.2 研究内容", "2.2 研究内容"),
    ("2.3 总体框架", "2.3 总体框架"),
    ("2.4 重点难点", "2.4 重点难点"),
    ("2.5 主要目标", "2.5 主要目标"),
    ("3 拟采取的研究方案及可行性分析", None),
    ("3.1 研究方法", "3.1 研究方法"),
    ("3.2 技术路线", "3.2 技术路线"),
    ("3.3 实验手段", "3.3 实验手段"),
    ("3.4 关键技术", "3.4 关键技术"),
    ("3.5 可行性分析", "3.5 可行性分析"),
    ("4 本项目的特色与创新点", "4 特色与创新点"),
    ("5 研究基础与工作条件", None),
    ("5.1 项目负责人研究基础", "5.1 项目负责人研究基础"),
    ("5.2 指导教师研究基础", "5.2 指导教师研究基础"),
    ("5.3 工作条件", "5.3 工作条件"),
    ("6 承担的与本项目相关的科研项目情况", "6 承担的与本项目相关的科研项目情况"),
    ("7 完成大创项目情况", "7 完成大创项目情况"),
    ("8 申请人成果和奖励情况", "8 申请人成果和奖励情况"),
    ("9 预期成果形式", "9 预期成果形式"),
    ("10 项目经费概要", "10 项目经费概要"),
]


def _set_font(run, name="宋体", size=12):
    run.font.name = name
    run.font.size = Pt(size)
    rPr = run._element.get_or_add_rPr()
    rf = rPr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rPr.append(rf)
    for attr in ("w:eastAsia", "w:ascii", "w:hAnsi"):
        rf.set(qn(attr), name)


def _para(doc, text, size=12):
    p = doc.add_paragraph()
    r = p.add_run(text)
    _set_font(r, "宋体", size)
    return p


def build_clean(path: str) -> str:
    """造一份结构完整、基本合规的申报书，作为评测基线。"""
    from PIL import Image
    import numpy as np

    tmpdir = os.path.dirname(path)
    png = os.path.join(tmpdir, "fig_tmp.png")
    arr = (np.ones((360, 720, 3)) * 240).astype("uint8")
    Image.fromarray(arr).save(png)

    doc = Document()
    for heading, body_key in _ORDER:
        if heading == "1.3 参考文献":
            _para(doc, heading)
            for i, ref in enumerate((
                "张三. 智能体工具调用的授权建模研究. 软件学报, 2024.",
                "李四. 大模型工具调用的越权检测方法. 计算机学报, 2025.",
                "王五. 面向任务的最小权限修复. 信息安全学报, 2025.",
            ), 1):
                _para(doc, f"[{i}] {ref}")
            continue
        _para(doc, heading)
        if body_key is None:
            continue
        if body_key in _BODY:
            _para(doc, _BODY[body_key])
        if heading == "3.2 技术路线":
            p = doc.add_paragraph()
            p.add_run().add_picture(png, width=Cm(14.0))
            _para(doc, "图1　技术路线图", size=10.5)
            _para(doc, "注：本图为研究技术路线示意。", size=9)
        if heading == "3.3 实验手段":
            _para(doc, "表1　研究进度安排", size=10.5)
    doc.save(path)
    return path


# ---------------------------------------------------------------- 缺陷注入
def _replace_all(doc, old, new):
    n = 0
    for p in doc.paragraphs:
        if old in p.text:
            for r in p.runs:
                if old in r.text:
                    r.text = r.text.replace(old, new)
                    n += 1
    return n


def _append_para(doc, text, **kw):
    return _para(doc, text, **kw)


def _mut_placeholder(doc):
    _append_para(doc, "摘要一般包括五部分：研究领域、研究内容、研究方法、创新点与预期成果。")


def _mut_markdown(doc):
    _append_para(doc, "本项目的关键结论是 **任务条件化** 与 `字段级` 判定。")


def _mut_halfwidth(doc):
    _append_para(doc, "本项目的关键在于任务,授权,字段三者的一致,这是核心判断。")


def _mut_empty(doc):
    for _ in range(5):
        doc.add_paragraph()


def _after_heading(doc, prefix):
    """取某个标题后的第一个段落。"""
    for i, p in enumerate(doc.paragraphs):
        if p.text.strip().startswith(prefix):
            if i + 1 < len(doc.paragraphs):
                return doc.paragraphs[i + 1]
            return None
    return None


def _mut_font(doc):
    for name in ("楷体", "仿宋", "黑体"):
        for _ in range(2):
            p = doc.add_paragraph()
            r = p.add_run(f"补充说明文字（{name}）")
            _set_font(r, name, 12)


def _mut_size(doc):
    for size in (8, 9.5, 10.5, 14):
        for _ in range(2):
            p = doc.add_paragraph()
            r = p.add_run(f"补充说明文字（{size}pt）")
            _set_font(r, "宋体", size)


def _mut_number_gap(doc):
    _replace_all(doc, "图1", "图3")


def _mut_fig_unref(doc):
    _replace_all(doc, "（图1）", "。")


def _mut_citation_ghost(doc):
    p = _after_heading(doc, "2.2 研究内容")
    if p is not None:
        r = p.add_run("相关结论可参见已有工作[99]。")
        _set_font(r, "宋体", 12)


def _mut_dup(doc):
    text = _BODY["1.2 国内外研究现状及发展动态"]
    for _ in range(2):
        _append_para(doc, text)


def _mut_date(doc):
    p = doc.paragraphs[-1]
    r = p.add_run("项目计划于2030年完成。")
    _set_font(r, "宋体", 12)


def _mut_fig_width(doc):
    if doc.inline_shapes:
        doc.inline_shapes[0].width = Cm(18.0)


def _mut_missing_section(doc):
    for p in list(doc.paragraphs):
        if p.text.strip().startswith("3.2 技术路线"):
            p._element.getparent().remove(p._element)
            break


def _mut_over_words(doc):
    for i, p in enumerate(doc.paragraphs):
        if p.text.strip().startswith("1.1 研究意义"):
            target = doc.paragraphs[i + 1] if i + 1 < len(doc.paragraphs) else None
            if target is not None:
                big = "研究意义与必要性" * 1200
                if target.runs:
                    target.runs[0].text = big
                else:
                    target.add_run(big)
            break


def _mut_tracked(doc):
    p = _after_heading(doc, "2.2 研究内容")
    if p is None:
        return
    for cand in p.runs:
        if cand.text.strip():
            r = cand._element
            ins = OxmlElement("w:ins")
            ins.set(qn("w:id"), "901")
            ins.set(qn("w:author"), "gp-eval")
            ins.set(qn("w:date"), "2026-01-01T00:00:00Z")
            r.addprevious(ins)
            ins.append(r)
            return


def _zip_rewrite(src, dst, fn):
    with zipfile.ZipFile(src) as zin:
        items = [(i, zin.read(i.filename)) for i in zin.infolist()]
    out = []
    for info, data in items:
        nd = fn(info.filename, data)
        if nd is None:
            continue
        out.append((info, nd))
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
        for info, data in out:
            z.writestr(info, data)


def _mut_broken_rel(src, dst):
    from lxml import etree

    state = {"done": False}

    def fn(name, data):
        if name == "word/_rels/document.xml.rels" and not state["done"]:
            root = etree.fromstring(data)
            for rel in root:
                if (rel.get("Type") or "").endswith("/image"):
                    rel.set("Target", "../NULL")
                    state["done"] = True
                    break
            return etree.tostring(root, xml_declaration=True,
                                  encoding="UTF-8", standalone=True)
        if state["done"] and name.startswith("word/media/"):
            return None
        return data
    _zip_rewrite(src, dst, fn)


def _mut_bad_mime(src, dst):
    from lxml import etree

    def fn(name, data):
        if name == "[Content_Types].xml":
            root = etree.fromstring(data)
            for el in root:
                if el.tag.endswith("Default") and (el.get("Extension") or "").lower() in ("png", "jpg", "jpeg"):
                    el.set("ContentType", "image/.jpg")
                    break
            return etree.tostring(root, xml_declaration=True,
                                  encoding="UTF-8", standalone=True)
        return data
    _zip_rewrite(src, dst, fn)


MUTATIONS = [
    ("placeholder_left", "docx", _mut_placeholder),
    ("markdown_residue", "docx", _mut_markdown),
    ("halfwidth_punct", "docx", _mut_halfwidth),
    ("empty_paragraph", "docx", _mut_empty),
    ("font_mixed", "docx", _mut_font),
    ("size_mixed", "docx", _mut_size),
    ("number_gap", "docx", _mut_number_gap),
    ("figure_not_referenced", "docx", _mut_fig_unref),
    ("citation_ghost", "docx", _mut_citation_ghost),
    ("duplicate_paragraph", "docx", _mut_dup),
    ("date_conflict", "docx", _mut_date),
    ("figure_width_overflow", "docx", _mut_fig_width),
    ("missing_section", "docx", _mut_missing_section),
    ("total_over_words", "docx", _mut_over_words),
    ("tracked_changes", "docx", _mut_tracked),
    ("docx_broken_rel", "zip", _mut_broken_rel),
    ("docx_bad_mime", "zip", _mut_bad_mime),
]


# ---------------------------------------------------------------- 运行
def _run(docx_path: str, schema_id: str | None) -> dict:
    t0 = time.perf_counter()
    data = selfcheck.run(docx_path, schema_id, None, force=True,
                         out=os.path.join(os.path.dirname(docx_path),
                                          "_eval_report.md"))
    ms = int((time.perf_counter() - t0) * 1000)
    rules = {i["rule"] for i in data["issues"]}
    return {"ms": ms, "counts": data["counts"], "rules": rules,
            "issues": data["issues"], "verdict": data["verdict"]}


def benchmark(schema_id: str = "dachuang_scu", workdir: str | None = None) -> dict:
    workdir = workdir or tempfile.mkdtemp(prefix="gp-eval-")
    os.makedirs(workdir, exist_ok=True)
    clean = os.path.join(workdir, "clean.docx")
    build_clean(clean)

    base = _run(clean, schema_id)
    results = []
    for name, stage, fn in MUTATIONS:
        src = os.path.join(workdir, f"m_{name}.docx")
        if stage == "docx":
            doc = Document(clean)
            fn(doc)
            doc.save(src)
        else:
            fn(clean, src)
        r = _run(src, schema_id)
        new_rules = r["rules"] - base["rules"]
        detected = name in new_rules
        results.append({
            "mutation": name, "expected_rule": name, "detected": detected,
            "new_rules": sorted(new_rules), "extra_rules": sorted(new_rules - {name}),
            "ms": r["ms"],
        })

    # 增量：冷启动 vs 命中缓存 vs 改一处
    state_dir = os.path.join(workdir, ".gp")
    shutil.rmtree(state_dir, ignore_errors=True)
    t0 = time.perf_counter()
    selfcheck.run(clean, schema_id, None, force=True)
    cold = int((time.perf_counter() - t0) * 1000)
    t0 = time.perf_counter()
    cached = selfcheck.run(clean, schema_id, None, force=False)
    warm = int((time.perf_counter() - t0) * 1000)
    # 改一处：正常改一个字后重跑（不能直接把字节追加到 docx 上，会破坏 zip）
    changed_path = os.path.join(workdir, "clean_changed.docx")
    d2 = Document(clean)
    p2 = d2.add_paragraph()
    r2 = p2.add_run("补充一句说明。")
    _set_font(r2, "宋体", 12)
    d2.save(changed_path)
    t0 = time.perf_counter()
    selfcheck.run(changed_path, schema_id, None, force=False)
    changed = int((time.perf_counter() - t0) * 1000)

    detected_n = sum(1 for r in results if r["detected"])
    return {
        "schema": schema_id,
        "clean": {"counts": base["counts"], "rules": sorted(base["rules"]),
                  "verdict": base["verdict"]},
        "mutations": results,
        "recall": round(detected_n / len(results), 3),
        "detected": detected_n,
        "total": len(results),
        "timing": {"cold_ms": cold, "warm_ms": warm, "change_ms": changed,
                   "cache_hit": bool(cached.get("cached"))},
        "workdir": workdir,
    }


# ---------------------------------------------------------------- 历史评审对照
def human_recall(golden_path: str, template_path: str, draft_path: str) -> dict:
    """用人工评审意见当真值，看工具能召回多少。"""
    with open(golden_path, encoding="utf-8") as f:
        items = json.load(f)["items"]

    cache: dict[str, dict] = {}

    def get(doc_key):
        if doc_key in cache:
            return cache[doc_key]
        if doc_key == "template_repaired":
            tmp = tempfile.mkdtemp(prefix="gp-hr-")
            fixed = os.path.join(tmp, "repaired.docx")
            shutil.copy2(template_path, fixed)
            from . import docxutil
            docxutil.repair(fixed)
            cache[doc_key] = _run(fixed, None)
        elif doc_key == "template_raw":
            cache[doc_key] = _run(template_path, None)
        else:
            cache[doc_key] = _run(draft_path, "dachuang_scu")
        return cache[doc_key]

    rows = []
    hit = verifiable = 0
    for it in items:
        doc_key = it.get("doc", "draft")
        data = get(doc_key)
        found = it["rule"] in data["rules"]
        kw = it.get("keyword")
        if not found and kw:
            found = any(kw in (i["title"] + i["detail"]) for i in data["issues"])
        ver = bool(it.get("verifiable", True))
        if ver:
            verifiable += 1
            hit += 1 if found else 0
        rows.append({"id": it["id"], "label": it["label"], "rule": it["rule"],
                     "detected": found, "verifiable": ver, "doc": doc_key})
    return {"items": rows, "hit": hit, "verifiable": verifiable,
            "recall": round(hit / verifiable, 3) if verifiable else 0.0}


# ---------------------------------------------------------------- 记分卡
def scorecard_md(bench: dict, human: dict | None = None) -> str:
    L = ["# grant-proposal 技能评测记分卡", ""]
    L.append(f"- schema：`{bench['schema']}`")
    c = bench["clean"]["counts"]
    L.append(f"- 干净样本基线：P0 {c['P0']} · P1 {c['P1']} · P2 {c['P2']}"
             f"（{len(bench['clean']['rules'])} 条规则触发）")
    L.append(f"- **种子缺陷召回：{bench['detected']}/{bench['total']} = "
             f"{bench['recall'] * 100:.1f}%**")
    t = bench["timing"]
    L.append(f"- 耗时：冷启动 {t['cold_ms']} ms · 命中缓存 {t['warm_ms']} ms · "
             f"改一处重跑 {t['change_ms']} ms（缓存命中={t['cache_hit']}）")
    L.append("")
    L.append("## 逐条缺陷注入")
    L.append("")
    L.append("| # | 注入缺陷 | 期望规则 | 检出 | 耗时 | 附带触发 |")
    L.append("|---|---|---|---|---|---|")
    for i, r in enumerate(bench["mutations"], 1):
        L.append(f"| {i} | `{r['mutation']}` | `{r['expected_rule']}` | "
                 f"{'✅' if r['detected'] else '❌'} | {r['ms']} ms | "
                 f"{', '.join('`'+x+'`' for x in r['extra_rules'][:4]) or '—'} |")
    L.append("")
    if human:
        L.append(f"## 对照人工评审：{human['hit']}/{human['verifiable']} = "
                 f"{human['recall'] * 100:.1f}%")
        L.append("")
        L.append("| 编号 | 人工评审发现 | 对应规则 | 工具检出 |")
        L.append("|---|---|---|---|")
        for it in human["items"]:
            if not it["verifiable"]:
                mark = "—（该文档不可验证）"
            else:
                mark = "✅" if it["detected"] else "❌"
            L.append(f"| {it['id']} | {it['label']} | `{it['rule']}` | {mark} |")
        L.append("")
    L.append("## 怎么读这份结果")
    L.append("")
    L.append("- 召回率高 = 规则确实在做事；漏检的条目要补规则或补 schema。")
    L.append("- 附带触发多 = 规则之间耦合紧，可能带来噪音，需要收窄。")
    L.append("- 缓存命中耗时应显著低于冷启动，否则增量没生效。")
    L.append("- 干净样本的 P0 必须为 0，否则说明有误报（假阳性）。")
    return "\n".join(L) + "\n"
