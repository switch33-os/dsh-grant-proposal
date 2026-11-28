# -*- coding: utf-8 -*-
"""冒烟测试：不依赖外部文档，验证 schema、规则、出图、增量缓存。

运行：
    python tests/test_smoke.py
"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from gpkit import figcheck, figrecipes, rules, schema as schema_mod, state  # noqa: E402


class TestSchema(unittest.TestCase):
    def test_all_schemas_load(self):
        rows = schema_mod.list_schemas()
        ids = {r["id"] for r in rows}
        for want in ("nsfc_general", "provincial_fund", "university_project", "dachuang_scu"):
            self.assertIn(want, ids)
        for r in rows:
            s = schema_mod.load(r["id"])
            self.assertTrue(s.name)
            nodes = list(s.walk())
            self.assertGreater(len(nodes), 5)
            ids_seen = [n.id for n in nodes]
            self.assertEqual(len(ids_seen), len(set(ids_seen)), f"{s.id} 有重复 id")

    def test_normalize_title(self):
        n = schema_mod.normalize_title
        self.assertEqual(n("1.1　本项目的特色与创新点（建议2-3点）；"), "特色与创新点")
        self.assertEqual(n("（一）立项依据与研究内容"), "立项依据与研究内容")

    def test_score_prefers_heading_start(self):
        sc = schema_mod._score
        self.assertGreater(sc("研究内容", ["研究内容"]), sc("关于研究内容的一些补充说明而已", ["研究内容"]))


class TestRules(unittest.TestCase):
    def test_config_loads(self):
        cfg = rules.load_cfg()
        self.assertIn("placeholders", cfg)
        self.assertGreater(len(cfg["placeholders"]), 3)
        self.assertIn("thresholds", cfg)


class TestFigures(unittest.TestCase):
    def test_recipe_validation(self):
        self.assertTrue(figrecipes.validate({"recipe": "nope"}))
        self.assertTrue(figrecipes.validate({"recipe": "barh"}))
        self.assertEqual(figrecipes.validate({
            "recipe": "bars", "data": {"values": [1, 2]}}), [])

    def test_render_and_cache(self):
        spec = {
            "id": "t1", "recipe": "bars", "size_cm": [12.0, 6.0],
            "caption": "图1　测试", "source": "测试来源",
            "data": {"labels": ["A", "B"], "values": [3, 7]},
            "options": {"value_suffix": "%", "ymax": 10},
        }
        with tempfile.TemporaryDirectory() as d:
            r1 = figrecipes.render(spec, d)
            self.assertEqual(r1["status"], "rendered", r1)
            self.assertTrue(os.path.exists(r1["path"]))
            self.assertLessEqual(r1["width_cm"], 12.01)
            r2 = figrecipes.render(spec, d)
            self.assertEqual(r2["status"], "cached", r2)
            chk = figcheck.check_png(r1["path"], max_width_cm=12.0, max_height_cm=8.0)
            self.assertTrue(chk["ok"], chk["issues"])

    def test_matrix_and_flow_specs(self):
        for spec in (
            {"id": "m", "recipe": "matrix", "size_cm": [12, 6],
             "data": {"cols": ["a", "b"], "rows": [["1", "2"]]}},
            {"id": "f", "recipe": "flow", "size_cm": [12, 9],
             "data": {"stages": [{"title": "一", "desc": "x"}, {"title": "二"}]}},
        ):
            with tempfile.TemporaryDirectory() as d:
                r = figrecipes.render(spec, d)
                self.assertEqual(r["status"], "rendered", r)


class TestState(unittest.TestCase):
    def test_fingerprint_changes(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.txt")
            with open(p, "w", encoding="utf-8") as f:
                f.write("hello")
            fp1 = state.fingerprint(p, "schema-a")
            fp2 = state.fingerprint(p, "schema-b")
            self.assertNotEqual(fp1, fp2)
            sdir = state.project_state_dir(p)
            state.put_last(sdir, "selfcheck", {"fingerprint": fp1, "counts": {"P0": 0}})
            self.assertTrue(state.is_unchanged(sdir, "selfcheck", fp1))
            self.assertFalse(state.is_unchanged(sdir, "selfcheck", fp2))


if __name__ == "__main__":
    unittest.main(verbosity=2)
