"""Assemble reversible, separated R12 geometry samples and audit DXF readbacks."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from itertools import product
import json
import math
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from typing import NamedTuple

# Use the previewer's DXF reader, but inspect the closure bit and fail on skipped entities.
_spec = spec_from_file_location("_bundle_reader", Path(__file__).with_name("view_dxf.py"))
_reader = module_from_spec(_spec)
_spec.loader.exec_module(_reader)


class Entity(NamedTuple):
    kind: str
    nodes: tuple
    closed: bool = False


def _read(path, skip_text=False, meshes=None):
    groups, omitted = {}, []
    records = iter(_reader._records(path))
    for entity_no,(kind, raw) in enumerate(records,1):
        fields = dict(raw)
        flags = int(fields.get(70, 0))
        mesh = None
        vertices = []
        if kind == "POLYLINE":
            if flags & (2|4|16|32) or (flags & 64 and flags != 64):
                raise ValueError(f"{path}: 不支持的 POLYLINE 标志 {flags}")
            for tag, item in records:
                if tag == "SEQEND":
                    break
                if tag != "VERTEX":
                    raise ValueError(f"{path}: POLYLINE 缺少 SEQEND")
                vertices.append(dict(item))
            else:
                raise ValueError(f"{path}: POLYLINE 意外截断")
            if flags & 64:
                nf = sum(71 in v for v in vertices)
                nv = len(vertices) - nf
                if int(fields.get(71, nv)) != nv or int(fields.get(72, nf)) != nf:
                    raise ValueError(f"{path}: POLYFACE 计数不符")
                referenced = set()
                for v in vertices:
                    if 71 not in v:
                        continue
                    idx = [abs(int(v.get(k, 0))) for k in range(71, 75)]
                    if idx[3] not in (0, idx[2]) or len(set(idx[:3])) != 3:
                        raise ValueError(f"{path}: 仅支持三角网")
                    referenced.update(idx[:3])
                if referenced != set(range(1, nv+1)):
                    raise ValueError(f"{path}: POLYFACE 孤立顶点或索引错误")
                mesh = (entity_no,nv,nf)
            elif not (flags & 8) and any(float(v.get(30,0)) for v in vertices):
                raise ValueError(f"{path}: 二维 POLYLINE 含独立顶点 Z，须先核对高程")
        if kind == "LWPOLYLINE" and (flags & ~129 or 30 in fields):
            raise ValueError(f"{path}: LWPOLYLINE 标志或 Z 编码不支持")
        try:
            name, key, values = _reader._entity(kind, raw, vertices)
        except (_reader._Skip, KeyError, OverflowError, ValueError) as exc:
            raise ValueError(f"{path}: 不支持或损坏的 {kind} ({exc})") from exc
        if key == "texts":
            if not skip_text:
                raise ValueError(f"{path}: 不转换 TEXT，明确接受省略时用 --skip-text")
            for point, value in values:
                omitted.append(dict(layer=name, xyz=list(point), text=value))
            continue
        if kind == "3DFACE" and len(values) != 1:
            raise ValueError(f"{path}: 不自动拆分四边面")
        for value in values:
            nodes = (value,) if key == "points" else tuple(value)
            closed = key == "lines" and kind != "LINE" and bool(flags & 1)
            if closed and nodes[0] == nodes[-1]:
                nodes = nodes[:-1]  # view_dxf supplies the final closing edge
            if key == "faces":
                a, b, c = nodes
                x, y, z = (u-v for u, v in zip(b, a))
                i, j, k = (u-v for u, v in zip(c, a))
                if x*j == y*i and x*k == z*i and y*k == z*j:
                    raise ValueError(f"{path}: 退化三角面 {name}")
            if closed and len(nodes) < 3:
                raise ValueError(f"{path}: 闭线顶点不足")
            groups.setdefault(name, []).append(Entity(key, nodes, closed))
            if meshes is not None:
                meshes.setdefault(name, []).append(mesh)
    if not groups:
        raise ValueError(f"{path}: 无可用几何")
    return groups, omitted


def _summary(entities):
    counts = dict(points=0, lines=0, closed=0, faces=0)
    for e in entities:
        counts[e.kind] += 1
        counts["closed"] += int(e.closed)
    return counts


def _bounds(entities):
    axes = list(zip(*(v for e in entities for v in e.nodes)))
    return [[fn(axis) for axis in axes] for fn in (min, max)]


def _digest(path):
    with path.open("rb") as f:
        return sha256(f.read()).hexdigest()


def _components(faces):
    """Partition by exact shared edges (a single common point is not a seam)."""
    parent = list(range(len(faces)))
    seen = {}

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, face in enumerate(faces):
        for a, b in zip(face.nodes, face.nodes[1:]+face.nodes[:1]):
            neighbor = seen.setdefault((min(a, b), max(a, b)), i)
            parent[root(i)] = root(neighbor)
    parts = defaultdict(list)
    for i in range(len(faces)):
        parts[root(i)].append(i)
    return list(parts.values())


def _move(e, offset):
    new = tuple(tuple(x+d for x, d in zip(p, offset)) for p in e.nodes)
    if any(not math.isfinite(x) or abs(x)>1e15 for p in new for x in p):
        raise ValueError("平移超出可读取坐标范围")
    if len(set(new)) != len(set(e.nodes)):
        raise ValueError("平移会使同一对象的顶点重合，请分批或保留原坐标")
    return e._replace(nodes=new)


def _mesh_info(faces, ids):
    nodes = dict.fromkeys(p for i in ids for p in faces[i].nodes)
    if max(len(nodes), len(ids)) > 32767:
        raise ValueError("连通网超过 R12 有符号短整数容量，需预先分网")
    edges = Counter((a, b) for i in ids for a, b in
                    zip(faces[i].nodes, faces[i].nodes[1:]+faces[i].nodes[:1]))
    pairs = {(min(a,b), max(a,b)) for a,b in edges}
    boundary = sum(edges[a,b]+edges[b,a] == 1 for a,b in pairs)
    bad = sum(edges[a,b]+edges[b,a] > 2 or max(edges[a,b],edges[b,a]) > 1 for a,b in pairs)
    info = dict(vertices=len(nodes), faces=len(ids), edges=len(pairs), boundary_edges=boundary,
                inconsistent_edges=bad, source_face_numbers=[i+1 for i in ids])
    if not boundary and not bad:
        base = next(iter(nodes))
        def det(triangle):
            (x,y,z),(u,v,w),(i,j,k) = [tuple(a-b for a,b in zip(p,base)) for p in triangle]
            return x*(v*k-w*j)+y*(w*i-u*k)+z*(u*j-v*i)
        info["signed_volume"] = math.fsum(det(faces[i].nodes) for i in ids)/6
    return info


def _encode(groups, parts):
    if len(groups) > 32766:
        raise ValueError("图层超出 R12 容量")
    lines = []
    def emit(*args):
        lines.extend(format(a, ".17g") if isinstance(a,float) else str(a) for a in args)
    def point(p):
        emit(10,p[0],20,p[1],30,p[2])
    emit(0,"SECTION",2,"HEADER",9,"$ACADVER",1,"AC1009",0,"ENDSEC",0,"SECTION",2,"TABLES")
    emit(0,"TABLE",2,"LTYPE",70,1,0,"LTYPE",2,"CONTINUOUS",70,0,3,"Solid line",
         72,65,73,0,40,0,0,"ENDTAB")
    names = list(dict.fromkeys(["0", *groups]))
    emit(0,"TABLE",2,"LAYER",70,len(names))
    for i, name in enumerate(names):
        emit(0,"LAYER",2,name,70,0,62,7 if i == 0 else 1+i%6,6,"CONTINUOUS")
    emit(0,"ENDTAB",0,"ENDSEC",0,"SECTION",2,"BLOCKS",0,"ENDSEC",0,"SECTION",2,"ENTITIES")
    for name, entities in groups.items():
        for e in entities:
            if e.kind == "points":
                emit(0,"POINT",8,name)
                point(e.nodes[0])
            elif e.kind == "lines":
                emit(0,"POLYLINE",8,name,66,1,70,8+int(e.closed),10,0,20,0,30,0)
                for p in e.nodes:
                    emit(0,"VERTEX",8,name,70,32)
                    point(p)
                emit(0,"SEQEND",8,name)
        faces = [e for e in entities if e.kind == "faces"]
        for ids in parts[name]:
            nodes = dict.fromkeys(p for i in ids for p in faces[i].nodes)
            emit(0,"POLYLINE",8,name,66,1,70,64,71,len(nodes),72,len(ids),10,0,20,0,30,0)
            for i,p in enumerate(nodes,1):
                nodes[p] = i
                emit(0,"VERTEX",8,name,70,192)
                point(p)
            for i in ids:
                a,b,c = (nodes[p] for p in faces[i].nodes)
                emit(0,"VERTEX",8,name,70,128,10,0,20,0,30,0,71,a,72,b,73,c)
            emit(0,"SEQEND",8,name)
    emit(0,"ENDSEC",0,"EOF")
    data = ("\r\n".join(lines)+"\r\n").encode("ascii")
    if len(data) > 16 * 1024**2:
        raise ValueError("超出 16 MiB 读回上限，请分批")
    return data


def _write(path, groups, parts):
    data = _encode(groups,parts)
    with path.open("xb") as f:
        f.write(data)


def _save(path, data):
    with Path(path).open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def _flat(groups):
    return [e for entries in groups.values() for e in entries]


def pack(target, sources, *, columns=None, gap=10., zero_z=False, skip_text=False,
         relative_sources=False):
    """Create TARGET.dxf and TARGET.json. Input order is the placement order."""
    target = Path(target).resolve()
    manifest = target.with_suffix(".json")
    if target.suffix.lower() != ".dxf":
        raise ValueError("输出须是 .dxf")
    if target.exists() or manifest.exists():
        raise FileExistsError("DXF 或清单已存在")
    groups,parts,items,columns = _assemble(sources, columns, gap, zero_z, skip_text)
    if relative_sources:
        for i in items:
            i["source"] = Path(os.path.relpath(i["source"],target.parent)).as_posix()
    _write(target,groups,parts)
    _verify_pack(target,groups,items)
    result = _manifest(target,groups,parts,items,columns,gap,zero_z)
    _save(manifest,result)
    return result


def _assemble(sources, columns, gap, zero_z, skip_text):
    sources = [Path(p).resolve(strict=True) for p in sources]
    count = len(sources)
    if not count or not math.isfinite(gap) or gap <= 0:
        raise ValueError("请提供至少一个源文件，间距须为正数")
    if columns is None:
        columns = math.ceil(math.sqrt(count))
    if type(columns) is not int or columns < 1:
        raise ValueError("列数须为正整数")
    columns = min(columns,count)
    batches, items = [], []
    widths = [0.] * columns
    heights = [0.] * math.ceil(count/columns)
    for i, source in enumerate(sources):
        digest = _digest(source)
        batch, omitted = _read(source, skip_text)
        if _digest(source) != digest:
            raise ValueError(f"{source}: 读取期间源文件变动")
        batches.append(batch)
        all_entities = _flat(batch)
        lo, hi = _bounds(all_entities)
        row, col = divmod(i,columns)
        widths[col] = max(widths[col],hi[0]-lo[0])
        heights[row] = max(heights[row],hi[1]-lo[1])
        items.append(dict(id=i+1, source=str(source), sha256=digest, row=row, column=col,
                          original_bounds=[lo,hi], counts=_summary(all_entities),
                          omitted_texts=omitted, layers=[]))
    groups, parts, used_names = {}, {}, set()
    for item,batch in zip(items,batches):
        lo = item["original_bounds"][0]
        col, row = item["column"],item["row"]
        dx = sum(widths[:col])+col*gap-lo[0] if count > 1 else 0.
        dy = sum(heights[:row])+row*gap-lo[1] if count > 1 else 0.
        offset = [dx,dy,-lo[2] if zero_z else 0.]
        item["offset"] = offset
        item["inverse_offset"] = [-d for d in offset]
        item["max_inverse_error"] = 0.
        for j,(source_name,entities) in enumerate(batch.items(),1):
            if count == 1 and re.fullmatch(r"[0-9a-zA-Z_]{1,31}",source_name):
                name = source_name
            else:
                suffix = re.sub("[^a-zA-Z0-9_]+","_",source_name)
                name = ("B%04d_%03d_%s" % (item["id"],j,suffix))[:31]
            if name.casefold() in used_names:
                raise ValueError(f"R12 层名冲突 {name}")
            used_names.add(name.casefold())
            faces = [e for e in entities if e.kind == "faces"]
            ids = parts[name] = _components(faces)
            meshes = [_mesh_info(faces,part) for part in ids]
            entries = [e for e in entities if e.kind != "faces"] + [faces[i] for p in ids for i in p]
            moved = groups[name] = [_move(e,offset) for e in entries]
            for p,mesh in zip(ids,meshes):
                vertices = {v for i in p for v in _move(faces[i],offset).nodes}
                if len(vertices)!=mesh["vertices"]:
                    raise ValueError(f"{source_name} 网格顶点平移后重合，请分批或保留原坐标")
            err = max(abs((b-d)-a) for e,f in zip(entries,moved) for p,q in zip(e.nodes,f.nodes)
                      for a,b,d in zip(p,q,offset))
            item["max_inverse_error"] = max(item["max_inverse_error"],err)
            item["layers"].append(dict(original=source_name, packed=name,
                                       counts=_summary(entries), meshes=meshes))
            # _write uses positions in the component-ordered sequence.
            start = 0
            parts[name] = []
            for p in ids:
                parts[name].append(range(start,start+len(p)))
                start += len(p)
        item["bounds"] = _bounds(e for L in item["layers"] for e in groups[L["packed"]])
    return groups,parts,items,columns


def _verify_pack(target,groups,items):
    audit = {}
    actual, _ = _read(target,meshes=audit)
    if actual != groups:
        raise ValueError("拼图复读与平移后的几何或次序不一致，请勿导入")
    for item in items:
        for layer in item["layers"]:
            seen = dict.fromkeys(m for m in audit[layer["packed"]] if m is not None)
            expect = [(m['vertices'],m['faces']) for m in layer["meshes"]]
            if [m[1:] for m in seen]!=expect:
                raise ValueError("拼图复读共享顶点或分网数不一致，请勿导入")


def _manifest(target,groups,parts,items,columns,gap,zero_z):
    return dict(schema="3dmine-bundle/1", dxf=target.name, sha256=_digest(target),
                  columns=columns, gap=gap, zero_z=zero_z, counts=_summary(_flat(groups)),
                  layers=len(groups), meshes=sum(map(len,parts.values())),
                  omitted_texts=sum(len(i["omitted_texts"]) for i in items),
                  packed_geometry_verified=True, items=items)


def _distance(a,b):
    return max(abs(x-y) for x,y in zip(a,b))


def _compare(a,b,tol):
    """Compare directed geometry. Return diagnostics for otherwise equal shapes."""
    if a.kind != b.kind:
        return None
    src, dst = a.nodes, b.nodes
    flags = []
    cyclic = a.kind == "faces" or a.closed
    if a.closed != b.closed:
        ring = dst if a.closed else src
        repeated = _distance(ring[0],ring[-1]) <= tol
        if repeated:
            if a.closed:
                dst = dst[:-1]
            else:
                src = src[:-1]
        cyclic = True
        flags.append("closure_bit_changed" if repeated else "closing_edge_changed")
    if len(src) != len(dst):
        return None
    best = None
    for reverse in (False, True):
        if reverse and a.kind == "points":
            break
        seq = dst[::-1] if reverse else dst
        for start in range(len(seq) if cyclic else 1):
            if _distance(src[0],seq[start]) > tol:
                continue
            err = 0.
            for i,p in enumerate(src):
                err = max(err,_distance(p,seq[(start+i)%len(seq)]))
                if err > tol:
                    break
            else:
                changed = flags + (["face_reversed" if a.kind == "faces" else "line_reversed"]
                                   if reverse else [])
                result = (len(changed),err,tuple(changed))
                if best is None or result < best:
                    best = result
        if best is not None:
            break
    return best


def _cell(e,tol):
    return tuple(math.floor(min(c)/tol) for c in zip(*e.nodes))


def _assign(options, owners, chosen):
    # Augment instead of greedily reusing a nearby candidate. Equal duplicates count.
    for start in sorted(options,key=lambda k: (len(options[k]),k)):
        if start in chosen:
            continue
        todo = [start]
        paths = {start:None}
        for left in todo:
            free = None
            for right in options[left]:
                if right not in owners:
                    free = right
                    break
                other = owners[right]
                if other not in paths and other in options:
                    todo.append(other)
                    paths[other] = left
            if free is not None:
                while left is not None:
                    owners[free] = left
                    free, chosen[left] = chosen.get(left), free
                    left = paths[left]
                break


def _match(expected, actual, tol):
    buckets = defaultdict(list)
    for j,(_,e,_) in enumerate(actual):
        buckets[e.kind,_cell(e,tol)].append(j)
    choices, details = {}, {}
    for i,(layer,e) in enumerate(expected):
        x,y,z = _cell(e,tol)
        candidates = []
        for u,v,w in product((-1,0,1),repeat=3):
            for j in buckets.get((e.kind,(x+u,y+v,z+w)),()):
                name,f,_ = actual[j]
                value = _compare(e,f,tol)
                if value is not None:
                    score,err,changed = value
                    details[i,j] = err,changed
                    candidates.append((score,layer.casefold()!=name.casefold(),err,j))
        choices[i] = sorted(candidates)
    owners, chosen = {}, {}
    for exact in (True, False):
        options = {i:[j for score,_,_,j in opts if (score==0)==exact and j not in owners]
                   for i,opts in choices.items() if i not in chosen}
        _assign(options,owners,chosen)
    # Detect geometrically indistinguishable candidates on different layers.
    possible = defaultdict(set)
    for i,opts in choices.items():
        for score,_,_,j in opts:
            if score==0:
                possible[j].add(expected[i][0])
    return chosen, details, possible


def _sample(name,e):
    return dict(layer=name, kind=e.kind, closed=e.closed, vertices=len(e.nodes),
                first=list(e.nodes[0]),last=list(e.nodes[-1]))


def _mesh_preserved(indices, spec, expected, actual, mesh_refs, chosen, tol):
    """One output POLYFACE must contain exactly this shell, with bijective nodes."""
    refs = {mesh_refs[chosen[i]] for i in indices if i in chosen}
    if len(refs)!=1 or None in refs:
        return False
    _,_,nv,nf = refs.pop()
    if nv!=spec["vertices"] or nf!=spec["faces"]:
        return False
    paired = {}
    for i in indices:
        if i not in chosen:
            return False
        src = expected[i][1].nodes
        dst = actual[chosen[i]][1].nodes
        errors = [max(_distance(p,dst[(k+r)%3]) for k,p in enumerate(src)) for r in range(3)]
        turn = errors.index(min(errors))
        if errors[turn]>tol:
            return False
        for k,p in enumerate(src):
            q = dst[(k+turn)%3]
            if paired.setdefault(p,q)!=q:
                return False
    return len(paired)==len(set(paired.values()))==nv


def _line_status(e,f,issues):
    """Only a directed, explicitly repeated exact endpoint may substitute physically."""
    if not issues:
        return None
    if e.closed == f.closed:
        return "line_reversed"
    if not e.closed:
        return "unexpected_closure_flag"
    if "line_reversed" in issues:
        return "lost_flag_and_reversed"
    if "closing_edge_changed" in issues:
        return "lost_closing_edge"
    if f.nodes[0]!=f.nodes[-1]:
        return "near_endpoint_not_exact"
    if (len(f.nodes)!=len(e.nodes)+1 or len(set(f.nodes[:-1]))!=len(e.nodes)
            or issues!=("closure_bit_changed",)):
        return "extra_or_ambiguous_vertices"
    return "lost_flag_exact_endpoint"


def _audit_item(item, groups, actual, mesh_refs, tol, known, recovered=None):
    expected = [(layer["packed"],e) for layer in item["layers"] for e in groups[layer["packed"]]]
    chosen, details, possible = _match(expected,actual,tol)
    matched = set(chosen.values())
    valid = [e for i,(_,e) in enumerate(expected)
             if i in chosen and not details[i,chosen[i]][1]]
    row = dict(id=item["id"],source=item["source"], expected=item["counts"],
               actual=_summary(e for _,e,_ in actual), max_error=0., layers=[],
               missing=len(expected)-len(chosen), extra=len(actual)-len(chosen),
               matched_counts=_summary(valid),samples=[],
               readbacks=sorted(set(number for _,_,number in actual)))
    stats = {}
    changes = Counter()
    incidents,ordinal = Counter(),Counter()
    line_events = []
    equivalent = []
    candidates = Counter(i for i,j in details if expected[i][0]==actual[j][0])
    duplicates = Counter((name,e) for name,e,_ in actual)
    incidents["duplicate_in_layer"] = sum(n-1 for n in duplicates.values())
    incidents["missing"] = row["missing"]
    incidents["extra"] = row["extra"]
    for _,e,_ in actual:
        if e.kind=="lines":
            seq = e.nodes[:-1] if e.nodes[0]==e.nodes[-1] else e.nodes
            incidents["internal_repeated_vertices"] += len(seq)-len(set(seq))
    if recovered is not None and (row["missing"] or row["extra"] or
            incidents["duplicate_in_layer"] or incidents["internal_repeated_vertices"]):
        raise ValueError(f"第 {item['id']} 项缺失、多出或含重复图元或顶点，拒绝恢复")
    base = 0
    for layer in item["layers"]:
        seq = groups[layer["packed"]]
        faces = [base+j for j,e in enumerate(seq) if e.kind=="faces"]
        base += len(seq)
        first = 0
        preserved = []
        for spec in layer["meshes"]:
            last = first+spec["faces"]
            preserved.append(_mesh_preserved(faces[first:last],spec,expected,
                                             actual,mesh_refs,chosen,tol))
            first = last
        if first!=len(faces):
            raise ValueError("清单分网面数与实际不一致")
        stats[layer["packed"]] = dict(original=layer["original"],packed=layer["packed"],
                    expected=layer["counts"], matched=0,missing=0,changed=0,
                    ambiguous=0,foreign_layer=0, observed=Counter(), mesh_preserved=preserved)
    for i,(name,e) in enumerate(expected):
        layer = stats[name]
        ordinal[name,e.kind] += 1
        if i not in chosen:
            layer["missing"] += 1
            if len(row["samples"]) < 8:
                row["samples"].append(dict(issue="missing",**_sample(name,e)))
            continue
        j = chosen[i]
        observed,returned,file_no = actual[j]
        err,issues = details[i,j]
        allowed = False
        if e.kind=="lines" and issues:
            category = _line_status(e,returned,issues)
            incidents[category] += 1
            allowed = category=="lost_flag_exact_endpoint"
            line_events.append(dict(category=category,source_layer=layer["original"],
                     packed=name,line_number=ordinal[name,e.kind],observed=observed,
                     readback=file_no,declared_closed=e.closed,returned_closed=returned.closed,
                     expected_vertices=len(e.nodes),actual_vertices=len(returned.nodes),
                     first=list(returned.nodes[0]),last=list(returned.nodes[-1]),max_error=err))
        elif issues:
            incidents.update(issues)
        if observed!=name:
            incidents["layer_renamed"] += 1
        if candidates[i]>1:
            incidents["ambiguous_within_layer"] += 1
        if not issues or allowed:
            equivalent.append(e)
        if recovered is not None:
            if observed!=name or candidates[i]!=1 or (issues and not allowed):
                raise ValueError(f"{name} 层第 {ordinal[name,e.kind]} 个 {e.kind} 不唯一或不等价，拒绝恢复")
            entry = returned._replace(nodes=returned.nodes[:-1],closed=True) if allowed else returned
            recovered.setdefault(name,[]).append(entry)
        row["max_error"] = max(row["max_error"],err)
        layer["observed"][observed] += 1
        layer["matched"] += int(not issues)
        layer["changed"] += int(bool(issues))
        changes.update(issues)
        if issues and len(row["samples"]) < 8:
            row["samples"].append(dict(issue=issues,readback=file_no,**_sample(name,e)))
        if observed.casefold()!=name.casefold():
            if observed.casefold() in known:
                layer["foreign_layer"] += 1
            if len(possible[j]) > 1:
                layer["ambiguous"] += 1
    for j,(name,e,index) in enumerate(actual):
        if j not in matched and len(row["samples"]) < 12:
            row["samples"].append(dict(issue="extra",readback=index,**_sample(name,e)))
    row["changes"] = dict(changes)
    row["incidents"] = dict(+incidents)
    row["line_events"] = line_events
    row["physical_matched_counts"] = _summary(equivalent)
    row["physical_geometry_ok"] = not (row["missing"] or row["extra"]) and len(equivalent)==len(expected)
    row["layers"] = list(stats.values())
    row["meshes_preserved"] = sum(sum(s["mesh_preserved"]) for s in stats.values())
    row["meshes_expected"] = sum(len(s["mesh_preserved"]) for s in stats.values())
    row["mesh_grouping_preserved"] = (row["meshes_preserved"]==row["meshes_expected"]
                                      and row["expected"]["faces"]==row["actual"]["faces"])
    row["geometry_ok"] = not (row["missing"] or row["extra"] or changes)
    row["ok"] = row["geometry_ok"] and not any(s["foreign_layer"] for s in stats.values())
    return row


def check(manifest, readbacks, *, tol=1e-6, report=None):
    """Compare separately exported model-space files to the verified packed DXF."""
    return _inspect(manifest,readbacks,tol,report)


def _inspect(manifest, readbacks, tol, report=None, recovered=None):
    manifest = Path(manifest).resolve(strict=True)
    doc = json.loads(manifest.read_text(encoding="utf-8-sig"))
    if doc["schema"]!="3dmine-bundle/1" or not doc.get("packed_geometry_verified"):
        raise ValueError("不是有效的拼图清单")
    target = manifest.with_suffix(".dxf")
    if target.name!=doc["dxf"] or _digest(target)!=doc["sha256"]:
        raise ValueError("拼图文件与清单不一致")
    groups,_ = _read(target)
    items = doc["items"]
    if not math.isfinite(tol) or tol < 1e-12 or (len(items)>1 and tol*2>=doc["gap"]):
        raise ValueError("容差须有限且至少 1e-12，多项时须小于间距的一半")
    if [l["packed"] for item in items for l in item["layers"]] != list(groups):
        raise ValueError("清单分层对应关系有误")
    for item in items:
        batch = [e for L in item["layers"] for e in groups[L["packed"]]]
        if item["counts"]!=_summary(batch) or item["bounds"]!=_bounds(batch):
            raise ValueError(f"第 {item['id']} 项清单计数或边界不一致")
    slots = [[] for _ in items]
    mesh_slots = [[] for _ in items]
    files, stray = [], []
    known = {name.casefold() for name in groups}
    for file_no, source in enumerate(readbacks,1):
        source = Path(source).resolve(strict=True)
        digest = _digest(source)
        mesh_ids = {}
        batch,_ = _read(source,meshes=mesh_ids)
        if digest!=_digest(source):
            raise ValueError("读取期间回读文件变动")
        files.append(dict(id=file_no,path=str(source), sha256=digest,counts=_summary(_flat(batch)),
                          identical_to_pack=digest==doc["sha256"]))
        for layer, entries in batch.items():
            for e,mesh in zip(entries,mesh_ids[layer]):
                lo,hi = _bounds([e])
                found = []
                for j,item in enumerate(items):
                    a,b = item["bounds"]
                    if (a[0]-tol <= lo[0] and hi[0] <= b[0]+tol and
                        a[1]-tol <= lo[1] and hi[1] <= b[1]+tol):
                        found.append(j)
                if len(found) != 1:
                    stray.append(dict(readback=file_no,**_sample(layer,e)))
                else:
                    slots[found[0]].append((layer,e,file_no))
                    mesh_slots[found[0]].append((file_no,*mesh) if mesh is not None else None)
    if not files:
        raise ValueError("至少需要一个回读 DXF")
    rows = [_audit_item(i,groups,b,ids,tol,known,recovered)
            for i,b,ids in zip(items,slots,mesh_slots)]
    aliases = defaultdict(set)
    for row in rows:
        for layer in row["layers"]:
            for name in layer["observed"]:
                aliases[name.casefold()].add(layer["packed"])
    for row in rows:
        for layer in row["layers"]:
            seen = layer["observed"]
            layer["observed"] = dict(seen)
            layer["separate"] = (not layer["ambiguous"] and not layer["missing"]
                                 and len(seen)==1 and not layer["foreign_layer"]
                                 and len(aliases[next(iter(seen)).casefold()])==1)
        row["layers_separate"] = all(l["separate"] for l in row["layers"])
    geometry_ok = not stray and all(r["geometry_ok"] for r in rows)
    ok = not stray and all(r["ok"] for r in rows)
    layers_separate = all(r["layers_separate"] for r in rows)
    mesh_ok = (all(r["mesh_grouping_preserved"] for r in rows)
               and not any(e["kind"]=="faces" for e in stray))
    matched = {key:sum(r["matched_counts"][key] for r in rows) for key in doc["counts"]}
    physical = {key:sum(r["physical_matched_counts"][key] for r in rows) for key in doc["counts"]}
    incidents = Counter()
    for r in rows:
        incidents.update(r["incidents"])
        incidents["unproven_layers"] += sum(not l["separate"] for l in r["layers"])
        incidents["meshes_not_preserved"] += r["meshes_expected"]-r["meshes_preserved"]
    incidents["unassigned"] = len(stray)
    result = dict(schema="3dmine-bundle-check/1", ok=ok, geometry_ok=geometry_ok,
                  physical_geometry_ok=not stray and all(r["physical_geometry_ok"] for r in rows),
                  physical_matched_counts=physical, incidents=dict(+incidents),
                  physical_matched_items=sum(r["physical_geometry_ok"] for r in rows),
                  matched_counts=matched, mesh_grouping_preserved=mesh_ok,
                  meshes_expected=sum(r["meshes_expected"] for r in rows),
                  meshes_preserved=sum(r["meshes_preserved"] for r in rows),
                  layers_separate=layers_separate,strict_ok=ok and layers_separate,
                  manifest=str(manifest),packed_sha256=doc["sha256"], tol=tol,
                  expected=doc["counts"],omitted_texts=doc["omitted_texts"],
                  readbacks=files,unassigned=len(stray),unassigned_samples=stray[:12],
                  matched_items=sum(r["ok"] for r in rows),items=rows)
    if report is not None:
        _save(report,result)
    return result


def _verified_sources(manifest, source_root):
    """Reassemble from originals, including the explicit closure flags and face order."""
    doc = json.loads(manifest.read_text(encoding="utf-8-sig"))
    packed = manifest.with_suffix(".dxf")
    if doc["schema"]!="3dmine-bundle/1" or packed.name!=doc["dxf"]:
        raise ValueError("恢复需要原拼图及同名来源清单")
    names = [Path(row["source"]) for row in doc["items"]]
    if not names or any(n.suffix.lower()!=".dxf" for n in names):
        raise ValueError("请提供有效的 DXF 源清单")
    original = [Path(os.path.abspath(manifest.parent/n)) for n in names]
    if source_root is not None:
        root = Path(source_root).resolve(strict=True)
        common = Path(os.path.commonpath([p.parent for p in original]))
        paths = [(root/p.relative_to(common)).resolve(strict=True) for p in original]
        if not root.is_dir() or not all(p.is_relative_to(root) for p in paths):
            raise ValueError("重定位后有来源超出指定目录")
    else:
        paths = [p.resolve(strict=True) for p in original]
    for p,row in zip(paths,doc["items"]):
        if not p.is_file() or _digest(p)!=row["sha256"]:
            raise ValueError(f"原 DXF 与清单不符，拒绝恢复 {p.name}")
    groups,parts,items,cols = _assemble(paths,doc["columns"],doc["gap"],doc["zero_z"],True)
    for actual,previous in zip(items,doc["items"]):
        actual["source"] = previous["source"]
    rebuilt = _manifest(packed,groups,parts,items,cols,doc["gap"],doc["zero_z"])
    if rebuilt!=doc or sha256(_encode(groups,parts)).hexdigest()!=doc["sha256"]:
        raise ValueError("原件重建的分层、坐标、网格、闭合、清单或拼图不一致，拒绝恢复")
    return doc,parts,paths


def restore(target, manifest, readbacks, *, source_root=None):
    """Restore only a missing flag plus one exact repeated end, in a new full R12 DXF."""
    target = Path(target).absolute()
    audit = target.with_suffix(".json")
    if target.suffix.lower()!=".dxf":
        raise ValueError("恢复输出须为 DXF")
    if os.path.lexists(target) or os.path.lexists(audit):
        raise FileExistsError("恢复 DXF 或同名报告已存在")
    manifest = Path(manifest).resolve(strict=True)
    if manifest.suffix.lower()!=".json":
        raise ValueError("须指定原始 JSON 清单")
    digest = _digest(manifest)
    doc,parts,paths = _verified_sources(manifest,source_root)
    tol = 1e-9
    recovered = {}
    before = _inspect(manifest,readbacks,tol,recovered=recovered)
    if (not before["physical_geometry_ok"] or not before["layers_separate"]
            or not before["mesh_grouping_preserved"]
            or set(before["incidents"])!={"lost_flag_exact_endpoint"}):
        raise ValueError("仅允许与原闭线逐点相符且精确复点的丢标志情形，不可有其他差异或无变更")
    if _digest(manifest)!=digest or before["packed_sha256"]!=doc["sha256"]:
        raise ValueError("读取期间拼图或清单变化")
    # Geometry comes from the matched readbacks. Validate the final bytes before publishing.
    data = _encode(recovered,parts)
    with NamedTemporaryFile(dir=target.parent,suffix=".dxf",delete_on_close=False) as tmp:
        tmp.write(data)
        tmp.close()
        after = check(manifest,[tmp.name],tol=tol)
        if (not after["strict_ok"] or not after["mesh_grouping_preserved"]
                or after["incidents"] or _read(Path(tmp.name))[0]!=recovered):
            raise ValueError("恢复候选未通过严格复读")
    if (_digest(manifest)!=digest or _digest(manifest.with_suffix(".dxf"))!=doc["sha256"]
            or any(_digest(p)!=row["sha256"] for p,row in zip(paths,doc["items"]))
            or any(_digest(Path(f["path"]))!=f["sha256"] for f in before["readbacks"])):
        raise ValueError("核验期间来源或回读文件有变化")
    fields = ("strict_ok","geometry_ok","physical_geometry_ok","layers_separate","incidents",
              "matched_counts","matched_items","physical_matched_items","mesh_grouping_preserved",
              "meshes_preserved","meshes_expected")
    result = dict(schema="3dmine-bundle-restore/1",ok=True,output=target.name,
                  sha256=sha256(data).hexdigest(),manifest=str(manifest),manifest_sha256=digest,
                  packed_sha256=doc["sha256"],readbacks=before["readbacks"],tol=tol,
                  omitted_texts=doc["omitted_texts"],coordinates="packed",
                  restored=before["incidents"]["lost_flag_exact_endpoint"],
                  before={k:before[k] for k in fields},after={k:after[k] for k in fields},
                  items=[dict(id=row["id"],source=str(p),source_sha256=orig["sha256"],
                              restored=row["line_events"],max_error=row["max_error"])
                         for row,p,orig in zip(before["items"],paths,doc["items"])])
    with target.open("xb") as f:
        f.write(data)
    _save(audit,result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action",required=True)
    prepare = subs.add_parser("pack",help="独占新建 R12 拼图和同名 JSON 清单")
    prepare.add_argument("target")
    prepare.add_argument("sources",nargs="+")
    prepare.add_argument("--columns",type=int)
    prepare.add_argument("--gap",type=float,default=10.)
    prepare.add_argument("--zero-z",action="store_true")
    prepare.add_argument("--skip-text",action="store_true")
    prepare.add_argument("--relative-sources",action="store_true")
    compare = subs.add_parser("check",help="按源逐对象检查一个或多个 DXF 回读")
    compare.add_argument("manifest")
    compare.add_argument("readbacks",nargs="+")
    compare.add_argument("--tol",type=float,default=1e-6)
    compare.add_argument("--report")
    recover = subs.add_parser("restore",help="核原件及全部回读，独占新建恢复闭合标志的 DXF 和审计 JSON")
    recover.add_argument("target")
    recover.add_argument("manifest")
    recover.add_argument("readbacks",nargs="+")
    recover.add_argument("--source-root",help="按原件的共同父目录下相对路径重定位")
    args = vars(parser.parse_args())
    action = args.pop("action")
    try:
        result = {"pack":pack,"check":check,"restore":restore}[action](**args)
    except (OSError,ValueError,KeyError,TypeError,OverflowError) as exc:
        parser.error(str(exc))
    msg = {k:v for k,v in result.items() if k not in ("items","unassigned_samples")}
    msg["sources"] = len(result["items"])
    print(json.dumps(msg,ensure_ascii=False,indent=2))
    return 0 if result.get("ok",True) else 1


if __name__ == "__main__":
    raise SystemExit(main())

