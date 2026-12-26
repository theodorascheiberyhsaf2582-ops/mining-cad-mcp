"""Conservatively restore packed points and line closure flags only. Never process mesh readbacks."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
import os
from pathlib import Path

import bundle_dxf as b

# Same search radius as bundle_dxf.restore. It never establishes acceptance on its own.
SEARCH = 1e-9


def _check_codes(path):
    """Reject records that a geometry-only reader could otherwise silently normalize."""
    allowed = {
        "POINT": {10, 20, 30},
        "LINE": {10, 20, 30, 11, 21, 31},
        "LWPOLYLINE": {10, 20, 38, 43, 70, 90},
        "POLYLINE": {10, 20, 30, 66, 70},
        "VERTEX": {10, 20, 30, 70},
        "SEQEND": set(),
    }
    common = {5, 6, 8, 62, 100, 330}
    parent = None
    sizes = {}
    for kind, record in b._reader._records(path):
        if kind not in allowed:
            raise ValueError(f"点线回读出现不支持的图元 {kind}")
        counts = Counter(k for k, v in record)
        repeated = {100, 10, 20} if kind == "LWPOLYLINE" else {100}
        if any(k not in common | allowed[kind] or (n > 1 and k not in repeated)
               for k, n in counts.items()):
            raise ValueError(f"{kind} 存在不支持或重复的组码")
        f = dict(record)
        name = f[8]
        if not name or name != name.strip() or name != b._reader._text(name):
            raise ValueError("需明确的原拼图层名")
        flags = int(f.get(70, 0))
        if kind in ("VERTEX", "SEQEND"):
            if name != parent:
                raise ValueError("子记录层名不符")
            if kind == "VERTEX":
                if flags != 32:
                    raise ValueError("仅接受三维折线顶点")
                sizes[name][-1] += 1
            else:
                parent = None
            continue
        if parent is not None:
            raise ValueError("POLYLINE 未结束")
        size = None
        if kind == "POLYLINE":
            if flags not in (8, 9) or int(f[66]) != 1 or any(float(f.get(c, 0)) for c in (10, 20, 30)):
                raise ValueError("仅接受三维点线回读，不接受网格")
            parent, size = name, 0
        elif kind == "LWPOLYLINE":
            if flags not in (0, 1) or float(f.get(43, 0)) != 0 or int(f[90]) != counts[10]:
                raise ValueError("只接受零宽直段轻量折线")
            size = counts[10]
        sizes.setdefault(name, []).append(size)
    groups, _ = b._read(path)
    for name, entries in groups.items():
        for size, e in zip(sizes[name], entries, strict=True):
            if size is not None and len(e.nodes) != size:
                raise ValueError(f"{name} 已有闭合位且含额外末点")
    return groups


def _coordinates(src, dst, allow_16g):
    changed = 0
    largest = 0.
    for p, q in zip(src, dst, strict=True):
        for x, y in zip(p, q, strict=True):
            if x == y:
                continue
            error = abs(x - y)
            if not allow_16g or error > SEARCH or float(format(x, ".16g")) != y:
                raise ValueError(f"坐标变动 {x!r} -> {y!r}")
            largest = max(largest, error)
            changed += 1
    return changed, largest


def _match_layer(name, original, actual, allow_16g):
    """Require degree one on both sides, including reversed and cyclic competitors."""
    if len(original) != len(actual):
        raise ValueError(f"{name} 点线数不符")
    used = set()
    ordinals = Counter()
    for index, src in enumerate(original, 1):
        ordinals[src.kind] += 1
        where = f"{name} {src.kind} #{ordinals[src.kind]}"
        if len(set(src.nodes)) != len(src.nodes):
            raise ValueError(f"{where} 原件顶点重复")
        hits = [(i, result) for i, dst in enumerate(actual)
                if (result := b._compare(src, dst, SEARCH)) is not None]
        if len(hits) != 1 or hits[0][0] in used:
            raise ValueError(f"{where} 同层候选数 {len(hits)} 或候选已用，无法一一对应")
        j, (_, _, issues) = hits[0]
        used.add(j)
        raw = actual[j]
        fixed = raw
        if issues:
            reason = b._line_status(src, raw, issues)
            if reason != "lost_flag_exact_endpoint":
                raise ValueError(f"{where} 拒绝 {reason}")
            fixed = raw._replace(nodes=raw.nodes[:-1], closed=True)
        if len(set(fixed.nodes)) != len(fixed.nodes) or fixed.closed != src.closed:
            raise ValueError(f"{where} 回读顶点重复或闭合错误")
        try:
            changed, err = _coordinates(src.nodes, fixed.nodes, allow_16g)
        except ValueError as exc:
            raise ValueError(f"{where} {exc}") from exc
        yield fixed, dict(packed=name, kind=src.kind, kind_no=ordinals[src.kind],
                          packed_no=index, returned_no=j + 1, candidates=1,
                          original_closed=int(src.closed), before_closed=int(raw.closed),
                          after_closed=int(fixed.closed), removed_endpoint=int(bool(issues)),
                          before_nodes=len(raw.nodes), after_nodes=len(fixed.nodes),
                          first_xyz=str(raw.nodes[0]), last_xyz=str(raw.nodes[-1]),
                          changed_components=changed, max_error=err)


class _Candidate(bytes):
    """Pass in-memory bytes to the existing DXF reader before creating any output."""
    def open(self, mode):
        if mode != "rb":
            raise ValueError(mode)
        return BytesIO(self)

    def __str__(self):
        return "candidate.dxf"


def restore_lines(target, manifest, readback, *, source_root=None, allow_16g=False):
    target = Path(target).absolute()
    audit, detail = target.with_suffix(".json"), target.with_suffix(".csv")
    if target.suffix.lower() != ".dxf" or Path(manifest).suffix.lower() != ".json":
        raise ValueError("指定全新 DXF、原 JSON 清单、纯点线回读 DXF")
    if any(os.path.lexists(p) for p in (target, audit, detail)):
        raise FileExistsError("DXF、同名 JSON 或 CSV 已存在")
    manifest = Path(manifest).resolve(strict=True)
    readback = Path(readback).resolve(strict=True)
    pack = manifest.with_suffix(".dxf")
    if readback.suffix.lower() != ".dxf":
        raise ValueError("回读须为 DXF")
    hashes = {p: b._digest(p) for p in (manifest, pack, readback)}
    doc, _, paths = b._verified_sources(manifest, source_root)
    if hashes[pack] != doc["sha256"] or doc["gap"] <= 2 * SEARCH:
        raise ValueError("拼图摘要不符或分隔距离不足")
    packed, _ = b._read(pack)
    expected = {k: [e for e in seq if e.kind != "faces"] for k, seq in packed.items()}
    expected = {k: seq for k, seq in expected.items() if seq}
    actual = _check_codes(readback)
    if expected.keys() != actual.keys():
        raise ValueError(f"点线层集合不符 {sorted(expected.keys() ^ actual.keys())[:5]}")
    rows, recovered = [], {}
    for item in doc["items"]:
        for layer in item["layers"]:
            name = layer["packed"]
            if name not in expected:
                continue
            recovered[name] = []
            for e, row in _match_layer(name, expected[name], actual[name], allow_16g):
                recovered[name].append(e)
                rows.append(dict(item=item["id"], **row))
    restored = sum(r["removed_endpoint"] for r in rows)
    if not restored:
        raise ValueError("无可恢复闭线")
    data = b._encode(recovered, {k: [] for k in recovered})
    if _check_codes(_Candidate(data)) != recovered:
        raise ValueError("候选 DXF 严格复读失败")
    table = StringIO(newline="")
    writer = csv.DictWriter(table, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    csv_bytes = table.getvalue().encode("utf-8-sig")
    sources = [dict(id=item["id"], path=str(p), sha256=item["sha256"])
               for item, p in zip(doc["items"], paths, strict=True)]
    result = dict(schema="3dmine-restore-lines/1", scope="packed_points_lines_only",
                  mesh_checked=False, output=target.name, sha256=sha256(data).hexdigest(),
                  manifest=str(manifest), manifest_sha256=hashes[manifest], packed_sha256=hashes[pack],
                  readback=str(readback), readback_sha256=hashes[readback],
                  detail=detail.name, detail_sha256=sha256(csv_bytes).hexdigest(),
                  layers=len(recovered), restored=restored, search_tol=SEARCH,
                  allow_16g=allow_16g, rounded_entities=sum(r["changed_components"] > 0 for r in rows),
                  rounded_components=sum(r["changed_components"] for r in rows),
                  max_error=max(r["max_error"] for r in rows), omitted_texts=doc["omitted_texts"],
                  before=b._summary(b._flat(actual)), after=b._summary(b._flat(recovered)),
                  sources=sources)
    if (any(b._digest(p) != h for p, h in hashes.items()) or
            any(b._digest(Path(s["path"])) != s["sha256"] for s in sources)):
        raise ValueError("核验期间源件、拼图、清单或回读发生变化")
    for path, payload in ((target, data), (detail, csv_bytes)):
        with path.open("xb") as stream:
            stream.write(payload)
    if b._digest(target) != result["sha256"] or b._digest(detail) != result["detail_sha256"]:
        raise ValueError("输出校验失败，勿使用")
    b._save(audit, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target")
    parser.add_argument("manifest")
    parser.add_argument("readback")
    parser.add_argument("--source-root", help="重定位至原件共同父目录")
    parser.add_argument("--allow-16g", action="store_true",
                        help="额外允许原值 .16g 的精确浮点结果，误差最多 1e-9，仍保留回读值")
    try:
        result = restore_lines(**vars(parser.parse_args()))
    except (OSError, ValueError, KeyError, TypeError, OverflowError) as exc:
        parser.error(str(exc))
    print(json.dumps({k: v for k, v in result.items() if k != "sources"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
