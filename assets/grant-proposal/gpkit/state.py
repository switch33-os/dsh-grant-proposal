# -*- coding: utf-8 -*-
"""增量状态：按“文件内容 + schema + 规则版本”判断要不要重跑。

状态放在目标文件同目录的 .gp/ 下，不污染全局配置，也方便整个项目打包搬走。
"""
from __future__ import annotations

import hashlib
import json
import os
import time

TOOL_VERSION = "1.0.0"


def project_state_dir(path: str) -> str:
    base = path if os.path.isdir(path) else os.path.dirname(os.path.abspath(path))
    d = os.path.join(base, ".gp")
    os.makedirs(os.path.join(d, "cache"), exist_ok=True)
    return d


def fingerprint(path: str, *extra) -> str:
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    except Exception:  # noqa: BLE001
        h.update(b"<missing>")
    for e in extra:
        h.update(("|" + str(e)).encode("utf-8"))
    h.update(("|tool=" + TOOL_VERSION).encode("utf-8"))
    return h.hexdigest()[:20]


def _last_path(state_dir: str, kind: str) -> str:
    return os.path.join(state_dir, f"last_{kind}.json")


def get_last(state_dir: str, kind: str) -> dict | None:
    p = _last_path(state_dir, kind)
    if not os.path.exists(p):
        return None
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return None


def put_last(state_dir: str, kind: str, payload: dict) -> None:
    with open(_last_path(state_dir, kind), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    hist = os.path.join(state_dir, "history.jsonl")
    rec = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "kind": kind,
           "fingerprint": payload.get("fingerprint"),
           "p0": payload.get("counts", {}).get("P0"),
           "p1": payload.get("counts", {}).get("P1"),
           "p2": payload.get("counts", {}).get("P2")}
    try:
        with open(hist, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:  # noqa: BLE001
        pass


def is_unchanged(state_dir: str, kind: str, fp: str) -> bool:
    last = get_last(state_dir, kind)
    return bool(last and last.get("fingerprint") == fp)
