"""Produce an offline evidence-linked review in Chinese. No source text is executable."""
from __future__ import annotations
import json,re
from html import escape
from pathlib import Path
from urllib.parse import quote
from design_inputs import field,title,FIELDS

EMPTY='待核'
def f(x,n=2):
    if x is None:return EMPTY
    if isinstance(x,(tuple,list)):return '、'.join(map(str,x))
    if isinstance(x,bool):return '是' if x else '否'
    if not isinstance(x,(int,float)):return str(x)
    if x==0:return '0'
    if abs(x)<10**(-n):return f'{x:.4g}'
    return f'{x:,.{n}f}'.rstrip('0').rstrip('.') if n else f'{x:,.0f}'

def label(v,u,n=2):
    return f(v,n)+' '+u if v is not None else EMPTY

def read(path):
    with path.open(encoding='utf-8-sig') as h:return json.load(h)

def compose(s,plan,trail,a,r,out):
    pages=[]
    def page(t):pages.append((t,[]))
    def put(k,*data):pages[-1][1].append((k,*data))
    def p(t):put('p',t)
    def h(t):put('h',t)
    def note(t):put('note',t)
    def flag(t):put('flag',t)
    def table(headers,rows,widths,right=(),cap=12):
        if not rows:return
        put('table',headers,rows[:cap],widths,right)
        if len(rows)>cap:note(f'此处仅列前 {cap} 行，共 {len(rows)} 行。完整数值见配套明细文件。')
    def facts(keys):
        data=[]
        for k in keys.split():
            v=field(s,k)
            if v is not None:
                u=FIELDS.get(k,('','',''))[2]
                text=f(v,6) if u in ('文本','序列','') else label(v,u,6)
                data.append([title(k),text])
        table(['项目','原件采用值'],data,[28,72])
    def evidence():
        h('资料版本与检索')
        role={'geo':'地质','combined':'综合','basis':'设计条件','support':'仅索引'}
        table(['编号','来源名称','用途','摘要前 12 位'],[[v['id'],v['name'],role[v['role']],v['sha256'][:12]] for v in plan['sources']],[11,49,16,24],cap=6)
        note(f'原件 {a["source_count"]} 份，提取 {a["record_count"]:,} 条记录，{len(trail):,} 处取值有定位。完整 SHA-256 见资料清单.csv。')
    def det(label_,keys):
        h(label_)
        data=[[title(k),f(field(s,k))] for k in keys.split()]
        table(['专题','给定条件与适用边界'],data,[26,74])
    def gaps():
        if a['supplement']:
            h('附加资料仍需补充')
            p('、'.join(map(title,a['supplement']))+'。空缺项不计为零。')
    def clues():
        hints=a['clues']
        h('非标准表格和正文线索')
        p(f'另检出矿界候选 {hints.get("boundaries",0)} 组、孔口表 {hints.get("collar_tables",0)} 张、资源记录 {hints.get("resource_rows",0)} 条和块段明细 {hints.get("block_rows",0)} 行。')
        note('候选只用于定位。应打开 candidates/勘验问题.md，再按证据索引.csv 查原文。候选编号 S001 和字段出处 S01 表示同一顺序的第 1 份文件。')
    def mapping():
        h('从取值追到原文')
        note('按字段出处.csv 的资料号和位置回到原件。P 为段落，T/R/C 为表、行和原始单元格，PAGE 为 PDF 文件页序。合并表、坐标轴向和量纲需连同表头复核。')
        wanted=['name','basis.mineral','crs','zmin','zmax','basis.area_m2','basis.model_date','basis.model_ore_t','mode','production.ore_per_year_t','production.recovery','production.dilution']
        sel=sorted([v for v in trail if v['field'] in wanted],key=lambda v:wanted.index(v['field']))
        table(['字段','原文取值','单位','资料与定位'],[[v['title'],v['raw'],v['unit'],v['source']+' / '+v['loc']] for v in sel],[27,34,12,27])
    if not r:
        page('资料核查与补件')
        flag('当前只生成资料核查记录。'+('关键输入未通过，没有生成采矿几何、资源利用量和生产计划。' if a['errors'] else '已完成资料提取。完整建模时还会核查几何、计量、生产及能力。'))
        evidence()
        issues=[msg for msg in a['errors'] if not msg.startswith('缺少 ')]
        if issues:
            h('优先处理')
            for line in issues[:5]:p(line)
            if len(issues)>5:note('其余错误见问题清单.csv。')
        if a['missing']:
            h('缺少明示依据的必要字段')
            p('、'.join(map(title,a['missing']))+'。')
        note('先核对每份原件的版本与适用范围。没有自动定位的内容也可能在原文中，需要补做映射。')
        page('原件核对路径')
        mapping()
        clues()
        gaps()
        if a['notices']:
            page('资料处理提示')
            for item in a['notices'][:12]:p(item)
            note('全部记录见问题清单.csv 及 sources/sources.json。')
    else:
        b=s['basis'];site=s['site'];prod=s['production'];v=a['verified']
        gm=r['geometry']['metrics'];opens=s['mode']=='open'
        c=r['calc'];m=c['metrics'];cap=r['capacity'];q=cap['metrics']
        cut=r['cut'];volume=('地形下切方' if gm.get('terrain_cut_m3') is not None else '理想境界体积') if opens else '采场总体积'
        pct=lambda x:f(x*100,3)+'%'
        grade=lambda x:label(x,'%',4)
        ton=lambda x:label(x,'t')
        m3=lambda x:label(x,'m³')
        group='台阶' if opens else '采场'
        page(('露天' if opens else '地下')+'开采方案复核稿')
        p(site['revision']+'  /  '+b['mineral']+'  /  资源基准日 '+b['model_date'])
        if a['teaching']:flag('虚构教学算例。全部尺寸、能力与价格仅用于复算。不得套用到实际矿山。')
        else:flag('供方案讨论和专业复核。权属、岩土、水文、安全设施和专项设计须依实际调查及适用依据审查。本稿不能用于施工或投产。')
        table(['复核项目','计算结果','口径'],[
          [volume,m3(m['target_m3']),'几何范围，见图册'],
          ['实计块体积',m3(m['total_m3']),'块体与开采范围的交量'],
          ['界内采用原矿',ton(m['ore_t']),b['component']+' '+grade(m['grade_pct'])],
          ['明确废石',ton(m['waste_t']),'按原始物料类别'],
          ['采出混合矿',ton(m['mixed_t']),b['component']+' '+grade(m['mixed_grade_pct'])],
          ['等效满产年限',label(m['life_y'],'年',3),f"年混合矿 {ton(prod['ore_per_year_t'])}"],
          ['按能力调整',label(q.get('scenario_years'),'个生产年'),'同时限制运输与加工']
        ],[26,31,43],(1,))
        h('结论受哪些条件限制')
        p(site['method'])
        if not m['coverage_complete'] or not m['measured_complete']:flag('给定块未覆盖全部范围，所有量仅代表已计部分，缺失空间不能归入废石。')
        if m['excluded_t']:flag('界内另有 '+ton(m['excluded_t'])+' 未采用物料，未安排运输和成本。')
        for item in (cap['warnings']+[n for n in a['notices'] if n not in cap['warnings']])[:3]:note(item)
        note('“待核”表示未提供或当前口径不适用。数值按原精度计算，文内为显示值。打开同目录 index.html 可逐项查看图件、表格和来源。')
        page('地质依据与矿权范围')
        evidence()
        facts('crs z_datum basis.grade_basis basis.model_scope')
        h('矿权及模型复算')
        table(['项目','原件','复算','单位'],[
          ['水平投影面积',f(b.get('area_m2')),f(v.get('area_m2')),'m²'],
          ['矿石总量',f(b['model_ore_t']),f(v['model_ore_t']),'t'],
          ['废石总量',f(b.get('model_waste_t')),f(v['model_waste_t']),'t'],
          [b['component']+' 平均品位',f(b['model_grade_pct'],5),f(v['model_grade_pct'],5),'%']
        ],[33,27,27,13],(1,2))
        p(f'矿界共 {len(s["boundary"])} 个拐点，标高 {f(s["zmin"])} 至 {f(s["zmax"])} m。原表含 {len(s["blocks"]):,} 个块，品位按原矿吨位加权。')
        note(site.get('permit','权属核对材料待补。'))
        note('三维坐标采用东、北、高的顺序，长度单位为米。不得将图上投影、登记面积相符解释为对权属范围的确认。')
        page('矿体认识与建设条件')
        det('地质报告摘要','basis.geology basis.exploration basis.rock basis.water basis.environment')
        det('方案依据与控制条件','site.method site.land site.rock site.water')
        note('复核地质分区与设计边界是否相符，并查明新旧勘查、采空区、保安范围与限制开采地段的空间关系。所列原文不能替代专项论证。')
    if a.get('drilling'):
        page('钻孔与块模型质量')
        dm=read(out/'drilling/model.json');val=dm['validation']['overall'];grid=dm['grid'];stats=dm['metrics']
        p(f'由 {dm["holes"]} 个钻孔生成 {dm["composites"]} 个组合样。以给定地质域和搜索参数作块心距离反比估值。合成长度 {f(dm["composite_m"])} m。')
        table(['检查项','结果'],[
            ['网格原点 E、N、Z',f(grid['origin'])+' m'],['块尺寸 E、N、Z',' × '.join(map(f,grid['size']))+' m'],
            ['网格总块数',f(stats['grid_blocks'])],['成功估值',f(stats['estimated'])],
            ['未估 / 跨域 / 域外',f(stats['unestimated'])+' / '+f(stats['partial'])+' / '+f(stats['outside'])],
            ['未组合长度',label(dm['omitted_m'],'m')],['整孔留验可预测样数',f'{val["predicted"]} / {val["targets"]}'],
            ['留验覆盖率',label(val['coverage']*100 if val['coverage'] is not None else None,'%')],
            ['平均绝对误差',label(val['mae_pp'],'百分点',5)],['均方根误差',label(val['rmse_pp'],'百分点',5)]
        ],[39,61])
        flag('误差仅描述留验时可预测的组合样。它不代表未覆盖部分，也不验证地质域本身。未组合、未估和跨域记录均保留，不按零品位填补。')
        for t in dm['notices'][:4]:note(t)
        note('在 drilling 下按孔号查孔迹测站、组合明细、未组合段、估值权重和整孔留验。矿岩块段.csv 只列本次采用块。')
    if not r:return pages
    page('境界、台阶与运输' if opens else '采场、开拓与中段')
    if opens:
        p(f'从标高 {f(gm["floor_z"])} m 的坑底向上布置 {gm["benches"]} 个台阶，每级高 {f(gm["height_m"])} m。坡面角 {f(gm["face_deg"])}°，平台宽 {f(gm["berm_m"])} m。')
        table(['台阶','底高 m','顶高 m','理想体积 m³','地形切方 m³'],[
            [x['group'],f(x['zmin']),f(x['zmax']),f(x['volume_m3']),f(x.get('terrain_cut_m3'))] for x in r['geometry']['groups']],[15,15,15,27,28],(1,2,3,4))
        p('封顶包络体积 '+m3(gm['pit_volume_m3'])+'。'+('按三角网地形切算后为 '+m3(gm['terrain_cut_m3'])+'。' if gm.get('terrain_cut_m3') is not None else '当前未给地形，结果为理想包络。'))
        h('道路中心线')
        table(['检查项','结果','比较依据'],[
            ['空间长度',label(gm['road_length_m'],'m'),'平距 '+label(gm['road_horizontal_m'],'m')],
            ['最大绝对纵坡',grade(gm['road_max_grade_pct']),'给定核对值 '+grade(gm['road_grade_limit_pct'])],
            ['纵坡符合给定值',f(gm['road_grade_ok']),'按各线段逐段检查'],
            ['平面走廊在界内',f(gm['road_corridor_inside_xy']),'路宽 '+label(gm['road_width_m'],'m')],
            ['中心线标高在界内',f(gm['road_center_inside_z']),'以给定上下限为准']
        ],[32,25,43])
        p(site.get('transport','需补运输设计依据。'))
        flag('道路仅为给定参考线。尚未嵌入坡面，未计道路占量。须复核坑内连通、转弯、断面、排水及形成顺序后重建工程网。')
    else:
        p('列入中段标高 '+f(gm['levels'])+' m。主开拓长度 '+label(gm['access_length_m'],'m')+'，各中段巷道合计 '+label(gm['drift_length_m'],'m')+'。')
        table(['采场','底高 m','顶高 m','体积 m³','接触','对齐中段'],[
            [x['group'],f(x['zmin']),f(x['zmax']),f(x['volume_m3']),f(x['connected']),f(x['levels_aligned'])] for x in r['geometry']['groups']],[16,15,15,20,13,21],(1,2,3))
        h('中心线与工程量')
        p(f'中心线可达巷道 {gm["reachable_drifts"]}/{gm["drift_count"]} 条，接触采场 {gm["connected_stopes"]}/{gm["stope_count"]} 个。')
        p(f'采用 {f(gm["width_m"])} m × {f(gm["height_m"])} m 的矩形参考断面。开拓参考方量 {m3(gm["access_reference_m3"])}，巷道参考方量 {m3(gm["drift_reference_m3"])}。')
        p(site.get('transport','需补运输设计依据。'))
        flag('接触含点接触。中心线连通不保证断面可通行。采场与井巷分别量算，交叉处尚未扣重。须专门复核矿柱、支护、开拓、通风及安全出口。')
    note('图件见 geometry/plan.svg、section.svg 和分层图。道路或井巷逐段长度、高差和与边界的关系见 geometry/alignment.csv。')

    page('分区矿岩量与采出回算')
    p('采用类别为'+f(prod['categories'])+'，边界品位为 '+grade(prod['cutoff_pct'])+'。按给定顺序分组，跨组块按几何交量计入。')
    table([group,'原矿 t','废石 t','未采用 t','混合矿 t'],[
        [b0['group'],*[f(b0[t]) for t in ('ore_t','waste_t','excluded_t','mixed_t')]] for b0 in cap['groups']
    ],[16,21,21,20,22],(1,2,3,4))
    h('体积与质量分别核对')
    p(f'入选矿体积 {m3(m["ore_m3"])}，明确废石 {m3(m["waste_m3"])}，未采用 {m3(m["excluded_m3"])}。合计 {m3(m["total_m3"])}。')
    p('已计量与目标体积差额为 '+m3(m['gap_m3'] if abs(m['gap_m3'])>1e-7 else 0)+'，按目标减已计量计算。原始差值和容差见 cut/cutblocks.json。')
    table(['项目','结果','复算式或口径'],[
        ['废矿质量比',label(m.get('strip_ratio_t_t'),'t/t',4),'明确废石 ÷ 入选原矿'],
        ['回收矿石',ton(m['recovered_t']),'原矿 × '+pct(prod['recovery'])],
        ['损失',ton(m['loss_t']),'原矿减回收矿石'],
        ['混合矿',ton(m['mixed_t']),'回收矿石 ÷ (1 − '+pct(prod['dilution'])+')'],
        ['混入量',ton(m['dilution_t']),'混合矿减回收矿石'],
        ['采出组分量',ton(m['mixed_contained_t']),'回收矿石 × 原矿品位']
    ],[24,29,47],(1,))
    note(site['mix'])
    note('同一块内假定密度和品位均匀，损失矿与原矿同品位，混入物按零品位。全块分类只用于检查位置，最终计量按切块明细。')
    if r.get('exchange'):
        ex=r['exchange']
        page('三维裁切与交换复核')
        p('原始块、分组交量和可回读网格分别存档。切到同一坐标的水平或剖切面，可追到原模型中的编号、密度和品位。')
        table(['对象','数值','核对文件'],[
            ['原始块',f(ex['blocks']),'exchange/blocks.dxf'],
            ['原块与分组交量记录',f(ex['pairs']),'exchange/pairs.csv'],
            ['裁切实体',f(ex['pieces']),'exchange/cut.dxf'],
            ['网格体积合计',m3(ex['total_m3']),'exchange/pieces.csv'],
            ['逐对最大体积差',label(ex['max_error_m3'],'m³',7),'exchange/exchange.json']
        ],[32,28,40],(1,))
        h('按分组回算')
        table([group,'实体数','网格 m³','计量 m³','覆盖齐全'],[[z['group'],f(z['pieces']),f(z['dxf_m3']),f(z['parts_m3']),f(z['coverage_complete'])] for z in ex['groups']],[17,15,24,24,20],(1,2,3))
        note('同一原块可能跨组，受地表分片影响时同一交量也可形成多个闭合体。相邻体的共面不能按面积再加一次。')
        note('原块和交量实体是两组对照，不能相加。层名按分组和物料区分，编号对照见质心表与实体表。年分摊比例仅分配吨位，不能把它直接画成工作面推进线。')
        note('体积复核来自读取 DXF 文件逐面计算，尚须在目标软件里另存并复读。')
    page('生产顺序与能力调整')
    p(f'给定顺序为 {f(prod["order"])}。年工作 {prod["workdays"]} 天，满产日混合矿量 {ton(m["mixed_t_per_day"])}。按组内混合矿份额分摊原矿和废石。')
    h('原年度安排')
    table(['年','混合矿 t','废石 t','运输量 t','需用台数','运力缺口 t'],[
        [f(z['year']),*[f(z[k]) for k in ('mixed_t','waste_t','freight_t','units','fleet_gap_t')]] for z in cap['baseline']],[7,20,20,20,13,20],(0,1,2,3,4,5),8)
    if 'fleet_capacity_tpy' in q:
        p(f'每台 {f(site["haul_t"])} t/趟 × {site["trips"]} 趟/班 × {site["shifts"]} 班/天 × {prod["workdays"]} 天 × {pct(site["availability"])}，合 {label(q["unit_capacity_tpy"],"t/年")}。{site["available_units"]} 台共 {label(q["fleet_capacity_tpy"],"t/年")}。')
    if cap['scenario']:
        h('同时受运力与加工能力限制时')
        p('年混合矿上限取计划与加工能力较小值 '+ton(q['annual_mixed_ceiling_t'])+'。混合矿与明确废石合计受车队运力约束。')
        table(['年','分组','混合矿 t','废石 t','运输量 t','品位 %'],[
            [f(z['year']),f(z['groups']),*[f(z[k]) for k in ('mixed_t','waste_t','freight_t','mixed_grade_pct')]] for z in cap['scenario']],[7,19,19,20,20,15],(0,2,3,4,5),8)
    else:flag('加工或运输依据不足，未推算受限年度安排。')
    note(site.get('phasing','基建与达产时间另行核定。'))
    note('年度分摊未验证工作面准备、超前剥离、接续和调度。该试算不能代替分期采掘计划。')
    page('运输、加工与废石去向')
    det('系统条件','site.freight site.product site.disposal site.staff')
    h('量能与空间')
    table(['项目','结果','说明'],[
        ['加工上限',label(site.get('plant_capacity_tpy'),'t/年'),'混合矿入口能力'],
        ['产品产率',pct(site['yield_rate']) if 'yield_rate' in site else EMPTY,'以给定质量基准计算'],
        ['产品',ton(q.get('product_t')),'混合矿乘产品产率'],
        ['加工余量',ton(q.get('residue_t')),'混合矿减产品'],
        ['松散系数',f(site.get('swell')),'松方与原状体积之比'],
        ['明确废石松方',m3(q.get('loose_waste_m3')),'原状体积乘松散系数'],
        ['接纳空间',m3(site.get('dump_m3')),'给定空间'],
        ['空间余量',m3(q.get('space_balance_m3')),'负值表示短缺']
    ],[28,31,41],(1,))
    if cap['missing']:flag('未提供能力数据，缺项包括'+'、'.join(cap['missing'])+'。')
    note('产品和加工余量只做质量平衡，未给选矿回收率、各产物品位及含水率时不推算金属平衡。接纳空间仅核对累计明确废石，未计加工余量、表土和其他来源。')
    note('应结合运距、循环时间、设备检修、季节影响和各处置场的分期可用容量复核。')
    page('费用与方案比较口径')
    if m['economics_complete']:
        ec=s['economics']
        p('计价对象为采出混合矿。按当年全部销售、明确废石单独计费、每个生产年全额计固定费的口径计算。金额为人民币。')
        table(['项目','给定条件','合计金额 / 元'],[
            ['销售额',label(ec['price_yuan_t'],'元/t'),f(m['revenue_yuan'])],
            ['混合矿变动成本',label(ec['cost_yuan_t'],'元/t'),f(m['variable_cost_yuan'])],
            ['废石费用',label(ec['waste_yuan_t'],'元/t'),f(m['waste_cost_yuan'])],
            ['固定费用',label(ec['fixed_yuan_y'],'元/年'),f(m['fixed_cost_yuan'])],
            ['经营差额','收入减上述三项',f(m['operating_balance_yuan'])],
            ['初始投资','一次列入',f(m['capex_yuan'])],
            ['扣投资后差额','原年度安排',f(m['balance_after_capex_yuan'])],
            ['扣投资后差额','能力调整情景',f(q.get('scenario_balance_after_capex_yuan'))]
        ],[32,34,34],(2,))
        if cap['scenario']:
            h('能力调整情景的分年收支')
            table(['年','销售额 / 元','变动与废石费 / 元','固定费 / 元','经营差额 / 元'],[
                [f(w['year']),f(w['revenue_yuan']),f(w['variable_cost_yuan']+w['waste_cost_yuan']),f(w['fixed_cost_yuan']),f(w['operating_balance_yuan'])] for w in cap['scenario']],[8,23,25,20,24],(0,1,2,3,4),8)
    else:
        facts('economics.price_yuan_t economics.cost_yuan_t economics.waste_yuan_t economics.fixed_yuan_y economics.capex_yuan')
        flag('价格、成本或投资输入不全，未推算完整经济结果。缺少 '+ '、'.join(title('economics.'+k) for k in m['economics_missing'])+'。')
    note('这里的差额用于同口径方案比较。未推算税费、折现、融资、建设期现金流和价格波动，不能由正差额认定项目经济可行。')
    note('实际工作还需核对销售产品、计价水分、各专业投资、环保及闭坑费用，并与未采用物料的去向、成本和生产时序统一。')
    page('配套工程与专业复核')
    det('公用工程和安全条件','site.power site.supply '+('' if opens else 'site.ventilation ')+'site.safety')
    det('环境与闭坑','site.environment site.closure')
    h('进入下一阶段前')
    p('核清现状、权属、坐标和储量口径，逐项确定现场缺测数据、需委托专题和边界条件。核对地形与采空区更新日期，确认需避让的设施和范围。')
    p('依据勘察与试验、核定的生产规模和现场工艺，复核采矿方法、开拓运输、稳定性、防排水、供电、应急与环境方案。每项修订应同步回算工程量、进度、投资及相应附图。')
    gaps()
    page('校核记录与成果使用')
    mapping()
    h('图表交接')
    if r.get('phases'):p('打开 phases/index.html，选计划与年度，按组查询矿废量和余量。各期保留完整交网，颜色仅表示组进度。组内没有实际推进线时，不能把图示当作年末采掘界。')
    p('先读问题清单.csv，再查 geometry/design.dxf 和平剖面。按 cut/parts.csv 中的原块与分组交量追到 parts/blocks.csv 和 groups.csv，最后查 schedule.csv 与 capacity 内的能力约束试算。')
    note('导入 3DMine 后，分别保存线和网，重新打开后核对坐标范围、标高、线的闭合标志、网格片数及开边。计算脚本的几何检查不能代替本项目的实机回读。')
    page('限制与原件复查')
    warnings=list(dict.fromkeys(a['notices']+[i for i in r['geometry']['warnings'] if '跨界或跨组块单列' not in i]+
        [i for i in c['warnings'] if '个明确废石块' in i]))
    priority=[x for x in warnings if any(t in x for t in ('尾差','极小余量','主开拓','超过输入纵坡','地下项目附带地表'))]
    for item in (priority+[x for x in warnings if x not in priority])[:9]:note(item)
    clues()
    note('完整警示分别保存在 audit.json、geometry/geometry.json、parts/calc.json 与 capacity/capacity.json。若原件或假设变动，另建目录重跑整套结果。')
    return pages

def word_doc(path,name,badge,pages):
    from docx import Document
    from docx.enum.style import WD_STYLE_TYPE
    from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches,Pt,RGBColor
    def tag(t,**kw):
        el=OxmlElement('w:'+t)
        for k,v in kw.items():el.set(qn('w:'+k),str(v))
        return el
    d=Document();sec=d.sections[0]
    sec.page_width=Inches(8.5);sec.page_height=Inches(11)
    sec.left_margin=sec.right_margin=sec.top_margin=sec.bottom_margin=Inches(1)
    sec.header_distance=sec.footer_distance=Inches(.45)
    for st,size,lead,face,bold,c,gap in [
        ('Normal',12,18,'宋体',False,'162D3C',7),('Heading 1',18,27,'微软雅黑',True,'000000',9),
        ('Heading 2',14,22,'微软雅黑',True,'000000',5),('Bar',10,15,'微软雅黑',True,'126458',5),
        ('Small',10.5,16,'微软雅黑',False,'3B586D',6),('Review',10.5,17,'微软雅黑',True,'853909',9),
        ('Cell',10.5,15,'微软雅黑',False,'163B4C',0),('HeaderCell',10,14,'微软雅黑',True,'FFFFFF',0)]:
        s=d.styles[st] if st in d.styles else d.styles.add_style(st,WD_STYLE_TYPE.PARAGRAPH)
        s.font.name='Times New Roman' if st=='Normal' else 'Calibri'
        s.font.size=Pt(size);s.font.bold=bold;s.font.color.rgb=RGBColor.from_string(c)
        ft=s.element.get_or_add_rPr().rFonts
        for k in list(ft.attrib):
            if 'theme' in k.lower():del ft.attrib[k]
        ft.set(qn('w:eastAsia'),face)
        fmt=s.paragraph_format;fmt.space_before=Pt(0);fmt.space_after=Pt(gap);fmt.line_spacing=Pt(lead)
        fmt.widow_control=True;fmt.keep_with_next=st.startswith('Heading')
        s.element.get_or_add_pPr().append(tag('snapToGrid',val=0))
    hp=sec.header.paragraphs[0];hp.style='Bar';hp.add_run('3DMine     /     '+(name[:23]+'…' if len(name)>24 else name)+'      ·      '+badge)
    fp=sec.footer.paragraphs[0];fp.style='Small'
    fp.add_run('方案研究     /     仅供复核，禁止直接施工                                 第 ')
    fp._p.append(tag('fldSimple',instr=' PAGE '));fp.add_run(' 页')
    d.core_properties.title=name+' · '+badge;d.core_properties.author='3DMine 方案复核'
    def tab(head,rows,ws,right):
        t=d.add_table(rows=0,cols=len(ws));t.autofit=False;t.alignment=WD_TABLE_ALIGNMENT.CENTER
        for i,col in enumerate(t.columns):col.width=Inches(6.47*ws[i]/sum(ws))
        b=tag('tblBorders')
        for edge in 'top bottom left right insideH insideV'.split():b.append(tag(edge,val='single',sz=4,color='D0DFE3'))
        t._tbl.tblPr.append(b);m=tag('tblCellMar')
        for side,pad in [('top',33),('bottom',33),('left',65),('right',65)]:m.append(tag(side,w=pad,type='dxa'))
        t._tbl.tblPr.append(m)
        for i,row in enumerate([head,*rows]):
            tr=t.add_row();pr=tr._tr.get_or_add_trPr()
            if max(map(lambda v:len(str(v)),row))<550:pr.append(tag('cantSplit'))
            if not i:pr.append(tag('tblHeader'))
            if len(row)!=len(ws):raise ValueError('报告表头与列不一致')
            for j,(cell,text) in enumerate(zip(tr.cells,row)):
                cell.width=Inches(6.47*ws[j]/sum(ws));cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
                cell._tc.get_or_add_tcPr().append(tag('shd',fill='15394D' if not i else ('EBF3F3' if i%2 else 'FFFFFF')))
                q=cell.paragraphs[0];q.style='HeaderCell' if not i else 'Cell';q.add_run(str(text))
                if j in right:q.alignment=2
    for n,(t,body) in enumerate(pages,1):
        v=d.add_paragraph(f'{n:02}   {t}','Heading 1')
        if n>1:v.paragraph_format.page_break_before=True
        after=False
        for kind,*args in body:
            if kind=='table':tab(*args);after=True;continue
            x=d.add_paragraph(args[0],{'p':'Normal','h':'Heading 2','note':'Small','flag':'Review'}[kind])
            if after or kind=='h':x.paragraph_format.space_before=Pt(7)
            after=False
    with path.open('xb') as h:d.save(h)

def html_doc(out,name,badge,pages):
    e=lambda x:escape(str(x),quote=True)
    path=lambda x:quote(x,safe='/.-_')
    content=['''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data: file:; base-uri 'none'">
<title>''',e(name+' · '+badge),'''</title><style>
*{box-sizing:border-box}body{margin:0;background:#eef3f3;color:#17354b;font:16px/1.8 "Microsoft YaHei",system-ui,sans-serif}
header{background:#11354a;color:white;padding:36px max(4%,(100% - 1190px)/2)}header b{color:#98e6c8;letter-spacing:.13em;font-size:.85rem}
h1,h2,h3{margin:.3em 0;line-height:1.45}h2{color:#11354a;font-size:1.5rem}h2 i{color:#0c775f;font-size:1.1rem;font-style:normal;padding-right:.8em}h3{margin-top:1.3em;color:#166454;font-size:1.08rem}
main{padding:1.7rem 3%;max-width:1280px;margin:auto;display:grid;grid-template-columns:240px minmax(0,1fr);gap:24px}
a{color:#0d645c;text-underline-offset:3px}nav{position:sticky;top:.9em;align-self:start;max-height:94vh;overflow:auto;padding-left:10px}nav a{display:block;text-decoration:none;padding:.23em 0;font-size:.92rem}
section{background:white;margin:0 0 22px;padding:clamp(16px,3vw,38px);border:1px solid #d6e1e4;border-radius:8px}
p,td,th,header{overflow-wrap:anywhere}.note{font-size:.94rem;color:#3f5d72}.flag{background:#fff5e6;padding:.8em 1.2em;border-left:4px solid #cb7c17;color:#783400}
table{font-variant-numeric:tabular-nums;border-collapse:collapse;width:100%;font-size:.93rem;margin:.5em 0}th,td{text-align:left;padding:.45em .75em;border:1px solid #d5e4e7}th{background:#16394e;color:white}tr:nth-child(even){background:#edf6f6}.num{text-align:right}
.wrap{overflow:auto}.links{display:flex;flex-wrap:wrap;gap:.55em;margin:1em 0}.links a{background:#e6f4ef;border:1px solid #c1ded4;border-radius:5px;padding:.28em .7em;text-decoration:none}a:hover{text-decoration:underline}img{width:100%;margin-top:.7em;height:auto}.pair{display:grid;grid-template-columns:1fr 1fr;gap:.7em}
@media(max-width:880px){main{display:block}nav{position:static;max-height:none;margin-bottom:1em;display:flex;flex-wrap:wrap;gap:.45em 1em}.pair{display:block}table{min-width:555px}}@media print{main{display:block;padding:0}body{background:white;font-size:10pt}header{padding:0;color:#11354a}nav,.links,.pair{display:none}section{padding:0;break-before:page;border:0}section:first-child{break-before:auto}tr{break-inside:avoid}th{background:white;color:#123}}
</style><body>''']
    add=content.append
    add(f'<header><b>3DMine　/　{e(badge)}</b><h1>{e(name)}</h1></header><main><nav>')
    for i,(t,_) in enumerate(pages,1):add(f'<a href="#s{i}">{i:02}　{e(t)}</a>')
    add('<a href="#files">图表与计算明细</a></nav><article>')
    def links(seq):
        text=[f'<a href="{path(k)}">{e(v)}</a>' for k,v in seq if (out/k).is_file()]
        if text:add('<div class="links">'+''.join(text)+'</div>')
    for i,(t,body) in enumerate(pages,1):
        add(f'<section id="s{i}"><h2><i>{i:02}</i>{e(t)}</h2>')
        if i==1:
            links([('方案复核稿.docx','可编辑报告'),('资料核查报告.docx','可编辑报告'),('方案图册.pdf','A3 图册'),('geometry/model.html','交互三维模型'),('geometry/design.dxf','3DMine 输入 DXF'),('exchange/blocks.html','原始块模型'),('exchange/cut.html','界内矿岩模型'),('phases/index.html','逐年回放与能力对照'),('问题清单.csv','问题清单'),('字段出处.csv','字段出处')])
        for kind,*args in body:
            if kind=='h':add('<h3>'+e(args[0])+'</h3>')
            elif kind!='table':add(f'<p class="{kind}">{e(args[0])}</p>')
            else:
                head,rows,ws,nums=args
                add('<div class="wrap"><table>')
                for k,row in enumerate([head,*rows]):
                    tag='td' if k else 'th';add('<tr>')
                    for j,v in enumerate(row):
                        cl='num' if j in nums else 'txt'
                        add(f'<{tag} class="{cl}">{e(v)}</{tag}>')
                    add('</tr>')
                add('</table></div>')
        if i==1 and (out/'geometry/plan.svg').is_file():
            add('<div class="pair">')
            for key,tit in [('plan','总平面'),('section','剖面')]:
                add(f'<a href="geometry/{key}.svg"><img alt="{tit}" src="geometry/{key}.svg"></a>')
            add('</div>')
        add('</section>')
    add('<section id="files"><h2>图表与计算明细</h2>')
    dirs={'':'复核稿、原始值与定位','geometry':'几何与图件','geometry/planes':'各水平图','geometry/detail':'矿岩分区和详图','cut':'几何求交','parts':'资源利用与分年','capacity':'运输和加工约束','phases':'分期开采图与逐组对账','drilling':'钻孔和估值','exchange':'原始块、裁切实体和质心','candidates':'待复核的原文线索','sources':'本地资料索引'}
    for sub,t in dirs.items():
        files=sorted(f for f in (out/sub).glob('*') if f.is_file() and f.suffix.lower() in ('.csv','.dxf','.docx','.pdf','.json','.html','.md','.svg'))
        if files:
            add(f'<h3>{e(t)}</h3>')
            links([(f.relative_to(out).as_posix(),f.name) for f in files])
    add('<p class="note">文件包含原文摘录和坐标，请按原件权限保存。归档时保留同目录的 manifest.json，验证时使用 design.py verify。</p></section></article></main></body></html>')
    with (out/'index.html').open('x',encoding='utf8') as h:h.write(''.join(content))

def write(spec,plan,trail,audit,result,out,word):
    pages=compose(spec,plan,trail,audit,result,out)
    name=spec.get('name') or plan['sources'][0]['name']
    badge=('虚构教学  /  ' if audit['teaching'] else '')+('方案复核稿' if result else '资料核查报告')
    if word:word_doc(out/('方案复核稿.docx' if result else '资料核查报告.docx'),name,badge,pages)
    html_doc(out,name,badge,pages)

