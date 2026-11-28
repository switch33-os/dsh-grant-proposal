#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""grant-proposal 命令行入口。

用法示例：
  python gp.py doctor 申报书.docx --fix
  python gp.py outline 申报书.docx
  python gp.py plan --schema dachuang_scu 申报书.docx
  python gp.py check 申报书.docx --schema dachuang_scu
  python gp.py fig render figs/manifest.json
  python gp.py selfcheck 申报书.docx --schema dachuang_scu --figs figs
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gpkit.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
