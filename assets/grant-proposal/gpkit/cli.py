# -*- coding: utf-8 -*-
"""gp.py 命令行实现。"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys

from . import (__version__, docxutil, rules, schema as schema_mod, selfcheck,
               state, structure)
# 重模块（matplotlib / PIL / evaluemod）按需在子命令里导入：
# 只跑 selfcheck 时不付 import matplotlib 的启动成本。


def _utf8():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass


def _dump(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=1))


def _h(title: str):
    print("\n" + "=" * 66)
    print(title)
    print("=" * 66)


# ---------------------------------------------------------------- doctor
def cmd_doctor(args):
    results = []
    for p in args.files:
        h = docxutil.inspect_zip(p)
        rec = h.to_dict()
        if args.fix and (h.broken_rels or h.bad_mime):
            rep = docxutil.repair(p)
            rec["repair"] = rep
            h2 = docxutil.inspect_zip(p)
            rec["after"] = h2.to_dict()
        results.append(rec)
    if args.json:
        _dump(results)
        return 0
    for r in results:
        _h(f"体检：{os.path.basename(r['path'])}　（{r['size_kb']} KB，{r['parts']} 个部件）")
        if r.get("error"):
            print(f"  ✗ 解析错误：{r['error']}")
        if not r["broken_rels"] and not r["bad_mime"] and not r["external_images"]:
            print("  ✓ 文件包结构正常")
        for b in r["broken_rels"]:
            print(f"  ✗ 损坏图片关系 {b['id']} → {b['target']!r}（目标部件不存在）")
        for b in r["bad_mime"]:
            print(f"  ✗ MIME 非法：.{b['extension']} = {b['content_type']}，应为 {b['expected']}")
        for b in r["external_images"]:
            print(f"  ! 外部链接图片 {b['id']} → {b['target']!r}")
        if r["tracked_changes"]:
            print(f"  ! 修订痕迹 {r['tracked_changes']} 处")
        if r["comments"]:
            print(f"  ! 批注 {r['comments']} 条")
        if r.get("repair"):
            rp = r["repair"]
            if rp["changed"]:
                print(f"  ✓ 已修复（备份：{rp['backup']}）")
                for a in rp["actions"]:
                    print(f"      · {a}")
            else:
                print("  · 无需修复")
    return 0


# ---------------------------------------------------------------- outline
def cmd_outline(args):
    doc = docxutil.open_docx(args.file)
    facts = structure.extract(doc, args.file)
    if args.json:
        _dump({"sections": [s.to_dict() for s in facts.sections],
               "total_hanzi": facts.total_hanzi, "total_chars": facts.total_chars,
               "figures": facts.figures, "tables": facts.tables,
               "page": facts.page})
        return 0
    _h(f"结构：{os.path.basename(args.file)}")
    print(f"正文 {facts.total_hanzi} 汉字 / {facts.total_chars} 字符；"
          f"版心 {facts.page['content_cm'][0]}×{facts.page['content_cm'][1]} cm")
    for s in facts.sections:
        h = s.heading
        if h.level > args.depth:
            continue
        pad = "  " * (h.level - 1)
        num = (h.number + " ") if h.number else ""
        print(f"{pad}{num}{h.title}  〔{s.hanzi}字｜图{s.figures}｜表{s.tables}〕")
    return 0


# ---------------------------------------------------------------- schema
def cmd_schema(args):
    if args.action == "list":
        rows = schema_mod.list_schemas()
        if args.json:
            _dump(rows)
            return 0
        _h("可用 schema")
        for r in rows:
            print(f"  {r['id']:<22} {r['name']}  （{r['sections']} 个章节）")
            if r["aliases"]:
                print(f"  {'':<22} 别名：{'、'.join(r['aliases'])}")
        return 0
    sch = schema_mod.load(args.name)
    if args.json:
        _dump(sch.raw)
        return 0
    _h(f"schema：{sch.name}（{sch.id}）")
    if sch.notes:
        print(sch.notes)
    if sch.limits:
        print("\n字数/篇幅约束：")
        for k, v in sch.limits.items():
            print(f"  · {k}: {v}")
    print()

    def walk(nodes, d=0):
        for n in nodes:
            bud = ""
            if n.hanzi:
                bud = f"  〔{n.hanzi.get('min', '')}~{n.hanzi.get('max', '')}字〕"
            fig = f"  〔配图≥{n.require_figures}〕" if n.require_figures else ""
            req = "" if n.required else "（可选）"
            print("  " * d + f"- {n.title}{req}{bud}{fig}")
            walk(n.children, d + 1)
    walk(sch.roots)
    return 0


# ---------------------------------------------------------------- plan
def cmd_plan(args):
    sch = schema_mod.load(args.schema)
    facts = None
    if args.file:
        doc = docxutil.open_docx(args.file)
        facts = structure.extract(doc, args.file)
    if facts is None:
        plan = {"schema": sch.id, "schema_name": sch.name, "limits": sch.limits,
                "rows": [], "issues": [], "extra_headings": []}
        for n in sch.walk():
            bud = n.hanzi or {}
            plan["rows"].append({
                "id": n.id, "level": n.level, "title": n.title, "required": n.required,
                "status": "待写", "hanzi": 0,
                "budget": (f"{bud.get('min', '')}~{bud.get('max', '')}".strip("~") or "-"),
                "figures_required": n.require_figures, "figures_found": 0, "hint": n.hint})
    else:
        plan = schema_mod.build_plan(sch, facts)
    md = schema_mod.render_plan_md(plan)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(md)
        print(f"已写出：{args.out}")
    else:
        print(md)
    return 0


# ---------------------------------------------------------------- check
def cmd_check(args):
    doc = docxutil.open_docx(args.file)
    facts = structure.extract(doc, args.file)
    sch = schema_mod.load(args.schema)
    res = schema_mod.check_structure(sch, facts)
    if args.json:
        _dump(res)
        return 0
    _h(f"结构对照：{os.path.basename(args.file)} ← {sch.name}")
    for m in res["matched"]:
        mark = "✓" if m["found"] else ("✗" if m.get("required", True) else "·")
        doc_t = (f"  → {m.get('number', '')} {m.get('doc_title', '')}"
                 if m["found"] else "")
        print(f"  {mark} {m['id']:<8} {m['title']}{doc_t}")
    if res["extra_headings"]:
        print("\n未收录的标题：")
        for h in res["extra_headings"]:
            print(f"  ? {h['number']} {h['title']}（{h['hanzi']}字）")
    if res["issues"]:
        print("\n问题：")
        for i in res["issues"]:
            print(f"  [{i['severity']}] {i['title']}\n        {i['detail']}")
    return 0


# ---------------------------------------------------------------- fig
def cmd_fig(args):
    from . import figcheck, figrecipes
    action = args.fig_action
    if action == "render":
        if not os.path.exists(args.spec):
            print(f"找不到 spec：{args.spec}", file=sys.stderr)
            return 2
        with open(args.spec, encoding="utf-8") as f:
            cfg = json.load(f)
        if "figs" in cfg:
            results = figrecipes.render_manifest(args.spec, args.outdir, args.dpi, args.force)
        else:
            outdir = args.outdir or os.path.dirname(os.path.abspath(args.spec))
            results = [figrecipes.render(cfg, outdir, args.dpi, args.force)]
        if args.json:
            _dump(results)
        else:
            for r in results:
                if r["status"] == "error":
                    print(f"  ✗ {r.get('id')}: {'；'.join(r['errors'])}")
                elif r["status"] == "cached":
                    print(f"  · {r.get('id')} 未变化，跳过（{r.get('width_cm')}×{r.get('height_cm')}cm）")
                else:
                    print(f"  ✓ {r.get('id')} → {os.path.basename(r['path'])}  "
                          f"{r['width_cm']}×{r['height_cm']}cm @{r['dpi']}dpi")
        return 0 if all(r["status"] != "error" for r in results) else 1
    # check
    recs = figcheck.check_paths(args.paths, args.max_width_cm, args.max_height_cm)
    if args.json:
        _dump(recs)
    else:
        for r in recs:
            flag = "✓" if r["ok"] else "⚠"
            print(f"{flag} {r['name']}：{r.get('width_cm')}×{r.get('height_cm')}cm "
                  f"@{r.get('dpi') or '无'}dpi {r.get('mode')}")
            for i in r["issues"]:
                print(f"    - {i}")
    return 0


# ---------------------------------------------------------------- review
def cmd_review(args):
    health = docxutil.inspect_zip(args.file)
    err = None
    try:
        doc = docxutil.open_docx(args.file)
    except Exception as e:  # noqa: BLE001
        doc = None
        err = e
    if doc is None:
        issues = rules.rule_health(None, health)
        issues.append(rules.Issue("P0", "cannot_open", "文档无法被解析",
                                  f"{type(err).__name__}: {err}", "先运行 gp doctor --fix。"))
        items = [i.to_dict() for i in issues]
        facts = None
    else:
        facts = structure.extract(doc, args.file)
        items = rules.run(facts, health)
    if args.json:
        _dump({"file": args.file, "issues": items,
               "counts": {s: sum(1 for i in items if i["severity"] == s) for s in ("P0", "P1", "P2")}})
        return 0
    _h(f"风险扫描：{os.path.basename(args.file)}")
    for sev in ("P0", "P1", "P2"):
        group = [i for i in items if i["severity"] == sev]
        if not group:
            continue
        print(f"\n[{sev}] {len(group)} 项")
        for i in group:
            print(f"  · {i['title']}")
            if i["detail"]:
                print(f"      {i['detail']}")
            if i["evidence"]:
                print(f"      定位：{'；'.join(i['evidence'][:3])}")
            if i["fix"]:
                print(f"      改法：{i['fix']}")
    if not items:
        print("  ✓ 未发现可自动识别的风险")
    return 0


# ---------------------------------------------------------------- selfcheck
def cmd_selfcheck(args):
    data = selfcheck.run(args.file, args.schema, args.figs, args.force, args.out)
    if args.json:
        _dump(data)
        return 0
    print()
    print(data.get("report_path", ""))
    print(f"结论：{data['verdict']}")
    c = data["counts"]
    print(f"P0 {c['P0']} · P1 {c['P1']} · P2 {c['P2']}"
          + ("　（缓存）" if data.get("cached") else ""))
    return 0 if c["P0"] == 0 else 1


def cmd_eval(args):
    from . import evaluemod
    bench = evaluemod.benchmark(args.schema, args.workdir)
    human = None
    if args.template and args.draft:
        golden = args.golden
        if not golden:
            root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            golden = os.path.join(root, "examples", "golden", "human_review_20261021.json")
        human = evaluemod.human_recall(golden, args.template, args.draft)
    md = evaluemod.scorecard_md(bench, human)
    out = args.out or os.path.join(os.getcwd(), "grant-proposal-评测记分卡.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write(md)
    if args.json:
        _dump({"bench": {k: v for k, v in bench.items() if k != "workdir"},
               "human": human})
    else:
        print(f"记分卡：{out}")
        print(f"种子缺陷召回：{bench['detected']}/{bench['total']} = "
              f"{bench['recall'] * 100:.1f}%")
        if human:
            print(f"人工评审召回：{human['hit']}/{human['verifiable']} = "
                  f"{human['recall'] * 100:.1f}%")
        t = bench["timing"]
        print(f"耗时：冷启动 {t['cold_ms']} ms / 命中缓存 {t['warm_ms']} ms / "
              f"改一处 {t['change_ms']} ms")
    return 0 if bench["recall"] >= 0.8 else 1


# ---------------------------------------------------------------- state
def cmd_state(args):
    sdir = state.project_state_dir(args.file)
    if args.action == "status":
        last = state.get_last(sdir, "selfcheck")
        print(f"状态目录：{sdir}")
        if not last:
            print("尚无运行记录")
            return 0
        print(f"上次运行：{last.get('time')}　指纹 {last.get('fingerprint')}")
        print(f"结论：{last.get('verdict')}　计数 {last.get('counts')}")
        hist = os.path.join(sdir, "history.jsonl")
        if os.path.exists(hist):
            with open(hist, encoding="utf-8") as f:
                lines = [l for l in f if l.strip()]
            print(f"历史 {len(lines)} 次：")
            for line in lines[-8:]:
                try:
                    r = json.loads(line)
                    print(f"  {r['time']}  {r['kind']:<10} P0={r['p0']} P1={r['p1']} P2={r['p2']}")
                except Exception:  # noqa: BLE001
                    pass
    else:
        if os.path.isdir(sdir):
            shutil.rmtree(sdir)
            print(f"已清除：{sdir}")
        else:
            print("没有状态目录")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="gp", description="申报书工业化辅助：模板解析 / 结构对照 / 图表生成 / 交付前自查")
    p.add_argument("--version", action="version", version=f"gp {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("doctor", help="docx 文件体检与修复")
    d.add_argument("files", nargs="+")
    d.add_argument("--fix", action="store_true", help="修复坏图片关系与非法 MIME（先备份）")
    d.add_argument("--json", action="store_true")
    d.set_defaults(func=cmd_doctor)

    o = sub.add_parser("outline", help="抽取标题结构与字数")
    o.add_argument("file")
    o.add_argument("--depth", type=int, default=3)
    o.add_argument("--json", action="store_true")
    o.set_defaults(func=cmd_outline)

    s = sub.add_parser("schema", help="列出/查看申报书规范")
    s.add_argument("action", choices=["list", "show"])
    s.add_argument("name", nargs="?")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_schema)

    pl = sub.add_parser("plan", help="生成写作工单")
    pl.add_argument("file", nargs="?")
    pl.add_argument("--schema", required=True)
    pl.add_argument("--out")
    pl.set_defaults(func=cmd_plan)

    c = sub.add_parser("check", help="结构对照检查")
    c.add_argument("file")
    c.add_argument("--schema", required=True)
    c.add_argument("--json", action="store_true")
    c.set_defaults(func=cmd_check)

    f = sub.add_parser("fig", help="声明式出图 / 图文件合规检查")
    fsub = f.add_subparsers(dest="fig_action", required=True)
    fr = fsub.add_parser("render", help="按 JSON spec（或 manifest）出图")
    fr.add_argument("spec")
    fr.add_argument("--outdir")
    fr.add_argument("--dpi", type=int, default=300)
    fr.add_argument("--force", action="store_true", help="忽略缓存强制重画")
    fr.add_argument("--json", action="store_true")
    fc = fsub.add_parser("check", help="检查生成图的 dpi/尺寸/色彩")
    fc.add_argument("paths", nargs="+")
    fc.add_argument("--max-width-cm", type=float, default=15.0)
    fc.add_argument("--max-height-cm", type=float, default=15.0)
    fc.add_argument("--json", action="store_true")
    f.set_defaults(func=cmd_fig)

    r = sub.add_parser("review", help="评审规则风险扫描")
    r.add_argument("file")
    r.add_argument("--json", action="store_true")
    r.set_defaults(func=cmd_review)

    sc = sub.add_parser("selfcheck", help="交付前一体化自查（增量）")
    sc.add_argument("file")
    sc.add_argument("--schema")
    sc.add_argument("--figs", nargs="*", default=None, help="额外检查的图片目录")
    sc.add_argument("--force", action="store_true", help="忽略缓存")
    sc.add_argument("--out", help="报告输出路径")
    sc.add_argument("--json", action="store_true")
    sc.set_defaults(func=cmd_selfcheck)

    st = sub.add_parser("state", help="查看/清除增量状态")
    st.add_argument("action", choices=["status", "clear"])
    st.add_argument("file")
    st.set_defaults(func=cmd_state)

    ev = sub.add_parser("eval", help="技能自评测：种子缺陷注入 + 人工评审对照 + 耗时")
    ev.add_argument("--schema", default="dachuang_scu")
    ev.add_argument("--golden", help="人工评审真值 JSON")
    ev.add_argument("--template", help="含损坏/体例问题的模板 docx")
    ev.add_argument("--draft", help="待评的申报书正文 docx")
    ev.add_argument("--workdir", help="评测临时目录")
    ev.add_argument("--out", help="记分卡输出路径")
    ev.add_argument("--json", action="store_true")
    ev.set_defaults(func=cmd_eval)
    return p


def main(argv=None):
    _utf8()
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except FileNotFoundError as e:
        print(f"文件不存在：{e}", file=sys.stderr)
        return 2
    except Exception as e:  # noqa: BLE001
        print(f"错误：{type(e).__name__}: {e}", file=sys.stderr)
        if os.environ.get("GP_DEBUG"):
            raise
        return 1
