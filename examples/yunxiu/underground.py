"""Physical mine, synthetic geological envelope and systems. All lengths are in metres."""
import math
from fabric import plus
from network import ore_y, COLUMNS, INFO

STATES={"回采":"#e49252","准备":"#edc26e","开拓":"#86b3be","充填":"#52b7a5","留设":"#9c92b2"}
SYSTEMS={"ramp":"ramp","cage":"shaft","hoist":"shaft","fan":"shaft","intake":"drift",
         "return":"return","upper":"return","raise":"raise","access":"access",
         "station":"drift","ore":"ore","water":"service","service":"service","crusher":"ore"}

def add_underground(scene,model,analysis):
    flows={r["id"]:r for r in analysis["airways"]}
    pts=model["nodes"]
    for row in model["edges"][:model["physical"]]:
        uid,kind,z=row["id"],row["kind"],row["level"]
        origin,end=row["a"],row["b"]
        a,b=pts[origin],pts[end]
        flow=flows.get(uid,{})
        shade=INFO[kind][1]
        item=scene.item(f"V{uid:03}",row["name"],SYSTEMS[kind],f"UG_{z}_{kind.upper()}",z,
            medium="ug",kind=kind,axis=uid,nodes=[origin,end],a=a,b=b,length=row["length"],
            width=row["width"],height=row["height"],k=row["k"],q=flow.get("flow_m3s"),
            speed=flow.get("velocity_ms"),loss=flow.get("friction_drop_pa"),
            caption=INFO[kind][0],color=shade)
        # Same rectangular section as the three native working copies.
        item.beam(a,b,row["width"],row["height"],shade).line([a,b])
    for s in model["stopes"]:
        z=s["level"]
        c=STATES[s["state"]]
        obj=scene.item(s["code"],s["name"],"stope",f"ST_{z}",z,medium="ug",color=c,
                       state=s["state"],airway=s["airway"],caption="采场空区包络",
                       extent=[s["dx"],s["dy"],50],a=s["bottom"],b=s["top"])
        rings=[]
        w,h=s["dx"]/2,s["dy"]/2
        for j,(v,coef) in enumerate(((0,.77),(9,1),(38,.92),(50,.72))):
            x=s["x"]
            y=ore_y(x,z+v)
            outline=[(-.82,-.97),(.85,-.97),(1,-.44),(.93,.85),(.44,1),(-.93,.88),(-1,.03)]
            rings.append([(x+u*w*coef,y+t*h*coef,z+v) for u,t in outline])
        obj.rings(rings,c)
    for r in model["rooms"]:
        p=r["p"];k=r["kind"];z=r["level"]
        obj=scene.item(r["code"],r["name"],"chamber",f"CH_{z}_{k.upper()}",z,medium="ug",
             color=INFO[k][1],extent=r["size"],p=p,caption="井下硐室",kind=k)
        obj.box(p,r["size"],INFO[k][1]).line([p])
        w,d,h=r["size"]
        obj.box(plus(p,(0.,0.,h*.50)),[w*.92,d*.86,.4],"#d9eaf0")
    body=scene.item("GEO-01","倾斜矿体包络","body","GEO_ENVELOPE",medium="ug",color="#e9ac67",
                    caption="虚拟地质体",note="按 25 个采场构造的演示包络，未估算资源量。")
    rings=[]
    for z in range(568,1001,24):
        row=[]
        ts=[i*math.tau/40 for i in range(40)]
        for a in ts:
            x=55+(421+7*math.sin(z/37))*math.copysign(abs(math.cos(a))**.45,math.cos(a))
            y=ore_y(x,z)+(51+4*math.sin(2*a+z/41))*math.copysign(abs(math.sin(a))**.66,math.sin(a))
            row.append((x,y,z))
        rings.append(row)
    body.rings(rings,"#d28f53")
    # Accessories are identified as conceptual routes. They are not ventilation airways.
    def route(code,title,kind,level,points,r,color,note,medium="ug"):
        ob=scene.item(code,title,kind,("SYS_"+kind+"_"+str(level)).upper(),level,
                      medium=medium,color=color,caption="辅助系统示意",note=note,
                      path=points,length=sum(math.dist(a,b) for a,b in zip(points,points[1:])))
        ob.line(points)
        for a,b in zip(points,points[1:]):
            ob.pipe(a,b,r,color,n=8)
        return ob

    for i,z in enumerate(model["levels"],1):
        route(f"DR-{z}",f"+{z} 集水管线","water",z,
            [[365,37,z-1.5],[-187,37,z-1.5],[-187,-155,z-1.5],[-240,-155,z-1.5],pts[f"P{i}"]],
            .66,"#328fed","由运输巷汇入该中段泵房，按节点示意。")
        route(f"PW-{z}",f"+{z} 供电干线","power",z,
            [[-189,-154,z+1],[-240,-154,z+1],pts[f"E{i}"],[-240,-155,z+2],
             [-185,-155,z+2],[-185,41,z+2],[365,41,z+2]],.48,"#eecb46",
            "分段电缆示意，无负荷选型。")
        route(f"CF-{z}",f"+{z} 通信与压风","comms",z,
            [[-185,-153,z+1.3],[-185,39,z+1.3],[-340,39,z+1.3]],.5,"#be8fe9","随副井石门敷设的示意路径。")
        route(f"FL-{z}",f"+{z} 充填干管","fill",z,
            [[-36,-153,z+49],[-36,ore_y(-36,z+50),z+49],
             [365,ore_y(365,z+50),z+49]],.66,"#a3c466","从主井侧分出，分配至各采场上口。")
        for j,x in enumerate(COLUMNS,1):
            tie=[x,ore_y(-36,z+50)+(ore_y(365,z+50)-ore_y(-36,z+50))*(x+36)/401,z+49]
            if x < -36:
                tie=[-36,ore_y(-36,z+50),z+49]
            route(f"FB-{z}-{j}",f"+{z} 充填分支 {j}","fill",z,[tie,pts[f"U{i}{j}"]],
                  .42,"#b3ca78","充填至采场上口。")
    route("DR-M","分级排水立管","water",0,
          [pts["P5"],pts["P4"],pts["P3"],pts["P2"],pts["P1"],[-240,-224,984],
           [-75,-300,984],[-75,-300,1000]],.89,"#3189fc","示意送至主广场水处理设施。")
    route("PW-M","副井电力立缆","power",0,
          [[-184,-296,1000],[-184,-296,989],[-189,-154,989],[-189,-154,601]],
          .74,"#f0c949","中段变电所随副井引入。")
    route("CF-M","压风通信干管","comms",0,
          [[-195,-343,1000],[-195,-343,992],[-185,-153,992],[-185,-153,601]],
          .64,"#bb8be1","随副井下行，沿中段向斜坡道延伸。")
    route("FL-M","充填输送立管","fill",0,
          [[81,-356,1000],[81,-356,990],[-36,-153,990],[-36,-153,649]],
          .82,"#95be67","示意由地面充填站下行至各分段。")
    route("WP-1","主水仓吸水联络","water",600,
          [[-312,-234,596],[-270,-235,594],[-240,-224,598]],.77,"#3196fc","一号水仓至泵房。")
    route("WP-2","备用水仓吸水联络","water",600,
          [[-312,-252,596],[-270,-252,594],[-240,-224,598]],.77,"#3196fc","二号水仓至泵房。")
    # Explicit riser and section markers provide context in transparent cutaways.
    for a in ("M0","A0","F0","PORT"):
        title={"M0":"主井口","A0":"副井口","F0":"回风井口","PORT":"斜坡道口"}[a]
        x,y,z=pts[a]
        ob=scene.item("KY-"+a,title,"collar","SHAFT_COLLARS",medium="ug",p=pts[a],color="#f8e2ae",
                      caption="井口基准",note="共用坐标连接地面构筑物。")
        if a=="PORT":
            ob.box([x,y,z],[8.2,1.5,6.8],"#d4bc8a")
        else:
            ob.cylinder(x,y,z-1.5,7,1.5,"#d9d2b5",20)
        ob.line([pts[a]])
