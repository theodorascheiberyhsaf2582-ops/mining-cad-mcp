"""Feature-aware open-surface loft. No invented pavement thickness, wall footings or ground closure."""
from __future__ import annotations
import csv,hashlib,json,math,os,re,shutil,struct,sys,tempfile
from collections import Counter,defaultdict
from pathlib import Path
from types import SimpleNamespace

import hint_surface as H
from hint_surface import need

COLORS={'surface':(55,94,111),'shoulder':(153,176,186),'ditch':(25,164,177),
        'wall':(220,160,76),'bench':(205,197,139),'cut':(177,121,86),'fill':(106,151,116),
        'steep':(164,138,101),'transition':(144,139,124)}
LINE={'CENTER':(248,217,94),'LEFT':(124,223,230),'RIGHT':(124,223,230),'OPEN':(248,80,54)}
TITLE={'surface':'行车道','shoulder':'路肩','ditch':'边沟','wall':'支挡面','bench':'平台',
       'cut':'向上坡面','fill':'向下坡面','steep':'陡面','transition':'过渡'}
def encoded(x):
    return json.dumps(x,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf8')

def cross(a,b,c):
    x,y,z=(v-u for u,v in zip(a,b));i,j,k=(v-u for u,v in zip(a,c))
    return (y*k-z*j,z*i-x*k,x*j-y*i)

def steps(a,b,fa,fb):
    """Monotone strip: force lane & shoulder seams; align homologous edges before optimizing diagonals."""
    yield 0,0,1
    yield 1,0,0
    yield 1,1,1
    yield 2,1,0
    na,nb=len(a),len(b)
    if na==nb and fa==fb:
        for i in range(2,na-1):
            if math.dist(a[i+1],b[i])<=math.dist(a[i],b[i+1]):
                yield i,i,1
                yield i+1,i,0
            else:
                yield i,i,0
                yield i,i+1,1
        return
    need(na*nb<=65536,"断面过于复杂，需另行设计连面关系。")
    def marked(f,i):
        return f[i-1],f[i] if i<len(f) else 'end'
    # A pair of matching break points is a strong anchor; transitions can still start or finish.
    dist={(2,2):0.}
    parent={}
    for i in range(2,na):
        for j in range(2,nb):
            if (i,j)==(2,2):continue
            left=dist.get((i-1,j),math.inf)
            right=dist.get((i,j-1),math.inf)
            anchor=marked(fa,i)==marked(fb,j)
            delta=math.dist(a[i],b[j])
            dist[i,j]=min(left,right)+delta+(0 if anchor else 2.)
            parent[i,j]=int(left<right)
    i,j=na-1,nb-1
    arc=[]
    while i>2 or j>2:
        forward=parent[i,j]
        if forward:i-=1
        else:j-=1
        arc.append((i,j,forward))
    yield from reversed(arc)

def loft(rows,check):
    pts=[]
    grid=[]
    faces=defaultdict(list)
    changes=0
    special=[]
    for row in rows:
        start=len(pts)
        pts.append((row['x'],row['y'],row['z']))
        item={}
        for side in ('left','right'):
            ids=[start]
            for p in row[side][1:]:
                ids.append(len(pts));pts.append(H.position(row,p))
            item[side]=ids
            if abs(row.get(side+"_gap",0.))>.002:special.append(ids[-1])
        grid.append(item)
    min_area=math.inf
    down=0
    intervals=[]
    for k,(r,s) in enumerate(zip(rows,rows[1:])):
        for side in ('left','right'):
            a,b=r[side],s[side]
            fa,fb=r[side+'_types'],s[side+'_types']
            aa,bb=grid[k][side],grid[k+1][side]
            if fa!=fb:changes+=1
            # March in increasing offset. The left strip reverses the lateral direction.
            for i,j,advance_a in steps(a,b,fa,fb):
                if advance_a:
                    face=(aa[i],aa[i+1],bb[j])
                    name=fa[i]
                else:
                    face=(aa[i],bb[j+1],bb[j])
                    name=fb[j]
                if side=='left':face=face[::-1]
                # E,N,Z basis. Horizontal projections may vanish for vertical walls.
                normal=cross(*(pts[z] for z in face));area=math.hypot(*normal)/2
                need(area>0 and math.isfinite(area),f"第 {k+1} 对断面有退化面，需检查同桩点。")
                min_area=min(min_area,area)
                if normal[2]<-1e-10:
                    down+=1
                    if len(intervals)<30:intervals.append((r["s"],side,name))
                faces[name].append(face)
    faces=dict(faces)
    counts={k:len(f) for k,f in faces.items()}
    span=len(grid[0]['left'])+len(grid[0]['right'])+len(grid[-1]['left'])+len(grid[-1]['right'])-4
    bcount=span+2*(len(rows)-1)
    # Verify watertight adjacency *within* the open ribbon, and one perimeter only.
    edge={}
    used=set()
    for flist in faces.values():
        for face in flist:
            used.update(face)
            for a,b in zip(face,(face[1],face[2],face[0])):
                key=(min(a,b),max(a,b))
                cnt,delta=edge.get(key,(0,0))
                edge[key]=(cnt+1,delta+(1 if a<b else -1))
    outline=Counter()
    for (a,b),(n,delta) in edge.items():
        need(n==1 or n==2 and delta==0,"有重边或三角面方向不连续。")
        if n==1:outline[a]+=1;outline[b]+=1
    need(len(used)==len(pts)==check['shared_vertices'] and len(outline)==bcount and set(outline.values())=={2}
         and len(pts)-len(edge)+sum(counts.values())==1,"道路表面存在漏点、意外开口或拓扑不完整。")
    check.update(triangles=sum(counts.values()),face_groups=counts,transition_halves=changes,
                 min_triangle_area_m2=min_area,negative_plan_faces=down,negative_examples=intervals,
                 boundary_edges=bcount,edges=len(edge),euler=1,closed_solid=False)
    return pts,faces,grid,special

def local_mesh(pts,faces):
    ids=sorted({k for face in faces for k in face})
    remap={k:i for i,k in enumerate(ids)}
    return tuple(pts[i] for i in ids),tuple(tuple(remap[j] for j in face) for face in faces)

def alignment(pts,grid,special):
    lines=[('CENTER',tuple(pts[r['left'][0]] for r in grid))]
    for side in ('left','right'):
        lines.append((side.upper(),tuple(pts[r[side][2]] for r in grid)))
    lines.extend(('OPEN',(pts[i],)) for i in special)
    return lines

def native(out,pts,faces,grid,special):
    owner=Path(__file__).resolve().parents[2]/'3dmine-control/scripts'
    if str(owner) not in sys.path:sys.path.insert(0,str(owner))
    import native_geometry as ng
    import native_return
    need(Path(ng.__file__).resolve().parent==owner,"缺少同版本的 3DMine 文件适配器。")
    meshes=[]
    layers={k:LINE[k] for k in ['CENTER','LEFT','RIGHT']}
    if special:layers['OPEN']=LINE['OPEN']
    for key,fs in faces.items():
        name='RD_'+key.upper()
        layers[name]=COLORS[key]
        meshes.append(ng._mesh(name,*local_mesh(pts,fs)))
    lines=[ng.String(k,p) for k,p in alignment(pts,grid,special)]
    model=ng.Model(lines,meshes,layers,[])
    count=sum(len(m.vertices)+len(m.faces) for m in meshes)+sum(len(line.vertices) for line in lines)
    need(count<=ng._MAX_ITEMS,"3DMine 单工程超出 30 万记录，请分段生成。")
    output=ng._render(model)
    out.mkdir()
    for name,data in output.items():
        (out/name).write_bytes(data)
    strings,found,_,_,_=native_return._decode((out/'geometry.3dp').read_bytes())
    ng._compare_geometry(model,strings,found,by_layer=True)
    need(ng._read_strings((out/'geometry.3ds').read_bytes())==lines and
         ng._read_meshes((out/'geometry.3dm').read_bytes())==meshes,"3DMine 分件回读不一致。")
    return dict(objects=count,meshes=len(found),faces=sum(len(v.faces) for v in found),
                file_verified=True,desktop_open_verified=False)

def origin_of(pts):
    return [round((min(col)+max(col))/2.,3) for col in zip(*pts)]

def glb(out,pts,faces,origin):
    """glTF uses local east/up/south. Split only those faces that would collapse at float32."""
    vs=[(x-origin[0],z-origin[2],origin[1]-y) for x,y,z in pts]
    header={"asset":{"version":"2.0","generator":"Mining CAD MCP 2.8"},
            "scene":0,"scenes":[{"nodes":[]}],"meshes":[],"nodes":[],"materials":[],"accessors":[],
            "bufferViews":[],"extras":{"origin_ENZ_m":origin,"axes":"X east, Y up, Z south","closed":False}}
    blob=bytearray()
    f3=struct.Struct("<3f")
    def buf(data,target,n,kind,ctype,**extra):
        v=len(header["bufferViews"])
        header["bufferViews"].append(dict(buffer=0,byteOffset=len(blob),byteLength=len(data),target=target))
        blob.extend(data)
        header["accessors"].append(dict(bufferView=v,componentType=ctype,count=n,type=kind,**extra))
        return len(header["accessors"])-1
    def group(key,fs,m,translation):
        data,indices=local_mesh(vs,fs)
        positions=[f3.unpack(f3.pack(*(x-y for x,y in zip(p,translation)))) for p in data]
        blocked=[]
        for n,tri in enumerate(indices):
            if math.hypot(*cross(*(positions[i] for i in tri)))==0.:blocked.append(n)
        if blocked:
            need(len(fs)>1,"单面不能可靠编码至 GLB，请使用双精度工程。")
            hit=set(blocked)
            normal=[f for i,f in enumerate(fs) if i not in hit]
            if normal:group(key,normal,m,translation)
            for i in blocked:group(key,[fs[i]],m,vs[fs[i][0]])
            return
        accessor=buf(b''.join(f3.pack(*p) for p in positions),34962,len(data),"VEC3",5126,
                min=list(map(min,zip(*positions))),max=list(map(max,zip(*positions))))
        ind=buf(b''.join(struct.pack('<3I',*f) for f in indices),34963,len(indices)*3,"SCALAR",5125)
        label=TITLE[key]
        header["scenes"][0]["nodes"].append(len(header["nodes"]))
        header["nodes"].append(dict(name=label,mesh=len(header["meshes"]),translation=list(translation)))
        header["meshes"].append(dict(name=label,primitives=[dict(attributes=dict(POSITION=accessor),
                                       indices=ind,material=m,mode=4)]))
    for name,fs in faces.items():
        m=len(header['materials'])
        rgb=[(x/255.)**2.2 for x in COLORS[name]]
        header["materials"].append(dict(name=TITLE[name],doubleSided=True,
            pbrMetallicRoughness=dict(baseColorFactor=rgb+[1.],metallicFactor=0.,roughnessFactor=.83)))
        group(name,fs,m,[0.,0.,0.])
    header["buffers"]=[{"byteLength":len(blob)}]
    h=encoded(header);h+=b' '*(-len(h)%4)
    binary=struct.pack('<4sIIII',b'glTF',2,28+len(h)+len(blob),len(h),0x4e4f534a)+h+struct.pack('<I4s',len(blob),b'BIN\x00')+blob
    out.write_bytes(binary)

def obj(folder,pts,faces,origin):
    with (folder/'road.obj').open('x',encoding='ascii',newline='\n') as out, (folder/'road.mtl').open('x',encoding='ascii') as mat:
        out.write('# ENZ metres. Add origin '+str(origin)+' for survey coordinates\nmtllib road.mtl\n')
        for pt in pts:out.write('v %.10f %.10f %.10f\n'%tuple(a-b for a,b in zip(pt,origin)))
        for key,fs in faces.items():
            mat.write('newmtl '+key+'\nKd %.6f %.6f %.6f\nillum 1\n\n'%tuple(x/255. for x in COLORS[key]))
            out.write('g '+key+'\nusemtl '+key+'\ns off\n')
            for i,j,k in fs:out.write(f'f {i+1} {j+1} {k+1}\n')

def dxf(path,pts,faces,grid,special,*,mesh=True):
    """3D POLYLINE breaklines and optional 3DFACE surfaces in survey metres."""
    with path.open('x',encoding='ascii',newline='\r\n') as out:
        def emit(*fields):out.write('\n'.join(str(x) for x in fields)+'\n')
        def point(v,di=0):
            for j,c in enumerate(v):emit(10+di+j*10,format(c,'.10f'))
        emit(0,'SECTION',2,'HEADER',9,'$ACADVER',1,'AC1009',0,'ENDSEC')
        emit(0,'SECTION',2,'TABLES',0,'TABLE',2,'LAYER',70,len(faces)+6)
        for key,ix in dict(CENTER=2,LEFT=4,RIGHT=4,OPEN=1,TOE_L=6,TOE_R=6,**dict(
                zip(('RD_'+k.upper() for k in faces),[7,8,4,32,33,94,52,12,65]))).items():
            emit(0,'LAYER',2,key,70,0,62,ix,6,'CONTINUOUS')
        emit(0,'ENDTAB',0,'ENDSEC',0,'SECTION',2,'ENTITIES')
        chain=alignment(pts,grid,special)+[('TOE_L' if k=='left' else 'TOE_R',tuple(pts[r[k][-1]] for r in grid)) for k in ('left','right')]
        for layer,poly in chain:
            if len(poly)==1:
                emit(0,'POINT',8,layer);point(poly[0])
                continue
            emit(0,'POLYLINE',8,layer,66,1,10,0,20,0,30,0,70,8)
            for p in poly:
                emit(0,'VERTEX',8,layer);point(p);emit(70,32)
            emit(0,'SEQEND',8,layer)
        if mesh:
            for key,triangles in faces.items():
                layer='RD_'+key.upper()
                for a,b,c in triangles:
                    emit(0,'3DFACE',8,layer)
                    for di,i in enumerate((a,b,c,c)):point(pts[i],di)
        emit(0,'ENDSEC',0,'EOF')

def profiles(out,rows,pts,grid,check):
    with (out/'vertices.csv').open('x',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['id','station_m','side','ordinal','offset_right_m','E','N','Z','edge','gap_at_end_m'])
        for r,ix in zip(rows,grid):
            for side in ('left','right'):
                for j,n in enumerate(ix[side]):
                    if side=='right' and j==0:continue
                    writer.writerow([n,r["s"],('C' if j==0 else side[0].upper()),j,r[side][j][0],*pts[n],
                         r[side+"_types"][j-1] if j else 'center',r.get(side+'_gap','') if j+1==len(ix[side]) else ''])
    with (out/'open_ends.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,['station','side','offset','design_z','ground_z','gap_m'])
        w.writeheader()
        w.writerows(check['open_ends'])

def display(rows,pts,faces,grid,origin,check,name):
    # Position array is in metres and shifted before sending to the GPU.
    def gs(r,side):
        line=r.get(side+'_ground',[])
        return [[round(a,5),round(z,5)] for a,z in line]
    sections=[]
    for r,g in zip(rows,grid):
        sections.append([r["s"],g["left"][0],len(g["left"])-1,len(g["right"])-1,
                         round(r['nx'],11),round(r['ny'],11),gs(r,'left'),gs(r,'right'),
                         r.get('left_gap'),r.get('right_gap')])
    return dict(schema='mining-road-view/1',name=name,origin=origin,
                points=[round(a-b,8) for pt in pts for a,b in zip(pt,origin)],
                groups=[dict(name=TITLE[k],key=k,rgb=COLORS[k],faces=[i for t in fs for i in t]) for k,fs in faces.items()],
                sections=sections,check={k:check.get(k) for k in ('ground_checked','plan_m','triangles','shared_vertices',
                        'first','last','station_count','closed_ends','labels_verified','negative_plan_faces')},
                gaps=[[x['station'],x['side'],x['gap_m']] for x in check['open_ends']])

def build(source,folder,*,annotations=None,extra=None):
    """Create one new delivery, never modify the HintCAD project or an existing result."""
    import gzip
    dest=Path(folder)
    need(dest.is_absolute() and not os.path.lexists(dest) and dest.parent.is_dir() and dest.parent.resolve()==dest.parent
         and not dest.is_relative_to(Path(source).parent),"输出须是输入以外的新建本地目录。")
    rows,check=H.parse(source,annotations)
    pts,faces,grid,special=loft(rows,check)
    origin=origin_of(pts)
    check['origin_ENZ_m']=origin
    check["bounds_ENZ_m"]=[list(map(f,zip(*pts))) for f in (min,max)]
    check['width_m']=[f(r['right'][2][0]-r['left'][2][0] for r in rows) for f in (min,max)]
    with tempfile.TemporaryDirectory(dir=dest.parent,prefix=".road-") as td:
        out=Path(td)/"new"
        out.mkdir()
        profiles(out,rows,pts,grid,check)
        check['native']=native(out/'3DMine',pts,faces,grid,special)
        glb(out/'road.glb',pts,faces,origin)
        obj(out,pts,faces,origin)
        dxf(out/'road.dxf',pts,faces,grid,special)
        dxf(out/'axes.dxf',pts,faces,grid,special,mesh=False)
        view=display(rows,pts,faces,grid,origin,check,source.stem)
        if extra:extra(view,out)
        blob=gzip.compress(encoded(view),compresslevel=6,mtime=0)
        (out/'road.json.gz').write_bytes(blob)
        note=("本成果按 PM 直线、圆弧和 3DR 横断面生成，保留源平面和高程基准，未做投影转换。单位为米。\n"
              "road.glb 为局部东、上、南。road.obj 为局部东、北、高，与 road.mtl 同放。原点见 road.json 的 origin_ENZ_m。\n"
              "3DMine/geometry.3dp 与 road.dxf、axes.dxf、vertices.csv 使用原始东、北、高坐标。axes.dxf 只含特征线和标记。\n"
              "保留相邻原桩的断面点并连成三角网。桩间为直线插值，路线里程和弦长分别列出。模型是开放设计表面，"
              "没有虚构的路面厚度、地基、支挡结构或交地封口。变化段的三角面分组仅供查看，须对照实际断面。\n"
              "open_ends.csv 单列绝对高差大于 0.002 m 的设计末端。无已核对的 HDM、DMX 时不能判断是否交地。"
              "请在工程应用前由专业人员核查线位、相邻路臂、坡墙与地形。\n")
        (out/'说明.txt').write_text(note,encoding='utf-8-sig')
        check.update(name=source.stem,schema='hint-surface/1',units='m',axes='ENZ',
                     files={f.relative_to(out).as_posix():H.sha(f) for f in out.rglob('*') if f.is_file()})
        (out/'road.json').write_text(json.dumps(check,indent=2,ensure_ascii=False,allow_nan=False),'utf8')
        need(not os.path.lexists(dest) and out.resolve()==dest.parent/Path(td).name/'new'
             and dest.parent.resolve()==dest.parent,"输出位置在生成过程中改变。")
        out.rename(dest)
    return dict(ok=True,folder=str(dest),sha256=H.sha(dest/'road.json'),station_count=len(rows),
                triangles=check['triangles'],vertices=len(pts),plan_m=check['plan_m'],closed_solid=False,
                ground_checked=check['ground_checked'],open_ends=len(check['open_ends']) if check["ground_checked"] else None,
                desktop_open_verified=False)
