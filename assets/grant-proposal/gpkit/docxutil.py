# -*- coding: utf-8 -*-
"""docx 读取 / 体检 / 修复 / 版心核算。

设计原则：
- 只做可验证的机械检查，不猜研究内容。
- 修改原文件前一定先备份到 <同名>.bak/<时间戳>/ 下。
- 损坏的 docx 不能让整个流程崩掉：python-docx 打不开时退回 zip 层解析。
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import time
import zipfile
from dataclasses import dataclass, field
from typing import Any

from lxml import etree

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"

W = "{%s}" % W_NS

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".emf", ".wmf", ".webp"}
MIME_OK = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".gif": "image/gif", ".bmp": "image/bmp", ".tif": "image/tiff",
    ".tiff": "image/tiff", ".webp": "image/webp",
}
HANZI_RE = re.compile(r"[\u4e00-\u9fff]")


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def count_hanzi(text: str) -> int:
    return len(HANZI_RE.findall(text or ""))


def count_chars(text: str) -> int:
    return len(re.sub(r"\s+", "", text or ""))


def backup_file(path: str, tag: str = "manual") -> str:
    """把文件复制到 <dir>/<stem>.bak/<ts>-<tag><ext>，返回备份路径。"""
    d = os.path.dirname(os.path.abspath(path))
    stem, ext = os.path.splitext(os.path.basename(path))
    bdir = os.path.join(d, f"{stem}.bak")
    os.makedirs(bdir, exist_ok=True)
    ts = time.strftime("%Y%m%d-%H%M%S")
    dst = os.path.join(bdir, f"{ts}-{tag}{ext}")
    shutil.copy2(path, dst)
    return dst


@dataclass
class Health:
    """一个 docx 的文件级健康状况。"""
    path: str = ""
    ok: bool = True
    error: str | None = None
    has_docx: bool = False
    size_kb: float = 0.0
    parts: int = 0
    images: list[dict] = field(default_factory=list)      # 关系声明的图片
    missing_images: list[dict] = field(default_factory=list)
    external_images: list[dict] = field(default_factory=list)
    broken_rels: list[dict] = field(default_factory=list)  # 目标越出包 / NULL / 空
    bad_mime: list[dict] = field(default_factory=list)
    tracked_changes: int = 0
    comments: int = 0
    placeholders: int = 0

    def to_dict(self) -> dict:
        return {
            "path": self.path, "ok": self.ok, "error": self.error,
            "size_kb": round(self.size_kb, 1), "parts": self.parts,
            "images": self.images, "missing_images": self.missing_images,
            "external_images": self.external_images, "broken_rels": self.broken_rels,
            "bad_mime": self.bad_mime, "tracked_changes": self.tracked_changes,
            "comments": self.comments,
        }


def inspect_zip(path: str) -> Health:
    """纯 zip 层体检，不依赖 python-docx，损坏文件也能跑。"""
    h = Health(path=path)
    h.size_kb = os.path.getsize(path) / 1024.0
    try:
        z = zipfile.ZipFile(path)
    except Exception as e:  # noqa: BLE001
        h.ok = False
        h.error = f"{type(e).__name__}: {e}"
        return h
    with z:
        names = set(z.namelist())
        h.parts = len(names)
        rels_name = "word/_rels/document.xml.rels"
        rels: list[dict] = []
        if rels_name in names:
            try:
                root = etree.fromstring(z.read(rels_name))
                for rel in root:
                    rels.append({
                        "id": rel.get("Id"),
                        "type": (rel.get("Type") or "").split("/")[-1],
                        "target": rel.get("Target"),
                        "external": (rel.get("TargetMode") or "") == "External",
                    })
            except Exception as e:  # noqa: BLE001
                h.ok = False
                h.error = f"rels 解析失败: {e}"
        for r in rels:
            if r["type"] != "image":
                continue
            tgt = r["target"] or ""
            if r["external"]:
                h.external_images.append(r)
                continue
            # 归一化包内路径
            norm = os.path.normpath(os.path.join("word", tgt)).replace("\\", "/")
            norm = norm.lstrip("/")
            rec = {"id": r["id"], "target": tgt, "resolved": norm}
            h.images.append(rec)
            if ("NULL" in tgt.upper()) or (".." in tgt.replace("\\", "/")) or norm not in names:
                h.broken_rels.append(rec)
                h.missing_images.append(rec)
        # 媒体目录里的“孤儿”文件（声明了却没进包 / 进了包没声明）不致命，先记着
        # Content_Types 的 MIME 合法性
        ct_name = "[Content_Types].xml"
        if ct_name in names:
            try:
                root = etree.fromstring(z.read(ct_name))
                for el in root:
                    if not el.tag.endswith("Default"):
                        continue
                    ext = (el.get("Extension") or "").lower()
                    ctype = el.get("ContentType") or ""
                    if ext in {e.lstrip(".") for e in IMAGE_EXT}:
                        want = MIME_OK.get("." + ext)
                        if want and ctype != want:
                            h.bad_mime.append({"extension": ext, "content_type": ctype,
                                               "expected": want})
            except Exception:  # noqa: BLE001
                pass
        # 修订 / 批注
        doc_name = "word/document.xml"
        if doc_name in names:
            try:
                doc = etree.fromstring(z.read(doc_name))
                h.tracked_changes = len(doc.findall(".//" + W + "ins")) + \
                    len(doc.findall(".//" + W + "del"))
                h.placeholders = len(doc.findall(".//" + W + "t"))
            except Exception:  # noqa: BLE001
                pass
        if "word/comments.xml" in names:
            try:
                c = etree.fromstring(z.read("word/comments.xml"))
                h.comments = len(c.findall(".//" + W + "comment"))
            except Exception:  # noqa: BLE001
                h.comments = 0
    if h.broken_rels or h.bad_mime or h.external_images:
        h.ok = False
    return h


def _placeholder_png_bytes() -> bytes:
    """1x1 全透明 PNG，用于替换损坏图片关系，保证文档可打开。"""
    try:
        from PIL import Image
        import io
        buf = io.BytesIO()
        Image.new("RGBA", (1, 1), (0, 0, 0, 0)).save(buf, format="PNG")
        return buf.getvalue()
    except Exception:  # noqa: BLE001
        return bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
            "0000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082"
        )


def repair(path: str) -> dict:
    """修复可机械修复的问题：坏图片关系、非法 MIME。

    - 坏关系（target 指向包外/NULL/不存在的部件）→ 换成一个 1x1 透明 PNG，保留版式位置。
    - image/.jpg 之类非法 MIME → 改为标准值。
    修改前备份；返回修复摘要。
    """
    h = inspect_zip(path)
    if not (h.broken_rels or h.bad_mime):
        return {"changed": False, "actions": [], "backup": None}
    bak = backup_file(path, tag="pre-repair")
    tmp = path + ".gp-tmp"
    actions = []
    with zipfile.ZipFile(path) as zin:
        items = [(i, zin.read(i.filename)) for i in zin.infolist()]
    fixed_rels = set()
    add_placeholder = False
    new_items = []
    for info, data in items:
        name = info.filename
        if name == "word/_rels/document.xml.rels":
            root = etree.fromstring(data)
            for rel in root:
                if (rel.get("Type") or "").split("/")[-1] != "image":
                    continue
                tgt = rel.get("Target") or ""
                if (rel.get("TargetMode") or "") == "External":
                    continue
                bad = ("NULL" in tgt.upper()) or (".." in tgt) or tgt.startswith("/")
                if bad:
                    rel.set("Target", "media/gp_placeholder.png")
                    fixed_rels.add(rel.get("Id"))
                    add_placeholder = True
                    actions.append(f"关系 {rel.get('Id')} 指向 {tgt!r} → 已替换为占位图")
            data = etree.tostring(root, xml_declaration=True,
                                  encoding="UTF-8", standalone=True)
        elif name == "[Content_Types].xml":
            root = etree.fromstring(data)
            changed = False
            for el in root:
                if not el.tag.endswith("Default"):
                    continue
                ext = (el.get("Extension") or "").lower()
                ctype = el.get("ContentType") or ""
                want = MIME_OK.get("." + ext)
                if want and ctype != want and ext in {e.lstrip(".") for e in IMAGE_EXT}:
                    el.set("ContentType", want)
                    actions.append(f"ContentType {ext}: {ctype} → {want}")
                    changed = True
            if changed:
                data = etree.tostring(root, xml_declaration=True,
                                      encoding="UTF-8", standalone=True)
        new_items.append((info, data))
    if add_placeholder:
        import zipfile as _zf
        zi = _zf.ZipInfo("word/media/gp_placeholder.png")
        zi.compress_type = _zf.ZIP_DEFLATED
        new_items.append((zi, _placeholder_png_bytes()))
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for info, data in new_items:
            zout.writestr(info, data)
    os.replace(tmp, path)
    return {"changed": True, "actions": actions, "backup": bak}


@dataclass
class Block:
    kind: str          # "p" | "table"
    index: int
    text: str = ""
    style: str = ""
    para: Any = None
    table: Any = None
    heading_level: int | None = None
    number: str = ""
    hanzi: int = 0
    in_table: bool = False


def _ooxml_text(el) -> str:
    return "".join(t.text or "" for t in el.iter(W + "t"))


def iter_blocks(doc) -> list[Block]:
    """按文档顺序返回段落与表格。

    同时把表格单元格里的段落展开进流里——很多申报书模板把正文整段放在表格里，
    不展开就抽不到任何章节。
    """
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    body = doc.element.body
    out: list[Block] = []
    i = 0

    def add_para(p_el, parent, in_table: bool):
        nonlocal i
        p = Paragraph(p_el, parent)
        txt = p.text
        st = p.style.name if p.style is not None else ""
        out.append(Block(kind="p", index=i, text=txt, style=st, para=p,
                         hanzi=count_hanzi(txt), in_table=in_table))
        i += 1

    for child in body.iterchildren():
        if child.tag == W + "p":
            add_para(child, doc, False)
        elif child.tag == W + "tbl":
            tbl = Table(child, doc)
            out.append(Block(kind="table", index=i, text="", table=tbl))
            i += 1
            for tr in child.findall(W + "tr"):
                for tc in tr.findall(W + "tc"):
                    for p_el in tc.iter(W + "p"):
                        add_para(p_el, tbl, True)
    return out


@dataclass
class PageMetrics:
    page_w_cm: float = 21.0
    page_h_cm: float = 29.7
    margin_l_cm: float = 3.17
    margin_r_cm: float = 3.17
    margin_t_cm: float = 2.54
    margin_b_cm: float = 2.54

    @property
    def content_w_cm(self) -> float:
        return round(self.page_w_cm - self.margin_l_cm - self.margin_r_cm, 2)

    @property
    def content_h_cm(self) -> float:
        return round(self.page_h_cm - self.margin_t_cm - self.margin_b_cm, 2)

    def to_dict(self) -> dict:
        return {
            "page_cm": [round(self.page_w_cm, 2), round(self.page_h_cm, 2)],
            "margins_cm": [round(self.margin_l_cm, 2), round(self.margin_r_cm, 2),
                           round(self.margin_t_cm, 2), round(self.margin_b_cm, 2)],
            "content_cm": [self.content_w_cm, self.content_h_cm],
        }


def page_metrics(doc) -> PageMetrics:
    m = PageMetrics()
    try:
        s = doc.sections[0]
        if s.page_width:
            m.page_w_cm = s.page_width.cm
        if s.page_height:
            m.page_h_cm = s.page_height.cm
        if s.left_margin:
            m.margin_l_cm = s.left_margin.cm
        if s.right_margin:
            m.margin_r_cm = s.right_margin.cm
        if s.top_margin:
            m.margin_t_cm = s.top_margin.cm
        if s.bottom_margin:
            m.margin_b_cm = s.bottom_margin.cm
    except Exception:  # noqa: BLE001
        pass
    return m


def open_docx(path: str):
    from docx import Document
    return Document(path)
