"""3dmine-road/2 to reviewable HintCAD text and ASCII DXF. No application automation."""
from __future__ import annotations

from bisect import bisect_left, bisect_right
import csv
import io
import json
import math
from pathlib import Path
import re

from hint_formats import (EXTENSIONS, HEADERS, MAX_BYTES, checked_path, inspect_file,
                          integer, number, parse, read_local, require, sha)

__all__ = ["EXTENSIONS", "build", "verify", "inspect_file"]
SCHEMA = "3dmine-hint-road/1"
INPUTS = ("coordinates.csv", "sections.csv", "profiles.csv", "faces.csv")
MANIFEST = "bridge.json"
STATIONS = "station_m,relative_m,vertex,section,east_m,north_m,design_z_m,ground_z_m,normal_status"
STAKE = "section,station_m,role,offset_left_m,east_m,north_m,design_z_m"
NORMAL = "section,station_m,offset_left_m,east_m,north_m,ground_z_m"
TABLES = {"stations.csv": STATIONS, "stakeout.csv": STAKE, "normal.csv": NORMAL}
TOL = 1e-6
EPS = 1e-8


def _check_close(a, b, name, tol=TOL):
    require(abs(a - b) <= tol, f"{name} 不一致")


def _match(p, q, name):
    require(math.dist(p, q) <= TOL, f"{name} 不一致")


def _object(data):
    def unique(items):
        result = {}
        for k, v in items:
            require(k not in result, f"JSON 重复键 {k[:40]}")
            result[k] = v
        return result
    try:
        result = json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique,
                            parse_float=number, parse_constant=number)
    except (RecursionError, OverflowError) as exc:
        raise ValueError("JSON 数值或嵌套过大") from exc
    require(isinstance(result, dict), "JSON 须为对象")
    return result


def _rows(data, header):
    fields = header.split(",")
    try:
        reader = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
        require(next(reader, None) == fields, f"CSV 表头不符，期望 {header}")
        for line_no, row in enumerate(reader, 2):
            require(len(row) == len(fields) and line_no <= 200001, f"CSV 列数错误或行数过多，第 {line_no} 行")
            yield row
    except csv.Error as exc:
        raise ValueError("CSV 格式错误") from exc


def _csv(header, rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(header.split(","))
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8-sig")


def _position(points, distances, s):
    require(-TOL <= s <= distances[-1] + TOL, "里程在路线以外")
    i = min(len(points)-2, max(0, bisect_right(distances, s)-1))
    t = (s - distances[i]) / (distances[i+1] - distances[i])
    return tuple(a + (b - a) * t for a, b in zip(points[i], points[i+1]))


def _axis(points):
    require(2 <= len(points) <= 2048, "路线顶点数量越界")
    runs, slopes, lengths, tangents = [0.0], [], [], []
    for a, b in zip(points, points[1:]):
        run = math.dist(a[:2], b[:2])
        require(run > TOL, "路线中存在平距为零或过短的段")
        runs.append(runs[-1] + run)
        lengths.append(math.dist(a, b))
        slopes.append((b[2] - a[2]) / run)
        tangents.append(((b[0]-a[0])/run, (b[1]-a[1])/run))
    return runs, slopes, lengths, tangents


def _normal(s, runs, tangents):
    i = bisect_left(runs, s - EPS)
    if 0 < i < len(runs)-1 and abs(runs[i] - s) <= EPS:
        if math.dist(tangents[i-1], tangents[i]) > 1e-9:
            return None
    east, north = tangents[min(len(tangents)-1, max(0, i-1))]
    return (-north, east)


def _source(source):
    require(source.name.lower() == "road.json", "请输入 3dmine-road/2 的 road.json")
    raw = read_local(source)
    road = _object(raw)
    require(road.get("schema") == "3dmine-road/2" and road.get("units") == "m", "需要米制 3dmine-road/2")
    for key in ("crs", "z_datum"):
        require(isinstance(road.get(key), str) and 0 < len(road[key].strip()) <= 4096,
                f"{key} 缺失或过长")
    require(road.get("source") is None or
            (isinstance(road["source"],str) and len(road["source"]) <= 4096), "来源说明无效")
    require(road.get("crossfall_assumed") is None or type(road["crossfall_assumed"]) is bool,
            "横坡假设标志无效")
    require(isinstance(road.get("files"), dict) and isinstance(road.get("metrics"), dict)
            and isinstance(road.get("segments"), list), "缺少道路源文件清单、分段或汇总")
    require(number(road.get("road_width")) > 0, "平台宽度无效")
    checks = {"road.json": sha(raw)}
    data = {}
    for name in INPUTS:
        blob = read_local(source.parent / name)
        checks[name] = sha(blob)
        require(road["files"].get(name) == checks[name], f"{name} 与 road.json 指纹不符")
        data[name] = blob
    return road, checks, data


def _geometry(data, road):
    layers = {"ROAD_AXIS": [], "ROAD_LEFT": [], "ROAD_RIGHT": [], "DTM": []}
    xs = {}
    for layer, obj, kind, idx, e, n, z in _rows(data["coordinates.csv"], "图层,对象号,几何,点序,东坐标_m,北坐标_m,标高_m"):
        if layer == "ROAD_XS":
            pts = xs.setdefault(integer(obj), [])
        elif layer in layers:
            require(obj == "1", f"{layer} 对象号异常")
            pts = layers[layer]
        else:
            continue
        require(kind == ("网格顶点" if layer == "DTM" else "开线") and integer(idx) == len(pts) + 1,
                f"{layer} 点序或几何类型错误")
        pts.append((number(e), number(n), number(z)))
    axis = layers["ROAD_AXIS"]
    runs, slopes, lengths, tangents = _axis(axis)
    m = road["metrics"]
    require(len(road["segments"]) == len(lengths), "道路分段数量错误")
    for i, seg in enumerate(road["segments"]):
        require(isinstance(seg, dict) and seg.get("segment") == i+1, "道路段号错误")
        for key, val in (("start_m", runs[i]), ("end_m", runs[i+1]), ("along_m", lengths[i]),
                         ("grade_pct", slopes[i]*100)):
            _check_close(number(seg.get(key)), val, f"第 {i+1} 段 {key}")
    _check_close(number(m.get("horizontal_m")), runs[-1], "水平里程")
    _check_close(number(m.get("along_m")), sum(lengths), "空间长度")
    require(len(layers["ROAD_LEFT"]) == len(layers["ROAD_RIGHT"]) == len(axis), "边线与中线点数不符")
    dtm, faces = layers["DTM"], []
    for layer, seq, *nodes in _rows(data["faces.csv"], "图层,面序,顶点1,顶点2,顶点3"):
        if layer == "DTM":
            ix = list(map(integer, nodes))
            require(integer(seq) == len(faces)+1 and len(set(ix)) == 3 and 1 <= min(ix) <= max(ix) <= len(dtm),
                    "DTM 顶点或面序无效")
            tri = tuple(dtm[i-1] for i in ix)
            a, b, c = tri
            require(abs((b[0]-a[0])*(c[1]-a[1]) - (c[0]-a[0])*(b[1]-a[1])) > 1e-12, "DTM 退化面")
            faces.append(tri)
    require(bool(dtm) == bool(faces) and max(len(dtm), len(faces)) <= 32767, "DTM 规模或面点关系不符")
    return layers, xs, faces, runs, tangents


def _sections(data, road, layers, xs, runs):
    sections = []
    fields = "section,station_m,center_e,center_n,center_z,span_m,missing_m,cut_m2,fill_m2"
    for row in _rows(data, fields):
        idx, s = integer(row[0]), number(row[1])
        center = tuple(map(number, row[2:5]))
        require(idx == len(sections)+1 and (not sections or s > sections[-1][0]), "断面编号或里程顺序错误")
        _match(_position(layers["ROAD_AXIS"], runs, s), center, "断面中心")
        pts = xs.get(idx, [])
        require(len(pts) >= 3 and any(math.dist(center, p) <= TOL for p in pts), "断面缺少中心或边缘")
        _match(_position(layers["ROAD_LEFT"], runs, s), pts[-1], "左边缘")
        _match(_position(layers["ROAD_RIGHT"], runs, s), pts[0], "右边缘")
        _check_close(math.dist(pts[-1][:2], pts[0][:2]), number(row[5]), "断面宽度")
        sections.append((s, idx, center, pts))
    require(2 <= len(sections) <= 4096 and len(sections) == len(xs) == road["metrics"].get("sections"),
            "断面数量不符")
    return sections


def _profiles(blob, axis, runs, sections, missing):
    fields = "类型,横断编号,中线里程_m,分片,端点,横轴_m,平台Z_m,地形Z_m,理想坑面Z_m,E_m,N_m,平台面,地形面,坑壳面"
    pieces, cross_centers = [], {}
    first = None
    for row in _rows(blob, fields):
        s, z = number(row[5]), number(row[6])
        ground = number(row[7]) if row[7] else None
        pos = number(row[9]), number(row[10]), z
        if row[0] == "横断":
            idx = integer(row[1])
            require(1 <= idx <= len(sections), "横断编号越界")
            _check_close(number(row[2]), sections[idx-1][0], "横断里程")
            if abs(s) < EPS:
                _match(pos, sections[idx-1][2], "横断分片中心")
                if ground is not None:
                    _check_close(ground, cross_centers.setdefault(idx, ground), "横断地面高程")
            continue
        require(row[0] == "纵断" and integer(row[3]) == len(pieces)+1, "纵断分片序号错误")
        _match(_position(axis, runs, s), pos, "纵断中线位置")
        if first is None:
            require(row[4] == "1", "纵断分片缺起点")
            _check_close(s, pieces[-1][1] if pieces else 0, "纵断分片连接", EPS)
            first = (s, ground)
        else:
            a, g = first
            require(row[4] == "2" and s > a and (g is None) == (ground is None), "纵断分片终点或地形不符")
            if pieces and pieces[-1][3] is not None and g is not None:
                _check_close(pieces[-1][3], g, "纵断地面高程")
            pieces.append((a, s, g, ground))
            first = None
    require(first is None and pieces, "纵断为空或不完整")
    _check_close(pieces[-1][1], runs[-1], "纵断终点")
    _check_close(sum(b-a for a,b,z,_ in pieces if z is None), missing, "地形缺测长度")
    return pieces, cross_centers


def _ground(pieces, ends, s):
    i = min(bisect_left(ends, s - EPS), len(pieces)-1)
    for a, b, za, zb in pieces[i:i+2]:
        if za is not None and a-EPS <= s <= b+EPS:
            return za + (zb-za)*min(1.0, max(0.0, (s-a)/(b-a)))
    return None

def _cut_triangle(tri, p, normal, half):
    # A vertical plane through the center normal to the tangent. X is positive left.
    nx, ny = normal
    plane = [((x-p[0])*nx + (y-p[1])*ny, (x-p[0])*ny - (y-p[1])*nx, z) for x,y,z in tri]
    hits = [(x,z) for x,h,z in plane if abs(h) < EPS]
    for (x,h,z), (u,k,v) in zip(plane, plane[1:]+plane[:1]):
        if min(h,k) <= -EPS and max(h,k) >= EPS:
            f = h/(h-k)
            hits.append((x+f*(u-x), z+f*(v-z)))
    if len(hits) < 2:
        return None
    (x,z), (u,v) = min(hits), max(hits)
    a, b = max(-half,x), min(half,u)
    if b-a <= EPS:
        return None
    return a, b, z+(a-x)*(v-z)/(u-x), z+(b-x)*(v-z)/(u-x)


def _cut(faces, p, normal, half, ground):
    chunks = sorted(c for face in faces if (c := _cut_triangle(face, p, normal, half)))
    points = []
    for i,(a,b,za,zb) in enumerate(chunks):
        if points:
            last, height = points[-1]
            if a > last + EPS:
                return []
            if a < last - EPS:
                # Adjacent triangles can both contribute the same coincident edge.
                require(abs(chunks[i-1][0]-a) < EPS and abs(last-b) < EPS
                        and abs(chunks[i-1][2]-za) < TOL and abs(height-zb) < TOL, "DTM 断面覆盖重叠")
                continue
            _check_close(height, za, "DTM 断面接缝")
        else:
            if a > -half + EPS:
                return []
            points.append((-half, za))
        if a < -EPS and b > EPS:
            z = za - a*(zb-za)/(b-a)
            points.append((0.0, z))
        points.append((0.0 if abs(b) <= EPS else b, zb))
    if not points or points[-1][0] < half - EPS:
        return []
    points[-1] = (half, points[-1][1])
    centers = [z for t,z in points if not t]
    require(len(centers) == 1, "DTM 法向断面缺少中点")
    _check_close(centers[0], ground, "纵横地面线交点")
    return points


def _nearby(faces, sections, half):
    """Sweep bounding boxes in the direction with greatest axis extent."""
    from heapq import heappush, heappop
    dim = max((0,1), key=lambda j: max(r[2][j] for r in sections)-min(r[2][j] for r in sections))
    other = 1-dim
    def bounds(tri, j):
        return min(p[j] for p in tri)-half-EPS, max(p[j] for p in tri)+half+EPS
    boxes = sorted((*bounds(f, dim), *bounds(f, other), i) for i,f in enumerate(faces))
    active, expiry, pos, hits = {}, [], 0, 0
    for s, idx, p, pts in sorted(sections, key=lambda r: r[2][dim]):
        x, y = p[dim], p[other]
        while pos < len(boxes) and boxes[pos][0] <= x:
            _, end, lo, hi, i = boxes[pos]
            active[i] = (lo,hi)
            heappush(expiry, (end,i))
            pos += 1
        while expiry and expiry[0][0] < x:
            del active[heappop(expiry)[1]]
        candidates = [faces[i] for i,(lo,hi) in active.items() if lo <= y <= hi]
        hits += len(candidates)
        require(hits <= 3000000, "断面候选三角形过多，请按路段处理")
        yield s, idx, p, candidates


def _station(start, relative):
    return f"{start + relative:.3f}"


def _assemble(road, data, start):
    layers, xs, faces, runs, tangents = _geometry(data, road)
    axis = layers["ROAD_AXIS"]
    sections = _sections(data["sections.csv"], road, layers, xs, runs)
    missing = number(road["metrics"].get("centerline_missing_m"))
    pieces, cross = _profiles(data["profiles.csv"], axis, runs, sections, missing)
    ends = [p[1] for p in pieces]
    half = number(road["road_width"])/2
    require(half > TOL, "平台宽度过小")
    # Keep all true grade/plan vertices, source cross stations and ground breakpoints.
    # Coalesce roundoff at the same point only. Never merge distinct mm labels.
    positions = {}
    def add(s):
        key = _station(start,s)
        _check_close(positions.setdefault(key,s), s, "不同里程取至毫米后桩号冲突", EPS)
        return key
    vertices = {add(s):i for i,s in enumerate(runs,1)}
    sections_at = {add(s):idx for s,idx,_,_ in sections}
    require(vertices.keys() <= sections_at.keys(), "源断面未包含所有路线顶点")
    for s in ends:
        add(s)
    normal_sections = {}
    for s, idx, p, candidates in _nearby(faces, sections, half):
        ground = _ground(pieces, ends, s)
        if ground is not None and idx in cross:
            _check_close(ground, cross[idx], "原纵横断地面线")
        normal = _normal(s, runs, tangents)
        if normal is None:
            status, points = "turn", []
        elif ground is None:
            status, points = "missing_center", []
        else:
            points = _cut(candidates, p, normal, half, ground)
            status = "ok" if points else "missing_span"
        normal_sections[idx] = status, points, normal
    stations, stakes, cuts = [], [], []
    for key, s in sorted(positions.items(), key=lambda kv: kv[1]):
        e,n,z = _position(axis,runs,s)
        idx = sections_at.get(key)
        status = normal_sections[idx][0] if idx else ""
        stations.append((key,s,vertices.get(key),idx,e,n,z,_ground(pieces,ends,s),status))
    for s, idx, p, pts in sections:
        key = _station(start,s)
        for i,q in enumerate(pts):
            offset = math.dist(q[:2],p[:2])
            if offset < TOL:
                role, offset = "CENTER", 0.0
            else:
                role = "RIGHT" if i == 0 else "LEFT" if i == len(pts)-1 else "DECK"
                if (q[0]-p[0])*(pts[0][0]-p[0]) + (q[1]-p[1])*(pts[0][1]-p[1]) > 0:
                    offset = -offset
            stakes.append((idx,key,role,offset,*q))
        _, points, normal = normal_sections[idx]
        for x,z in points:
            cuts.append((idx,key,x,p[0]+normal[0]*x,p[1]+normal[1]*x,z))
    return {name:_csv(TABLES[name], rows) for name,rows in zip(TABLES, (stations,stakes,cuts))}


def _read_tables(blobs, meta):
    stations, sections, axis, vertices = [], {}, [], []
    start = number(meta["start_station_m"])
    require(0 <= start <= 1e9 and round(start,3) == start, "起桩须为非负米数，最多三位小数")
    for key,rel,vertex,idx,e,n,z,g,status in _rows(blobs["stations.csv"], STATIONS):
        s = number(rel)
        require(_station(start,s) == key and (not stations or number(key) > number(stations[-1][0])),
                "桩号与水平里程错误或不递增")
        p = (number(e),number(n),number(z))
        ground = number(g) if g else None
        if vertex:
            require(integer(vertex) == len(axis)+1 and idx, "交点编号或断面关系无效")
            axis.append(p)
            vertices.append((key,s,p))
        if idx:
            require(integer(idx) == len(sections)+1 and status in {"ok","turn","missing_center","missing_span"},
                    "断面编号或状态错误")
            sections[idx] = (key,s,p,ground,status)
        else:
            require(not status, "非断面位置出现横断标记")
        stations.append((key,s,p,ground))
    runs, slopes, lengths, tangents = _axis(axis)
    require(2 <= len(sections) <= 4096 and stations[0][:2] == vertices[0][:2] and
            stations[-1][:2] == vertices[-1][:2], "起终桩或断面数量错误")
    for run, (_,s,_) in zip(runs,vertices):
        _check_close(run,s,"交点水平里程")
    for _,s,p,_ in stations:
        _match(_position(axis,runs,s),p,"桩位坐标")
    _check_close(number(meta["horizontal_m"]), runs[-1], "长度")
    _check_close(number(meta["along_m"]), sum(lengths), "空间长度")
    stakes, cuts = {}, {}
    for idx,key,role,off,e,n,z in _rows(blobs["stakeout.csv"], STAKE):
        require(idx in sections and key == sections[idx][0], "放样桩号无效")
        p = sections[idx][2]
        q = number(e),number(n),number(z)
        offset = number(off)
        _check_close(abs(offset),math.dist(p[:2],q[:2]),"放样横距")
        if role == "CENTER":
            _match(p,q,"放样中桩")
        stakes.setdefault(idx,[]).append((role,offset,q))
    for idx,key,off,e,n,z in _rows(blobs["normal.csv"], NORMAL):
        require(idx in sections and key == sections[idx][0], "法向桩号无效")
        cuts.setdefault(idx,[]).append((number(off), (number(e),number(n),number(z))))
    half = number(meta["platform_width_m"])/2
    for idx, (key,s,p,ground,status) in sections.items():
        pts = stakes.get(idx,[])
        require(len(pts) >= 3 and pts[0][0] == "RIGHT" and pts[-1][0] == "LEFT" and
                [role for role,off,_ in pts[1:-1] if role != "DECK"] == ["CENTER"] and
                all(a[1] < b[1] for a,b in zip(pts,pts[1:])), "放样点角色或顺序错误")
        normal = _normal(s, runs, tangents)
        nx,ny = normal or (-tangents[bisect_left(runs,s)-1][1],tangents[bisect_left(runs,s)-1][0])
        for role,off,q in pts:
            if role in ("RIGHT","LEFT"):
                _check_close(nx*(q[0]-p[0])+ny*(q[1]-p[1]), half if role=="LEFT" else -half, "放样边线")
            if role == "CENTER":
                _check_close(off,0.0,"中桩横距")
        require((normal is None) == (status == "turn") and (idx in cuts) == (status == "ok"),
                "法向断面状态不符")
        if normal is not None:
            require((ground is None) == (status == "missing_center"), "地面高程状态错误")
        if idx not in cuts:
            continue
        points = cuts[idx]
        require(points[0][0] == -half and points[-1][0] == half and
                all(a[0] < b[0] for a,b in zip(points,points[1:])) and any(x == 0 for x,_ in points),
                "法向断面范围或顺序错误")
        for x,q in points:
            _match(q[:2], (p[0]+nx*x,p[1]+ny*x), "法向断面坐标")
            if x == 0:
                _check_close(q[2],ground,"断面地面中心")
    return stations, sections, vertices, slopes, stakes, cuts

def _ascii(lines):
    return ("\r\n".join(lines) + "\r\n").encode("ascii")


def _dxf(entities):
    """R12 3D polylines and points with an explicit layer table, in model coordinates."""
    layers = {"0":7, "ROAD_AXIS":1, "ROAD_LEFT":3, "ROAD_RIGHT":5,
              "ROAD_XS":8, "STAKE":2, "DTM_HDM":4, "DTM_LONG":6}
    lines = []
    def put(*args):
        lines.extend(map(str,args))
    def xyz(p):
        for code,x in zip((10,20,30),p):
            put(code,f"{x:.9f}")
    put(0,"SECTION",2,"HEADER",9,"$ACADVER",1,"AC1009",0,"ENDSEC",
        0,"SECTION",2,"TABLES",0,"TABLE",2,"LTYPE",70,1,
        0,"LTYPE",2,"CONTINUOUS",70,0,3,"Solid line",72,65,73,0,40,0,
        0,"ENDTAB",0,"TABLE",2,"LAYER",70,len(layers))
    for layer,color in layers.items():
        put(0,"LAYER",2,layer,70,0,62,color,6,"CONTINUOUS")
    put(0,"ENDTAB",0,"ENDSEC",0,"SECTION",2,"BLOCKS",0,"ENDSEC",0,"SECTION",2,"ENTITIES")
    for layer,points in entities:
        if len(points) == 1:
            put(0,"POINT",8,layer)
            xyz(points[0])
        else:
            put(0,"POLYLINE",8,layer,66,1,10,0,20,0,30,0,70,8)
            for point in points:
                put(0,"VERTEX",8,layer)
                xyz(point)
                put(70,32)
            put(0,"SEQEND",8,layer)
    put(0,"ENDSEC",0,"EOF")
    return _ascii(lines)


def _read_dxf(blob, expected):
    text = blob.decode("ascii").splitlines()
    require(len(text) % 2 == 0 and text[-4:] == ["0","ENDSEC","0","EOF"], "DXF 尾部不完整")
    i = text.index("ENTITIES")+1
    def take(code):
        nonlocal i
        require(i+1 < len(text) and text[i] == str(code), "DXF 组码错误")
        val = text[i+1]
        i += 2
        return val
    for layer, points in expected:
        polyline = len(points) > 1
        require(take(0) == ("POLYLINE" if polyline else "POINT") and take(8) == layer, "DXF 图层或实体错误")
        if polyline:
            require([take(c) for c in (66,10,20,30,70)] == ["1","0","0","0","8"], "DXF 三维折线错误")
        for point in points:
            if polyline:
                require(take(0) == "VERTEX" and take(8) == layer, "DXF 顶点错误")
            _match(point,tuple(number(take(c)) for c in (10,20,30)), "DXF 坐标")
            if polyline:
                require(take(70) == "32", "DXF 顶点标记错误")
        if polyline:
            require(take(0) == "SEQEND" and take(8) == layer, "DXF 折线未闭合记录")
    require(i == len(text)-4, "DXF 额外实体")


def _products(blobs,meta):
    stations, sections, vertices, slopes, stakes, cuts = _read_tables(blobs,meta)
    start = meta["start_station_m"]
    complete = number(meta["centerline_missing_m"]) == 0 and all(p[3] is not None for p in stations)
    warnings = [
        "只通过文件回读。未在纬地或 AutoCAD 中导入，未核定工程适用性。",
        "按米制 E,N,Z 计算，JDW 改为 N,E。桩号按平面里程累计至毫米，不含断链。",
        "交点及变坡点沿用原折线。零曲线参数仅表示未设，ZDM 为待核纵坡草稿。",
        "未生成原生项目、路幅分配、加宽、超高或工程量。原斜断放样点仅供复核。",
    ]
    if start == 0:
        warnings.append("起桩为 0 m，未提供项目起桩时仅表示本地相对里程。")
    if not (meta.get("source") or "").strip():
        warnings.append("源道路未附来源说明，须另核资料依据。")
    if meta.get("crossfall_assumed"):
        warnings.append("源道路横坡为假设值，边桩标高随源平台。")
    design = [v for i,v in enumerate(vertices) if i in (0,len(vertices)-1)
              or abs(slopes[i]-slopes[i-1]) > 1e-12]
    jdw = [f"{start:.3f}"]
    for i,(_,_,(e,n,_)) in enumerate(vertices):
        label = "BP" if i == 0 else "EP" if i == len(vertices)-1 else str(i)
        jdw.append(f"{label}\t{n:.9f}\t{e:.9f}\t0\t0\t0")
    outputs = {
        "road.jdw": _ascii(jdw),
        "road.sta": _ascii([HEADERS["sta"]] + [f"{r[0]:>12} {i:10d}" for i,r in enumerate(stations,1)]),
        "road.zdm": _ascii([HEADERS["zdm"], f"{len(design):10d}"] +
                    [f"{key:>12} {p[2]:.8f} 0.00000000 0.000 0.00000000" for key,_,p in design]),
    }
    if complete:
        outputs["road.dmx"] = _ascii([HEADERS["dmx"]] +
                                     [f"{key:>12} {g:.8f}" for key,_,_,g in stations])
    else:
        warnings.append("中线地面线含缺测，不输出 DMX 和 HDM，避免跨空白区插值。")
    entities = [("ROAD_AXIS", [v[2] for v in vertices])]
    for layer,i in (("ROAD_LEFT",-1), ("ROAD_RIGHT",0)):
        entities.append((layer,[stakes[idx][i][2] for idx in sections]))
    for idx in sections:
        pts = stakes[idx]
        entities.append(("ROAD_XS",[p[2] for p in pts]))
        entities.extend(("STAKE",[p[2]]) for p in pts if p[0] != "DECK")
    if complete:
        entities.append(("DTM_LONG",[(p[0],p[1],g) for _,_,p,g in stations]))
    hdm = [HEADERS["hdm"]]
    skipped = {}
    for idx, (key,_,_,g,status) in sections.items():
        if status != "ok":
            skipped[status] = skipped.get(status,0)+1
            continue
        points = cuts[idx]
        entities.append(("DTM_HDM",[p for _,p in points]))
        if not complete:
            continue
        hdm.append(f"{key:>12}")
        for direction in (1,-1):
            side = sorted((abs(x),p[2]) for x,p in points if x*direction > 0)
            vals = [f"{len(side):10d}"]
            last_x, last_z = 0, g
            for x,z in side:
                require(round(x-last_x,9)>0,"HDM 点距过小")
                vals.extend((f"{x-last_x:.9f}",f"{z-last_z:.9f}"))
                last_x, last_z = x,z
            hdm.append(" ".join(vals))
        hdm.append("")
    if len(hdm)>1:
        outputs["road.hdm"] = _ascii(hdm)
    if skipped:
        warnings.append("折角无唯一法向，或法向地形缺测。跳过的断面见 stations.csv 的 normal_status。")
    warnings.append("HDM 只取中线法向两侧各半个平台宽的原 DTM 截线，未外推边坡。")
    outputs["road.dxf"] = _dxf(entities)
    summary = dict(start_station_m=start, end_station_m=number(stations[-1][0]),
                   horizontal_m=meta["horizontal_m"], along_m=meta["along_m"],
                   plan_vertices=len(vertices), grade_vertices=len(design), stations=len(stations),
                   sections=len(sections), hdm_sections=len(cuts) if complete else 0,
                   normal_sections=len(cuts), skipped_sections=skipped, dxf_entities=len(entities),
                   ground_points=len(stations) if complete else 0, centerline_missing_m=meta["centerline_missing_m"],
                   stakeout_points=3*len(sections), section_points=sum(map(len,stakes.values())))
    return outputs, entities, summary, warnings


def _reread(outputs,entities,summary,blobs):
    _read_dxf(outputs["road.dxf"], entities)
    reports = {name[5:]:parse(name[5:],data) for name,data in outputs.items() if name != "road.dxf"}
    stations = reports["sta"]["rows"]
    require(len(stations)==summary["stations"] and len(reports["jdw"]["rows"])==summary["plan_vertices"]
            and len(reports["zdm"]["rows"])==summary["grade_vertices"], "回读计数错误")
    for report in reports.values():
        require(not report["warnings"], "回读报告存在异常")
    for point,p in zip(reports["jdw"]["rows"],entities[0][1],strict=True):
        _match((point["east_m"],point["north_m"]),p[:2],"JDW 东北轴序")
    if "dmx" in reports:
        require([s["station"] for s in reports["dmx"]["rows"]] == [s["station"] for s in stations],
                "DMX 与 STA 桩号错误")
    if "hdm" in reports:
        ground = {r["station"]:r["ground_z_m"] for r in reports["dmx"]["rows"]}
        reference = {}
        for _,key,x,_,_,z in _rows(blobs["normal.csv"],NORMAL):
            reference.setdefault(key,[]).append((number(x),number(z)))
        require(len(reference)==summary["hdm_sections"]==reports["hdm"]["total"],"HDM 数量错误")
        for row in reports["hdm"]["rows"]:
            key = row["station"]
            require(key in reference and key in ground, "HDM 缺少中心高程")
            for sign,side in ((1,"left"),(-1,"right")):
                x,z = 0.0,ground[key]
                ref = sorted((abs(d),h) for d,h in reference[key] if d*sign>0)
                for (dx,dz), expected in zip(row[side],ref,strict=True):
                    x,z = x+dx,z+dz
                    _match((x,z),expected,"HDM 逐点平距与高差")


def _result(out, report):
    return dict(ok=True,schema=SCHEMA,out=str(out),scope="file_only",native_verified=False,
                manifest=MANIFEST,source_sha256=report["source_sha256"],files=report["files"],
                summary=report["summary"],warnings=report["warnings"])


def build(source: Path, out: Path, *, start_station_m: float = 0.0) -> dict:
    """Create an entirely new exchange folder. Never launch native software."""
    start = number(start_station_m)
    require(type(start_station_m) in (int,float) and 0 <= start <= 1e9 and round(start,3) == start,
            "起桩须为非负米数，最多三位小数")
    out = checked_path(out,new=True)
    road, checks, data = _source(Path(source))
    m = road["metrics"]
    meta = {"start_station_m":start,"horizontal_m":number(m.get("horizontal_m")),
            "along_m":number(m.get("along_m")), "platform_width_m":number(road["road_width"]),
            "centerline_missing_m":number(m.get("centerline_missing_m")),
            "crossfall_assumed":road.get("crossfall_assumed"),"crs":road["crs"],
            "z_datum":road["z_datum"],"source":road.get("source")}
    blobs = _assemble(road,data,start)
    outputs, entities, summary, warnings = _products(blobs,meta)
    _reread(outputs,entities,summary,blobs)
    blobs.update(outputs)
    require(max(map(len,blobs.values())) <= MAX_BYTES, "单项输出超过 16 MiB，请按路段导出")
    report = dict(schema=SCHEMA,scope="file_only",native_verified=False,source_sha256=checks,metadata=meta,
                  files={name:sha(data) for name,data in blobs.items()},summary=summary,warnings=warnings)
    blobs[MANIFEST] = (json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2)+"\n").encode("utf-8")
    out.mkdir(parents=True,exist_ok=False)
    for name,payload in blobs.items():
        path = checked_path(out/name,new=True)
        with path.open("xb") as stream:
            stream.write(payload)
    return verify(out)


def verify(out: Path) -> dict:
    """Reparse the package without reopening any original inputs or interpreting paths."""
    out = checked_path(out)
    report = _object(read_local(out/MANIFEST))
    require(report.get("schema")==SCHEMA and report.get("native_verified") is False
            and report.get("scope")=="file_only", "不是受支持的文件级交换清单")
    checks, meta = report.get("source_sha256"), report.get("metadata")
    require(isinstance(checks,dict) and set(checks)=={"road.json",*INPUTS}
            and all(isinstance(x,str) and re.fullmatch("[0-9a-f]{64}",x) for x in checks.values()),
            "输入指纹清单无效")
    require(isinstance(meta,dict) and all(type(meta.get(k)) in (int,float) for k in
            ("start_station_m","horizontal_m","along_m","centerline_missing_m","platform_width_m"))
            and meta["centerline_missing_m"] >= 0 and meta["platform_width_m"] > 0, "里程或宽度元数据错误")
    require(all(isinstance(meta.get(k), str) and meta[k].strip() for k in ("crs","z_datum"))
            and (meta.get("source") is None or isinstance(meta["source"], str)), "缺少坐标和高程基准或来源说明无效")
    blobs = {name:read_local(out/name) for name in TABLES}
    expected, entities, summary, warnings = _products(blobs,meta)
    claimed = report.get("files")
    require(isinstance(claimed,dict) and set(claimed)==set(blobs)|set(expected), "清单文件名错误")
    require({p.name for p in out.iterdir()} == set(claimed)|{MANIFEST}, "目录文件缺失或有额外文件")
    actual = {name:read_local(out/name) for name in expected}
    for name, content in (blobs|actual).items():
        require(claimed[name] == sha(content), f"{name} 指纹不符")
    require(actual == expected, "交换文件与坐标表重新构造的结果不符")
    require(report.get("summary")==summary and report.get("warnings")==warnings, "摘要或警示与复核不符")
    _reread(actual,entities,summary,blobs)
    return _result(out,report)
