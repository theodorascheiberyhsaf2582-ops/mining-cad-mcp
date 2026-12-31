"""Vector output for the workbench. A3, 420 x 297 mm, positive paper Y points down.

All entities are built in memory from checked workbench data. No CAD files,
object names, output paths or scripts are accepted from the front end.
"""
from __future__ import annotations
from collections import Counter
import base64
import hashlib
import io
import math
from pathlib import Path
import re
import sys
from functools import lru_cache
from threading import RLock


HERE=Path(__file__).resolve().parent
_LOCK=RLock()
TEMPLATE='697a2d3e67589979e17479efb4d6403569eba7d6c30d0a36d4f6902aa8a31b49'
WEIGHTS=(5,9,13,15,18,20,25,30,35,40,50,53,60,70,80,90,100,106,120,140,158,200,211)
PAPER=(420.,297.)


def require(ok,message):
    if not ok:raise ValueError(message)


def _valid(n):
    return type(n) in (int,float) and abs(n)<1e12 and math.isfinite(n)


def _fmt(n):
    require(_valid(n),'出图数据含无效坐标。')
    s=f'{n:.11f}'.rstrip('0').rstrip('.')
    return '0' if s in ('-0','') else s


def clean_text(value):
    """Plain TEXT only. Suppress escape/control sequences interpreted by CAD."""
    require(type(value) is str and len(value)<=300,'注记内容过长。')
    value=''.join(c for c in value if c.isprintable() or c=='\u3000')
    value=value.replace('\\','／').replace('%%','％％').replace('^','＾')
    require(value and len(value.encode('utf-8'))<=720,'注记内容有误。')
    return value


def layer_name(s):
    require(type(s) is str and re.fullmatch('[A-Z][A-Z0-9_-]{0,39}',s) and
            s not in ('DEFPOINTS','VP-NOPLOT','SAMPLE-LAYER'),'图层名有误。')
    return s


def style_color(col,mono,layer,fill=False):
    if col is None:return None
    require(re.fullmatch(r'#[0-9a-fA-F]{6}',col),'图元颜色有误。')
    col=col.lower()
    if not mono or col=='#ffffff':return col
    v=int(col[1:],16)
    y=round(.2126*(v>>16)+.7152*(v>>8&255)+.0722*(v&255))
    if fill:
        y=255 if y==255 else min(249,max(20,y))
    else:
        y=171 if 'GRID' in layer or y>185 else 71 if y>115 else 22
    return '#'+f'{y:02x}'*3


# Normalized to the existing paper radius, with positive Y down. Each painted
# outline is one closed, simple polygon even for a cross. Keep logical circles
# intact for reference points, indexes, signatures and legend bindings.
_T=1./3
SYMBOLS={
    'square':((-1,-1),(1,-1),(1,1),(-1,1)),
    'diamond':((0,-1),(1,0),(0,1),(-1,0)),
    'cross':((-_T,-1),(_T,-1),(_T,-_T),(1,-_T),(1,_T),(_T,_T),
             (_T,1),(-_T,1),(-_T,_T),(-1,_T),(-1,-_T),(-_T,-_T)),
}


def _paint(op):
    if op['type']!='circle' or op.get('symbol','circle')=='circle':return op
    x,y,r=op['x'],op['y'],op['radius']
    return dict(op,type='path',closed=True,dash=[],
                xy=[(x+r*a,y+r*b) for a,b in SYMBOLS[op['symbol']]])


def primitives(sheet,mono):
    """Yield a small, checked set of drawing primitives for all three renderers."""
    for _,o in _indexed_primitives(sheet,mono):
        yield o


def _indexed_primitives(sheet,mono):
    """Keep the source index even when a fill and outline are painted separately."""
    require(type(sheet) is dict and 0<len(sheet.get('ops',()))<=120000,'无可用图元或图元数量过多。')
    total=0
    def point(x,y):
        require(_valid(x) and _valid(y) and -.05<=x<=420.05 and -.05<=y<=297.05,'图元坐标超出 A3 图幅。')
    # The original report uses translucent polygons. Preserve crossing lines
    # even in CAD readers that render all solid hatches as opaque.
    under={'STOPE','ORE','WASTE'}
    def ordered():
        for i,o in enumerate(sheet['ops']):
            if o['layer'] in under and o['type']=='path' and o.get('fill'):yield i,dict(o,color=None)
        for i,o in enumerate(sheet['ops']):
            yield i,dict(o,fill=None) if o['layer'] in under and o['type']=='path' and o.get('fill') else o
    for i,raw in ordered():
        o=dict(raw)
        layer=layer_name(o['layer'])
        kind=o['type']
        if layer=='PAPER':continue
        o['color']=style_color(o['color'],mono,layer)
        if kind=='text':
            point(o['x'],o['y'])
            require(o['color'] and o['align'] in ('start','middle','end') and _valid(o['size']) and
                    0<o['size']<=25,'图纸文字样式有误。')
            o['value']=clean_text(o['value'])
        else:
            o['fill']=style_color(o.get('fill'),mono,layer,True)
            if not o['color'] and not o['fill']:continue
            if o['color']:
                require(_valid(o['width']) and 0<o['width']<=4,'线宽数值有误。')
            if kind=='path':
                require(2<=len(o['xy'])<=300000,'图形顶点数量异常。')
                total+=len(o['xy'])
                for x,y in o['xy']:point(x,y)
                require(len(o['dash'])<=12 and all(_valid(v) and v>0 for v in o['dash']),'虚线样式有误。')
                require(not o['fill'] or len(o['xy'])>2,'填充区域有误。')
            elif kind=='circle':
                point(o['x'],o['y'])
                require(_valid(o['radius']) and 0<o['radius']<=160,'图纸圆半径超出范围。')
                if o.get('symbol','circle')!='circle':
                    symbol=o['symbol']
                    require(type(symbol) is str and symbol in SYMBOLS,'图纸点符号无效。')
                    total+=len(SYMBOLS[symbol])
                    for sign in (-1,1):
                        point(o['x']+sign*o['radius'],o['y']+sign*o['radius'])
            else:raise ValueError('图纸含未知对象。')
        require(total<=600000,'图形顶点过多，请缩小出图范围。')
        yield i,o


def _fonts():
    folders=[HERE.parents[1]/'3dmine-control'/'runtime'/'fonts',Path(sys.executable).resolve().parent/'fonts']
    for f in folders:
        family=[f/('MinePracticeSC-'+weight+'.ttf') for weight in ('Regular','Bold')]
        if all(x.is_file() for x in family):return family
    raise ValueError('缺少工作台随附的中文字体，请修复程序。')


@lru_cache(maxsize=1)
def _face_names():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    names=('WorkbenchRegular','WorkbenchBold')
    for name,f in zip(names,_fonts()):
        pdfmetrics.registerFont(TTFont(name,str(f)))
    return names


def require_plot_glyphs(value, field):
    """Catch missing custom lettering before a preview, library write or PDF export."""
    from reportlab.pdfbase import pdfmetrics
    with _LOCK:
        maps=[pdfmetrics.getFont(name).face.charToGlyph for name in _face_names()]
        missing=next((c for c in value if any(not m.get(ord(c)) for m in maps)),None)
    if missing is not None:
        hint='直径可用 Φ 表示。' if missing=='⌀' else '请改用其他文字。'
        raise ValueError(f'{field}中的「{missing}」(U+{ord(missing):04X}) 无法用随附 PDF 字体打印。{hint}')


def text_width(value,size,bold=False):
    from reportlab.pdfbase import pdfmetrics
    with _LOCK:
        return pdfmetrics.stringWidth(value,_face_names()[bool(bold)],size)


def pdf(sheets,mono=False):
    """One PDF page per model sheet. The TrueType fonts travel with the file."""
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.lib.units import mm
    from reportlab.lib.colors import HexColor
    with _LOCK:
        fonts=_face_names()
        buf=io.BytesIO()
        c=Canvas(buf,pagesize=(420*mm,297*mm),invariant=True,pageCompression=1)
        c.setTitle('矿山工作台 - A3 图纸复核')
        c.setAuthor('矿山工作台')
        for i,sheet in enumerate(sheets):
            c.bookmarkPage('S'+str(i))
            c.addOutlineEntry(clean_text(sheet['code']+'  '+sheet['title']),'S'+str(i))
            c.saveState();c.scale(mm,mm)
            c.setLineCap(1);c.setLineJoin(1)
            for o in primitives(sheet,mono):
                o=_paint(o)
                if o['type']=='text':
                    c.setFont(fonts[bool(o['bold'])],o['size'])
                    c.setFillColor(HexColor(o['color']))
                    draw={'middle':c.drawCentredString,'end':c.drawRightString,'start':c.drawString}[o['align']]
                    draw(o['x'],297-o['y'],o['value'])
                    continue
                fill=int(bool(o.get('fill')))
                stroke=int(bool(o.get('color')))
                if fill:c.setFillColor(HexColor(o['fill']))
                if stroke:
                    c.setStrokeColor(HexColor(o['color']));c.setLineWidth(o['width'])
                    c.setDash(o.get('dash',[]))
                if o['type']=='circle':
                    c.circle(o['x'],297-o['y'],o['radius'],fill=fill,stroke=stroke)
                else:
                    p=c.beginPath()
                    x,y=o['xy'][0];p.moveTo(x,297-y)
                    for x,y in o['xy'][1:]:p.lineTo(x,297-y)
                    if o['closed']:p.close()
                    c.drawPath(p,stroke=stroke,fill=fill)
            c.restoreState();c.showPage()
        c.save()
        data=buf.getvalue()
        require(data.startswith(b'%PDF') and data.rstrip().endswith(b'%%EOF') and len(data)<128*1024**2,'图册写入失败或数据量过大。')
        return data


# Only original main-view coordinates can be measured. Do not infer scale
# from pixel dimensions, a title pasted into a report, or a secondary view.
_PREVIEW_SVG_LIMIT=2*1024**2
_PREVIEW_LIMIT=4*1024**2
_PREVIEW_POINTS=25000
_PREVIEW_PATHS={
    'pit':frozenset('BENCH_CREST BENCH_TOE PIT_RIM ROAD_AXIS ROAD_EDGE SURFACE_LIMIT '
                    'CONTOUR PLANT_YARD MINERAL_BAND TURNING_PAD BUILDING CONVEYOR SILO STOCKPILE'.split()),
    'pit_cut':frozenset('PIT_SEC_TERRAIN PIT_SEC_SLOPE PIT_SEC_BENCH PIT_SEC_ROAD PIT_SEC_FLOOR'.split()),
    'mine':frozenset('LEVEL_AXIS RAMP_AXIS FOCUS_AXIS DRIFT_BOUNDARY FOCUS_BOUNDARY'.split()),
    'section':frozenset(['SECTION_PROFILE']),
    'vent':frozenset(['VENT_AXIS','VENT_FOCUS']),
    'road':frozenset('TERRAIN_20M ALIGNMENT PAVEMENT_EDGE'.split()),
    'cross':frozenset(['DESIGN_LINE','EXISTING_GROUND']),
}
_PREVIEW_CENTRES={
    'pit':frozenset(),
    'pit_cut':frozenset(),
    'mine':frozenset(['FOCUS_NODE','JUNCTION','VERTICAL']),
    'section':frozenset(['SECTION_POINT','SECTION_ORIGIN']),
    'vent':frozenset(),
    'road':frozenset(['SELECTED','OPEN_END']),
    'cross':frozenset(['DESIGN_VERTEX','CENTER','ENDPOINT','GAP_POINT']),
}
_PREVIEW_PRIORITY=frozenset(['FOCUS_NODE','SELECTED','SECTION_POINT','CENTER','VERTICAL'])


def _preview_measure(sheet,ops):
    code=sheet.get('code')
    if type(code) is not str:return None
    if code=='OP-01':kind='pit'
    elif code=='OP-02':kind='pit_cut'
    elif code in ('UG-01','UG-02'):kind='mine'
    elif code=='UG-03':kind='section'
    elif code=='UG-04':kind='vent'
    elif code=='RD-01':kind='road'
    elif re.fullmatch(r'RD-02(?:-[0-9]{4,8})?',code):kind='cross'
    else:return None
    axes,unit={'section':(['U','V'],'局部坐标 / m'),
               'pit_cut':(['E','Z'],'剖面 E、Z / m'),
               'cross':(['偏距','高程'],'偏距、高程 / m')}.get(kind,(['E','N'],'平面坐标 / m'))
    world=sheet.get('world')
    if (sheet.get('unit')!=unit or type(world) not in (tuple,list) or len(world)!=3 or
            not all(_valid(n) for n in world)):return None
    ox,oy,u=world
    ratio=sheet.get('ratio')
    match=type(ratio) is str and re.fullmatch(r'1\s*:\s*([0-9]{1,10}(?:\.[0-9]{1,8})?)',ratio)
    if not match or not 1e-6<=u<1e7 or abs(float(match[1])-1000*u)>1e-7:return None
    frames=[o for o in ops if o['layer']=='GRID_BORDER']
    if len(frames)!=1:return None
    frame=frames[0]
    if (frame['type']!='path' or not frame['color'] or frame.get('closed') is not True or
            len(frame['xy'])!=4):return None
    (l,t),(x1,y1),(r,b),(x3,y3)=frame['xy']
    if (not (0<=l<r<=420 and 0<=t<b<=297) or (x1,y1,x3,y3)!=(r,t,l,b)):return None
    grid=[o for o in ops if o['layer']=='GRID_TEXT' and o['type']=='text']
    labels=[o['value'] for o in grid if o['value'].endswith(' / m')]
    if sorted(labels)!=sorted(a+' / m' for a in axes):return None
    if kind=='pit_cut':
        cut=sheet.get('pit_section')
        stamps=[o['value'] for o in ops if o['layer']=='PIT_SECTION_ID' and o['type']=='text']
        if not (isinstance(cut,dict) and cut.get('north')==1000 and stamps==['N=1000 m'] and
                (l,t,r,b)==(34,42,305,144)):return None
    if kind=='vent' and (l,t,r,b)!=(34,44,305,168):return None
    axis_x=14
    if kind in ('road','cross'):
        # Both binding layouts have a fixed grid and corresponding axis label.
        # Do not accept a moved grid with an unrelated unit caption.
        if l not in (34,54) or (t,r,b)!=(42,169 if kind=='road' else 305,248):return None
        axis_x=l-20
    hpos=(280,39) if kind=='vent' else (r,b+12 if kind=='pit_cut' else 260)
    for label,x,y in ((axes[1],axis_x,39),(axes[0],*hpos)):
        if not any(o['value']==label+' / m' and abs(o['x']-x)<1e-6 and abs(o['y']-y)<1e-6
                   for o in grid):return None
    # Recompute the coordinates printed at the bottom and left of the model grid.
    # The generated ticks use four decimal places, with trailing zeros removed.
    ticks=[0,0]
    for o in grid:
        if o['value'] in labels:continue
        if not re.fullmatch(r'-?[0-9]+(?:\.[0-9]{1,4})?',o['value']):return None
        if o['align']=='middle' and abs(o['y']-b-5.6)<1e-6 and l<=o['x']<=r:
            actual=ox+o['x']*u
            ticks[0]+=1
        elif o['align']=='end' and abs(o['x']-l+2.6)<1e-6 and t<=o['y']-1<=b:
            actual=oy-(o['y']-1)*u
            ticks[1]+=1
        else:return None
        if abs(actual-float(o['value']))>.000051:return None
    if min(ticks)<2:return None
    origin={'cross':'CENTER','section':'SECTION_ORIGIN'}.get(kind)
    if origin and sum(o['layer']==origin for o in ops)!=1:return None

    # Keep the source order within each priority. At equal distance the
    # first point wins, as in inspector/core.cjs. A shaft's crosshair is
    # decorative, and a circle contributes its centre only.
    priority=[];ordinary=[];count=0;origin_seen=False
    for o in ops:
        layer=o['layer']
        if not o['color']:continue
        if o['type']=='circle' and layer in _PREVIEW_CENTRES[kind]:
            points=[(o['x'],o['y'])]
        elif o['type']=='path' and layer in _PREVIEW_PATHS[kind]:
            points=o['xy']
        else:continue
        if not all(l<=x<=r and t<=y<=b for x,y in points):continue
        count+=len(points)
        if count>_PREVIEW_POINTS:return None
        if layer in ('CENTER','SECTION_ORIGIN'):
            if origin_seen:return None
            origin_seen=True
            x,y=points[0]
            if abs(ox+x*u)>1e-6 or (layer=='SECTION_ORIGIN' and abs(oy-y*u)>1e-6):return None
        target=priority if layer in _PREVIEW_PRIORITY else ordinary
        target.append(dict(layer=layer,points=[[x,y] for x,y in points]))
    if not count or (origin and not origin_seen):return None
    return dict(box=[l,t,r,b],world=[ox,oy,u],axes=axes,snap=priority+ordinary)


def preview_vectors(sheet,mono=False,*,pick=None):
    """Return a passive A3 SVG and optional metre calibration, or None for PNG fallback.

    Sheet positions are millimetres from the upper left. For a position
    inside box, world = [ox + x*u, oy - y*u]. Snap points use paper units.
    """
    import json
    from html import escape
    prefix=('<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="297mm" '
            'viewBox="0 0 420 297" preserveAspectRatio="xMidYMid meet" '
            'stroke-linecap="round" stroke-linejoin="round" fill-rule="evenodd" '
            'font-family="Microsoft YaHei, Noto Sans CJK SC, SimHei, sans-serif" '
            'xml:space="preserve"><rect width="420" height="297" fill="#ffffff"/>')
    parts=[prefix];size=len(prefix)+len('</svg>');ops=[]
    targets={};index=[]
    for i,o in _indexed_primitives(sheet,mono):
        ops.append(o)
        # Exactly one slot per visible SVG node, excluding the paper rectangle.
        # Resolve logical circle styles before _paint turns symbols into paths.
        if pick is not None:
            target=pick(i,o)
            index.append(-1 if target is None else targets.setdefault(target,len(targets)))
        o=_paint(o)
        kind=o['type']
        if kind=='text':
            # Use the PDF's advance and alphabetic baseline even if the viewer
            # uses a fallback face. Never place source text inside an attribute.
            x,y=_fmt(o['x']),_fmt(o['y'])
            length=text_width(o['value'],o['size'],o['bold'])
            weight='700' if o['bold'] else '400'
            node=(f'<text x="{x}" y="{y}" font-size="{_fmt(o["size"])}" '
                  f'font-weight="{weight}" fill="{o["color"]}" text-anchor="{o["align"]}" '
                  f'textLength="{_fmt(length)}" lengthAdjust="spacingAndGlyphs">'
                  f'{escape(o["value"],quote=True)}</text>')
        else:
            style=f'fill="{o.get("fill") or "none"}"'
            if o['color']:
                style+=f' stroke="{o["color"]}" stroke-width="{_fmt(o["width"])}"'
                if kind=='path' and o['dash']:
                    style+=' stroke-dasharray="'+' '.join(map(_fmt,o['dash']))+'"'
            if kind=='circle':
                node=(f'<circle cx="{_fmt(o["x"])}" cy="{_fmt(o["y"])}" '
                      f'r="{_fmt(o["radius"])}" {style}/>')
            else:
                # Enforce the byte limit as we go, including a single long path.
                coords=[];remaining=_PREVIEW_SVG_LIMIT-size
                for x,y in o['xy']:
                    pair=_fmt(x)+','+_fmt(y)
                    remaining-=len(pair)+1
                    if remaining<0:return None
                    coords.append(pair)
                d='M'+' '.join(coords)+('Z' if o['closed'] else '')
                node=f'<path d="{d}" {style}/>'
        size+=len(node.encode('utf-8'))
        if size>_PREVIEW_SVG_LIMIT:return None
        parts.append(node)
    parts.append('</svg>')
    result=dict(format='cad-preview/1',svg=''.join(parts),measure=_preview_measure(sheet,ops))
    def over_limit():
        return len(json.dumps(result,ensure_ascii=False,separators=(',',':'),
                              allow_nan=False).encode('utf-8'))>_PREVIEW_LIMIT
    if result['measure'] and over_limit():
        result['measure']=None
    if pick is not None:
        result['pick']=dict(format='cad-pick/1',targets=[list(t) for t in targets],index=index)
        if over_limit():del result['pick']
    return result


def thumbnail(sheet,mono=False):
    """Produce a bounded inline preview from the same strokes as the vector output."""
    from PIL import Image,ImageDraw,ImageFont
    scale=5
    image=Image.new('RGB',(420*scale,297*scale),'white')
    pen=ImageDraw.Draw(image)
    fonts=_fonts()
    @lru_cache(maxsize=64)
    def font(bold,height):
        return ImageFont.truetype(str(fonts[bold]),height)
    for o in primitives(sheet,mono):
        o=_paint(o)
        kind=o['type']
        if kind=='text':
            align={'start':'ls','end':'rs','middle':'ms'}[o['align']]
            pen.text((o['x']*scale,o['y']*scale),o['value'],anchor=align,fill=o['color'],
                     font=font(bool(o['bold']),max(1,round(o['size']*scale))))
        else:
            w=max(1,round(o.get('width',0)*scale)) if o['color'] else 0
            if kind=='circle':
                x,y,r=o['x']*scale,o['y']*scale,o['radius']*scale
                pen.ellipse((x-r,y-r,x+r,y+r),fill=o.get('fill'),outline=o['color'],width=w)
                continue
            pts=[(x*scale,y*scale) for x,y in o['xy']]
            if o.get('fill'):pen.polygon(pts,fill=o['fill'])
            if not o['color']:continue
            if o['closed']:pts.append(pts[0])
            dash=[max(1,v*scale) for v in o.get('dash',[])]
            if not dash:
                pen.line(pts,fill=o['color'],width=w,joint='curve')
                continue
            idx=0;left=dash[0]
            for (x,y),(u,v) in zip(pts,pts[1:]):
                dist=math.hypot(u-x,v-y)
                if dist<1e-6:continue
                dx,dy=(u-x)/dist,(v-y)/dist
                pos=0.
                while pos<dist-1e-6:
                    step=min(left,dist-pos)
                    if idx%2==0:
                        pen.line([(x+dx*pos,y+dy*pos),(x+dx*(pos+step),y+dy*(pos+step))],
                                 fill=o['color'],width=w)
                    pos+=step;left-=step
                    if left<1e-6:idx+=1;left=dash[idx%len(dash)]
    for width in (1176,960,756,588):
        preview=image.resize((width,round(width*297/420)),Image.Resampling.LANCZOS)
        preview=preview.quantize(colors=64,method=Image.Quantize.FASTOCTREE,dither=Image.Dither.NONE)
        buf=io.BytesIO();preview.save(buf,'PNG')
        if len(buf.getvalue())<=130000:return base64.b64encode(buf.getvalue()).decode('ascii')
    raise ValueError('当前图纸预览内容过多，请选择较小图幅。')

def _palette(value,fill=False):
    # Preserve ink and line hierarchy on the white paper in both CAD themes.
    return (7,int(value[1:],16))


# The fixed table in cad_template.dxf is retained for the built-in controls.
# Preserve other paper patterns exactly instead of substituting a lookalike.
STOCK_PATTERNS={(): 'Continuous', (3.,1.5): 'MIN-DASH',
                (6.,1.5,1.,1.5): 'MIN-AXIS', (.5,1.2): 'MIN-DOTS'}


def dxf_weight(width):
    """DXF group 370, hundredths of a mm. Equidistant values use the thinner pen."""
    target=round(width*100,8)
    return min(WEIGHTS,key=lambda v:abs(v-target))


def dxf_pattern(dash):
    pattern=tuple(round(x,8) for x in dash)
    # In PDF/SVG an odd list flips paint and space on its second repetition.
    if len(pattern)%2:pattern*=2
    require(len(pattern)<=24 and all(0<x<=20 for x in pattern),'线型节距不在出图范围。')
    return pattern


def _patterns(ops):
    names=STOCK_PATTERNS.copy()
    for op in ops:
        if not op.get('color') or not op.get('dash'):continue
        pattern=dxf_pattern(op['dash'])
        if pattern not in names:
            require(len(names)<516,'一张图纸最多可增加 512 个线型。')
            # Same name for the same paper pattern, also when sheets are combined.
            text=','.join(_fmt(x) for x in pattern).encode('ascii')
            name='MIN-P-'+hashlib.sha256(text).hexdigest()[:20].upper()
            require(name not in names.values(),'不同线型重名，请检查图纸。')
            names[pattern]=name
    return names


def _appearance(o,names,fill=False):
    ink=o['fill'] if fill else o['color']
    rgb=_palette(ink,fill)
    weight=dxf_weight(o.get('width',.18))
    pattern=() if fill else dxf_pattern(o.get('dash') or ())
    return rgb,weight,names[pattern]


def _tagged(*items):
    return ''.join(f'{k:3d}\n{v}\n' for k,v in zip(items[::2],items[1::2]))


@lru_cache(maxsize=1)
def _template():
    data=(HERE/'cad_template.dxf').read_bytes().replace(b'\r\n',b'\n')
    require(hashlib.sha256(data).hexdigest()==TEMPLATE,'CAD 图幅模板不完整，请修复工作台。')
    return data.decode('utf-8')


def _header(sheet,layers,entities,seed,patterns=()):
    """Fill a blank R2013 A3 drawing. The sole non-plotting viewport is locked to paper."""
    x0,y0,u=sheet.get('world',(0.,297.,1.))
    require(all(_valid(n) for n in (x0,y0,u)) and 0<u<1e7,'图幅比例未定义。')
    cx,cy=x0+210*u,y0-148.5*u
    t=_template()
    def variable(name,*pairs):
        nonlocal t
        start=t.index(_tagged(9,'$'+name))
        end=t.index('  9\n$',start+10)
        t=t[:start]+_tagged(9,'$'+name,*pairs)+t[end:]
    variable('HANDSEED',5,f'{seed+1:X}')
    variable('INSUNITS',70,6 if 'world' in sheet else 4)
    variable('LTSCALE',40,_fmt(u))
    variable('TEXTSIZE',40,_fmt(2.75*u))
    variable('EXTMIN',10,_fmt(x0),20,_fmt(y0-297*u),30,0.)
    variable('EXTMAX',10,_fmt(x0+420*u),20,_fmt(y0),30,0.)
    variable('LIMMIN',10,_fmt(x0),20,_fmt(y0-297*u))
    variable('LIMMAX',10,_fmt(x0+420*u),20,_fmt(y0))
    for value,rep in [('210.000011',cx),('148.500011',cy),('333.333311',332*u),('297.000011',297*u)]:
        t=t.replace('\n'+value+'\n','\n'+_fmt(rep)+'\n')
    if patterns:
        anchor=_tagged(0,'TABLE',2,'LTYPE',5,'2',330,0,100,'AcDbSymbolTable',70,6)
        require(t.count(anchor)==1,'CAD 线型表入口有误。')
        pos=t.index(_tagged(0,'ENDTAB'),t.index(anchor))
        t=t[:pos]+''.join(patterns)+t[pos:]
        t=t.replace(anchor,anchor[:-2]+str(6+len(patterns))+'\n')
    row_start=t.index(_tagged(0,'LAYER',5,'35'))
    row_end=t.index(_tagged(0,'ENDTAB'),row_start)
    t=t[:row_start]+''.join(layers)+t[row_end:]
    anchor=_tagged(0,'TABLE',2,'LAYER',5,'1',330,0,100,'AcDbSymbolTable',70,4)
    require(t.count(anchor)==1,'CAD 图层表入口有误。')
    t=t.replace(anchor,anchor[:-2]+str(3+len(layers))+'\n')
    section=_tagged(0,'SECTION',2,'ENTITIES')
    require(t.count(section)==1,'CAD 模型空间入口有误。')
    t=t.replace(section,section+''.join(entities))
    buf=t.replace('\n','\r\n').encode('utf-8')
    require(len(buf)<=96*1024**2,'单张图纸过大，请缩小出图范围。')
    return buf


def dxf(sheet,mono=False):
    """Generate native 2D entities. Plan sheets keep original horizontal coordinates."""
    ops=[_paint(o) for o in primitives(sheet,mono)]
    # A non-plotting backdrop keeps model-space text legible on black backgrounds.
    ops.insert(0,dict(type='path',layer='PAPER',xy=[(0,0),(420,0),(420,297),(0,297)],
                      closed=True,width=.13,dash=[],color=None,fill='#ffffff'))
    x0,y0,u=sheet.get('world',(0.,297.,1.))
    require(all(_valid(v) for v in (x0,y0,u)) and 0<u<1e7,'比例不正确。')
    def xy(x,y):
        return _fmt(x0+x*u),_fmt(y0-y*u)
    def color_tags(col):
        aci,rgb=col
        return [62,aci,420,rgb] if rgb is not None else [62,aci]
    def hkey(k):
        return f'{k:X}'
    sequence=4096
    def take():
        nonlocal sequence
        sequence+=1
        return hkey(sequence)
    names=_patterns(ops)
    patterns=[]
    for pattern,name in sorted(names.items()):
        if pattern in STOCK_PATTERNS:continue
        tags=[0,'LTYPE',5,take(),330,2,100,'AcDbSymbolTableRecord',100,'AcDbLinetypeTableRecord',
              2,name,70,0,3,'Paper pattern (mm)',72,65,73,len(pattern),40,_fmt(math.fsum(pattern))]
        for i,n in enumerate(pattern):
            tags.extend((49,_fmt(-n if i%2 else n),74,0))
        patterns.append(_tagged(*tags))
    appearances={}
    for o in ops:
        for fill in (True,False):
            if o.get('fill' if fill else 'color'):
                name='FILL_'+o['layer'] if fill else o['layer']
                appearances.setdefault(name,Counter())[_appearance(o,names,fill)]+=1
    defaults={k:v.most_common(1)[0][0] for k,v in appearances.items()}
    require(0<len(defaults)<=512,'图层数量不符合出图要求。')
    layers=[]
    for name,(col,weight,ltype) in sorted(defaults.items()):
        layers.append(_tagged(0,'LAYER',5,take(),330,1,100,'AcDbSymbolTableRecord',100,'AcDbLayerTableRecord',
                              2,name,70,0,*color_tags(col),6,ltype,290,int(name!='FILL_PAPER'),370,weight,390,13,347,21))
    entities=[]
    def emit(kind,o,*tags,fill=False):
        name=('FILL_' if fill else '')+o['layer']
        col,weight,ltype=_appearance(o,names,fill)
        dc,dw,dt=defaults[name]
        sty=[]
        if col!=dc:sty+=color_tags(col)
        if weight!=dw:sty.extend((370,weight))
        if ltype!=dt:sty.extend((6,ltype))
        entities.append(_tagged(0,kind,5,take(),330,17,100,'AcDbEntity',8,name,*sty,*tags))
    def hatch(o,points):
        if len(points)<3:return
        tags=[100,'AcDbHatch',10,0,20,0,30,0,210,0,220,0,230,1,2,'SOLID',70,1,71,0,
              91,1,92,3,72,0,73,1,93,len(points)]
        for x,y in points:tags.extend((10,x,20,y))
        tags.extend((97,0,75,0,76,1,98,0))
        emit('HATCH',o,*tags,fill=True)
    for o in ops:
        kind=o['type']
        if kind=='text':
            a={'start':0,'middle':1,'end':2}[o['align']]
            x,y=xy(o['x'],o['y'])
            # CAD text height is measured on the capital letters, not the font em box.
            emit('TEXT',o,100,'AcDbText',10,x,20,y,30,0,40,_fmt(o['size']*.73*u),1,o['value'],
                 7,'CN-B' if o['bold'] else 'CN',41,.97,72,a,11,x,21,y,31,0,100,'AcDbText',73,0)
            continue
        if kind=='circle':
            x,y=xy(o['x'],o['y'])
            if o['fill']:
                hatch(o,[xy(o['x']+o['radius']*math.cos(t*math.pi/12),o['y']+o['radius']*math.sin(t*math.pi/12)) for t in range(24)])
            if o['color']:emit('CIRCLE',o,100,'AcDbCircle',10,x,20,y,30,0,40,_fmt(o['radius']*u))
            continue
        points=[]
        for a,b in o['xy']:
            pt=xy(a,b)
            if not points or points[-1]!=pt:points.append(pt)
        closed=bool(o['closed'])
        if len(points)>2 and points[-1]==points[0]:
            points.pop();closed=True
        if o['fill']:hatch(o,points)
        if not o['color'] or len(points)<2:continue
        if len(points)==2:
            a,b=points
            emit('LINE',o,100,'AcDbLine',10,a[0],20,a[1],30,0,11,b[0],21,b[1],31,0)
        else:
            tags=[100,'AcDbPolyline',90,len(points),70,129 if closed else 128]
            for x,y in points:tags.extend((10,x,20,y))
            emit('LWPOLYLINE',o,*tags)
    result=_header(sheet,layers,entities,sequence,patterns)
    return result



def _records(buf,*,used_patterns=None):
    """Conservative reader for our own DXF and the fixed AutoCAD round trip."""
    require(isinstance(buf,bytes) and len(buf)<128*1024**2 and
            buf.rstrip().endswith(b'EOF'),'DXF 数据不完整。')
    stream=io.TextIOWrapper(io.BytesIO(buf),encoding='utf-8-sig',newline=None)
    features={};layers={};view=None;unit=None;scale=None;layout=False;styles={}
    group={};area='';header='';linetypes={};paper_scale=None
    def cols(c):
        return tuple(float(n) for n in group.get(c,()))
    def val(c,fallback=None):
        return group.get(c,[fallback])[0]
    def test(kind):
        nonlocal area,view,layout
        if kind=='SECTION':area=val(2);return
        if kind=='ENDSEC':area='';return
        if area=='TABLES':
            if kind=='LTYPE':
                name=val(2).upper()
                require(name not in linetypes,'CAD 线型表含重名记录。')
                steps=cols(49)
                require(int(val(73,0))==len(steps) and len(steps)<=24 and
                        not any(cols(74)) and all(_valid(x) and x*(-1)**i>0 for i,x in enumerate(steps)) and
                        abs(math.fsum(map(abs,steps))-float(val(40,0)))<1e-7,
                        'CAD 线型定义或节距有变化。')
                linetypes[name]=tuple(round(x,8) for x in steps)
            if kind=='LAYER':
                layers[val(2)]=(int(val(370,-3)),val(6,'CONTINUOUS').upper(),int(val(420,-1)),int(val(290,1)))
            if kind=='STYLE':
                # AutoCAD keeps bold TrueType by family + weight, and may omit the file field.
                styles[val(2)]=(str(val(3,'')).lower(),val(1000),int(val(1071,0)))
            return
        if area=='OBJECTS' and kind=='LAYOUT':
            if 'A3' in group.get(1,[]) and 44 in group and 45 in group:
                layout=abs(float(val(44))-420)<.001 and abs(float(val(45))-297)<.001
            return
        if area!='ENTITIES':return
        if kind=='VIEWPORT' and val(8)=='VP-NOPLOT':
            require(int(val(90,0))&16384,'图纸视口没有锁定比例。')
            view=tuple(float(val(k)) for k in (10,20,40,41,12,22,45))
            return
        if kind=='VIEWPORT':return
        require(kind in ('TEXT','LINE','LWPOLYLINE','CIRCLE','HATCH') and
                int(val(67,0))==0,'返回了非预期的图纸实体。')
        name=val(8)
        require(name in layers and 5 in group and val(5) not in features,'缺失图层或实体编号重复。')
        color=int(val(420,layers[name][2]))
        style=(int(val(370,layers[name][0])),val(6,layers[name][1]).upper(),color)
        require(float(val(30,0))==0 and float(val(31,0))==0 and
                float(val(210,0))==0 and float(val(220,0))==0 and float(val(230,1))==1,'图纸出现非平面实体。')
        require(style[1] in linetypes and float(val(48,1))==1,'CAD 线型缺失或实体线型比例有变化。')
        if used_patterns is not None:used_patterns[style[1]]=linetypes[style[1]]
        tags=(name,kind,style)
        if kind=='TEXT':
            align=int(val(72,0))
            tags+=(val(1),val(7),align,int(val(73,0)))
            # AutoCAD updates the insertion point of justified text. Its anchor is group 11/21.
            n=11 if align else 10
            positions=(float(val(n)),float(val(n+10)),float(val(40)),float(val(41,1)),float(val(50,0)))
        elif kind=='LINE':
            positions=tuple(float(val(k)) for k in (10,20,11,21))
        elif kind=='CIRCLE':
            positions=tuple(float(val(k)) for k in (10,20,40))
        else:
            xx,yy=cols(10),cols(20)
            require(len(xx)==len(yy),'二维路径顶点坐标不完整。')
            if kind=='HATCH':
                require(val(2)=='SOLID' and int(val(91))==1 and int(val(93))==len(xx)-1 and
                        int(val(73))==1 and int(val(72))==0,'图纸填充边界有变化。')
            else:
                require(int(val(90))==len(xx) and not any(cols(42)),'多段线顶点有变化。')
                flags=int(val(70,0))
                # Bit 128 carries a dash pattern across the vertices. On a solid
                # polyline either value draws the same uninterrupted stroke.
                if linetypes[style[1]]:tags+=(flags&128,)
                tags+=(flags&1,)
            positions=xx+yy
        require(all(_valid(v) for v in positions),'图纸回读含无效数字。')
        features[val(5)]=(tags,positions)
    for line in stream:
        code=int(line.strip())
        value=stream.readline().rstrip('\r\n')
        if code!=1:value=value.strip()
        if code==0:
            if 0 in group:test(val(0))
            group={}
        if code==9:header=value
        if header=='$INSUNITS' and code==70:unit=int(value);header=''
        if header=='$LTSCALE' and code==40:scale=float(value);header=''
        if header=='$PSLTSCALE' and code==70:paper_scale=int(value);header=''
        group.setdefault(code,[]).append(value)
    require(paper_scale==0,'CAD 图纸空间线型比例有变化。')
    require(features and layout and view and unit in (4,6) and _valid(scale) and scale>0 and
            styles.get('CN')==('simhei.ttf','SimHei',34) and
            styles.get('CN-B') in (('simhei.ttf','SimHei',33554466),('','SimHei',33554466)) and
            abs(view[6]/297-scale)<1e-7 and abs(view[2]-420)<1e-7 and abs(view[3]-297)<1e-7,
            '图纸的字体、单位、A3 图框或视口比例不一致。')
    return features,{v[0][0]:layers[v[0][0]] for v in features.values()},unit,view


def compare(source,back=None):
    before={};after={}
    first,lookup,unit,v=_records(source,used_patterns=before)
    output=dict(entities=len(first),layers=len(lookup),units='m' if unit==6 else 'mm',
                types=dict(Counter(t[1] for t,_ in first.values())),view_height=v[6])
    if back is None:return output
    second,other,units,w=_records(back,used_patterns=after)
    require(before==after,'CAD 回读线型的线段或间距有变化。')
    require(first.keys()==second.keys() and lookup==other and unit==units,'CAD 回读实体、图层属性或图纸单位变化。')
    delta=0.
    def check(a,b):
        nonlocal delta
        require(len(a)==len(b),'CAD 回读坐标数不一致。')
        for x,y in zip(a,b):
            err=abs(x-y)
            require(err<=max(1.e-7,16*math.ulp(x)),'CAD 回读坐标偏差超过容差。')
            delta=max(delta,err)
    check(v,w)
    for key,(style,coords) in first.items():
        t,c=second[key]
        require(style==t,'回读的文字、线型、线宽、颜色或填充有变化。')
        check(coords,c)
    output['max_delta']=delta
    return output


def dwg(sheet,raw):
    """Only newly generated, verified content can reach the fixed local converter."""
    from tempfile import TemporaryDirectory
    import mine_link as L
    cad=L.mod('mine_cad')
    exe=cad.engine()
    require(raw==dxf(sheet,sheet.get('mono',False)),'待转换内容已变化。')
    compare(raw)
    with TemporaryDirectory(prefix="MineSheet-") as tmp:
        folder=Path(tmp)
        cad._write(folder/'input.dxf',raw)
        cad._run(exe,folder,'input.dxf',"_.ZOOM\n_E\n_.SAVEAS\n_2018\nmodelout.dwg\n_.QUIT\n_Y\n","write.scr")
        value=cad._result(folder,'modelout.dwg')
        require(value.startswith(b'AC1032'),'未生成有效的 DWG 文件。')
        cad._run(exe,folder,'modelout.dwg',"_.DXFOUT\nback.dxf\n16\n_.QUIT\n_Y\n","check.scr")
        back=cad._result(folder,'back.dxf')
        verified=compare(raw,back)
        require(cad._result(folder,'modelout.dwg')==value,'重开后 DWG 内容有变化。')
        return value,verified
