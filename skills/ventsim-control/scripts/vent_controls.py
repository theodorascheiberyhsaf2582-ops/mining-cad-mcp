"""Passive ventilation controls on a fixed set of rectangular airways.

A resistance is the *additional*, bidirectional, quadratic loss at reference
density. A sealed stopping is a zero-through-flow constraint, never a large
finite loss in the independent solver. No commands to physical devices.
"""
from __future__ import annotations

import math
import re
import uuid

LABELS = {
    "door": ("风门", "Door", {"open": "开启", "closed": "关闭有漏风"}),
    "stopping": ("密闭", "Seal", {"sealed": "完全密闭", "leaky": "有漏风"}),
    "regulator": ("调节风窗", "Reg", {"open": "全开", "throttled": "调节中"}),
    "curtain": ("风帘", "Curt", {"raised": "掀起", "lowered": "放下"}),
}
# Descriptive metadata only. Absence means unverified, never an inferred type.
DOOR_TYPES = {"ordinary": "普通风门", "automatic": "自动风门", "regulating": "调节风门"}
RESISTIVE = frozenset(("closed", "leaky", "throttled", "lowered"))
PROPERTIES = frozenset(("kind", "state", "position", "resistance_ns2_m8", "basis"))
# Input marker in the pinned template. DESIGN 6 writes 1000 after solving
# a blocked airway, with Type 1, exactly zero Q and a finite pressure delta.
NATIVE_BLOCK = 1.e9
SAVED_BLOCK = 1000.
# DESIGN 6.0.1.8 can use this different marker after the presets grid
# was applied. Never infer a stopping from a large finite resistance.
GRID_BLOCK = 750000100.


def _need(condition, message):
    if not condition:
        raise ValueError(message)


def _number(x):
    return type(x) in (int, float) and 0 <= x <= 1.e9 and math.isfinite(x)


def validate(item):
    _need(type(item) is dict and PROPERTIES <= item.keys() <= PROPERTIES | {"door_type"},
          "设施需给出类型、状态、位置、附加风阻和依据。")
    kind, state = item["kind"], item["state"]
    _need(type(kind) is str and kind in LABELS and type(state) is str and state in LABELS[kind][2],
          "设施与状态不匹配。")
    if "door_type" in item:
        _need(kind == "door", "只有风门可以记录门型。")
        _need(type(item["door_type"]) is str and item["door_type"] in DOOR_TYPES,
              "门型须为普通风门、自动风门或调节风门，待核时省略门型。")
    basis = item["basis"]
    _need(type(basis) is str and 0 < len(basis) <= 96 and basis == basis.strip() and
          all(ch.isprintable() or ch == "\u3000" for ch in basis), "请填 1～96 字的设施取值依据。")
    where = item["position"]
    _need(_number(where) and 0 < where < 1, "设施应位于支路两端之间，请给出从设计起点起算的比例。")
    r = item["resistance_ns2_m8"]
    _need(_number(r), "附加风阻应为有限的非负数。")
    if state in RESISTIVE:
        _need(0 < r < NATIVE_BLOCK, "请给出正的等效附加风阻，单位为 N·s²/m⁸。")
    else:
        _need(r == 0, "全开、掀起和完全密闭均填 0，完全密闭单独按零通流处理。")
    return item


def valid(item):
    if item is None:
        return True
    try:
        validate(item)
    except (ValueError, TypeError, OverflowError):
        return False
    return True


def caption(item):
    if item is None:
        return "无设施"
    name, _, states = LABELS[item["kind"]]
    if item["kind"] == "door":
        if "door_type" not in item:
            return f"风门（门型待核，{states[item['state']]}）"
        name = DOOR_TYPES[item["door_type"]]
    return f"{name}（{states[item['state']]}）"


def blocked(edge):
    return (edge.get("control") or {}).get("state") == "sealed"


def extra(edge):
    return (edge.get("control") or {}).get("resistance_ns2_m8", 0.)


def loss(edge, length):
    w, h = edge["width"], edge["height"]
    return edge["k"] * length * 2*(w+h)/(w*h)**3 + extra(edge)


def native_r(edge, length):
    return NATIVE_BLOCK if blocked(edge) else loss(edge,length)


def point(start, end, ratio):
    return [a + (b-a)*ratio for a,b in zip(start,end)]


def summary(edge, start, end, flow=None):
    item = validate(edge["control"])
    closed = blocked(edge)
    return dict(item, airway_id=edge["id"], label=caption(item), blocked=closed,
                point_m=point(start,end,item["position"]),
                total_resistance_ns2_m8=None if closed else loss(edge,math.dist(start,end)),
                flow_m3s=flow, extra_drop_pa=None if closed or flow is None else extra(edge)*flow**2)


def native_name(edge):
    # One preset per controlled leg. No free text, paths or basis in native fields.
    return LABELS[edge["control"]["kind"]][1] + str(edge["id"]).zfill(3)


def native_presets(lines, edges):
    """Create additional resistances from the verified template layout."""
    present = [e for e in edges if "control" in e]
    if not present:
        return {}
    _need(len(present) <= 250, "一次最多导出 250 处通风设施。")
    i, end = lines.index("RESISTANCES"), lines.index("END\tRESISTANCES")
    original = [x.split("\t") for x in lines[i+1:end]]
    _need(original and len(original[0])==12 and original[0][0]=="2" and original[0][8]=="1.2",
          "未识别的原生风阻预设结构。")
    used = {int(row[0]) for row in original}
    next_id = max(used | {1}) + 1
    result, additions = {}, []
    for e in sorted(present,key=lambda e:e["id"]):
        validate(e["control"])
        _need("fixed_flow_m3s" not in e, "禁止在定风量边界上布置设施。")
        if blocked(e):
            result[e["id"]] = 1
        elif extra(e):
            row = original[0].copy()
            row[0], row[1] = str(next_id), native_name(e)
            row[2] = row[9] = format(extra(e), ".15g")
            row[10] = str(uuid.uuid4())
            additions.append("\t".join(row))
            result[e["id"]] = next_id
            next_id += 1
        else:
            result[e["id"]] = 0
    lines[end:end] = additions
    return result


def preset_record(table, line, *, display_rows=None):
    """Only read resistance records, never follow pointers or embedded actions."""
    data = line.split("\t")
    if not data or not re.fullmatch(r"[0-9]{1,8}", data[0]):
        return
    key = int(data[0])
    _need(len(table) < 4096 and key not in table, "风阻预设数量异常或编号重复。")
    # Column 4 is 0 in the factory table and the display row (not the
    # resistance ID) after accepting the preset editor. Collect ALL rows.
    if display_rows is not None:
        display_rows.append(data[4] if len(data)==12 else None)
    if len(data) != 12 or len(data[1]) > 80 or any(len(x)>128 for x in data[2:]):
        table[key] = None
        return
    # Only the subset understood here can be used for controlled interchange.
    if not re.fullmatch(r"(Door|Seal|Reg|Curt)[0-9]{3,10}", data[1]):
        table[key] = None
        return
    _need(data[4]=="0" or display_rows is not None, "单行不能确认预设显示顺序。")
    _need(all(float(data[k]) == 0 for k in (3,7)) and data[5].lower() == "false"
          and not data[6] and data[11].lower() == "false" and float(data[8]) == 1.2
          and math.isfinite(float(data[2])) and float(data[2])>0
          and math.isclose(float(data[9]),float(data[2]),rel_tol=1.e-6),
          "设施预设不能包含反向、线性、密度或通行设置的变化。")
    table[key] = dict(name=data[1], resistance_ns2_m8=float(data[2]))


def verified_grid(table, display_rows):
    """A numbered editor table must be a complete one-based permutation."""
    if not display_rows or all(x=="0" for x in display_rows):
        return False
    ok = (len(table)==len(display_rows) and
          set(display_rows)=={str(i) for i in range(1,len(table)+1)})
    _need(ok or not any(table.values()), "风阻预设显示行号重复、缺失或越界，请复核副本。")
    return ok


def saved_block_marker(info, row):
    """The grid marker must have both its native block flag and matching total."""
    if (info.get("resistance_grid_numbered") and
            int(row.get("Resistance Type","0"))==1 and float(row["Quantity"])==0 and
            float(row["Resistance"])==GRID_BLOCK and float(row.get("Resistance Total","nan"))==GRID_BLOCK):
        return GRID_BLOCK
    return SAVED_BLOCK


def note(edge):
    item=edge["control"]
    return f"MC {native_name(edge)} {item['state']} at {item['position']:.8g} from {edge['from']}"


def same_device(item, issued):
    """Position-only copies must match every other field in both directions."""
    return (item is not None and issued is not None and valid(item) and valid(issued)
            and dict(item, position=issued["position"]) == issued)


def at_position(item, issued, ratio, tag):
    """Keep both reviewed inputs and exact undo values across display rounding."""
    _need(_number(ratio) and 0 < ratio < 1, tag+" 设施位置必须在风路两端之间。")
    _need(same_device(item, issued), tag+" 设施类型、门型、状态或取值与定位副本不符。")
    for candidate in (item,issued):
        if math.isclose(ratio,candidate["position"],rel_tol=1.e-6,abs_tol=1.e-7):
            return dict(candidate)
    # Icon positions are decimal fractions. Use the same resolution in both
    # editors to avoid reporting a conflict on one rounded, shared position.
    pos=round(ratio,7)
    _need(0 < pos < 1, tag+" 设施离端点太近，不能在两端可靠还原。")
    return validate(dict(item,position=pos))


def check_saved_loss(edge, info, row, *, issued_at=None):
    """Edits can change the dimensions. Compare against the actual file values."""
    candidate=dict(edge, width=float(row["Width"]), height=float(row["Height"]), k=float(row["kFactor"]))
    verify_native(candidate,info,row,issued_at=issued_at)
    if not blocked(candidate):
        area=float(row["Area"])
        _need(area>0 and math.isclose(float(row["Resistance"]), float(row["kFactor"])*
              float(row["Length"])*float(row["Perimeter"])/area**3+extra(candidate),
              rel_tol=1.e-5,abs_tol=1.e-9),
              f"V{edge['id']:03d} 存档风阻与断面、长度或设施不一致，请重新计算后保存。")


def saved_control(edge, info, row, *, issued=None):
    """Only accept changes to the bound preset on a dedicated editor copy.

    A bare index is not a facility type. New installations, removal, switching
    kinds and changing a sealed stopping require an explicit workbench preview.
    """
    item=edge.get("control")
    if not item:
        return None
    key=int(row.get("Resistance Type","0"))
    tag=f"V{edge['id']:03d}"
    # A resistance-only edit cannot add, remove or restore a door annotation.
    _need(issued is None or (valid(issued) and issued.get("door_type") == item.get("door_type")),
          tag+" 门型与本轮副本不符，请重新核对设施。")
    _need(row.get("Notes")==note(edge),tag+" 设施标记与本轮副本不符。")
    if blocked(edge) or not extra(edge):
        return item
    preset=info.get("control_presets",{}).get(key)
    _need(key>1 and preset and preset["name"]==native_name(edge),
          tag+" 设施类型或预设已替换。请在工作台预览开闭、替换或拆除。")
    value=preset["resistance_ns2_m8"]
    if math.isclose(value,extra(edge),rel_tol=2.e-6,abs_tol=1.e-12):
        return item
    # Returning a dedicated editor copy to its issued value must also
    # recover its reviewed basis, without inventing a second provenance.
    if (issued and all(issued[k]==item[k] for k in ("kind","state","position")) and
            math.isclose(value,issued["resistance_ns2_m8"],rel_tol=2.e-6,abs_tol=1.e-12)):
        return validate(dict(issued))
    return validate(dict(item,resistance_ns2_m8=value,basis="本轮 Ventsim 副本保存的 "+native_name(edge)+" 预设，待复核"))


def reverse_position(edge, row):
    """Apply only after the two native endpoints have both been reversed."""
    if "control" in edge:
        position=float(row.get("iconpos","nan"))
        _need(0<position<1, f"V{edge['id']:03d} 的反向设施位置无效。")
        row["iconpos"]=str(1-position)


def verify_native(edge, info, row, *, issued_at=None):
    """Require the matching preset, not just a coincident saved total."""
    key = int(row.get("Resistance Type", "0"))
    tag = f"V{edge['id']:03d}"
    if "control" in edge:
        # In an explicit positioning group the note is an immutable issuance
        # marker. Compare that note to the issued device, iconpos to the live one.
        original=edge
        if issued_at is not None:
            at_position(edge["control"],issued_at,edge["control"]["position"],tag)
            original=dict(edge,control=issued_at)
        _need(row.get("Notes")==note(original), tag+" 设施类型、状态或位置标记与方案不符。")
        _need("iconpos" in row and math.isclose(float(row["iconpos"]),edge["control"]["position"],
              rel_tol=1.e-6,abs_tol=1.e-7), tag+" 设施位置偏离设计，请在工作台复核。")
    if blocked(edge):
        _need(key==1 and abs(float(row["Quantity"])) <= 1.e-9,
              tag+" 完全密闭须使用原生阻断状态且风量为零。")
        _need(float(row["Resistance"]) in (NATIVE_BLOCK,saved_block_marker(info,row)),
              tag+" 的密闭标记不符合原生档或已重算档。")
        return
    elif extra(edge):
        preset = info.get("control_presets", {}).get(key)
        _need(key>1 and preset and preset["name"]==native_name(edge)
              and math.isclose(extra(edge),preset["resistance_ns2_m8"],rel_tol=2.e-6,abs_tol=1.e-12),
              tag+" 的设施预设或附加风阻与方案不符，请复核。")
    else:
        _need(key==0, tag+" 出现当前方案没有记录的风阻设施。")
    if "control" in edge:
        _need("Resistance Type" in row and math.isclose(
              native_r(edge,float(row["Length"])),float(row["Resistance"]),rel_tol=2.e-5,abs_tol=1.e-9),
              tag+" 的原生总风阻与设施及摩擦参数不符。")
