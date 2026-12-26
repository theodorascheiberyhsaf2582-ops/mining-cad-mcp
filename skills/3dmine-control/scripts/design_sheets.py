"""Render the plain SVG sheets produced by design_geometry to vector A3 PDF.
This is a closed set of drawing primitives, not a general SVG interpreter.
"""
from pathlib import Path
from xml.etree import ElementTree as ET
import argparse,math,os,re

def build(folder, output, regular=None,bold=None):
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A3, landscape
    base=Path(folder)
    files=[base/'plan.svg',base/'section.svg',*sorted((base/'planes').glob('*.svg')),*sorted((base/'detail').glob('*.svg'))]
    output=Path(output)
    if not output.name.lower().endswith('.pdf') or output.exists() or output.is_symlink():raise ValueError('图册输出应为未使用的 PDF 路径')
    fdir=Path(__file__).resolve().parent.parent/'runtime/fonts'
    fonts=[Path(regular or fdir/'MinePracticeSC-Regular.ttf'),Path(bold or fdir/'MinePracticeSC-Bold.ttf')]
    for i,v in enumerate(fonts):
        if not v.is_file():raise ValueError('找不到中文字库，请指定可嵌入的中文 TTF 或 TTC 文件')
        pdfmetrics.registerFont(TTFont('SheetC'+str(i),str(v),subfontIndex=0))
    width,height=landscape(A3)
    scale=width/1440
    from io import BytesIO
    buffer=BytesIO()
    cv=Canvas(buffer,pagesize=(width,height),invariant=True,pageCompression=1)
    cv.setTitle('矿山方案图册 · 复核稿')
    cv.setAuthor('3DMine 设计复核')
    results=[]
    for idx,file in enumerate(files):
        if file.stat().st_size>24*1024*1024:raise ValueError('单张图幅过大')
        raw=file.read_bytes()
        if b'<!' in raw or b'\0' in raw:raise ValueError('仅接受几何模块直接输出的图件')
        r=ET.fromstring(raw)
        if r.get('viewBox')!='0 0 1440 1018' or r.get('width')!='420mm' or r.get('height')!='297mm':
            raise ValueError('图幅规格已变，需重新核实')
        label=next((a.text for a in r.iter() if a.tag.endswith('}text') and a.text),file.stem)
        if idx>1:label=file.stem+'   '+label
        cv.bookmarkPage(f's{idx}');cv.addOutlineEntry(label,f's{idx}')
        cv.saveState();cv.translate(0,height);cv.scale(scale,-scale)
        rendered=0;overflows=[]
        for item in r.iter():
            tag=item.tag.split('}')[-1];a=item.attrib
            if tag in ('svg','g'):continue
            cv.saveState()
            def num(name,fallback='0'):
                n=float(a.get(name,fallback))
                if not math.isfinite(n) or abs(n)>2e7:raise ValueError('坐标无效')
                return n
            def color(s):
                if s=='white':return HexColor('#ffffff')
                if not re.fullmatch('#[0-9a-fA-F]{6}',s):raise ValueError('图件含不支持的颜色')
                return HexColor(s)
            ff,st=a.get('fill','#142f46'),a.get('stroke','none')
            if ff!='none':
                cv.setFillColor(color(ff));cv.setFillAlpha(num('fill-opacity',1))
            if st!='none':
                cv.setStrokeColor(color(st));cv.setLineWidth(num('stroke-width',1))
                if a.get('stroke-linejoin')=='round':cv.setLineJoin(1)
                if 'stroke-dasharray' in a:cv.setDash(list(map(float,a['stroke-dasharray'].split())))
            style=dict(fill=int(ff!='none'),stroke=int(st!='none'))
            if tag=='text':
                s=item.text or ''
                x=num('x');y=num('y');size=num('font-size',16)
                font='SheetC'+str(int(num('font-weight',400)>=600))
                face=pdfmetrics.getFont(font).face
                unknown=sorted({ch for ch in s if ord(ch) not in face.charToGlyph and not ch.isspace()})
                if unknown:raise ValueError('字体缺字 '+''.join(unknown))
                w=pdfmetrics.stringWidth(s,font,size)
                anchor=a.get('text-anchor','start')
                if anchor=='middle':x-=w/2
                if anchor=='end':x-=w
                if x<20 or x+w>1420 or y<20 or y>995:overflows.append(s[:40])
                cv.translate(x,y);cv.scale(1,-1);cv.setFont(font,size);cv.drawString(0,0,s)
            elif tag=='rect':
                cv.roundRect(num('x'),num('y'),num('width'),num('height'),num('rx'),**style)
            elif tag=='circle':cv.circle(num('cx'),num('cy'),num('r'),**style)
            elif tag in ('polyline','polygon','path'):
                p=cv.beginPath()
                if tag=='path':
                    txt=a['d']
                    pattern=r'[MLZVH]|[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)'
                    if re.sub(pattern,'',txt).strip(' ,\t\n'):raise ValueError('不支持的路径命令')
                    tokens=iter(re.findall(pattern,txt))
                    for k in tokens:
                        if k=='Z':p.close();continue
                        if k in ('M','L'):x=float(next(tokens));y=float(next(tokens))
                        elif k=='H':x=float(next(tokens))
                        elif k=='V':y=float(next(tokens))
                        else:raise ValueError('需显式路径')
                        (p.moveTo if k=='M' else p.lineTo)(x,y)
                else:
                    for i,pair in enumerate(a['points'].split()):
                        x,y=map(float,pair.split(','))
                        (p.moveTo if not i else p.lineTo)(x,y)
                    if tag=='polygon':p.close()
                cv.drawPath(p,**style)
            else:raise ValueError('含不支持的图元 '+tag)
            rendered+=1;cv.restoreState()
        cv.restoreState();cv.showPage()
        results.append(dict(sheet=file.relative_to(base).as_posix(),title=label,objects=rendered,overflow=overflows))
    cv.save()
    with output.open('xb') as f:f.write(buffer.getvalue())
    return results

if __name__=='__main__':
    parser=argparse.ArgumentParser(description='从本技能 geometry 目录输出 A3 矢量图册')
    parser.add_argument('folder');parser.add_argument('output');parser.add_argument('--regular');parser.add_argument('--bold')
    a=parser.parse_args()
    print(build(a.folder,a.output,a.regular,a.bold))

