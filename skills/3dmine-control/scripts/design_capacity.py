"""Capacity-constrained annual scenarios for traceable mine study packages."""
from __future__ import annotations
import csv,math
from fractions import Fraction as F
from pathlib import Path
from design_calc import dispatch, tail_note
from design_inputs import csv_write, json_write, title

VARS=('ore_t','waste_t','excluded_t','mixed_t','loss_t','recovered_t','dilution_t',
      'mixed_contained_t','ore_m3','waste_m3','excluded_m3')
def close(a,b):
    return math.isclose(a,b,rel_tol=2e-9,abs_tol=1e-6)
def require(ok,reason):
    if not ok:raise ValueError(reason)
def unquote(v):
    return v[1:] if v[:1]=="'" and v[1:2] in ('-','+','=','@') else v
def load_groups(path,order,totals):
    with Path(path).open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
    if len(rows)!=len(order):raise ValueError('分组数量与采序不符')
    result=[]
    for i,(name,r) in enumerate(zip(order,rows),1):
        require(r['group'] in (name,"'"+name) and str(i)==r['sequence'],'分组顺序不一致')
        a={k:float(r[k]) for k in VARS}
        require(all(math.isfinite(q) and q>=0 for q in a.values()),'分组量为负或非有限')
        require(close(a['mixed_t'],a['recovered_t']+a['dilution_t']) and close(a['ore_t'],a['loss_t']+a['recovered_t']),'分组产量不平衡')
        result.append(dict(a,group=name))
    for k in VARS:require(close(math.fsum(r[k] for r in result),totals[k]),'组和不一致 '+k)
    return result

def ledger(groups,annual,haul,max_years=10000,*,source=None,diagnostics=None):
    """Schedule the same exact mixed and waste tonnes under both ceilings."""
    require(annual>0 and haul>0 and math.isfinite(annual+haul),'年能力须为正有限值')
    annual,haul=F(str(annual)),F(str(haul))
    exact=source['mixed_waste_t'] if source is not None else None
    demand={};by_name={}
    for g in groups:
        name=g['group']
        require(name not in demand,'生产分组重复')
        m,w=(map(F,exact[name]) if exact is not None else
             (F(str(g['mixed_t'])), F(str(g['waste_t']))))
        require(m>=0 and w>=0 and float(m)==g['mixed_t'] and float(w)==g['waste_t'],
                '精确计量与分组表不符 '+name)
        demand[name]=(m,w,any(g[k]>0 for k in VARS))
        by_name[name]=g
    plan,tail=dispatch(demand,annual,haul,max_years,geometric=source and source['geometric'])
    if tail and diagnostics is not None:diagnostics['scenario_numeric_tail']=tail
    rows=[];portions=[]
    for year,entries in enumerate(plan,1):
        shares=[]
        for name,piece in entries:
            g=by_name[name]
            parts={k:g[k]*float(piece) for k in VARS}
            parts.update(mixed_t=float(demand[name][0]*piece),waste_t=float(demand[name][1]*piece))
            portions.append(dict(group=name,year=year,fraction=float(piece),**parts))
            shares.append(parts)
        current={k:math.fsum(r[k] for r in shares) for k in VARS}
        current.update(year=year,groups=[name for name,_ in entries],
                       freight_t=current['mixed_t']+current['waste_t'])
        rows.append(current)
    annual,haul=float(annual),float(haul)
    for i in rows:
        require((i['freight_t']<=haul or close(i['freight_t'],haul)) and
                (i['mixed_t']<=annual or close(i['mixed_t'],annual)),'调整后仍超过年能力')
        i['mixed_grade_pct']=i['mixed_contained_t']*100/i['mixed_t'] if i['mixed_t'] else None
        i['freight_utilization']=i['freight_t']/haul
        i['production_utilization']=i['mixed_t']/annual
    for k in VARS:require(close(math.fsum(r[k] for r in rows),math.fsum(g[k] for g in groups)),'调整年度累计量不平衡 '+k)
    return rows,portions

def build(spec,calc,groups_path,out):
    """Derived scenarios; caller must pass calc from build_parts and its same-output group CSV."""
    site=spec['site'];prod=spec['production'];m=calc['metrics']
    groups=load_groups(groups_path,prod['order'],m)
    flags=[];missing=[];checks={};proposed=[];portions=[]
    fleet=('haul_t','trips','shifts','availability','available_units')
    for k in (*fleet,'plant_capacity_tpy','dump_m3','swell','yield_rate'):
        if k not in site:missing.append(title('site.'+k))
        elif (type(site[k]) not in (int,float) or not math.isfinite(site[k]) or site[k]<=0 or
              k in ('trips','shifts','available_units') and type(site[k])!=int or
              k in ('availability','yield_rate') and site[k]>1):raise ValueError('无效的能力输入 '+title('site.'+k))
    if not m['coverage_complete'] or not m['measured_complete']:
        flags.append('块体未覆盖全部几何，以下各量只代表已覆盖部分。')
    if m['excluded_t']>0:flags.append('被排除块有量，未纳入矿石或废石运输。需先明确去向和成本。')
    if 'yield_rate' in site:
        checks.update(product_t=m['mixed_t']*site['yield_rate'],residue_t=m['mixed_t']*(1-site['yield_rate']))
    if 'dump_m3' in site and 'swell' in site:
        required=m['waste_m3']*site['swell']
        checks.update(loose_waste_m3=required,space_balance_m3=site['dump_m3']-required)
        if required>site['dump_m3']+1e-7:flags.append('给定接纳空间小于累计明确废石松方，需复核去向、时序和容量。')
    single=cap=None
    if all(k in site for k in fleet):
        single_exact=math.prod(F(str(v)) for v in
                               (site['haul_t'],site['trips'],site['shifts'],prod['workdays'],site['availability']))
        fleet_exact=single_exact*site['available_units']
        single,cap=float(single_exact),float(fleet_exact)
        require(math.isfinite(cap) and cap>0,'运输能力量级异常')
        checks.update(unit_capacity_tpy=single,fleet_capacity_tpy=cap)
    base=[]
    process=site.get('plant_capacity_tpy')
    for w in calc['schedule']:
        load=w['mixed_t']+w['waste_t']
        need=max(int(load>0),math.ceil(load/single-1e-11)) if single else None
        item=dict(year=w['year'],mixed_t=w['mixed_t'],waste_t=w['waste_t'],freight_t=load,units=need,
                  fleet_gap_t=max(0.,load-cap) if cap is not None else None,plant_gap_t=max(0.,w['mixed_t']-process) if process else None)
        base.append(item)
        if item['fleet_gap_t'] and not close(item['fleet_gap_t'],0.):
            flags.append(f"原计划第 {w['year']} 年所列矿岩运输量超过给定设备能力，缺口 {item['fleet_gap_t']:,.2f} t。")
        if item['plant_gap_t'] and not close(item['plant_gap_t'],0.):
            flags.append(f"原计划第 {w['year']} 年混合矿量超过给定加工能力。")
    if cap and process:
        annual=min(prod['ore_per_year_t'],process)
        proposed,portions=ledger(groups,annual,fleet_exact,source=calc.get('dispatch'),diagnostics=checks)
        if 'scenario_numeric_tail' in checks:
            flags.append(tail_note(checks['scenario_numeric_tail'],spec.get('economics',{}),'能力试算'))
        elif len(proposed)>1 and max(proposed[-1]['production_utilization'],proposed[-1]['freight_utilization'])<=1e-8:
            flags.append('能力试算末年有极小余量，已保留该年，请复核交量与整年固定费。')
        checks.update(scenario_years=len(proposed),annual_mixed_ceiling_t=annual)
        for row in proposed:
            if 'yield_rate' in site:
                row['product_t']=row['mixed_t']*site['yield_rate'];row['residue_t']=row['mixed_t']-row['product_t']
            if 'swell' in site:row['loose_waste_m3']=row['waste_m3']*site['swell']
            if m['economics_complete']:
                ec=spec['economics']
                row['revenue_yuan']=row['mixed_t']*ec['price_yuan_t']
                row['variable_cost_yuan']=row['mixed_t']*ec['cost_yuan_t']
                row['waste_cost_yuan']=row['waste_t']*ec['waste_yuan_t']
                row['fixed_cost_yuan']=ec['fixed_yuan_y']
                row['operating_balance_yuan']=row['revenue_yuan']-row['variable_cost_yuan']-row['waste_cost_yuan']-row['fixed_cost_yuan']
        if m['economics_complete']:
            checks['scenario_balance_after_capex_yuan']=math.fsum(a['operating_balance_yuan'] for a in proposed)-spec['economics']['capex_yuan']
            expect=m['balance_after_capex_yuan']-(len(proposed)-len(base))*spec['economics']['fixed_yuan_y']
            require(close(checks['scenario_balance_after_capex_yuan'],expect),'调整后收支勾稽不符')
    if missing:flags.append('能力项目未全，缺失项保持空白。')
    out=Path(out);out.mkdir(exist_ok=False)
    result=dict(metrics=checks,missing=missing,baseline=base,scenario=proposed,warnings=flags,groups=groups)
    json_write(out/'capacity.json',result)
    for file,rows in [('原安排校核.csv',base),('能力约束试算.csv',proposed),('分组调整.csv',portions)]:
        if rows:csv_write(out/file,[list(rows[0])]+[list(x.values()) for x in rows])
    return result

