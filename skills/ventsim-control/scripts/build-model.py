"""Build a small rectangular-airway demonstration using the verified vendor DemoMine VSM layout."""
import argparse
import gzip
import json
import math
from pathlib import Path
import sys
import uuid
from ventsim import sha256,read_model
import vent_controls as VC

TEMPLATE_SHA='e5ab534843deaeacdd9a94f503f1e13b1214e4acce23d50da73749712230b322'


def text(value):
    if not isinstance(value,str) or not value.strip() or any(ord(c)<32 for c in value):
        raise ValueError('Names must be nonempty text without control characters')
    return value


def number(value):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):
        raise ValueError('Expected a finite number')
    return value


def positive(value):
    value=number(value)
    if value<=0: raise ValueError('Expected a positive value')
    return value


def clean_table(lines,section,new_rows):
    start=next(i for i,line in enumerate(lines) if line.split('\t')[0]==section)
    end=lines.index('END\t'+section,start)
    lines[start+1:end]=new_rows


def build(spec,template,out,dxf=None):
    if sha256(template)!=TEMPLATE_SHA:
        raise ValueError('Only the verified factory DemoMine.vsm template is supported')
    if out.exists() or (dxf and dxf.exists()):
        raise FileExistsError('Choose new output paths')
    if out.suffix.lower()!='.vsm' or (dxf and dxf.suffix.lower()!='.dxf'):
        raise ValueError('Expected .vsm / .dxf output extensions')
    name=text(spec['name'])
    nodes={}
    for n in spec['nodes']:
        key=text(n['id'])
        pt=tuple(number(n[k]) for k in ('x','y','z'))
        if key in nodes or pt in nodes.values(): raise ValueError('Duplicate node or coordinate')
        nodes[key]=pt
    if len(nodes)<2 or not spec['airways']:raise ValueError('Need nodes and airways')
    lines=gzip.decompress(template.read_bytes()).decode('utf-8-sig').splitlines()
    assignments=VC.native_presets(lines,spec['airways'])
    header=lines[0].split('\t')
    header[1]=name
    lines[0]='\t'.join(header)
    main=next(i for i,line in enumerate(lines) if line.startswith('MAIN\t'))
    fields=lines[main].split('\t')
    baseline=lines[main+2].split('\t') # Vendor ID 2, regular rectangular airway.
    index={key:fields.index(key) for key in fields if key}
    if baseline[index['Unique No']]!='2' or baseline[index['Branch Flags']]!='257':
        raise ValueError('Unexpected template branch layout')
    # With controls, opening DESIGN's resistance grid must not delete a
    # zero-valued shock preset and turn every branch into AUTO. Persist an
    # explicit manual zero for this loss-free teaching model instead.
    shock_type=1 if any("control" in e for e in spec["airways"]) else 20
    if shock_type==20:
        shock=lines[lines.index('SHOCKFACTORS')+1].split('\t')
        shock[:5]=[str(shock_type),'No local losses','0','0','0']
        shock[6]=str(uuid.uuid4())
        lines.insert(lines.index('SHOCKFACTORS')+1,'\t'.join(shock))
    ktemplate=lines[lines.index('KFACTORS')+1].split('\t')
    kvals={}
    edges=set()
    ids=set()
    used=set()
    output=[]
    drawing=['0','SECTION','2','ENTITIES']
    for a in spec['airways']:
        ident=a['id']
        if type(ident)!=int or ident<1 or ident in ids:raise ValueError('Expected unique positive integer airway IDs')
        ids.add(ident)
        start,end=a['from'],a['to']
        p1,p2=nodes[start],nodes[end]
        pair=frozenset((start,end))
        if len(pair)<2 or pair in edges: raise ValueError('Coincident or zero-length airway')
        edges.add(pair);used.update(pair)
        width,height,k=map(positive,(a['width'],a['height'],a['k']))
        fixed=positive(a['fixed_flow_m3s']) if 'fixed_flow_m3s' in a else None
        length=math.dist(p1,p2)
        area=width*height
        perimeter=2*(width+height)
        resistance=VC.native_r(a,length)
        if k not in kvals:
            kid=30+len(kvals)
            preset=ktemplate.copy()
            preset[0:3]=[str(kid),f'Project k {k:g}',str(k)]
            preset[7:9]=[str(k),str(uuid.uuid4())]
            lines.insert(lines.index('KFACTORS')+1,'\t'.join(preset))
            kvals[k]=kid
        vals=baseline.copy()
        updates={'MAIN':len(output)+1,'Unique No':ident,'GUID':str(uuid.uuid4()),'Branch Name':text(a['name']),
            'Entry Node':start,'Exit Node':end,'Width':width,'Height':height,'Area':area,'Perimeter':perimeter,
            'Length':length,'kFactor':k,'kFactor type':kvals[k],'shock Type':shock_type,'shock factor':0,
            'Resistance':resistance,'Resistance Type':assignments.get(ident,0),'Branch Flags':261 if fixed else 257,'QuantityFix':fixed or 0,
            'Quantity':0,'Resistance Total':0,'Calc Sim Pressure':0,'Pressure From':0,'Pressure To':0,
            'Pressure Branch':0,'Dry Massflow':0,'PressureRes':0,'heat active':'False',
            'Primary Layer':1,'Secondary Layer':1,'Show Flag':1}
        if 'control' in a:
            updates['Notes']=VC.note(a)
            updates['iconpos']=a['control']['position']
        for suffix,pt in [('1',p1),('2',p2)]:
            updates.update({axis+suffix:val for axis,val in zip('XYZ',pt)})
        for f in fields:
            if f.lower().startswith(('wb air','db air','p air')):updates[f]=0
        for key,val in updates.items():
            vals[index[key]]=str(val)
        output.append('\t'.join(vals))
        drawing.extend(['0','LINE','8','AIRWAYS'])
        for offset,p in enumerate((p1,p2)):
            for group,val in zip((10,20,30),p):
                drawing.extend([str(group+offset),str(val)])
    if used!=nodes.keys():raise ValueError('Unconnected node listed in input')
    clean_table(lines,'MAIN',output)
    zs=[p[2] for p in nodes.values()]
    clean_table(lines,'LEVELS',['1\tProject\t'+str(min(zs))+'\t'+str(max(zs))])
    if "surface_elevation_m" in spec:
        # Confirmed on this exact template by reading two independent Save As files.
        # Only act on an explicit mine-datum elevation, never derive it from airway z.
        elev=number(spec["surface_elevation_m"])
        i=lines.index("HEATPHYSICALS")
        env=lines[i+2].split("\t")
        if (lines[i+1]!="Description" or lines[i+3]!="AIRSIM" or
                len(env)!=28 or env[1]!="1944" or not -1e9<=elev<=1e9):
            raise ValueError("Unexpected environment layout or invalid surface elevation")
        env[1]=str(elev)
        lines[i+2]="\t".join(env)
    # The source row is on a hidden secondary layer. Use the enabled pair and
    # avoid calling mine airways shafts just because the example did.
    for section,label in (('PRIMARY','Network'),('SECONDARY','Project')):
        idx=lines.index(section)+2
        layer=lines[idx].split('\t')
        if layer[0]!='1' or layer[2]!='True':
            raise ValueError('Expected enabled first project layers')
        layer[1]=label
        lines[idx]='\t'.join(layer)
    # Center on the project, never on the factory example.
    center=[(min(pt[i] for pt in nodes.values())+max(pt[i] for pt in nodes.values()))/2 for i in range(3)]
    spread=max(math.dist(pt,center) for pt in nodes.values())*2
    for section in ('SAVEVIEWS','STATE'):
        i=lines.index(section)+1
        while lines[i]!='END\t'+section:
            parts=lines[i].split('\t')
            if len(parts)>=8:
                parts[1:4]=[str(c) for c in center]
                if section=='STATE':
                    parts[4:7]=[str(max(8.,spread*1.20)),str(math.pi),'1.20']
                lines[i]='\t'.join(parts)
            i+=1
    data=gzip.compress(('\r\n'.join(lines)+'\r\n').encode('utf-8'),mtime=0)
    out.parent.mkdir(exist_ok=True,parents=True)
    with out.open('xb') as f:f.write(data)
    info,_,rows=read_model(out)
    if len(rows)!=len(ids):raise ValueError('Reopened branch count mismatch')
    if dxf:
        dxf.parent.mkdir(exist_ok=True,parents=True)
        with dxf.open('x',encoding='ascii',newline='') as f:
            f.write('\r\n'.join(drawing+['0','ENDSEC','0','EOF','']))
    return {'name':info['title'],'airways':len(rows),'output':str(out),'sha256':sha256(out),'solution':'not calculated'}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--template',type=Path,default=Path(r'C:\Program Files\Ventsim DESIGN 6\examples\DemoMine.vsm'))
    parser.add_argument('--dxf',type=Path)
    a=parser.parse_args()
    try:print(json.dumps(build(json.loads(a.input.read_text(encoding='utf-8-sig')),a.template,a.out,a.dxf),ensure_ascii=False))
    except (ValueError,KeyError,OSError) as exc:sys.exit(str(exc))

