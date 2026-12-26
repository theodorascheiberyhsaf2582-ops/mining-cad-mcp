"""Strict readers for a subset of text formats from the local HintCAD examples.

Inputs are data only. In particular, references in PRJ/CTR are never resolved.
"""
from __future__ import annotations

import hashlib
import math
import os
from pathlib import Path
import re
import stat

HEADERS = {
    "dmx": "HINTCAD5.83_DMX_SHUJU", "sta": "HINTCAD5.84_STA_SHUJU",
    "zdm": "HINTCAD5.83_ZDM_SHUJU", "hdm": "HINTCAD5.83_HDM_SHUJU",
    "3dr": "HINTCAD5.83_HDM_SHUJU", "prj": "HINTCAD6.00_PRJ_SHUJU",
    "jd": "HINTCAD5.83_PM_SHUJU_JD", "pm": "HINTCAD5.83_PM_SHUJU_PM",
    "wid": "HINTCAD6.00_WID_SHUJU", "sup": "HINTCAD5.83_SUP_SHUJU",
    "ctr": "HINTCAD5.83_CTR_SHUJU", "lj": "HINTCAD5.83_LJ_SHUJU",
    "tf": "HINTCAD5.86_TF_SHUJU",
}
EXTENSIONS = frozenset((*HEADERS, "jdw", "jdx"))
MAX_BYTES = 16 * 1024 * 1024
_NUM = r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)"
_STATION = re.compile(fr"([A-Za-z]?)({_NUM})")


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def checked_path(path: Path, *, new=False) -> Path:
    """Check each component without following links. No path from file contents."""
    path = Path(path)
    require(".." not in path.parts, "不接受上级路径")
    if os.name == "nt":
        require((not path.drive or (path.root and re.fullmatch(r"[A-Za-z]:", path.drive)))
                and (not path.root or path.drive), "只接受本地盘路径")
        for part in path.parts[int(bool(path.anchor)):]:
            require(not os.path.isreserved(part), "拒绝设备名、数据流或歧义路径")
    path = path.absolute()
    for component in (*reversed(path.parents), path):
        try:
            st = component.lstat()
        except FileNotFoundError:
            if new:
                break
            raise
        require(not stat.S_ISLNK(st.st_mode)
                and not (getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT),
                "路径中不允许链接或重解析点")
        if component != path:
            require(stat.S_ISDIR(st.st_mode), "上级路径须为普通目录")
        elif new:
            raise FileExistsError(f"输出路径已存在，请指定新目录 {path}")
    return path


def read_local(path: Path) -> bytes:
    path = checked_path(path)
    st = path.lstat()
    require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1, "仅接受普通单链接文件")
    require(0 < st.st_size <= MAX_BYTES, f"{path.name} 为空或超过 16 MiB")
    with path.open("rb") as stream:
        require(os.path.samestat(st, os.fstat(stream.fileno())), "读取期间路径发生变化")
        data = stream.read(MAX_BYTES + 1)
    require(len(data) == st.st_size, "读取期间文件大小发生变化")
    return data


def sha(data):
    return hashlib.sha256(data).hexdigest()


def number(value):
    if isinstance(value, str):
        require(len(value) <= 40 and re.fullmatch(_NUM + r"(?:[eE][+-]?[0-9]+)?", value),
                "应为十进制数")
    else:
        require(type(value) in (int, float), "数值类型错误")
        require(abs(value) <= 1e12, "数值超出处理范围")
    val = float(value)
    require(math.isfinite(val) and abs(val) <= 1e12, "存在非有限或超范围的数值")
    return val


def integer(s):
    require(isinstance(s, str) and re.fullmatch(r"[0-9]{1,10}", s), "需要非负整数")
    return int(s)


def station(token):
    m = _STATION.fullmatch(token)
    require(m and len(token) < 42, "不支持的桩号")
    return {"station": token, "prefix": m[1], "station_m": number(m[2])}


def _prj(lines, info, notices):
    section = ""
    refs, empty, breaks = [], 0, []
    for line in lines:
        if line.startswith("["):
            tag = re.fullmatch(r"\[([^\]]+)\][0-9]*", line)
            require(tag, "项目分节无效")
            section = tag[1]
            continue
        if section not in {"文件名", "断链"}:
            continue
        key, sep, val = line.partition("=")
        require(sep, "项目条目缺少等号")
        key, val = key.strip(), val.strip()
        if section == "断链":
            if val:
                before, _, after = val.partition("=")
                breaks.append({"key": key, "before_m": number(before.strip()), "after_m": number(after.strip())})
            continue
        if not val:
            empty += 1
            continue
        require(len(val) <= 1024 and len(key) <= 256, "项目引用过长")
        # This is a lexical classification only. Do not expand variables or stat the reference.
        name = re.sub(r"^\.[\\/]", "", val)
        plain = bool(re.fullmatch(r'[^\\/:*?"<>|%\x00-\x1f]+', name) and not name.endswith((".", " ")))
        ext = name.rpartition(".")[2].lower() if "." in name else ""
        refs.append({"key": key, "reference": val, "simple_name": plain,
                     "format": ext, "reader_supported": ext in EXTENSIONS, "accessed": False})
    require(refs or empty, "未找到项目的文件名分节条目")
    info.update(references=len(refs), empty_slots=empty, chain_breaks=len(breaks),
                breaks=breaks[:20], simple_names=sum(r["simple_name"] for r in refs))
    notices.append("只列文件名分节中非空引用。未展开或访问引用，未确认文件是否存在。")
    if breaks:
        notices.append("保留原断链数值，摘要最多展示前 20 条，未换算连续里程。")
    return refs


def _plan(ext, table, info, notices):
    head, data = table[0], table[1:]
    rows = []
    if ext == "jdw":
        require(len(head) == 1 and len(data) >= 2, "JDW 应有起桩及至少两个点")
        info["start_station_m"] = number(head[0])
        for row in data:
            require(len(row) in (6, 7), "JDW 字段数不符")
            n, e, radius, entry, exit_ = map(number, row[1:6])
            virtual = integer(row[6]) if len(row) == 7 else 0
            require(virtual != 1 and min(radius, entry, exit_) >= 0, "JDW 缓和段、半径或虚交值不符")
            rows.append(dict(label=row[0], north_m=n, east_m=e, radius_m=radius,
                             entry_m=entry, exit_m=exit_, virtual=virtual))
        info["order"] = "N,E"
    elif ext == "jdx":
        require(len(head) == 6 and integer(head[0]) == len(data), "JDX 数量不符")
        info.update(start_station_m=number(head[1]), north_m=number(head[2]), east_m=number(head[3]),
                    raw_parameters=list(map(number, head[4:])))
        for row in data:
            require(len(row) == 6, "JDX 字段数不符")
            rows.append({"label": row[0], "raw_values": list(map(number, row[1:]))})
        notices.append("JDX 保留原数列，未转换角度或还原坐标。")
    elif ext == "jd":
        require(len(head) == 2 and len(data) == integer(head[0]) * 13, "JD 交点计数或记录长度不符")
        info["start_station_m"] = number(head[1])
        for i in range(0, len(data), 13):
            block = data[i:i+13]
            require(list(map(len, block)) == [5, 12, 10, 1] + [7, 8, 4] * 3, "JD 分组不符")
            a = block[0]
            for line in block[1:]:
                for field in line:
                    number(field)
            rows.append({"label": a[1], "north_m": number(a[3]), "east_m": number(a[4]),
                         "codes": [number(a[0]), number(a[2])],
                         "parameters": list(map(number, block[1])), "chainage_fields": list(map(number, block[2]))})
        notices.append("JD 仅校核常见交点块结构，未解算复合曲线。")
    else:
        require(len(head) == 4 and len(data) == integer(head[0]) * 3 + 2
                and len(data[0]) == len(data[-1]) == 6, "PM 线元数量或首尾记录不符")
        info.update(start_station_m=number(data[0][1]), north_m=number(data[0][4]), east_m=number(data[0][5]))
        for cell in data[0] + data[-1]:
            number(cell)
        for i in range(1, len(data)-1, 3):
            a, b, c = data[i:i+3]
            require([len(a), len(b), len(c)] == [7, 8, 4], "PM 线元分组不符")
            rows.append({"parameters": list(map(number, a)), "coordinates": list(map(number, b)),
                         "start_m": number(c[0]), "end_m": number(c[1]),
                         "angles": list(map(number, c[2:]))})
        notices.append("PM 保留线元原值，未解算线形或断链。")
    return rows


def _sections(ext, table, info, notices):
    require(len(table) % 3 == 0, "断面应由桩号、左侧、右侧三行组成")
    rows, nonpositive = [], 0
    for i in range(0, len(table), 3):
        head, left, right = table[i:i+3]
        require(len(head) == 1, "断面桩号行错误")
        row = station(head[0])
        for key, line in [("left", left), ("right", right)]:
            count = integer(line[0])
            require(len(line) == 1 + count * 2, "断面点数与坐标组数不符")
            pairs = [[number(x), number(y)] for x, y in zip(line[1::2], line[2::2])]
            nonpositive += sum(x <= 0 for x, _ in pairs)
            row[key] = pairs
        rows.append(row)
    if ext == "hdm":
        info["pairs"] = "从中桩向外逐点的平距和高差，单位米"
        if nonpositive:
            notices.append(f"含 {nonpositive} 组非正平距，保留原值供复核。")
    else:
        info["pairs"] = "原始成对数值"
        notices.append("3DR 与 HDM 表头相同，按 3DR 保留原始数对，不能按地面增量累加。")
    return rows

def _tables(ext, table, info, notices):
    if ext == "zdm":
        count = table.pop(0)
        require(len(count) == 1 and len(table) == integer(count[0]), "ZDM 变坡点数不符")
    if ext == "tf":
        labels = re.findall(r"\[([^\]]+)\]", " ".join(table.pop(0)))
        require(len(labels) == 62, "仅支持 62 列的 TF 表头")
        info["fields"] = labels
    if ext == "ctr":
        blocks, rows = [], []
        for line in table:
            if len(line) == 1 and re.fullmatch(r"[\w-]+\.DAT", line[0], re.I):
                blocks.append(line[0])
            else:
                require(blocks, "CTR 缺少 DAT 段")
                rows.append({"block": blocks[-1], **station(line[0]), "fields": line[1:]})
        info.update(blocks=len(blocks))
        notices.append("仅按 CTR 数据块分组，未解释结构物参数。")
        return rows
    columns = {"sta": 2, "dmx": 2, "zdm": 5, "sup": 7, "wid": 7, "lj": 20, "tf": 62}
    rows, side, groups, disorder = [], None, [], 0
    for line in table:
        if ext == "wid" and line in (["[LEFT]"], ["[RIGHT]"]):
            side = line[0][1:-1]
            groups.append(side)
            continue
        require(len(line) == columns[ext], f"{ext} 字段数不符")
        row = station(line[3] if ext == "sup" else line[0])
        if ext == "sta":
            row["index"] = integer(line[1])
            disorder += row["index"] != len(rows) + 1
        elif ext == "dmx":
            row["ground_z_m"] = number(line[1])
        elif ext == "zdm":
            station(line[3])
            row.update(design_z_m=number(line[1]), radius_m=number(line[2]),
                       extra_station=line[3], extra_value=number(line[4]))
        elif ext == "sup":
            row["values"] = list(map(number, line[:3] + line[4:]))
        else:
            row["values"] = list(map(number, line[1:]))
            if ext == "wid":
                require(side, "WID 缺少左右分组")
                row["side"] = side
        rows.append(row)
    if ext == "wid":
        require(groups == ["LEFT", "RIGHT"], "WID 缺少左右分组或顺序错误")
    if ext == "sta" and disorder:
        notices.append(f"{disorder} 条序号与行序不符，保留原序号。")
    if ext in ("wid", "sup", "lj", "tf"):
        notices.append("仅校核分组、列数和数值，未换算特殊标记值或复算工程量。")
    return rows


def parse(ext, data):
    require(ext in EXTENSIONS, "不支持该纬地数据格式")
    require(0 < len(data) <= MAX_BYTES and max(data.count(b"\n"),data.count(b"\r")) <= 200000,
            "文件为空或超过处理上限")
    try:
        raw, encoding = data.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        raw, encoding = data.decode("gb18030"), "gb18030"
    require(not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", raw), "拒绝二进制或控制字符")
    lines = [s.strip() for s in raw.replace("\r","\n").split("\n") if s.strip()]
    require(lines and max(map(len, lines)) <= 32768, "无记录或行过长")
    header = lines.pop(0) if ext in HEADERS else None
    require(header == HEADERS.get(ext) and lines, "表头、扩展名或版本不符，或无数据")
    info, notices = {}, []
    if ext == "prj":
        rows = _prj(lines, info, notices)
    else:
        require(sum(len(line.split()) for line in lines) <= 1000000, "字段过多，请按路段处理")
        table = [line.split() for line in lines]
        if ext in {"jdw", "jdx", "jd", "pm"}:
            rows = _plan(ext, table, info, notices)
        elif ext in {"hdm", "3dr"}:
            rows = _sections(ext, table, info, notices)
        else:
            rows = _tables(ext, table, info, notices)
        require(rows or ext == "ctr", "未找到数据行")
    if rows and "station" in rows[0]:
        prefixes = sorted({r["prefix"] for r in rows})
        info.update(first_station=rows[0]["station"], last_station=rows[-1]["station"], prefixes=prefixes)
        if any(prefixes):
            notices.append("桩号前缀已保留，未作断链换算。")
        if ext not in ("wid", "ctr"):
            conflicts = sum(a["prefix"] == b["prefix"] and a["station_m"] >= b["station_m"]
                            for a, b in zip(rows, rows[1:]))
            info["non_increasing"] = conflicts
            if conflicts:
                notices.append(f"同前缀出现 {conflicts} 处相邻桩号重复或递减。")
    return dict(ok=True, format=ext, header=header, encoding=encoding, sha256=sha(data), summary=info,
                rows=rows, total=len(rows), warnings=notices, native_verified=False, scope="file_only")


def inspect_file(path: Path, *, offset: int = 0, limit: int = 20) -> dict:
    """Read just one named local file, return a page of records without following references."""
    require(type(offset) is int and offset >= 0 and type(limit) is int and 1 <= limit <= 100,
            "offset 必须为非负整数，limit 为 1 到 100 的整数")
    path = Path(path)
    ext = path.suffix[1:].lower()
    require(ext in EXTENSIONS, "不支持该扩展名")
    result = parse(ext, read_local(path))
    rows = result["rows"][offset:offset + limit]
    # Limit a page of unusually dense cross sections without dropping an individual record.
    if ext in {"3dr", "hdm"}:
        pairs = 0
        for i, row in enumerate(rows):
            pairs += len(row["left"]) + len(row["right"])
            if i and pairs > 3000:
                rows = rows[:i]
                break
    end = offset + len(rows)
    result.update(offset=offset, limit=limit, rows=rows, next_offset=end if end < result["total"] else None)
    return result
