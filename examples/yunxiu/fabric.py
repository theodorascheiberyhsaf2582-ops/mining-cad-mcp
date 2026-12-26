"""A small metric geometry writer. East/north/up in CAD, east/up/south in glTF."""
from __future__ import annotations
import math, struct, json
from collections import defaultdict
from pathlib import Path

ZERO=(0.,0.,0.)
UP=(0.,0.,1.)
ORIGIN=(0.,0.,800.)
def unit(a):
    n=math.hypot(*a)
    if n<1e-10:raise ValueError("zero length")
    return tuple(x/n for x in a)
def cross(a,b):
    x,y,z=a
    p,q,r=b
    return y*r-z*q,z*p-x*r,x*q-y*p
def minus(a,b):return tuple(x-y for x,y in zip(a,b))
def plus(a,b):return tuple(x+y for x,y in zip(a,b))
def offset(p,a,s):return tuple(x+s*y for x,y in zip(p,a))
def affine(p,a,u,b,v):return tuple(v0+x*u+y*v for v0,x,y in zip(p,a,b))
def rgb(hexstr):
    h=hexstr.lstrip("#")
    return tuple(int(h[k:k+2],16) for k in (0,2,4))
def orient(a,b):
    w=unit(minus(b,a))
    t=UP if abs(w[2])<.999999 else (0,1,0)
    u=unit(cross(t,w))
    return u,cross(w,u)
def coords(pts,d=5):
    return [tuple(round(x,d) for x in pt) for pt in pts]


class Item:
    def __init__(self,code,title,category,layer,level=0,**props):
        self.meta=dict(id=code,name=title,group=category,layer=layer,level=level,**props)
        self.v=[]
        self.c=[]
        self.f=[]
        self.lines=[]

    def mesh(self,verts,faces,color):
        index=len(self.v)
        ps=coords(verts)
        self.v.extend(ps)
        if isinstance(color,str):
            self.c.extend([color]*len(ps))
        else:
            assert len(color)==len(ps)
            self.c.extend(color)
        for tri in faces:
            assert len(tri)==3 and min(tri)>=0 and max(tri)<len(ps)
            a,b,c=(ps[j] for j in tri)
            if math.hypot(*cross(minus(b,a),minus(c,a)))<1e-9:
                raise ValueError(("degenerate",self.meta["id"],tri,a,b,c))
            self.f.append(tuple(i+index for i in tri))
        return self

    def line(self,pts):
        p=coords(pts)
        assert p and all(a!=b for a,b in zip(p,p[1:]))
        self.lines.append(p)
        return self

    def rings(self,rows,color,closed=True,caps=True):
        n=len(rows[0])
        assert len(rows)>=2 and n>=2 and all(len(row)==n for row in rows)
        f=[]
        if caps and closed:
            j=(len(rows)-1)*n
            for i in range(1,n-1):
                f.extend([(0,i+1,i),(j,j+i,j+i+1)])
        for j in range(len(rows)-1):
            for i in range(n if closed else n-1):
                a=j*n+i;b=j*n+(i+1)%n
                f.extend([(a,b,b+n),(a,b+n,a+n)])
        return self.mesh([p for row in rows for p in row],f,color)

    def box(self,p,size,color,yaw=0):
        w,h,d=[v/2 for v in size]
        assert min(w,h,d)>0
        a,b=math.cos(yaw),math.sin(yaw)
        x,y,z=p
        return self.rings([[(x+i*a-j*b,y+i*b+j*a,z+k) for i,j in
                           ((-w,-h),(w,-h),(w,h),(-w,h))] for k in (-d,d)],color)

    def beam(self,a,b,w,h,color,up=None):
        if up is None:
            u,v=orient(a,b)
        else:
            axis=unit(minus(b,a))
            u=unit(cross(up,axis))
            v=cross(axis,u)
        outline=[(-w/2,-h/2),(w/2,-h/2),(w/2,h/2),(-w/2,h/2)]
        return self.rings([[affine(p,u,i,v,j) for i,j in outline] for p in [a,b]],color)

    def pipe(self,a,b,r,color,n=10,top=None):
        u,v=orient(a,b)
        profile=[(math.cos(i*math.tau/n),math.sin(i*math.tau/n)) for i in range(n)]
        return self.rings([[affine(p,u,x*rad,v,y*rad) for x,y in profile]
                           for p,rad in [(a,r),(b,r if top is None else top)]],color)

    def cylinder(self,x,y,z,r,h,color,n=16,top=None):
        return self.pipe((x,y,z),(x,y,z+h),r,color,n,top)

    def metadata(self):
        cols=list(zip(*self.v))
        return dict(self.meta,bounds=[list(map(f,cols)) for f in (min,max)],faces=len(self.f))


class Scene:
    def __init__(self):
        self.items=[]
        self.codes=set()
    def item(self,code,*a,**k):
        assert code not in self.codes,code
        self.codes.add(code)
        obj=Item(code,*a,**k)
        self.items.append(obj)
        return obj

    def stats(self):
        from collections import Counter
        return dict(objects=len(self.items),vertices=sum(len(i.v) for i in self.items),
                    triangles=sum(len(i.f) for i in self.items),categories=Counter(i.meta["group"] for i in self.items))

    def cad(self,select=None,lines_only=False):
        """Combine sibling pieces by layer for practical sizes in the native viewer."""
        import native_geometry as ng
        strings,meshes,colors=[],[],{}
        merged={}
        for obj in self.items:
            if select and not select(obj.meta):continue
            layer=obj.meta["layer"]
            if obj.lines:
                ax="L_"+layer
                for path in obj.lines:
                    strings.append(ng.String(ax,tuple(path)))
                colors[ax]=rgb(obj.c[0])
            if lines_only:continue
            colors.setdefault(layer,rgb(obj.c[0]))
            if layer not in merged:
                merged[layer]=[([],[])]
            v,f=merged[layer][-1]
            if len(v)+len(obj.v)>32000 or len(f)+len(obj.f)>32000:
                if not v:raise ValueError("split large object "+obj.meta["id"])
                v,f=[],[]
                merged[layer].append((v,f))
            off=len(v)
            v.extend(obj.v)
            f.extend(tuple(i+off for i in tri) for tri in obj.f)
        for layer,chunks in merged.items():
            for v,f in chunks:
                assert len(v)<=32767 and len(f)<=32767 and v and f,layer
                meshes.append(ng.Mesh(layer,tuple(v),tuple(f)))
        return ng.Model(strings,meshes,colors,[])

    def glb(self,path,select=None):
        """Indexed colors are linear per glTF. A mesh node is one inspectable object."""
        body=bytearray()
        accessors=[]
        views=[]
        meshes=[]
        nodes=[]
        mats=[]
        material_index={}
        linear=[round((v/255/12.92 if v/255<=.04045 else ((v/255+.055)/1.055)**2.4)*65535) for v in range(256)]
        def attr(buf,n,typ,ctype,**kwargs):
            while len(body)%4:body.append(0)
            views.append(dict(buffer=0,byteOffset=len(body),byteLength=len(buf),target=34963 if typ=="SCALAR" else 34962))
            body.extend(buf)
            accessors.append(dict(bufferView=len(views)-1,componentType=ctype,count=n,type=typ,**kwargs))
            return len(accessors)-1
        for item in self.items:
            if select and not select(item.meta):continue
            assert item.v and item.f and len(item.v)==len(item.c)
            group=item.meta["group"]
            alpha={"body":.23,"envelope":.38,"geology":.5}.get(group,1.)
            if alpha not in material_index:
                material_index[alpha]=len(mats)
                mats.append(dict(name=f"Yunxiu {alpha:g}",doubleSided=True,alphaMode="BLEND" if alpha<1 else "OPAQUE",
                          pbrMetallicRoughness=dict(baseColorFactor=[1,1,1,alpha],metallicFactor=.04,roughnessFactor=.8)))
            v=[(x-ORIGIN[0],z-ORIGIN[2],-(y-ORIGIN[1])) for x,y,z in item.v]
            pos=b"".join(struct.pack("<fff",*p) for p in v)
            fp=list(struct.iter_unpack("<fff",pos))
            p=attr(pos,len(v),"VEC3",5126,min=list(map(min,zip(*fp))),max=list(map(max,zip(*fp))))
            colors=b"".join(struct.pack("<4H",*(linear[t] for t in rgb(cl)),65535) for cl in item.c)
            c=attr(colors,len(v),"VEC4",5123,normalized=True)
            ind=b"".join(struct.pack("<3I",*face) for face in item.f)
            f=attr(ind,len(item.f)*3,"SCALAR",5125)
            label=item.meta["id"]+"  "+item.meta["name"]
            nodes.append(dict(mesh=len(meshes),name=label,extras=item.metadata()))
            meshes.append(dict(name=label,primitives=[dict(attributes=dict(POSITION=p,COLOR_0=c),indices=f,
                            material=material_index[alpha],mode=4)]))
        doc=dict(asset=dict(version="2.0",generator="Mining CAD · Yunxiu"),scene=0,
                 scenes=[dict(name="云岫铜矿 · 教学",nodes=list(range(len(nodes))))],
                 accessors=accessors,bufferViews=views,nodes=nodes,meshes=meshes,materials=mats,
                 buffers=[dict(byteLength=len(body))],
                 extras=dict(axes="east,up,-north",origin_ENZ_m=ORIGIN,unit="m",teaching=True))
        js=json.dumps(doc,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()
        js+=b" "*(-len(js)%4)
        body+=b"\0"*(-len(body)%4)
        out=struct.pack("<4s4I",b"glTF",2,28+len(js)+len(body),len(js),0x4e4f534a)+js
        out+=struct.pack("<I4s",len(body),b"BIN\0")+body
        path.parent.mkdir(exist_ok=True,parents=True)
        path.write_bytes(out)
        return len(out)
