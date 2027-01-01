"""Build the ten synthetic A3 selector previews in memory, never from a project."""
from __future__ import annotations

from contextlib import contextmanager
import json
from pathlib import Path
import re
import sys


_HERE = Path(__file__).resolve().parent
_AI = _HERE / 'ai'


@contextmanager
def _kit():
    # The test fixtures also prepend their own sibling modules when imported.
    saved = sys.path[:]
    root = _HERE.parent
    try:
        sys.path[:0] = [str(root / 'tests'), str(root / 'skills/mining-cad/scripts'),
                        str(root / 'skills/3dmine-control/scripts')]
        import test_cad_assess as kit
        yield kit
    finally:
        sys.path[:] = saved


def _pages(kit):
    """Same unstyled, in-memory examples as reference/build.py fixture_checks."""
    kit.plot._fonts()
    cad = kit.cad
    mine = kit.underground()
    # The report reader validates the entire book before returning its P01.
    report = kit.cad_report.read_sheets(
        (code, kit.geo.plot(mine, code=code, **options).encode()) for code, options in [
            ('P01', {}), ('A–A′', dict(section=True)), ('L01', dict(plane=15)),
            ('M00', dict(section=True, detail=True)), ('M01', dict(plane=15, detail=True))])
    return {
        'OP-01': cad.pit_sheet(kit.pit_model(), '露天', 'a'*64),
        'OP-02': kit.cad_pit_section.pit_section_sheet(kit.surface(), '露天', 'a'*64),
        'UG-01': cad.mine_sheet(kit.mine_state(), 1, False),
        'UG-02': cad.mine_sheet(kit.mine_state(), 1, True),
        'UG-03': cad.normal_sheet(kit.mine_state(), 1),
        'UG-04': kit.cad_vent.vent_sheet(kit.example(), 1),
        'RD-01': kit.plan(kit.road()),
        'RD-02': cad.cross_sheet(kit.road(), '合成路线', 'a'*64, 1, series=True),
        'RD-03': kit.profile(kit.model([(0, 100, 101), (50, 102, 101)])),
        'REPORT': report[0],
    }


def _target(binding, editable):
    if binding is None:
        return ''
    scope, key, field = binding
    if scope == 'layers' and key:
        fields = editable['layers'].get(key, {}).get('base', {})
    elif scope == 'legend' and key:
        fields = editable['legend']['items'].get(key, {}).get('fields', ())
    elif scope in ('legend', 'frame') and not key:
        fields = editable[scope]['fields']
    else:
        raise ValueError('未知的样页选择范围。')
    if field not in fields:
        raise ValueError('样图拾取目标与可编辑清单不一致。')
    return scope + '/' + key if key else scope


def _caption(op):
    value = op['value']
    # Native title blocks print the first 11 digits of a synthetic digest.
    # The P01 note refers to sidecars that are not part of this offline guide.
    if op['layer'] == 'TITLE':
        if re.fullmatch('[0-9a-fA-F]{11}', value):
            return '教学样例'
        if 'coordinates.csv' in value and 'geometry.json' in value:
            return '按东、北坐标投影，标签择位显示。图中工程量仅供虚构教学演示。'
    if re.search(r'[0-9a-fA-F]{11,}|[\\／]|://|[A-Za-z]:/|(?:^|\s)(?:\.\.?)?/\S', value):
        raise ValueError('样图中含未过滤的索引或路径。')
    return value


def _mm(value):
    value = round(value, 3)
    return int(value) if value == int(value) else value


def _primitive(plot, op, mono, target):
    """Whitelist only paint properties. No layer records, model units or file data."""
    kind = op['type']
    item = dict(type=kind, target=target)
    for name, gray in (('color', 'gray'), ('fill', 'grayFill')):
        if op.get(name):
            item[name] = op[name]
            if mono[name] != op[name]:
                item[gray] = mono[name]
    if kind == 'path':
        item.update(xy=[[_mm(x), _mm(y)] for x, y in op['xy']], closed=op['closed'])
        if op.get('dash') and op['color']:
            item['dash'] = list(op['dash'])
    else:
        item.update(x=_mm(op['x']), y=_mm(op['y']))
        if kind == 'circle':
            item['radius'] = op['radius']
            if 'symbol' in op:
                item['symbol'] = op['symbol']
        elif kind == 'text':
            value = _caption(op)
            item.update(value=value, size=op['size'], align=op['align'], bold=op['bold'],
                        textLength=_mm(plot.text_width(value, op['size'], op['bold'])))
        else:
            raise ValueError('未知的样图图元类型。')
    if kind != 'text' and op['color']:
        item['width'] = op['width']
    return item


def _model(kit, page, check):
    catalog = kit.ink.describe(page)
    if catalog['family'] != check['page_family'] or check['mono']:
        raise ValueError('清单与彩色样图的图种不一致。')
    # Resolve before converting logical symbols. The workbench handles heading,
    # mark and caption indices via cad_keys.entries, including multi-path signs.
    pick = kit.ink.pick_resolver(page, {}, catalog)
    color = kit.plot._indexed_primitives(page, False)
    mono = kit.plot._indexed_primitives(page, True)
    result = []
    for (i, op), (j, gray) in zip(color, mono, strict=True):
        if (i, op['type'], op['layer']) != (j, gray['type'], gray['layer']):
            raise ValueError('彩色与灰度样图的绘制顺序不一致。')
        target = _target(pick(i, op), check['editable'])
        result.append(_primitive(kit.plot, op, gray, target))
    return result


def build() -> dict:
    """Return visible primitives by index order, in mm from the A3 top left.

    Draw on white paper. For monochrome use gray/grayFill if present, otherwise
    retain color/fill. An absent stroke or fill means no paint on that channel.
    """
    index = json.loads((_AI / 'index.json').read_text(encoding='utf-8'))
    with _kit() as kit:
        pages = _pages(kit)
        if (kit.plot.PAPER != (420, 297) or index['fixtures'] != 'synthetic'
                or set(index['sheets']) != pages.keys()):
            raise ValueError('A3 教学样图与离线索引不一致。')
        result = {}
        for code in index['sheets']:
            check = json.loads((_AI / 'checks' / (code + '.json')).read_text(encoding='utf-8'))
            if check['sheet'] != code:
                raise ValueError('教学样图与清单编号不一致。')
            result[code] = _model(kit, pages[code], check)
        return result
