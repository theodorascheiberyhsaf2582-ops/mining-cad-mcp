"""Local report evidence index. No Office automation, formula evaluation or OCR."""
from __future__ import annotations

import argparse
import codecs
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

MIB = 1 << 20
MAX_BYTES = 128 * MIB
MAX_TEXT = 16 * MIB
MAX_RECORDS = 200_000
MAX_CHARS = 16_000_000
MAX_XML = 32 * MIB
MAX_PAGES = 2000
MAX_PDF = 64 * MIB
XMLNS = {
    "w": ("http://schemas.openxmlformats.org/wordprocessingml/2006/main",
          "http://purl.oclc.org/ooxml/wordprocessingml/main"),
    "s": ("http://schemas.openxmlformats.org/spreadsheetml/2006/main",
          "http://purl.oclc.org/ooxml/spreadsheetml/main"),
}
RELS = ("http://schemas.openxmlformats.org/officeDocument/2006/relationships",
        "http://purl.oclc.org/ooxml/officeDocument/relationships")


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _local(path):
    path = Path(path)
    _check(not str(path).startswith(("//", "\\\\")) and not path.drive.startswith("\\\\")
           and ".." not in path.parts and not (path.drive and not path.root),
           "仅允许本地路径，禁用 UNC、设备路径、上级目录和盘符相对路径")
    path = path.absolute()
    for part in path.parts[1:]:
        _check(not re.search(r'[<>:"|?*\x00-\x1f\\/>]', part)
               and not part.endswith((".", " "))
               and not re.fullmatch(r"(?i:con|prn|nul|aux|com[0-9¹²³]|lpt[0-9¹²³])",
                                    part.split(".")[0].rstrip()), "路径包含保留名或非法字符")
    for p in (*reversed(path.parents), path):
        try:
            info = p.lstat()
        except FileNotFoundError:
            continue
        _check(not stat.S_ISLNK(info.st_mode)
               and not getattr(info, "st_file_attributes", 0) & 0x400,
               "不接受符号链接、目录联接或其他重解析点")
    return path


def _load(path, limit):
    info = path.stat()
    _check(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= limit,
           f"{path.name} 需为非空普通文件且不超过 {limit // MIB} MiB")
    with path.open("rb") as f:
        data = f.read(info.st_size + 1)
        after = os.fstat(f.fileno())
    _check(os.path.samestat(info, after) and len(data) == info.st_size == after.st_size
           and info.st_mtime_ns == after.st_mtime_ns, "读取期间原件变化，请重新提取")
    return data


class _Source(dict):
    def __init__(self, path, data):
        super().__init__(name=path.name, sha256=hashlib.sha256(data).hexdigest(),
                         size=len(data), kind=path.suffix.lower().lstrip("."),
                         records=[], warnings=[])
        self.chars = 0
        self.locs = set()
        self.notices = set()

    def warn(self, message):
        if message not in self.notices:
            if len(self.notices) >= 500:
                message = "提示过多，后续同类问题请按原件和记录标记全面复核"
            if message not in self.notices:
                self["warnings"].append(message)
                self.notices.add(message)

    def add(self, loc, text, **fields):
        _check(loc not in self.locs, f"重复定位 {loc}")
        self.chars += len(text) + sum(len(v) for v in fields.values() if isinstance(v, str))
        _check(len(self.locs) < MAX_RECORDS and self.chars <= MAX_CHARS
               and len(text) <= 1_000_000, "提取记录或文本超限，按原始范围拆分后重试")
        self.locs.add(loc)
        self["records"].append(dict(loc=loc, text=text, **fields))


def _text(src, data):
    if data.startswith((codecs.BOM_UTF16_BE, codecs.BOM_UTF16_LE)):
        enc = "utf-16"
    else:
        enc = "utf-8-sig"
        try:
            data.decode(enc)
        except UnicodeDecodeError:
            enc = "gb18030"
            src.warn("按 GB18030 回退解码，请检查矿名、数字和单位")
    content = data.decode(enc)
    src["encoding"] = enc
    _check(not re.search(r"[\x00-\x08\x0b\x0e-\x1f]", content), "文本中含二进制控制字符")
    stream = io.StringIO(content, newline="")
    if src["kind"] == "txt":
        for i, line in enumerate(stream, 1):
            src.add(f"L{i:04d}", line.rstrip("\r\n"))
        return
    delim = "\t" if src["kind"] == "tsv" else ","
    reader = csv.reader(stream, delimiter=delim, strict=True)
    first = 1
    for r, row in enumerate(reader, 1):
        _check(r <= MAX_RECORDS and len(row) <= 16_384, "CSV 行列超限")
        for c, cell in enumerate(row, 1):
            src.add(f"R{r:03d}C{c:03d}", cell, row=r, col=c, line_start=first,
                    line_end=reader.line_num, group=f"R{r:03d}")
        first = reader.line_num + 1
    src.warn("CSV 按逻辑行编号，保留空字段，完全空行只占行号。请核对分隔符和表头")


class _SafeTree(ET.TreeBuilder):
    def __init__(self):
        super().__init__()
        self.depth = self.count = 0

    def doctype(self, *args):
        raise ValueError("拒绝 XML DTD 或实体声明")

    def start(self, tag, attrs):
        self.depth += 1
        self.count += 1
        _check(self.depth <= 100 and self.count <= 700_000 and len(attrs) <= 256,
               "XML 嵌套深度、元素数或属性数超过限制")
        return super().start(tag, attrs)

    def end(self, tag):
        self.depth -= 1
        return super().end(tag)


def _zip_guard(z):
    entries = z.infolist()
    _check(len(entries) <= 4096, "压缩包内条目过多")
    total = 0
    seen = set()
    for info in entries:
        name = info.filename
        _check(info.orig_filename == name and "\\" not in name and ":" not in name
               and all(s not in ("", ".", "..") and not s.endswith((" ", "."))
                       for s in name.removesuffix("/").split("/"))
               and not stat.S_ISLNK(info.external_attr >> 16), "压缩包内含不安全路径或链接")
        key = unicodedata.normalize("NFC", name).casefold()
        _check(key not in seen, "压缩包内有重名条目")
        seen.add(key)
        _check(not info.flag_bits & 1 and info.compress_type in (0, 8)
               and not key.endswith("vbaproject.bin"), "拒绝加密、宏或不支持的压缩方法")
        total += info.file_size
        _check(total <= 256 * MIB and info.file_size <= MAX_BYTES
               and info.file_size <= max(MIB, 250 * info.compress_size), "压缩包大小或压缩比超限")


def _xml(z, name):
    _check(name in z.NameToInfo and z.getinfo(name).file_size <= MAX_XML, "XML 缺失或超限 " + name)
    # No extraction to disk, XInclude resolution, DTD or external references.
    with z.open(name) as part:
        root = ET.parse(part, parser=ET.XMLParser(target=_SafeTree())).getroot()
    return root


def _namespace(root, kind, tag):
    for ns in XMLNS[kind]:
        if root.tag == f"{{{ns}}}{tag}":
            return f"{{{ns}}}"
    raise ValueError("文档类型、命名空间或根节点不匹配")


def _positive(value, minimum=1, maximum=16_384):
    _check(value and re.fullmatch(r"[0-9]{1,8}", value) and minimum <= int(value) <= maximum,
           "表格行列或合并范围有误")
    return int(value)


def _word(src, z):
    root = _xml(z, "word/document.xml")
    w = _namespace(root, "w", "document")
    body = root.find(w + "body")
    _check(body is not None, "Word 正文缺失")
    src.warn("Word 按正文结构编号，页眉页脚、脚注、批注、文本框、图件、自动编号和版面需回原件核对")
    revs = {"ins", "del", "moveFrom", "moveTo", "cellIns", "cellDel", "cellMerge"}
    gone = {"del", "moveFrom", "cellDel"}
    wrappers = {"sdt", "sdtContent", "customXml", "smartTag", *revs}

    def tag(node):
        return node.tag[len(w):] if node.tag.startswith(w) else ""

    def revisions(node, props):
        prop = node.find(w + props)
        return set() if prop is None else {tag(n) for n in prop if tag(n) in revs}

    def paragraph(p, flags):
        new, old = [], []
        marks = set(flags)
        def visit(n, deleted):
            name = tag(n)
            if name in ("p", "tbl", "txbxContent", "drawing", "object", "pict"):
                src.warn("存在嵌入对象、图形或文本框，请核对原件")
                return
            if n.tag.endswith("}AlternateContent"):
                src.warn("存在兼容分支，正文未展开该分支，需回原件核对")
                return
            if name in revs:
                marks.add(name)
            if name in ("vanish", "fldSimple", "fldChar", "instrText"):
                src.warn("存在隐藏文字或域，索引可含隐藏文字和域缓存，未执行域指令")
            deleted = deleted or name in gone or name == "delText"
            if name == "delText":
                marks.add("del")
            to = old if deleted else new
            if name in ("t", "delText"):
                to.append(n.text or "")
            elif name in ("br", "cr"):
                to.append("\n")
            elif name == "tab":
                to.append("\t")
            elif name == "noBreakHyphen":
                to.append("\u2011")
            else:
                for child in n:
                    visit(child, deleted)
        for child in p:
            visit(child, bool(flags & gone))
        return "".join(new), "".join(old), marks

    def add(loc, parts, flags, **fields):
        marks = set(flags)
        for _, _, m in parts:
            marks.update(m)
        if marks:
            src.warn("存在修订，text 排除已标记删除或移出的内容，修订状态需在原件确认")
            fields.update(revisions=sorted(marks), deleted_text="\n".join(o for _, o, _ in parts if o))
        src.add(loc, "\n".join(s for s, _, _ in parts), **fields)

    def contained(node, wanted, flags):
        for sub in node:
            name = tag(sub)
            if name in wanted:
                yield sub, flags
            elif name in wrappers:
                yield from contained(sub, wanted, flags | ({name} if name in revs else set()))

    def table(node, base, inherited):
        _check(len(base) <= 320, "嵌套表格过深")
        for r, (row, rf) in enumerate(contained(node, {"tr"}, inherited), 1):
            rf = rf | revisions(row, "trPr")
            before = row.find(w + "trPr/" + w + "gridBefore")
            grid = 1 if before is None else 1 + _positive(before.get(w + "val"), 0)
            rowloc = f"{base}R{r:03d}"
            for c, (cell, cf) in enumerate(contained(row, {"tc"}, rf), 1):
                cf = cf | revisions(cell, "tcPr")
                loc = f"{rowloc}C{c:03d}"
                span = cell.find(w + "tcPr/" + w + "gridSpan")
                width = 1 if span is None else _positive(span.get(w + "val"))
                merges = {}
                for k in ("vMerge", "hMerge"):
                    el = cell.find(w + "tcPr/" + w + k)
                    val = None if el is None else el.get(w + "val", "continue")
                    _check(val in (None, "restart", "continue"), "非法合并状态")
                    merges[k] = val
                parts, nested = [], []
                for block, bf in contained(cell, {"p", "tbl"}, cf):
                    if tag(block) == "p":
                        parts.append(paragraph(block, bf))
                    else:
                        nested.append((block, bf))
                add(loc, parts, cf, row=r, col=c, group=rowloc, grid_start=grid,
                    grid_end=grid+width-1, grid_span=width, nested_tables=len(nested), **merges)
                grid += width
                for i, (sub, sf) in enumerate(nested, 1):
                    table(sub, f"{loc}/T{i:03d}", sf)

    def blocks(node, prefix, flags):
        pi = ti = 0
        for index, n in enumerate(node, 1):
            name = tag(n)
            if name == "p":
                pi += 1
                add(f"{prefix}P{pi:04d}", [paragraph(n, flags)], flags)
            elif name == "tbl":
                ti += 1
                table(n, f"{prefix}T{ti:03d}", flags)
            elif name in wrappers:
                blocks(n, f"{prefix}B{index:04d}/", flags | ({name} if name in revs else set()))
            elif name == "altChunk" or n.tag.endswith("}AlternateContent"):
                src.warn("有未展开的正文分支或外部内容，请回原件核对")
    blocks(body, "", set())
    if any(tag(n).endswith("Change") for n in root.iter()):
        src.warn("存在属性修订，请核对原件的格式、行列及合并关系")

def _formats(z):
    """Keep XML cell values intact. Only recognize formats with unambiguous scaling."""
    if "xl/styles.xml" not in z.NameToInfo:
        return [("plain", 0)]
    root = _xml(z, "xl/styles.xml")
    s = _namespace(root, "s", "styleSheet")
    custom = {}
    for n in root.findall(s+"numFmts/"+s+"numFmt"):
        k = _positive(n.get("numFmtId"), 0, 65535)
        _check(k not in custom, "工作表自定义格式号重复")
        custom[k] = n.get("formatCode", "").strip()
    def category(i):
        if i in custom:
            code = custom[i]
            # Never treat a literal/escaped percent sign as a scale instruction.
            if re.fullmatch(r"(?:#,##)?0(?:\.[0#]+)?%", code):
                return "percent"
            if re.fullmatch(r"(?:#,##)?0(?:\.[0#]+)?(?:E[+-]0+)?|General", code, re.I):
                return "plain"
            return "review"
        if i in (9, 10):
            return "percent"
        if i in (0, 1, 2, 3, 4, 11, 12, 13, 37, 38, 39, 40, 48):
            return "plain"
        return "review"
    parent = [_positive(x.get("numFmtId", "0"), 0, 65535)
              for x in root.findall(s+"cellStyleXfs/"+s+"xf")]
    ans = []
    for x in root.findall(s+"cellXfs/"+s+"xf"):
        p = _positive(x.get("xfId", "0"), 0, 65535)
        base = parent[p] if p < len(parent) else (0 if p == 0 else None)
        fmt = x.get("numFmtId")
        i = _positive(fmt, 0, 65535) if fmt is not None else base
        kind = category(i)
        if i is None or (base != i and (x.get("applyNumberFormat") in ("0", "false")
                or (base not in (0, None) and x.get("applyNumberFormat") not in ("1","true")))):
            kind = "review"
        ans.append((kind, i))
    return ans or [("plain", 0)]


def _xlsx(src, z):
    book = _xml(z, "xl/workbook.xml")
    s = _namespace(book, "s", "workbook")
    rels = {}
    for rel in _xml(z, "xl/_rels/workbook.xml.rels"):
        rid = rel.get("Id")
        _check(rid and rid not in rels, "工作簿关系缺失或重复")
        if rel.get("TargetMode", "Internal") != "Internal":
            src.warn("工作簿含外部链接，未访问外部目标")
            continue
        rels[rid] = rel
    src["sheets"] = []
    formats = _formats(z)
    src.warn("按 XML 原值记录。数值格式另记，百分比原值是比例，日期序号、特殊样式和隐藏及合并区域需对照原件")
    src.warn("不执行公式，缓存可能过期。共享公式及数组公式需连同主单元格复核")
    strings = []
    def rich(n):
        # Do not append phonetic guides to the source string.
        return "".join(
            (part.text or "") if part.tag == s+"t" else part.findtext(s+"t", "")
            for part in n if part.tag in (s+"t", s+"r"))
    if "xl/sharedStrings.xml" in z.NameToInfo:
        pool = _xml(z, "xl/sharedStrings.xml")
        _namespace(pool, "s", "sst")
        strings = [rich(n) for n in pool.iter(s+"si")]
        del pool
    seen, targets = set(), set()
    for i, sheet in enumerate(book.findall(s+"sheets/"+s+"sheet"), 1):
        _check(i <= 1024, "工作表数量超过限制")
        title = sheet.get("name")
        _check(title and len(title) <= 255 and title.casefold() not in seen,
               "工作表名缺失、过长或重复")
        seen.add(title.casefold())
        rid = next((sheet.get("{"+ns+"}id") for ns in RELS if sheet.get("{"+ns+"}id")), None)
        _check(rid in rels, "未找到内部工作表关系")
        rel = rels[rid]
        ident = f"S{i:03d}"
        state = sheet.get("state", "visible")
        info = dict(id=ident, name=title, state=state)
        src["sheets"].append(info)
        if not rel.get("Type", "").endswith("/worksheet"):
            src.warn(f"{ident} 不是普通工作表，需另行核对")
            continue
        target = rel.get("Target", "")
        target = target[1:] if target.startswith("/") else "xl/" + target
        _check(re.fullmatch(r"xl/worksheets/[^/\\:]+\.xml", target), "非法工作表路径")
        _check(target not in targets, "工作表 XML 部件被重复引用")
        targets.add(target)
        ws = _xml(z, target)
        _namespace(ws, "s", "worksheet")
        info["merged"] = [n.get("ref") for n in ws.iter(s+"mergeCell")]
        columns = {}
        for col in ws.findall(s+"cols/"+s+"col"):
            if "style" not in col.attrib:
                continue
            low = _positive(col.get("min"))
            high = _positive(col.get("max"), low)
            for c in range(low, high+1):
                _check(c not in columns, "列范围存在重复样式，请核对工作表")
                columns[c] = col.get("style")
        # Mark non-anchor cells in merged ranges and all formula result ranges.
        # Sweep by row so a large merged blank area never expands to a cell matrix.
        active, events = {}, []
        refs = [(ref, "merged") for ref in info["merged"]]
        refs.extend((n.get("ref"), "formula_range") for n in ws.iter(s+"f")
                    if n.get("ref") and n.get("t") in ("array", "dataTable", "shared"))
        def bounds(address):
            m = re.fullmatch(r"\$?([A-Z]{1,3})\$?([1-9][0-9]{0,6})", address or "")
            _check(m, "工作表区域地址有误")
            col = 0
            for a in m[1]:
                col = col*26 + ord(a)-64
            _check(col <= 16384 and int(m[2]) <= 1048576, "工作表区域越界")
            return int(m[2]), col
        for j, (ref, kind) in enumerate(refs):
            pair = (ref or "").split(":")
            _check(len(pair) in (1, 2), "不支持多段工作表区域")
            top, left = bounds(pair[0])
            bottom, right = bounds(pair[-1])
            _check(top<=bottom and left<=right, "工作表区域倒置")
            events.extend([(top, j, (left, right, top, kind)), (bottom+1, j, None)])
        events.sort(reverse=True)
        last_row = scans = 0
        for row in ws.findall(s+"sheetData/"+s+"row"):
            number = _positive(row.get("r", str(last_row+1)), maximum=1_048_576)
            _check(number > last_row, "工作表行号异常")
            last_row = number
            while events and events[-1][0] <= number:
                _, j, region = events.pop()
                if region is None:
                    active.pop(j, None)
                else:
                    active[j] = region
            column = 0
            for cell in row.findall(s+"c"):
                address = cell.get("r")
                if address is None:
                    column += 1
                    x, letters = column, ""
                    while x:
                        x, rem = divmod(x-1, 26)
                        letters = chr(65+rem) + letters
                    address = letters + str(number)
                else:
                    m = re.fullmatch(r"([A-Z]{1,3})([1-9][0-9]{0,6})", address)
                    _check(m and int(m[2]) == number, "工作表地址与行不符")
                    prev, column = column, 0
                    for letter in m[1]:
                        column = column * 26 + ord(letter) - 64
                    _check(column > prev, "工作表列号异常")
                _check(column <= 16_384, "工作表列超限")
                loc = f"{ident}!{address}"
                kind = cell.get("t", "n")
                value = cell.findtext(s+"v")
                formula = cell.find(s+"f")
                extra = {}
                scans += len(active)
                _check(scans <= 20_000_000, "工作表合并或数组范围过多，请分表核对")
                for left, right, top, flag in active.values():
                    if left<=column<=right and (flag != "merged" or number != top or column != left):
                        extra[flag] = True
                if kind == "n":
                    style = cell.get("s", row.get("s", columns.get(column, "0")))
                    k = _positive(style, 0, 65535)
                    label, fmt = formats[k] if k < len(formats) else ("review", None)
                    extra.update(numeric_format=label, number_format_id=fmt)
                    if label == "review" and value:
                        src.warn("工作表含日期、未知或复杂数字格式。这类单元格不能直接作为设计输入")
                if formula is not None:
                    extra.update(formula=("="+formula.text) if formula.text else None,
                                 formula_type=formula.get("t", "normal"),
                                 shared_id=formula.get("si"), cached=value or None)
                    if not value:
                        src.warn(f"{loc} 公式缺少有效缓存，需回原件核算")
                if kind == "inlineStr":
                    inline = cell.find(s+"is")
                    value = "" if inline is None else rich(inline)
                elif kind == "s" and value:
                    value = strings[_positive(value, 0, len(strings)-1)]
                elif kind == "e":
                    src.warn(f"{loc} 单元格为错误值")
                src.add(loc, value or "", sheet=title, state=state, row=number,
                        col=column, group=f"{ident}!R{number}", cell_type=kind,
                        row_hidden=row.get("hidden") in ("1", "true"),
                        style=cell.get("s"), **extra)
        del ws
    _check(src["sheets"], "工作簿无工作表")


def _pdf_limits():
    """Restrict the disposable decoder only. The parent owns the wall timeout."""
    cap = 1024 * MIB
    if os.name == "nt":
        import ctypes as ct
        from ctypes import wintypes as wt
        class Basic(ct.Structure):
            _fields_ = [("per_process", ct.c_int64), ("per_job", ct.c_int64),
                        ("flags", wt.DWORD), ("min", ct.c_size_t), ("max", ct.c_size_t),
                        ("count", wt.DWORD), ("mask", ct.c_size_t),
                        ("priority", wt.DWORD), ("schedule", wt.DWORD)]
        class Extended(ct.Structure):
            _fields_ = [("basic", Basic), ("io", ct.c_uint64 * 6),
                        ("process", ct.c_size_t), ("job", ct.c_size_t),
                        ("peak_process", ct.c_size_t), ("peak_job", ct.c_size_t)]
        api = ct.WinDLL("kernel32", use_last_error=True)
        api.CreateJobObjectW.restype = wt.HANDLE
        handle = wt.HANDLE(api.CreateJobObjectW(None, None))
        limit = Extended()
        limit.basic.flags = 0x100  # JOB_OBJECT_LIMIT_PROCESS_MEMORY
        limit.process = cap
        if not (handle and api.SetInformationJobObject(handle, 9, ct.byref(limit), ct.sizeof(limit))
                and api.AssignProcessToJobObject(handle, wt.HANDLE(-1))):
            raise ValueError("无法为 PDF 解析器设置内存限制")
    elif sys.platform.startswith("linux"):
        import resource
        hard = resource.getrlimit(resource.RLIMIT_AS)[1]
        ceiling = cap if hard < 0 else min(cap, hard)
        resource.setrlimit(resource.RLIMIT_AS, (ceiling, ceiling))
    else:
        raise ValueError("当前系统不支持受限 PDF 解析，请改用已核对的文本转录件")


def _pdf_child():
    _pdf_limits()
    import logging
    logging.disable(logging.CRITICAL)
    try:
        from pypdf import PdfReader
    except ImportError:
        raise ValueError("当前 Python 缺少可用的 pypdf，PDF 未解析") from None
    raw = sys.stdin.buffer.read(MAX_PDF+1)
    _check(len(raw) <= MAX_PDF and raw.startswith(b"%PDF-"), "PDF 文件头或长度异常")
    reader = PdfReader(io.BytesIO(raw), strict=True)
    _check(not reader.is_encrypted, "加密 PDF 不支持")
    _check(0 < len(reader.pages) <= MAX_PAGES, "PDF 页数超限或为空")
    chars = 0
    for page in reader.pages:
        text = page.extract_text() or ""
        chars += len(text)
        _check(chars <= MAX_CHARS and len(text) <= 1_000_000, "PDF 页文本或累计文本过长")
        sys.stdout.buffer.write(json.dumps(text, ensure_ascii=False).encode("utf8") + b"\n")


def _pdf(src, data):
    try:
        p = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).absolute()),
                            "--pdf-worker"], input=data, capture_output=True,
                           timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        raise ValueError("PDF 解析超时，请按页分卷") from None
    if p.returncode:
        reason = p.stderr[:500].decode("utf8", "replace").strip()
        raise ValueError("PDF 解析中止，请核对依赖、文件结构或资源限制 " + reason)
    src.warn("PDF 按物理页编号。图件、分栏、表格顺序及字符映射需逐页核对，未做 OCR")
    for i, line in enumerate(p.stdout.splitlines(), 1):
        text = json.loads(line)
        loc = f"PAGE{i:03d}"
        sparse = len(re.sub(r"[\W_]", "", text)) < 12 or "\ufffd" in text
        if sparse:
            src.warn(f"{loc} 文本缺失、过少或异常，请核图，扫描件需 OCR 并校对")
        src.add(loc, text, page=i, check_ocr=sparse)


def read_source(path: Path) -> dict:
    """Read a single file into a JSON-compatible object. Never modify the input."""
    path = _local(path)
    kind = path.suffix.lower().lstrip(".")
    limit = {"pdf": MAX_PDF, "txt": MAX_TEXT, "csv": MAX_TEXT, "tsv": MAX_TEXT}.get(kind, MAX_BYTES)
    data = _load(path, limit)
    src = _Source(path, data)
    if kind in ("csv", "tsv", "txt"):
        _text(src, data)
    elif kind in ("docx", "xlsx"):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            _zip_guard(archive)
            (_word if kind == "docx" else _xlsx)(src, archive)
    elif kind == "pdf":
        _pdf(src, data)
    else:
        src["manifest_only"] = True
        src.warn("仅登记文件清单和哈希，未解析图层、几何或二进制正文")
    if not src.get("manifest_only") and not any(r["text"].strip() for r in src["records"]):
        src.warn("没有抽取到非空正文，请核实原始格式和内容，扫描件需 OCR 并校对")
    return dict(src)

_TERMS = {
    "矿界": r"矿区范围|矿业权|矿权|矿界|矿区拐点|边界|拐点|采矿许可证|矿区面积|开采范围|禁采|压覆",
    "坐标与标高": r"坐标|经度|纬度|标高|高程|海拔|高差|基准|中央子午线|投影|带号|高斯|CGCS|西安80|北京54|黄海|开采深度|^[XYZNＥＮ]$",
    "矿种及用途": r"矿种|矿石类型|主矿产|共生|伴生|用途|矿体|石灰岩|灰岩|砂岩|白云岩|玄武岩|花岗岩|[铁铜金锌铅磷铝锰煤]矿|煤层",
    "资源与储量": r"资源量|储量|保有|累计查明|探明|控制[的级类]?资源|推断|预测资源|可信|证实|可采|动用|损失量|矿石量|(?<!\d)(?:111|121|122|331|332|333|334)[aAbB]?(?!\d)",
    "单位": r"[万亿千百]?(?:吨|立方米|平方米|公顷|千克|公斤|千米|公里)|(?<![a-z])(?:kg|g|t|km|mm|cm|m|kt|mt|ha)(?:\^?[23²³])?(?![a-z])|[％%‰°]|(?:\d|单位|万)\s*米|单位",
    "密度与品位": r"密度|体重|容重|比重|品位|含量|质量分数|有害组分|工业指标|边界品位|CaO|MgO|SiO2|Fe2O3|TFe|Al2O3",
    "生产规模": r"生产规模|生产能力|产能|年产|开采规模|服务年限|年工作日|开采能力|建设规模|[吨t方]\s*/\s*[a年]",
    "水文地质": r"水文地质|地下水|地表水|涌水|充水|含水层|隔水|水位|降水|暴雨|洪水|径流|排水|汇水|侵蚀基准面",
    "工程地质": r"工程地质|围岩|边坡|节理|构造|裂隙|断层|岩溶|岩体|稳定性|抗压|内摩擦角|黏聚力|粘聚力|剥采比|剥离|倾角|产状",
    "环境地质": r"环境地质|地质灾害|崩塌|滑坡|泥石流|沉陷|塌陷|污染|保护区|生态|红线|复垦|水土保持|居民|敏感点",
    "版本与依据": r"截至|截止|基准日|评审|备案|批复|变更|修编|核实|调整|更正|有效期|原报告|现报告|不一致|差异",
}
_PATTERNS = {k: re.compile(v, re.I) for k, v in _TERMS.items()}


def _clues(sources):
    index = {k: [] for k in _TERMS}
    for src in sources:
        for record in src["records"]:
            value = record["text"]
            if not value.strip():
                continue
            normal = unicodedata.normalize("NFKC", value).strip()
            hits = {key: match.start() for key, pattern in _PATTERNS.items()
                    if (match := pattern.search(normal))}
            if not hits:
                continue
            record["topics"] = list(hits)
            for key in hits:
                index[key].append((src["name"], record["loc"]))
    return index


def _issues(sources, index):
    issues = [{
        "status": "待核对",
        "topic": key,
        "count": len(refs),
        "examples": [dict(name=name, loc=loc) for name, loc in refs[:24]],
        "review": ("关键词无命中，请查附表、图件和缺失材料" if not refs
                   else "多处命中，请核对版本、矿体、范围、基准日、分类和单位后判定差异" if len(refs) > 1
                   else "请回原件核对口径、条件和审批依据"),
    } for key, refs in index.items()]
    for source in sources:
        for warning in source["warnings"]:
            issues.append({"status": "待核对", "name": source["name"], "sha256": source["sha256"],
                           "review": warning})
    return issues


def _safe_cell(value):
    # Guard all source-controlled excerpts and filenames against spreadsheet execution.
    return "'" + re.sub(r"[\x00-\x1f]", " ", value)


def _write_csv(path, sources):
    with path.open("x", newline="", encoding="utf-8-sig") as f:
        out = csv.writer(f, quoting=csv.QUOTE_ALL)
        out.writerow(["文件", "SHA256", "定位", "工作表", "同行定位", "候选主题", "摘录（最多240字）", "状态"])
        for src in sources:
            for rec in src["records"]:
                if "topics" not in rec:
                    continue
                text = rec["text"]
                if len(text) > 240:
                    offsets = [m.start() for key in rec["topics"]
                               if (m := _PATTERNS[key].search(text))]
                    start = max(0, min(offsets, default=0) - 55)
                    text = ("…" if start else "") + text[start:start+238] + (
                        "…" if len(text) > start+238 else "")
                out.writerow([_safe_cell(src["name"]), src["sha256"], rec["loc"],
                              _safe_cell(rec["sheet"]) if "sheet" in rec else "",
                              rec.get("group", ""), "、".join(rec["topics"]), _safe_cell(text),
                              "待原件核对"])


def build(paths: list[Path], out: Path) -> dict:
    """Validate all inputs before exclusively creating a new results directory."""
    paths = list(paths)
    _check(0 < len(paths) <= 64, "请提供 1 至 64 份原件")
    out = _local(out)
    _check(not out.exists() and out.parent.is_dir(), "需指定已有父目录下全新的输出目录")
    sources, names, digests = [], set(), set()
    size = count = chars = 0
    for path in paths:
        src = read_source(Path(path))
        key = unicodedata.normalize("NFC", src["name"]).casefold()
        _check(key not in names and src["sha256"] not in digests, "同名或内容重复 " + src["name"])
        names.add(key)
        digests.add(src["sha256"])
        size += src["size"]
        count += len(src["records"])
        chars += sum(len(item["text"]) + len(item.get("deleted_text", ""))
                     + len(item.get("formula") or "") for item in src["records"])
        _check(size <= 512*MIB and count <= 400_000 and chars <= 32_000_000,
               "输入批次超限，请按来源分批")
        sources.append(src)
    index = _clues(sources)
    result = {"schema": "report-source/1", "sources": sources,
              "status": "仅供溯源，候选线索均待核对",
              "topic_counts": {k: len(v) for k, v in index.items()}}
    issues = _issues(sources, index)
    out.mkdir()
    # Write the authoritative manifest last. Treat a partial directory as failed.
    _write_csv(out/"线索清单.csv", sources)
    for name, data in [("未决问题.json", issues), ("sources.json", result)]:
        with (out/name).open("x", encoding="utf8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.write("\n")
    return result


def main():
    parser = argparse.ArgumentParser(description="地质报告本地来源与待复核线索索引")
    parser.add_argument("paths", nargs="+", type=Path, help="原始文件路径，目录不递归")
    parser.add_argument("--out", required=True, type=Path, help="全新输出目录")
    args = parser.parse_args()
    try:
        result = build(args.paths, args.out)
    except (OSError, ValueError, csv.Error, zipfile.BadZipFile, ET.ParseError,
            LookupError, RuntimeError, OverflowError) as exc:
        parser.exit(2, f"提取失败，输出不可用于下游。{exc}\n")
    print(json.dumps({"sources": len(result["sources"]),
                      "records": sum(len(s["records"]) for s in result["sources"]),
                      "topics": result["topic_counts"], "out": str(args.out)}, ensure_ascii=False))


if __name__ == "__main__":
    if sys.argv[1:] == ["--pdf-worker"]:
        try:
            _pdf_child()
        except Exception as exc:
            description = str(exc) if type(exc) is ValueError else type(exc).__name__
            sys.stderr.buffer.write(description[:200].encode("utf8", "replace"))
            sys.exit(2)
    else:
        main()

