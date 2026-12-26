"""Run an evidence-linked design study, from local source files to a review package."""
from __future__ import annotations
import argparse,csv,hashlib,json,math,os,sys,shutil,tempfile,zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
import design_inputs as di
import report_source,geo_candidates,design_geometry,design_cutblocks,design_calc,design_capacity,view_dxf

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for batch in iter(lambda:f.read(131072),b''):h.update(batch)
    return h.hexdigest()

def load(path):
    def unique(items):
        d={}
        for k,v in items:
            if k in d:raise ValueError('键重复 '+k[:90])
            d[k]=v
        return d
    def fail(s):raise ValueError('非有限值 '+s)
    if path.stat().st_size>64*1024*1024:raise ValueError('映射或记录过大，分区建模后汇总')
    return json.loads(path.read_text('utf-8-sig'),object_pairs_hook=unique,parse_constant=fail)

def inventory(root):
    found={}
    for p in sorted(root.rglob('*')):
        if p.is_symlink() or getattr(p,'is_junction',lambda:False)() or not p.resolve().is_relative_to(root.resolve()):
            raise ValueError('结果中出现重定向路径')
        if p.is_file() and p!=root/'manifest.json':
            found[p.relative_to(root).as_posix()]=dict(bytes=p.stat().st_size,sha256=sha(p))
    return found

def exchange_views(root,meta):
    for batch in meta['raw_batches']+meta['cut_batches']:
        file=root/'exchange'/batch['file']
        item=view_dxf.build(file,file.with_suffix('.html'))
        if item['skipped'] or item['faces']!=batch['faces']:raise ValueError('切块模型预览有未识别图元')

def verify(root):
    root=Path(root)
    declared=load(root/'manifest.json')
    if declared.get('schema')!='3dmine-package/2':raise ValueError('不支持的成果清单')
    real=inventory(root);expected=declared['files']
    diff=[x for x in sorted(set(real)|set(expected)) if real.get(x)!=expected.get(x)]
    if diff:raise ValueError('文件缺失、新增或改动 '+', '.join(diff[:8]))
    status=declared['status']
    audit=load(root/'audit.json')
    if status not in ('extracted','blocked','study') or status!=audit['status'] or (status=='blocked')!=bool(audit['errors']):
        raise ValueError('清单状态、核查状态或阻断项不符')
    required={'index.html','mapping.json','audit.json','design.json','sources/sources.json','evidence.json','问题清单.csv','资料清单.csv','字段出处.csv','candidates/geo_candidates.json'}
    if required-real.keys():raise ValueError('缺少基础文件')
    if status!='study' and any(x.startswith(('geometry/','cut/','capacity/','parts/','exchange/','phases/')) for x in real):
        raise ValueError('非建模成果中出现设计计算文件')
    if status=='study':
        if not {'geometry/model.html','geometry/design.dxf','parts/groups.csv','cut/parts.csv','capacity/原安排校核.csv'}<=real.keys():
            raise ValueError('方案缺少必要的图表')
        current=load(root/'design.json')
        plan=load(root/'mapping.json');sources=load(root/'sources/sources.json')['sources']
        bound,trail,errors,_=di.check_plan(plan,sources,[x['role'] for x in plan['sources']])
        if errors or bound!=current or trail!=load(root/'evidence.json') or di.inspect_spec(current)['errors']:
            raise ValueError('设计输入与原件摘录或字段定位不符')
        c=load(root/'parts/calc.json')
        g=load(root/'geometry/geometry.json')
        k=load(root/'cut/cutblocks.json')
        cap=load(root/'capacity/capacity.json')
        verify_values(current,g,k,c,cap)
        with tempfile.TemporaryDirectory(prefix='verify-mine-') as td:
            base=Path(td)
            gg=design_geometry.build(current,base/'geometry')
            kk=design_cutblocks.build(current,base/'cut')
            cc=design_calc.build_parts(current,kk,base/'parts')
            ca=design_capacity.build(current,cc,base/'parts/groups.csv',base/'capacity')
            verify_values(current,gg,kk,cc,ca)
            if any(x.startswith('exchange/') for x in real):
                if not {'exchange/exchange.json','exchange/blocks.html','exchange/cut.html'}<=real.keys():raise ValueError('切块模型与清单或预览不全')
                import design_exchange
                extra=design_exchange.build(base,base/'exchange',spec=current)
                if extra['blocks']!=len(current['blocks']):raise ValueError('交换原块数不一致')
                exchange_views(base,extra)
            if any(x.startswith('phases/') for x in real):
                import design_phases
                if not {'phases/index.html','phases/phases.json','phases/phases.csv'}<=real.keys():raise ValueError('年度回放文件不全')
                phase=design_phases.build(root,base/'phases')
                if phase['plans']['base']!=len(cc['schedule']):raise ValueError('回放年数和原安排不符')
            for file,path in inventory(base).items():
                # Recreate numeric outputs and the 3D file. Report and sheet typography may change between installations.
                if file.endswith('.svg') or file=='geometry/geometry.json' or file=='geometry/detail/block_labels.csv':continue
                if path!=real.get(file):raise ValueError('复算不一致 '+file)
            for key in ('metrics','groups','selection'):
                if gg[key]!=g[key]:raise ValueError('几何复算不一致 '+key)
    return dict(status=status,files=len(real),check='清单、取值及几何和计量复算一致' if status=='study' else '清单与状态一致')

def verify_values(spec,g,cuts,calc,cap):
    m=calc['metrics'];prod=spec['production']
    def eq(x,y,tag):
        if not math.isclose(x,y,rel_tol=2e-8,abs_tol=1e-6):raise ValueError('计算衔接未通过 '+tag)
    target=g['metrics'].get('terrain_cut_m3')
    if target is None:target=g['metrics'].get('pit_volume_m3',g['metrics'].get('stope_volume_m3'))
    eq(target,cuts['target_m3'],'几何与切块范围')
    eq(math.fsum(a['volume_m3'] for a in cuts['parts']),m['total_m3'],'原始交量与计量')
    eq(m['total_m3'],m['ore_m3']+m['waste_m3']+m['excluded_m3'],'矿岩分类体积')
    eq(m['mixed_t']*(1-prod['dilution']),m['ore_t']*prod['recovery'],'采出与回采')
    eq(m['mixed_grade_pct'],m['grade_pct']*(1-prod['dilution']),'品位稀释')
    eq(m['life_y'],m['mixed_t']/prod['ore_per_year_t'],'等效年')
    for rows in [calc['schedule'],cap['scenario']]:
        if not rows:continue
        for col in ['mixed_t','waste_t','ore_t','loss_t','mixed_contained_t','excluded_t']:
            eq(math.fsum(w[col] for w in rows),m[col],col)
    eq(calc['schedule'][-1]['remaining_mixed_t'],0,'期末余量')
    if spec['mode']=='open':
        eq(math.fsum(r['volume_m3'] for r in g['groups']),g['metrics']['pit_volume_m3'],'分台阶体积')
    if len(g['selection'])!=len(spec['blocks']):raise ValueError('选块行数不符')

def _run(geo,conditions,combined,refs,out,*,mapping=None,drill=None,word=False,sheets=False,exchange=False,phases=False,extract_only=False,regular=None,bold=None):
    import design_write
    paths=[*geo,*conditions,*combined,*refs]
    roles=['geo']*len(geo)+['basis']*len(conditions)+['combined']*len(combined)+['support']*len(refs)
    if not geo and not combined:raise ValueError('至少提供一份地质报告，或集成地质与设计条件的资料')
    dresult=None
    if drill:
        import drill_model
        dresult=drill_model.build(drill,out/'drilling')
        paths.append(out/'drilling'/'矿岩块段.csv');roles.append('geo')
    incoming=report_source.build(paths,out/'sources')
    sources=incoming['sources']
    if len(sources)!=len(paths):raise ValueError('资料数量变化')
    for f,s in zip(paths,sources):
        if f.name!=s['name'] or sha(f)!=s['sha256']:raise ValueError('提取后原件内容发生变化 '+f.name)
    hints=geo_candidates.build(sources,out/'candidates')
    proposal=di.propose(sources,roles)
    plan=load(mapping) if mapping else proposal
    try:spec,trail,failures,notes=di.check_plan(plan,sources,roles)
    except ValueError as e:
        spec,trail,failures,notes=di.check_plan(proposal,sources,roles)
        failures=['指定映射已拒绝。'+str(e)]+failures
        plan=proposal
    audit=di.inspect_spec(spec)
    audit['errors'][:0]=failures
    audit['notices'][:0]=notes
    audit['clues']=hints['summary']
    hard={'block_excess','block_sum_error','sum_error','resource_unit','axis_scale'}
    for key,n in hints['summary'].get('issue_counts',{}).items():
        if n and key in hard:
            issue_name={'block_excess':'荒料超过原矿','block_sum_error':'块段合计不符','sum_error':'同表分类加总不符','resource_unit':'单位冲突','axis_scale':'坐标量级与表头冲突'}[key]
            affected=any(q['code']==key and any(isinstance(ref,str) and any(roles[i]!='support' and ref.startswith(f'S{i+1:03}/') for i in range(len(roles))) for ref in q.get('refs',[])) for q in hints['issues'])
            msg=f'发现{issue_name} {n} 处，见 candidates/勘验问题.md。'
            if affected:audit['errors'].append(msg+'请核对适用范围并提供订正依据，保留冲突的旧版仅供索引。')
            else:audit['notices'].append(msg)
    for s in sources:
        if s.get('warnings'):audit['notices'].append('原件提取有限制，请核对 sources/sources.json 中的提示。文件 '+s['name'])
    if drill:
        audit['notices'].append('采用另附地质域、网格与样品参数生成的距离反比试算块，须核对域界、组合、未估块及整孔留验结果。')
        dm=load(out/'drilling/model.json')
        audit['drilling']=dict(config=drill.name,sha256=sha(drill),model_file='drilling/model.json')
        survey=load(drill).get('evidence',{})
        for key,k in [('project','name'),('crs','crs'),('z_datum','z_datum'),('component','basis.component'),('grade_basis','basis.grade_basis'),('model_date','basis.model_date')]:
            if survey.get(key)!=di.field(spec,k):audit['errors'].append('钻孔建模与报告的 '+di.title(k)+' 不一致')
        if not dm or dm.get('errors') or not dm['metrics']['estimated']:audit['errors'].append('钻孔试算无有效记录')
        for k in ['partial','unestimated']:
            if dm['metrics'][k]:
                audit['notices'].append('钻孔试算存在跨域或未估块，请逐项回查 drilling/未估块.csv。未估算的空间未进入产量。')
                break
        if dm['sources']['config']['sha256']!=sha(drill):audit['errors'].append('试算期间建模配置发生变化')
        if sha(out/'drilling'/'矿岩块段.csv')!=dm['files']['矿岩块段.csv']['sha256']:audit['errors'].append('钻孔试算块段表发生变化')
    result={}
    if not extract_only and not audit['errors']:
        # No stale files from previous builds take part in the pipeline.
        try:
            with tempfile.TemporaryDirectory(prefix='phase-',dir=out) as tmp:
                t=Path(tmp)
                g=design_geometry.build(spec,t/'geometry')
                cuts=design_cutblocks.build(spec,t/'cut')
                calc=design_calc.build_parts(spec,cuts,t/'parts')
                cap=design_capacity.build(spec,calc,t/'parts/groups.csv',t/'capacity')
                verify_values(spec,g,cuts,calc,cap)
                view=view_dxf.build(t/'geometry/design.dxf',t/'geometry/model.html')
                if view['skipped'] or view['faces']!=g['metrics']['dxf']['faces']:
                    raise ValueError('三维预览不完整')
                sections=['geometry','cut','parts','capacity']
                export=None
                if exchange:
                    import design_exchange
                    export=design_exchange.build(t,t/'exchange',spec=spec)
                    sections.append('exchange')
                    exchange_views(t,export)
                for sub in sections:(t/sub).rename(out/sub)
            result=dict(geometry=g,cut=cuts,calc=calc,capacity=cap,view=view,exchange=export)
        except (ValueError,TypeError,KeyError,IndexError,ArithmeticError) as e:
            audit['errors'].append('暂停方案计算。'+str(e))
        if result:
            m=calc['metrics']
            if not m['coverage_complete'] or not m['measured_complete']:
                audit['notices'].append('警告，给定块未覆盖全部开采几何。吨位、年限和费用只代表已覆盖部分。')
            if m['excluded_t']>0:audit['notices'].append('有界内未采用矿量，后续需核对其去向。')
            audit['notices']+=[x for x in calc['warnings'] if any(t in x for t in ('尾差','极小余量','地下项目附带地表'))]
            audit['notices']+=[x for x in cap['warnings'] if x not in audit['notices']]
            if sheets:
                import design_sheets
                sheetlist=design_sheets.build(out/'geometry',out/'方案图册.pdf',regular,bold)
                if any(a['overflow'] for a in sheetlist):
                    audit['notices'].append('图册存在超幅文字，请查看图册目录并调整字库或项目名称。')
                di.json_write(out/'图册目录.json',sheetlist)
    audit['status']='study' if result else ('blocked' if audit['errors'] else 'extracted')
    audit['source_count']=len(sources);audit['record_count']=sum(len(s['records']) for s in sources)
    audit['binding_count']=len(trail)
    audit['teaching']=bool(drill and '教学' in str(drill.name)) or any(any(k in name for k in ['教学','虚构','合成示例']) for name in [str(spec.get('name','')),str(spec.get('crs','')),str(spec.get('basis',{}).get('model_scope',''))])
    di.export_evidence(out,plan,trail,audit,spec)
    if result and phases:
        import design_phases
        phase=design_phases.build(out,out/'phases')
        if phase['plans']['base']!=len(result['calc']['schedule']):raise ValueError('分期图年数与原安排不符')
        result['phases']=phase
    design_write.write(spec,plan,trail,audit,result,out,word)
    for f,s in zip(paths,sources):
        if sha(f)!=s['sha256']:raise ValueError('原件与本次结果不在同一版本 '+f.name)
    files=inventory(out)
    di.json_write(out/'manifest.json',dict(schema='3dmine-package/2',status=audit['status'],files=files))
    return audit

def build(geo,conditions,out,*,combined=(),refs=(),**kw):
    out=Path(out).absolute()
    if out.exists() or out.is_symlink():raise ValueError('输出目录须为新路径')
    out.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(prefix='.design-',dir=out.parent) as td:
        folder=Path(td)/'package';folder.mkdir()
        report=_run(list(map(Path,geo)),list(map(Path,conditions)),list(map(Path,combined)),list(map(Path,refs)),folder,**kw)
        verify(folder)
        if out.exists() or out.is_symlink():raise ValueError('输出目录已被占用')
        folder.rename(out)
    return report

def main():
    p=argparse.ArgumentParser(description='地质资料 → 可追溯矿山方案复核稿')
    sub=p.add_subparsers(dest='cmd',required=True)
    for k in ('audit','build'):
        a=sub.add_parser(k)
        for q,h in [('geo','地质报告或其附表'),('basis','设计依据及项目条件'),('combined','同时含两类资料'),('support','仅索引的辅助资料')]:
            a.add_argument('--'+q,type=Path,action='append',default=[],help=h+'，多份时重复此选项')
        a.add_argument('--mapping',type=Path,help='按相同原件制作的 mapping.json')
        a.add_argument('--drill',type=Path,help='钻孔试算配置，调用 drill_model 生成块表')
        a.add_argument('--out',type=Path,required=True,help='新的结果目录')
        a.add_argument('--word',action='store_true',help='附可编辑 DOCX，需 python-docx')
        if k=='build':
            a.add_argument('--phases',action='store_true',help='编制逐期复核图、年表和离线回放。仅表达分组进度。')
            a.add_argument('--exchange',action='store_true',help='增补原始块和裁切后矿岩多面网、质心及明细')
            a.add_argument('--sheets',action='store_true',help='另附 A3 图册 PDF，需 reportlab 及中文字库')
            for arg in ('regular','bold'):a.add_argument('--'+arg,type=Path)
    q=sub.add_parser('verify');q.add_argument('path',type=Path)
    opt=p.parse_args()
    try:
        if opt.cmd=='verify':
            print(json.dumps(verify(opt.path),ensure_ascii=False));return 0
        values=vars(opt).copy();cmd=values.pop('cmd');values['conditions']=values.pop('basis');values['refs']=values.pop('support')
        report=build(**values,extract_only=cmd=='audit')
        print(json.dumps(dict(status=report['status'],bindings=report['binding_count'],records=report['record_count'],
                              problems=len(report['errors']),notices=len(report['notices']),out=str(opt.out)),ensure_ascii=False))
        return int(bool(report['errors']))
    except (ValueError,TypeError,OSError,RuntimeError,ImportError,KeyError,ArithmeticError,ET.ParseError,zipfile.BadZipFile,csv.Error) as e:p.exit(2,'未完成输出。'+str(e)+'\n')
if __name__=='__main__':raise SystemExit(main())

