"""Read-only bindings for the workbench's original, unstyled A3 operations.

Sheet.legend, road_sheet and design_geometry.plot emit a symbol immediately
before its caption. Match this pair by schema and caption, never by colour,
page coordinates or the position of an item in a particular example.
"""
from __future__ import annotations

from collections import Counter
import re


_DRAWINGS = {'OP-01', 'OP-02', 'UG-01', 'UG-02', 'UG-03', 'UG-04', 'RD-01', 'RD-02', 'RD-03'}
_REPORTS = {'PLAN', 'SECTION', 'BENCH', 'LEVEL', 'BLOCK_SECTION', 'BLOCK_PLAN'}


def family(code):
    """Group serial pages while keeping distinct templates independent."""
    if not isinstance(code, str):
        return 'OTHER'
    if code in _DRAWINGS:
        return code
    if re.fullmatch(r'RD-02-[0-9]{4,8}', code):
        return 'RD-02'
    if code == 'P01':
        return 'PLAN'
    if code == 'A–A′':
        return 'SECTION'
    if code == 'M00':
        return 'BLOCK_SECTION'
    if re.fullmatch(r'[BLM](?:0[1-9]|[1-9][0-9]{1,2})', code):
        return {'B': 'BENCH', 'L': 'LEVEL', 'M': 'BLOCK_PLAN'}[code[0]]
    return 'OTHER'


_LAYERS = {
    'FRAME': '图框与分隔线', 'PAPER': '图纸底色', 'TITLE': '图名与图签',
    'SCALE': '比例尺', 'NORTH': '指北针', 'GRID': '坐标网', 'GRID_BORDER': '坐标网边框',
    'GRID_TEXT': '坐标注记', 'PANEL': '分栏底色', 'PANEL_TEXT': '分栏标题',
    'LEGEND': '图例', 'LEGEND_TEXT': '图例文字', 'NOTES': '图纸说明',
    'TABLE': '表格线与底色', 'TABLE_LINE': '表格分隔线', 'TABLE_TEXT': '表格文字',
    'INSET_TITLE': '附图与附表标题', 'CONTROL': '控制点', 'ANCHOR': '引注锚点',
    'LEADER': '引线', 'LABEL': '引注文字', 'LABEL_BOX': '注记底框',
    'DIM': '尺寸线', 'DIM_TEXT': '尺寸文字', 'DIMENSION': '主图尺寸线',
    'DIM_ARROW': '尺寸箭头', 'DIM_LABEL': '主图尺寸文字',
    # OP-01 and OP-02
    'SURFACE_LIMIT': '地表模型边界', 'CONTOUR': '地形等高线', 'CONTOUR_TEXT': '等高线注记',
    'PIT_RIM': '采场境界', 'BENCH_CREST': '台阶坡顶线', 'BENCH_TOE': '台阶坡脚线',
    'SLOPE_TICK': '坡向短线', 'LEVEL_LABELS': '台阶标高', 'ROAD_AXIS': '环坑道路中线',
    'ROAD_EDGE': '道路外缘', 'PLANT_YARD': '工业场地台坪', 'BUILDING': '厂房与转运站',
    'TURNING_PAD': '坑底回车场', 'SILO': '料仓', 'CONVEYOR': '连廊',
    'STOCKPILE': '露天料堆', 'MINERAL_BAND': '矿化带',
    'PIT_SEC_TERRAIN': '外围地表', 'PIT_SEC_SLOPE': '台阶坡面',
    'PIT_SEC_BENCH': '平台与采场上缘', 'PIT_SEC_ROAD': '螺旋坡道路基',
    'PIT_SEC_FLOOR': '坑底与接坡', 'PIT_LOCATOR': '剖面位置示意',
    'PIT_DIRECTION': '剖面方向', 'PIT_TICK': '剖面标高刻度',
    'PIT_SECTION_ID': '剖切位置说明', 'PIT_SECTION_WARN': '交线复核提示',
    # UG-01 to UG-03
    'FOCUS_AXIS': '选中巷段轴线', 'FOCUS_BOUNDARY': '选中巷段轮廓', 'FOCUS_NODE': '选中巷段端点',
    'DRIFT_BOUNDARY': '巷道投影轮廓', 'LEVEL_AXIS': '近水平轴线', 'RAMP_AXIS': '有高差轴线',
    'VERTICAL': '垂直轴线符号', 'JUNCTION': '巷道交点',
    'SECTION_EDGE': '断面插图轮廓', 'SECTION_REF': '断面插图参考线',
    'SECTION_PROFILE': '法向断面轮廓', 'SECTION_CENTER': '断面坐标轴',
    'SECTION_ORIGIN': '断面原点', 'SECTION_LABEL': '断面原点注记', 'SECTION_POINT': '断面顶点',
    # UG-04
    'VENT_AXIS': '风路设计轴线', 'VENT_FOCUS': '选中风路', 'VENT_NODE': '风路端点',
    'VENT_ANCHOR': '设施定位点', 'VENT_LABEL': '风路引注', 'VENT_DETAIL': '选中风路详情',
    'VENT_REGISTER': '风路复核表', 'VENT_DOOR': '风门', 'VENT_REGULATOR': '调节风窗',
    'VENT_STOPPING': '密闭', 'VENT_CURTAIN': '风帘', 'VENT_FORWARD': '正向风量',
    'VENT_REVERSE': '反向风量', 'VENT_ZERO': '零或近零风量', 'VENT_MISSING': '风量缺测或冲突',
    # RD-01 to RD-03
    'ALIGNMENT': '路线中线', 'TERRAIN_20M': '地形等高线（20 m）', 'PAVEMENT_EDGE': '行车道面边界',
    'OPEN_END': '待核断面', 'SELECTED': '所选中桩', 'STA_MARK': '桩位标记',
    'STATION_RULE': '桩号表格线', 'STATION_TABLE': '桩号表文字',
    'DESIGN_LINE': '设计横断线', 'DESIGN_VERTEX': '设计断点', 'EXISTING_GROUND': '原地面线',
    'CENTER_LINE': '中桩参考线', 'CENTER': '中桩设计点', 'CENTER_GROUND': '中桩地面点',
    'CENTER_DIFFERENCE': '中桩高差线', 'CENTER_READING': '中桩高差读数',
    'ENDPOINT': '横断面端点', 'GAP_LINE': '待核端点高差', 'GAP_POINT': '待核端点地面点',
    'PROFILE_GRID': '纵断面网格', 'PROFILE_TEXT': '纵断面坐标注记',
    'PROFILE_TRACE': '中桩设计高程', 'PROFILE_GROUND': '中桩原地面高程',
    'PROFILE_SELECTED': '当前桩标记', 'PROFILE_SCALE': '纵横比例', 'PROFILE_VALUE': '中桩读数',
    # cad_report._INK and cad_report._layer
    'SUMMARY': '图内汇总', 'SECTION_TABLE': '剖面控制点表', 'BLOCK_TEXT': '块体注记',
    'LINEWORK': '其他图线', 'SLOPE': '坡向短线', 'ORE': '输入矿石块',
    'WASTE': '输入废石块', 'UNCLASSIFIED': '未分类块', 'SLICE': '给定标高设计轮廓',
    'BOUNDARY': '矿权平面界线', 'SECTION_AXIS': '剖切位置', 'TOE': '台阶坡脚',
    'CREST': '台阶坡顶', 'CONTACT': '地表交迹片段', 'ROAD': '道路参考中心线',
    'STOPE': '采场边界', 'ACCESS': '主开拓中心线', 'DRIFT': '巷道中心线',
    'LEVEL': '给定水平', 'TERRAIN': '输入地形', 'PIT': '理想境界',
    'CAP': '理想顶界', 'CUT': '地形限高内切方',
}


def label(layer):
    """Keep an unfamiliar layer identifiable, including generated DXF fill layers."""
    if not isinstance(layer, str):
        return ''
    if layer.startswith('FILL_') and layer[5:] in _LAYERS:
        return _LAYERS[layer[5:]] + '填充'
    return _LAYERS.get(layer, layer)


# The captions are a contract with the original generators, independent of
# user-facing layer names. Equivalent captions share a saved style key.
_MINE = {
    '选中巷段': 'FOCUS_AXIS', '近水平轴线  |ΔZ| ≤ 0.01 m': 'LEVEL_AXIS',
    '有高差轴线  |ΔZ| > 0.01 m': 'RAMP_AXIS', '可核对的断面投影轮廓': 'DRIFT_BOUNDARY',
}
_CAPTIONS = {
    'OP-01': {
        '地表模型边界': 'SURFACE_LIMIT', '地形等高线': 'CONTOUR', '采场境界': 'PIT_RIM',
        '台阶坡顶线': 'BENCH_CREST', '台阶坡脚线': 'BENCH_TOE', '环坑道路中线': 'ROAD_AXIS',
        '道路外缘': 'ROAD_EDGE', '工业设施及矿化带': 'INDUSTRY_AND_MINERAL',
    },
    'OP-02': {
        '外围地表': 'PIT_SEC_TERRAIN', '台阶坡面': 'PIT_SEC_SLOPE', '平台与采场上缘': 'PIT_SEC_BENCH',
        '螺旋坡道路基': 'PIT_SEC_ROAD', '坑底与接坡': 'PIT_SEC_FLOOR',
    },
    'UG-01': _MINE, 'UG-02': _MINE,
    'RD-01': {
        '路线中线': 'ALIGNMENT', '行车道面边界': 'PAVEMENT_EDGE', '地形等高线  /  20 m': 'TERRAIN_20M',
        '待核断面': 'OPEN_END', '所选中桩': 'SELECTED',
    },
    'RD-02': {
        '设计横断线': 'DESIGN_LINE', '原地面线': 'EXISTING_GROUND',
        '中桩参考线': 'CENTER_LINE', '待核端点高差': 'GAP_LINE',
    },
    'RD-03': {
        '中桩设计高程': 'PROFILE_TRACE', '中桩原地面高程': 'PROFILE_GROUND',
        '原地面缺测，未绘线': 'PROFILE_GROUND', '当前桩号': 'PROFILE_SELECTED',
    },
}
_REPORT = {
    '输入矿石块': 'ORE', '输入废石块': 'WASTE', '未分类块': 'UNCLASSIFIED',
    '给定标高设计轮廓': 'SLICE', '矿权平面界线': 'BOUNDARY', 'A–A′ 剖切位置': 'SECTION_AXIS',
    '台阶坡脚': 'TOE', '台阶坡顶': 'CREST', '地表交迹片段': 'CONTACT',
    '道路参考中心线': 'ROAD', '采场边界': 'STOPE', '主开拓中心线': 'ACCESS',
    '巷道中心线': 'DRIFT', '给定水平': 'LEVEL', '输入地形': 'TERRAIN',
    '理想境界': 'PIT', '理想顶界': 'CAP', '地形限高内切方': 'CUT',
}
_DOTS = {'OPEN_END', 'SELECTED'}
_SWATCHES = {'ORE', 'WASTE', 'UNCLASSIFIED', 'CUT'}

# Paper symbols only. The two calibration origins, shaft crosshairs,
# vertical ventilation axes and the surveyed RD-03 profile keep native circles.
_SYMBOLS = {
    'UG-01': {'FOCUS_NODE', 'JUNCTION'}, 'UG-02': {'FOCUS_NODE', 'JUNCTION'},
    'UG-03': {'SECTION_POINT'}, 'UG-04': {'VENT_NODE', 'VENT_ANCHOR'},
    'RD-01': {'OPEN_END', 'SELECTED', 'STA_MARK', 'PROFILE_SELECTED', 'LEGEND'},
    'RD-02': {'DESIGN_VERTEX', 'CENTER_GROUND', 'ENDPOINT', 'GAP_POINT'},
}


def symbol_allowed(fam, layer):
    if fam in _REPORTS:
        return layer not in {'FRAME', 'PAPER', 'TITLE', 'LEGEND', 'LABEL_BOX'}
    return (layer == 'ANCHOR' and fam in _DRAWINGS and fam != 'RD-03' or
            layer in _SYMBOLS.get(fam, ()))


def entries(sheet):
    """Return original legend pairs in paint order. Skip ambiguous bindings."""
    if not isinstance(sheet, dict) or not isinstance(sheet.get('ops'), (list, tuple)):
        return []
    kind = family(sheet.get('code'))
    report = kind in _REPORTS
    captions = _REPORT if report else _CAPTIONS.get(kind)
    if kind == 'UG-04':
        from cad_vent import LEGEND
        captions = {item[0]: key for key, item in LEGEND.items()}
    if not captions:
        return []
    ops = sheet['ops']
    layers = set()
    pairs = []
    counts = Counter()
    for i, op in enumerate(ops):
        if not isinstance(op, dict) or not isinstance(op.get('layer'), str):
            return []
        if op.get('type') in ('circle', 'path'):
            layers.add(op.get('layer'))
            continue
        if not i or op.get('type') != 'text' or op.get('layer') != ('LEGEND' if report else 'LEGEND_TEXT'):
            continue
        caption = op.get('value')
        key = captions.get(caption) if isinstance(caption, str) else None
        if not key:
            continue
        counts[key] += 1
        if kind == 'UG-04':
            # Every legend symbol is a sequence of paths immediately before
            # the caption, delimited by the preceding caption or panel title.
            first = i - len(LEGEND[key][3])
            if first < 0 or first and ops[first-1].get('layer') == 'LEGEND':
                continue
            marks = list(range(first, i))
            if all(ops[j].get('layer') == 'LEGEND' and ops[j].get('type') == 'path' for j in marks):
                pairs.append(dict(key=key, label=caption, layer='', mark=marks, text=i))
            continue
        mark = ops[i-1]
        if mark.get('layer') != 'LEGEND' or mark.get('type') != ('circle' if key in _DOTS else 'path'):
            continue
        if bool(mark.get('closed')) != (key in _SWATCHES):
            continue
        pairs.append(dict(key=key, label=caption, layer='', mark=[i-1], text=i))
    # A printed key may describe absent geometry (e.g. an unchecked ground
    # profile). The combined industrial legend has no single representative layer.
    for pair in pairs:
        key = pair['key']
        if key in layers and key in _LAYERS and pair['label'] != '原地面缺测，未绘线':
            pair['layer'] = key
    return [pair for pair in pairs if counts[pair['key']] == 1]


_ALIASES = {
    'UG-01': {'FOCUS_NODE': 'FOCUS_AXIS', 'FOCUS_BOUNDARY': 'FOCUS_AXIS'},
    'UG-02': {'FOCUS_NODE': 'FOCUS_AXIS', 'FOCUS_BOUNDARY': 'FOCUS_AXIS'},
    'RD-02': {'DESIGN_VERTEX': 'DESIGN_LINE', 'CENTER_GROUND': 'EXISTING_GROUND',
              'GAP_POINT': 'GAP_LINE'},
}


def linked(sheet):
    """Map non-text drawing operations to a single optional legend override.

    Only link present entries with real geometry. Separate text, callouts,
    tables, frames and inset axes keep their own layer styles.
    """
    keys = {e['key'] for e in entries(sheet) if e['layer']}
    if not keys:
        return {}
    kind = family(sheet['code'])
    aliases = _ALIASES.get(kind, {})
    result = {}
    endpoints, selected, anchors = [], [], []
    for i, op in enumerate(sheet['ops']):
        layer, shape = op.get('layer'), op.get('type')
        if kind == 'UG-04' and layer == 'VENT_ANCHOR' and shape == 'circle':
            anchors.append(i)
            continue
        if kind == 'RD-03' and layer == 'PROFILE_SELECTED' and shape == 'circle':
            selected.append(i)
            continue
        if kind == 'RD-02' and layer == 'ENDPOINT' and shape == 'circle':
            endpoints.append(i)
            continue
        key = aliases.get(layer, layer)
        if shape in ('circle', 'path') and key in keys:
            result[i] = key

    # UG-04 paints the focus last. Only located controls receive an anchor.
    if anchors:
        info = sheet.get('vent')
        rows = info.get('rows') if isinstance(info, dict) else None
        if isinstance(rows, list) and all(isinstance(row, dict) for row in rows):
            located = [r for r in reversed(rows) if r.get('point_m') is not None]
            if len(located) == len(anchors):
                for i, r in zip(anchors, located):
                    key = 'VENT_'+str(r.get('kind')).upper()
                    if key in keys:
                        result[i] = key
    # cross_sheet emits exactly two endpoints and two statuses in left/right order.
    if 'GAP_LINE' in keys and len(endpoints) == 2:
        cross = sheet.get('cross')
        status = cross.get('status') if isinstance(cross, dict) else None
        if isinstance(status, (list, tuple)) and len(status) == 2:
            for i, state in zip(endpoints, status):
                if state == '待核':
                    result[i] = 'GAP_LINE'
    # _chart emits the optional ground circle first and the design dot last.
    # Their shared layer also holds the current station line and caption.
    profile = sheet.get('longitudinal')
    if selected and isinstance(profile, dict) and 'ground' in profile:
        has_ground = profile['ground'] is not None
        if len(selected) == 1 + has_ground:
            if 'PROFILE_TRACE' in keys:
                result[selected[-1]] = 'PROFILE_TRACE'
            if has_ground and 'PROFILE_GROUND' in keys:
                result[selected[0]] = 'PROFILE_GROUND'
    return result
