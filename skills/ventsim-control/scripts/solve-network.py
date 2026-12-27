"""Independent isothermal airflow analysis of a closed rectangular network with fixed flow drivers."""
import argparse
from collections import defaultdict, deque
import csv
import gzip
import importlib.util
import json
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from ventsim import read_model, sha256
import vent_controls as VC

RHO = 1.2
IDENTITY = 'Independent steady incompressible Atkinson network solver'
PRESSURE_TOL = 1e-8
MAX_SWEEPS = 5000


def tree_path(tree,start,end):
    parents={start:None}
    queue=deque([start])
    while queue and end not in parents:
        node=queue.popleft()
        for other,i,sign in tree[node]:
            if other not in parents:
                parents[other]=(node,i,sign)
                queue.append(other)
    if end not in parents:
        raise ValueError('Passive network is disconnected; its inter-component pressure is indeterminate.')
    path=[]
    node=end
    while node!=start:
        node,i,sign=parents[node]
        path.append((i,sign))
    return list(reversed(path))


def friction(r,q):
    return r*q*abs(q)


def solve(spec):
    coords={n['id']:tuple(float(n[k]) for k in 'xyz') for n in spec['nodes']}
    edges=spec['airways']
    if len(coords)!=len(spec['nodes']) or not coords:raise ValueError('Invalid node identities')
    known={}; flows={}; resistances={}; adjacency=defaultdict(list); injection=dict.fromkeys(coords,0.0)
    for b in edges:
        i=b['id'];u=b['from'];v=b['to']
        if i in flows or u==v:raise ValueError('Duplicate or degenerate airway')
        length=math.dist(coords[u],coords[v])
        w,h,k=(float(b[n]) for n in ('width','height','k'))
        if not all(math.isfinite(t) and t>0 for t in (w,h,k,length)):
            raise ValueError(f'Invalid resistance inputs for airway {i}')
        if 'control' in b:
            VC.validate(b['control'])
            if 'fixed_flow_m3s' in b:raise ValueError('定风量边界不能设置通风设施。')
        r=VC.loss(b,length)
        if not math.isfinite(r) or r<=0:raise ValueError(f'Invalid positive resistance for airway {i}')
        resistances[i]=r
        if 'fixed_flow_m3s' in b:
            q=float(b['fixed_flow_m3s'])
            if not math.isfinite(q) or q<=0:raise ValueError('Fixed flow must be finite and positive in its specified direction')
            known[i]=q;injection[u]-=q;injection[v]+=q
        elif VC.blocked(b):
            q=0.0
        else:
            q=0.0;adjacency[u].append((v,i,1));adjacency[v].append((u,i,-1))
        flows[i]=q
    if not known:raise ValueError('At least one fixed-flow driver is required')
    # Construct one feasible flow using conservation on a passive spanning tree.
    root=next(iter(coords));queue=deque([root]);parents={root:None};order=[]
    tree=defaultdict(list);tree_ids=set()
    while queue:
        u=queue.popleft();order.append(u)
        for v,i,sign in adjacency[u]:
            if v in parents:continue
            parents[v]=(u,i,sign)
            tree[u].append((v,i,sign));tree[v].append((u,i,-sign));tree_ids.add(i)
            queue.append(v)
    if len(parents)!=len(coords):
        raise ValueError('All nodes must be connected through passive airways after fixed-flow drivers are removed')
    for v in reversed(order[1:]):
        u,i,sign=parents[v]
        flows[i]=-sign*injection[v]
        injection[u]+=injection[v]
    cycles=[]
    for b in edges:
        i=b['id']
        if i not in tree_ids and i not in known and not VC.blocked(b):
            cycles.append([(i,1)]+tree_path(tree,b['to'],b['from']))
    def loop_loss(cycle,delta=0.0):
        return sum(sign*friction(resistances[i],flows[i]+sign*delta) for i,sign in cycle)
    iterations=0
    for sweep in range(MAX_SWEEPS+1):
        mismatch=max((abs(loop_loss(cycle)) for cycle in cycles),default=0.0)
        if mismatch<=PRESSURE_TOL:break
        if sweep==MAX_SWEEPS:raise ArithmeticError(f'Pressure balance did not converge: {mismatch} Pa')
        for cycle in cycles:
            if abs(loop_loss(cycle))<=PRESSURE_TOL:continue
            # Beyond these offsets all oriented flows have identical sign; the root is bracketed.
            span=max(abs(flows[i]) for i,_ in cycle)+1.0
            lo,hi=-span,span
            for _ in range(70):
                mid=(lo+hi)/2
                if loop_loss(cycle,mid)>0:hi=mid
                else:lo=mid
            delta=(lo+hi)/2
            for i,sign in cycle:flows[i]+=sign*delta
        iterations=sweep+1
    p={root:0.0}
    for v in order[1:]:
        u,i,sign=parents[v]
        p[v]=p[u]-sign*friction(resistances[i],flows[i])
    continuity=dict.fromkeys(coords,0.0);result=[]
    for b in edges:
        i=b['id'];u,v=b['from'],b['to'];q=flows[i];r=resistances[i]
        dp=friction(r,q);gain=p[v]-p[u]+dp if i in known else 0
        continuity[u]-=q;continuity[v]+=q
        result.append(dict(id=i,name=b['name'],start=u,end=v,flow_m3s=q,resistance_Ns2_m8=None if VC.blocked(b) else r,
                           friction_drop_pa=dp,start_gauge_pa=p[u],end_gauge_pa=p[v],
                           required_driver_rise_pa=gain,velocity_ms=q/(b['width']*b['height'])))
        if 'control' in b:
            result[-1].update(control=VC.summary(b,coords[u],coords[v],q),node_delta_pa=p[u]-p[v],
                              friction_drop_pa=(r-VC.extra(b))*q*abs(q),
                              total_drop_pa=None if VC.blocked(b) else dp)
    mass_error=max(abs(q) for q in continuity.values())
    if mass_error>1e-8:raise ArithmeticError(f'Flow continuity not satisfied: {mass_error}')
    return dict(solver=IDENTITY,air_density_kg_m3=RHO,assumptions='Closed isothermal network, rectangular sections, specified passive quadratic resistances and ideal zero-flow seals only. No heat or natural pressure. One gauge reference.',
                reference_node=root,node_pressure_pa=p,node_balance_m3s=continuity,
                max_flow_residual_m3s=mass_error,max_passive_cycle_residual_pa=mismatch,
                passive_cycles=len(cycles),sweeps=iterations,airways=result)


def write_display(path,output,solution):
    lines=gzip.decompress(path.read_bytes()).decode('utf-8').splitlines()
    i=next(i for i,l in enumerate(lines) if l.startswith('MAIN\t'))
    header=lines[i].split('\t')
    rows={b['id']:b for b in solution['airways']}
    for j in range(i+1,lines.index('END\tMAIN',i)):
        v=lines[j].split('\t');b=rows[int(v[header.index('Unique No')])]
        values={'Quantity':b['flow_m3s'],'Resistance Total':b['resistance_Ns2_m8'] if b['resistance_Ns2_m8'] is not None else VC.NATIVE_BLOCK,
                'Pressure From':b['start_gauge_pa'],'Pressure To':b['end_gauge_pa'],
                'Pressure Branch':-b['node_delta_pa'] if b.get('control',{}).get('blocked') else -b.get('total_drop_pa',b['friction_drop_pa']),'Calc Sim Pressure':b['end_gauge_pa']-b['start_gauge_pa'],
                'Pressure Fan':b['required_driver_rise_pa'],'Dry Massflow':RHO*b['flow_m3s']}
        for k,val in values.items():v[header.index(k)]=format(val,'.15g')
        # The replay has its own marked title. Keep per-airway control identity
        # instead of erasing the location and state when adding flow values.
        if 'control' not in b:v[header.index('Notes')]=IDENTITY
        lines[j]='\t'.join(v)
    output.write_bytes(gzip.compress(('\r\n'.join(lines)+'\r\n').encode(),mtime=0))
    _,_,checked=read_model(output)
    if len(checked)!=len(rows) or any(not math.isclose(float(v['Quantity']),rows[int(v['Unique No'])]['flow_m3s'],abs_tol=1e-10,rel_tol=1e-12) for v in checked):
        raise ValueError('Saved display model did not retain independent result values')


def generate(input_path,output,template):
    if output.exists():raise FileExistsError('Choose a new output directory')
    spec=json.loads(input_path.read_text(encoding='utf-8-sig'))
    loader=importlib.util.spec_from_file_location('ventsim_builder',Path(__file__).with_name('build-model.py'))
    builder=importlib.util.module_from_spec(loader);loader.loader.exec_module(builder)
    output.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as workspace:
        temp=Path(workspace)/'artifacts';temp.mkdir()
        source=temp/'initial.vsm'
        spec['name']=spec['name']+' [Independent airflow / 独立风网解算]'
        builder.build(spec,template,source,temp/'geometry.dxf')
        solution=solve(spec)
        write_display(source,temp/'model.vsm',solution)
        with (temp/'results.csv').open('x',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=solution['airways'][0])
            writer.writeheader();writer.writerows(solution['airways'])
        solution['input_sha256']=sha256(input_path)
        solution['display_model_sha256']=sha256(temp/'model.vsm')
        (temp/'solution.json').write_text(json.dumps(solution,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
        temp.rename(output)
    return solution


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('spec',type=Path);parser.add_argument('output',type=Path)
    parser.add_argument('--template',type=Path,default=Path(r'C:\Program Files\Ventsim DESIGN 6\examples\DemoMine.vsm'))
    args=parser.parse_args()
    try:
        result=generate(args.spec,args.output,args.template)
        print(json.dumps(dict(output=str(args.output),solver=IDENTITY,branches=len(result['airways']),max_cycle_residual_pa=result['max_passive_cycle_residual_pa']),ensure_ascii=False))
    except (KeyError,ValueError,OSError,ArithmeticError) as exc:sys.exit(str(exc))
