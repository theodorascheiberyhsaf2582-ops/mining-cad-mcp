"""Independently check saved native airflows against a closed rectangular-airway teaching specification."""
import argparse
import collections
import json
import math
from pathlib import Path
import sys
from ventsim import read_model,sha256
import vent_controls as VC


def evaluate(spec,path,flow_tol,pressure_tol):
    _,_,rows=read_model(path)
    return evaluate_rows(spec,rows,flow_tol,pressure_tol,model=str(path),digest=sha256(path))


def evaluate_rows(spec,rows,flow_tol,pressure_tol,*,model,digest):
    """The MCP bridge passes its already bounded MAIN snapshot here."""
    by_id={int(r['Unique No']):r for r in rows}
    expected={b['id']:b for b in spec['airways']}
    if not by_id or len(by_id)!=len(rows) or set(by_id)!=set(expected):
        raise ValueError('Airway IDs differ from the scenario specification')
    nodes={n['id']:tuple(float(n[k]) for k in ('x','y','z')) for n in spec['nodes']}
    balance=collections.defaultdict(float)
    results=[]
    checks=[]
    # Tree potentials permit an independent check of pressure consistency around every unforced loop.
    neighbours=collections.defaultdict(list)
    for i,b in expected.items():
        row=by_id[i]
        a,z=b['from'],b['to']
        for name,source in [(a,'1'),(z,'2')]:
            observed=tuple(float(row[f'{axis}{source}']) for axis in 'XYZ')
            if math.dist(nodes[name],observed)>0.002:
                raise ValueError(f'Branch {i}: endpoint {name} changed')
        if abs(float(row['Width'])-b['width'])>1e-4 or abs(float(row['Height'])-b['height'])>1e-4:
            raise ValueError(f'Branch {i}: section dimensions changed')
        width,height,k=b['width'],b['height'],b['k']
        length=math.dist(nodes[a],nodes[z])
        if "control" in b: VC.validate(b["control"])
        resistance=k*length*(2*(width+height))/(width*height)**3 + VC.extra(b)
        flow=float(row['Quantity'])
        if not math.isfinite(flow):raise ValueError('Non-finite saved airflow')
        balance[a]-=flow;balance[z]+=flow
        pressure=resistance*flow*abs(flow)
        if not math.isfinite(pressure) or not math.isfinite(balance[a]) or not math.isfinite(balance[z]):
            raise ValueError('Pressure or flow accumulation is out of range')
        results.append(dict(id=i,start=a,end=z,quantity_m3s=flow,reference_resistance=None if VC.blocked(b) else resistance,
                            reference_pressure_drop_pa=pressure,native_pressure_branch=float(row['Pressure Branch'])))
        if VC.blocked(b):
            if 'fixed_flow_m3s' in b or abs(flow)>1.e-9:
                raise ValueError(f'Branch {i}: sealed airway must have zero flow and no driver')
            results[-1].update(blocked=True,reference_pressure_drop_pa=None)
        elif 'fixed_flow_m3s' in b:
            checks.append(abs(flow-b['fixed_flow_m3s'])<=flow_tol)
        else:
            neighbours[a].append((z,-pressure))
            neighbours[z].append((a,pressure))
    max_residual=0
    potentials={}
    for root in neighbours:
        if root in potentials:continue
        potentials[root]=0
        queue=[root]
        while queue:
            here=queue.pop()
            for there,dp in neighbours[here]:
                predicted=potentials[here]+dp
                if not math.isfinite(predicted):
                    raise ValueError('Loop potential is out of range')
                if there in potentials:
                    delta=abs(predicted-potentials[there])
                    if not math.isfinite(delta):raise ValueError('Loop pressure difference is out of range')
                    max_residual=max(max_residual,delta)
                else:
                    potentials[there]=predicted;queue.append(there)
    if not checks:
        raise ValueError('This validation mode expects at least one fixed volume-flow boundary')
    continuity_ok=all(checks) and max(map(abs,balance.values()))<=flow_tol
    return dict(checked_model=model,sha256=digest,airways=results,node_residual_m3s=dict(balance),
                allowable_flow_error_m3s=flow_tol,max_passive_loop_pressure_residual_pa=max_residual,
                fixed_flow_and_continuity_passed=continuity_ok, allowable_loop_residual_pa=pressure_tol,
                checked_conditions_passed=continuity_ok and max_residual<=pressure_tol,
                note='Pressure comparison assumes standard density, no local losses and rectangular sections. Inspect the reported residual before accepting.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('spec',type=Path)
    p.add_argument('saved_model',type=Path)
    p.add_argument('--flow-tol',type=float,default=0.05)
    p.add_argument('--pressure-tol',type=float,default=0.1,help='Absolute Pa tolerance for the idealised passive loop')
    p.add_argument('--out',type=Path,help='New JSON evidence file')
    args=p.parse_args()
    if not all(math.isfinite(v) and v>0 for v in (args.flow_tol,args.pressure_tol)):p.error('Invalid tolerance')
    result=evaluate(json.loads(args.spec.read_text(encoding='utf-8-sig')),args.saved_model,args.flow_tol,args.pressure_tol)
    report=json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)
    if args.out:
        with args.out.open('x',encoding='utf-8') as output:output.write(report)
    print(report)
    sys.exit(0 if result['checked_conditions_passed'] else 2)

