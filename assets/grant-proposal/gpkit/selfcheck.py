# -*- coding: utf-8 -*-
"""交付前自查编排器：健康检查 + 结构对照 + 规则扫描 + 图表合规，汇总成一份报告。"""
from __future__ import annotations

import json
import os
import time

from . import docxutil, rules, schema as schema_mod, state, structure

SEV_TITLE = {"P0": "P0 · 阻断（不修不能交）",
             "P1": "P1 · 要求未落实（评审会扣分）",
             "P2": "P2 · 体例与文字（逐条改）"}


def _md_report(data: dict) -> str:
    L: list[str] = []
    L.append("# 申报书交付前自查报告")
    L.append("")
    L.append(f"- 文件：`{os.path.basename(data['file'])}`")
    if data.get("schema"):
        L.append(f"- 对照规范：{data['schema_name']}（`{data['schema']}`）")
    L.append(f"- 时间：{data['time']}")
    L.append(f"- 结论：**{data['verdict']}**")
    c = data["counts"]
    L.append(f"- 问题计数：P0 {c['P0']} · P1 {c['P1']} · P2 {c['P2']}"
             + ("　（本次为缓存结果，加 `--force` 重跑）" if data.get("cached") else ""))
    L.append("")
    if data.get("cached"):
        return "\n".join(L) + "\n（内容未变化，沿用上次完整报告。）\n"

    L.append("## 篇幅")
    L.append("")
    L.append(f"- 正文汉字：**{data['words']['hanzi']}**，字符：{data['words']['chars']}")
    pg = data.get("page") or {}
    if pg:
        L.append(f"- 版心：{pg.get('content_cm', ['-', '-'])[0]} × "
                 f"{pg.get('content_cm', ['-', '-'])[1]} cm")
    L.append("")

    # 结构
    if data.get("structure"):
        st = data["structure"]
        L.append("## 结构对照")
        L.append("")
        L.append("| 规范 | 章节 | 文档中对应 | 字数 |")
        L.append("|---|---|---|---|")
        for m in st["matched"]:
            mark = "✅" if m["found"] else ("❌" if m.get("required", True) else "—")
            doc = f"{m.get('number', '')} {m.get('doc_title', '')}".strip() or "（未找到）"
            L.append(f"| {mark} | {m['title']} | {doc} | {m.get('hanzi', '')} |")
        L.append("")
        if st.get("extra_headings"):
            L.append("schema 未收录的标题（确认是否应为独立章节）：")
            L.append("")
            for h in st["extra_headings"]:
                L.append(f"- {h['number'] or ''} {h['title']}（{h['hanzi']} 字）")
            L.append("")

    # 图表
    if data.get("figures"):
        fg = data["figures"]
        L.append("## 图表")
        L.append("")
        L.append(f"- 题注：图 {len(fg['captions']['figures'])} 个，表 {len(fg['captions']['tables'])} 个")
        L.append(f"- 内嵌图片：{len(fg['images'])} 张")
        if fg["images"]:
            for im in fg["images"][:12]:
                L.append(f"  - {im['width_cm']} × {im['height_cm']} cm")
        if fg.get("file_checks"):
            L.append("")
            L.append("图片文件合规：")
            L.append("")
            for r in fg["file_checks"]:
                state_s = "✅" if r["ok"] else "⚠️"
                L.append(f"- {state_s} {r['name']}：{r.get('width_cm', '?')}×"
                         f"{r.get('height_cm', '?')}cm @{r.get('dpi') or '无'}dpi"
                         + ("；" + "；".join(r["issues"]) if r.get("issues") else ""))
        L.append("")

    # 问题
    for sev in ("P0", "P1", "P2"):
        items = [i for i in data["issues"] if i["severity"] == sev]
        if not items:
            continue
        L.append(f"## {SEV_TITLE[sev]}（{len(items)}）")
        L.append("")
        for i, it in enumerate(items, 1):
            L.append(f"**{i}. {it['title']}**　`{it['rule']}`")
            if it.get("detail"):
                L.append("")
                L.append(f"- 证据：{it['detail']}")
            if it.get("evidence"):
                L.append(f"- 定位：{'；'.join(it['evidence'][:5])}")
            if it.get("fix"):
                L.append(f"- 改法：{it['fix']}")
            L.append("")

    L.append("## 复现")
    L.append("")
    L.append("```powershell")
    L.append(f'python gp.py selfcheck "{data["file"]}"'
             + (f' --schema {data["schema"]}' if data.get("schema") else "")
             + ' --force')
    L.append("```")
    return "\n".join(L) + "\n"


def run(path: str, schema_id: str | None = None, fig_dirs: list[str] | None = None,
        force: bool = False, out: str | None = None) -> dict:
    path = os.path.abspath(path)
    cfg = rules.load_cfg()
    sdir = state.project_state_dir(path)
    fp = state.fingerprint(path, schema_id or "",
                           json.dumps(cfg, ensure_ascii=False, sort_keys=True))

    if not force and state.is_unchanged(sdir, "selfcheck", fp):
        last = state.get_last(sdir, "selfcheck")
        if last and last.get("report_path") and os.path.exists(last["report_path"]):
            return {**last, "cached": True}

    t0 = time.time()
    health = docxutil.inspect_zip(path)
    issues: list[dict] = []
    facts = None
    doc = None
    page = None

    try:
        doc = docxutil.open_docx(path)
    except Exception as e:  # noqa: BLE001
        issues.append(rules.Issue(
            "P0", "cannot_open", "文档无法被解析",
            f"{type(e).__name__}: {e}",
            "先 `gp doctor --fix` 修复损坏关系；仍失败则用 Word 打开另存为一份。").to_dict())

    if doc is not None:
        facts = structure.extract(doc, path)
        page = facts.page
        issues += rules.run(facts, health, cfg)
    else:
        # 文档打不开时，文件级问题仍要报出来（这是最需要看到的）
        issues += [i.to_dict() for i in rules.rule_health(None, health)]

    schk = None
    schema_name = ""
    if schema_id:
        sch = schema_mod.load(schema_id)
        schema_name = sch.name
        if facts is not None:
            schk = schema_mod.check_structure(sch, facts)
            issues += [dict(i, **{"evidence": i.get("evidence", [])}) for i in schk["issues"]]
        else:
            issues.append(rules.Issue(
                "P0", "structure_unavailable", "无法做结构对照",
                "文档打不开，结构检查已跳过。", "先修文件。").to_dict())

    figs = None
    if facts is not None:
        cw = (facts.page.get("content_cm") or [15.0])[0]
        ch = (facts.page.get("content_cm") or [15.0, 15.0])[1]
        file_checks = []
        if fig_dirs:
            from . import figcheck   # 只有需要查图时才导入 PIL
        for d in (fig_dirs or []):
            file_checks += figcheck.check_paths([d], max_width_cm=cw,
                                                max_height_cm=round(ch * 0.55, 2))
        for r in file_checks:
            if not r["ok"]:
                issues.append(rules.Issue(
                    "P1" if "版心" in "；".join(r["issues"]) else "P2",
                    "figure_file_spec", f"生成图不合规：{r['name']}",
                    "；".join(r["issues"]),
                    "按 300dpi、宽度 ≤ 版心重出图（改 spec 的 size_cm 后重跑 gp fig render）。").to_dict())
        figs = {
            "captions": {"figures": facts.figures, "tables": facts.tables},
            "images": facts.inline_images,
            "file_checks": file_checks,
        }

    # 去重 + 排序
    seen = set()
    uniq = []
    for i in issues:
        key = (i["rule"], i["title"])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(i)
    counts = {s: sum(1 for i in uniq if i["severity"] == s) for s in ("P0", "P1", "P2")}
    if counts["P0"]:
        verdict = "不可提交：先修 P0 阻断项"
    elif counts["P1"]:
        verdict = "可提交但会扣分：建议修完 P1"
    else:
        verdict = "结构体例层面可送审（研究内容仍需人工把握）"

    data = {
        "file": path, "schema": schema_id or "", "schema_name": schema_name,
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "verdict": verdict, "counts": counts,
        "issues": uniq,
        "words": {"hanzi": facts.total_hanzi if facts else 0,
                  "chars": facts.total_chars if facts else 0},
        "page": page,
        "structure": schk,
        "figures": figs,
        "health": health.to_dict() if health else None,
        "fingerprint": fp,
        "elapsed_ms": int((time.time() - t0) * 1000),
    }

    stem, _ = os.path.splitext(path)
    report_md = out or f"{stem}.自查报告.md"
    with open(report_md, "w", encoding="utf-8") as f:
        f.write(_md_report(data))
    data["report_path"] = os.path.abspath(report_md)
    with open(os.path.splitext(report_md)[0] + ".json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    state.put_last(sdir, "selfcheck", {**data, "cached": False})
    return data
