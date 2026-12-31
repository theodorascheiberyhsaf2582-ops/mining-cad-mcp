"""Render a proposed preset on the same sealed preview. Never publish or edit a library."""
from __future__ import annotations

from collections import Counter
import json
import re

import cad_appearance as ink
import cad_assess
import cad_keys
import cad_plot as plot
import cad_style_transfer as transfer


def validate(args):
    """The trial is strictly subordinate to one live, fully specified preview."""
    t = args['trial']
    ink.need(args.get('task') == 'preview' and args.get('review') is True and
             args.get('vectors') is True and type(args.get('styles')) is dict and
             type(t) is dict and {'ticket', 'preset_json'} <= set(t) <= {'ticket', 'preset_json', 'display'} and
             type(t['ticket']) is str and re.fullmatch('[0-9a-f]{64}', t['ticket']) and
             type(t['preset_json']) is str and 0 < len(t['preset_json']) <= transfer.LIMIT,
             '请在已更新的图纸预览中试用单份样式。')
    if 'display' in t:
        d = t['display']
        ink.need(type(d) is dict and set(d) == {'number', 'mono'} and
                 type(d['number']) is int and 0 <= d['number'] <= 512 and type(d['mono']) is bool,
                 '请从当前试用图选择页码和配色。')
    return t['ticket'], t['preset_json'], t.get('display')


def _merge(base, patch):
    """Match the library's partial preset semantics, including an explicit unsync."""
    out = base.copy()
    for key, val in patch.items():
        if isinstance(val, dict):
            value = _merge(out.get(key, {}), val)
            if value:
                out[key] = value
            else:
                out.pop(key, None)
        else:
            # An explicit false is also part of the transferable preset. If this
            # trial is saved later, a recipient must be able to release a link.
            out[key] = val
    return out


def _visible(sheet, mono, base_count):
    """Compare actual ink. Keep fill and stroke from the same source together."""
    result = {}
    for i, op in plot._indexed_primitives(sheet, mono):
        # Geometry and text stay inside this call. Ignore private metadata and
        # properties the renderer will not draw, such as the width of a fill.
        # Match the vector writer's 11 decimal places. Percentage scaling and text
        # fitting can add a floating-point tail even for a 100% preset. Normalize a
        # circle before expanding its symbol so all derived vertices agree.
        if op['type'] == 'circle':
            op = dict(op, radius=round(op['radius'], 11))
        o = plot._paint(op)
        kind = o['type']
        if kind == 'text':
            shape = (o['x'], o['y'], round(o['size'], 11), o['bold'], o['align'], o['value'])
        elif kind == 'path':
            shape = (o['xy'], o['closed'], tuple(o['dash']) if o['color'] else ())
        else:
            shape = (o['x'], o['y'], o['radius'])
        line = o.get('width') if o['color'] and kind != 'text' else None
        # The renderer keeps every original slot. Decorative borders and banners
        # are appended, so a banner can move past several corners without moving
        # on paper. Give these extras identities independent of their list index.
        key = (0, i)
        if i >= base_count:
            if o['layer'] == 'TITLE':
                key = (1, 0)
            elif o['layer'] == 'FRAME' and o.get('closed'):
                key = (2, 0)
            else:
                key = (3, i-base_count)
        result.setdefault(key, (i, []))[1].append((kind, shape, o['color'], o.get('fill'), line))
    return result


def _anchor(o):
    # Return one paper-space position only for the local preview's zoom button.
    # Never include this in a checklist, a preset, or an MCP tool result.
    if o['type'] != 'path':
        return [o['x'], o['y']]
    pts = o['xy']
    if o.get('closed'):
        return list(pts[0])
    i = (len(pts)-1)//2
    return [(a+b)/2 for a,b in zip(pts[i],pts[i+1])]


def _impact_group(original, family, scope):
    """Use original slots, even after a preset renames or relayers a heading."""
    if scope == 'frame':
        return lambda tag: 2
    native = family.startswith(('UG-', 'OP-', 'RD-'))
    slots = None

    def group(tag):
        nonlocal slots
        if tag[0] != 0:
            return 0
        # Share bindings across colour modes. Unchanged pages need no lookup.
        if slots is None:
            slots = {i for e in cad_keys.entries(original) for i in (*e['mark'], e['text'])}
        i = tag[1]
        if slots and (i in slots or ink._heading(original['ops'][i], native)):
            return 1
        return 0

    return group


def _diff(before, after, mono, base_count, details=False, *, group=None, impact=None):
    left = _visible(before, mono, base_count)
    right = _visible(after, mono, base_count)
    counts = Counter()
    spots = {}
    for tag in sorted(left.keys() | right.keys()):
        if tag in left and tag in right and left[tag][1] == right[tag][1]:
            continue
        op = after['ops'][right[tag][0]] if tag in right else before['ops'][left[tag][0]]
        key = op['layer']
        counts[key] += 1
        if impact is not None:
            impact[group(tag)] += 1
        if details and len(spots.setdefault(key, [])) < 64:
            xy = _anchor(op)
            if xy not in spots[key]:
                spots[key].append(xy)
    rows = []
    if details:
        # Label and coordinates are for this local preview only.
        for key in sorted(counts, key=lambda k: (-counts[k], k)):
            rows.append(dict(key=key, label=cad_keys.label(key), count=counts[key], at=spots[key][0], points=spots[key]))
    return sum(counts.values()), rows


def _vectors(sheet, mono):
    try:
        data = plot.preview_vectors(sheet, mono)
        if data:
            data.pop('measure', None)
        return data
    except (ValueError, OverflowError, OSError, UnicodeError):
        return None


def _readings(original, sheet, config, mono, assessment, cad=None):
    """Only a palette of printed values. No plan coordinates, titles or text strings."""
    import cad_standards
    spec = cad_standards.review(sheet, original=original, config=config, mono=mono)['editable']
    out = {}
    for field in assessment['changes']:
        path = field['path']
        parts = path.split('.')
        if len(parts) < 2:
            continue
        row = spec['layers'] if assessment['scope'] == 'layers' else spec['legend']['items']
        row = row.get(parts[-2], {})
        key = parts[-1]
        prop = {'width': 'width_mm', 'dash': 'dash_mm', 'size': 'size_mm', 'point': 'radius_mm'}.get(key, key)
        if prop in row.get('paper', {}):
            out[path] = row['paper'][prop]
        if cad is not None and prop in row.get('dxf', {}):
            cad[path] = row['dxf'][prop]
    return out


def preview(args, text, report, originals, sheets, pin, token, ticket_for, display=None):
    """Reference and editable fields are always regenerated by the server."""
    check = json.dumps(report, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    assessment = cad_assess.assess(check, text)
    page = args['page']
    family = report['page_family']
    scope = assessment['scope']
    reply = dict(ok=True, source_ticket=token, page=page, mono=args['mono'],
                 page_family=family, scope=scope, assessment=assessment, range=report['page'])
    if not assessment['applicable']:
        return reply
    record = transfer.inspect(scope, text)
    styles = ink.normalize(args['styles'])
    current = styles.setdefault(family, {})
    current[scope] = _merge(current.get(scope, {}), record['data'])
    styles = ink.normalize(styles)
    replacement = styles.get(family, {})
    proposed = list(sheets)
    mono = args['mono'] if display is None else display['mono']
    number = page+1 if display is None else display['number']
    eligible = [n+1 for n, s in enumerate(originals) if cad_keys.family(s['code']) == family]
    ink.need(number == 0 or number in eligible, '请只对照本册的同类图纸。')
    by_mode = {mono: []}
    if display is not None:
        by_mode[not mono] = []
        reply['impact'] = dict(schema='mining-cad-impact/1', sheet=report['sheet'], page_family=family,
                               scope=scope, origin=page+1, total=len(sheets), family_count=len(eligible),
                               columns=['drawing', 'legend', 'frame'], rows=[])
    for k in eligible:
        n = k-1
        original = originals[n]
        applied = ink.apply(original, replacement)
        proposed[n] = applied
        group = None
        if display is not None:
            group = _impact_group(original, family, scope)
            row = dict(number=k, color=[0, 0, 0], mono=[0, 0, 0])
            reply['impact']['rows'].append(row)
        for mode, changed in by_mode.items():
            impact = row['mono' if mode else 'color'] if display is not None else None
            if _diff(sheets[n], applied, mode, len(original['ops']), group=group, impact=impact)[0]:
                changed.append(k)
    pages = by_mode[mono]
    if not number:
        number = page+1 if page+1 in pages or not pages else pages[0]
    index = number-1
    candidate = ticket_for(args, proposed, pin, styles)
    result, before = proposed[index], sheets[index]
    count, rows = _diff(before, result, mono, len(originals[index]['ops']), details=True)
    # A temporary display mode/page never changes the target ticket or export options.
    # The check remains tied to the initiating page, in particular for conditional layers.
    if display is not None:
        reply['display'] = dict(number=number, mono=mono, eligible=eligible,
                                color_pages=by_mode[False], mono_pages=by_mode[True])
        initial = args['styles'].get(family, {})
        reply['dxf'] = [{}, {}]
        reply['printed'] = [_readings(originals[index], s, cfg, mono, assessment, cad)
                            for (s, cfg), cad in zip(((before, initial), (result, replacement)), reply['dxf'])]
        if mono != args['mono'] or index != page:
            reply['baseline'] = dict(preview=plot.thumbnail(before, mono), vectors=_vectors(before, mono))
    reply.update(ticket=candidate, name=record['name'], patch=record['data'],
                 group=replacement.get(scope, {}), changed=count, layers=rows,
                 changed_pages=pages, preview=plot.thumbnail(result, mono), vectors=_vectors(result, mono))
    return reply
