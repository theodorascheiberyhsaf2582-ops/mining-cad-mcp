"""Local file entry point for 3DMine design studies. No implicit file discovery."""
from __future__ import annotations
import argparse, json, html, sys, hashlib
from pathlib import Path
from urllib.parse import quote
import report_source as rs
import design_project as project
import drill_report
import design_reconcile as rec
import design_volume
from design_project import require

def assemble(a, *, defer_index=False):
    out=rs._local(a.out)
    require(not out.exists() and not any((p/'manifest.json').exists() for p in out.parents),
            '请在已有核验包以外选一个新目录')
    orig=rs._local(a.report)
    records={}
    def register(source):
        path=rs._local(source)
        require(path.is_file(),'未找到 '+str(path))
        require(path.name.casefold() not in records,'文件名重复 '+path.name)
        records[path.name.casefold()]=path
        return '资料/'+path.name
    settings={'schema':'3dmine-project/1'}
    settings['combined' if a.combined else 'geo']=[register(orig)]
    for role in ('geo','basis','support'):
        if getattr(a,role):
            settings.setdefault(role,[]).extend(register(v) for v in getattr(a,role))
    if a.grade:settings['grade']=a.grade
    for role in ('mapping','systems','road','drifts'):
        if getattr(a,role):settings[role]=register(getattr(a,role))
    if a.tables:
        ref=register(a.tables)
        settings.setdefault('support',[]).append(ref)
        table=project.design.load(rs._local(a.tables))
        source=table['source']['file']
        require(source in {Path(v).name for k in ('geo','combined','support') for v in settings.get(k,[]) if v!=ref},
                '四表映射的原件须为已列明的地质报告或附件')
        settings['support'].append('提取/追溯.json')
        settings['drill']='提取/建模.json'
    settings['word']=not a.basic
    settings['sheets']=not a.basic
    out.mkdir(parents=True,exist_ok=False)
    inputs=out/'资料'
    inputs.mkdir()
    for src in records.values():
        raw=rs._load(src,rs.MAX_PDF if src.suffix.lower()=='.pdf' else rs.MAX_BYTES)
        dst=inputs/src.name
        with dst.open('xb') as f:f.write(raw)
        require(project.design.sha(dst)==hashlib.sha256(raw).hexdigest()==project.design.sha(src),
                '复制期间原始文件变化 '+src.name)
        del raw
    config=out/'项目.json'
    warnings=[]
    if a.tables:
        try:
            drill_report.run(out/ref,out/'提取')
        except Exception as e:
            warnings.append('四张附表未能进入建模。'+str(e))
            settings.pop('drill')
            settings['support'].remove('提取/追溯.json')
    project.fields.json_write(config,settings)
    folder=out/'成果'
    result=project.execute(config,folder)
    record={'schema':'3dmine-from-report/1','project_status':result['status'],'warnings':warnings}
    if result['status']=='study':
        try:
            review=rec.Review(folder/project.PLAN)
            review.data['case']='成果/'+project.PLAN
            review.attempt('方案',review.run,None)
            review.write(out/'矿量复算')
            record['balance']=review.data['status']
            record['pending']=len(review.notes)
            if review.errors or record['balance']!='balanced':
                warnings.append('矿量存在差异。查矿量复算结果。')
        except Exception as e:warnings.append('矿量复算未完成。'+str(e))
        if not a.basic and not warnings:
            try:
                design_volume.execute(config,folder,out/'设计总说明.docx')
            except Exception as e:warnings.append('总说明未能输出。'+str(e))
    state=record['status']='blocked' if result['status']=='blocked' else 'partial' if warnings else result['status']
    project.fields.json_write(out/'状态.json',record)
    if defer_index:
        return record
    pages=[('项目与各专题总览','成果/index.html'),('设计总说明 · Word','设计总说明.docx'),('方案图册 · PDF','成果/03_方案/方案图册.pdf'),
           ('三维模型','成果/03_方案/geometry/model.html'),('分期与年末图','成果/03_方案/phases/index.html'),
           ('矿量复算','矿量复算/index.html'),('问题清单','成果/01_核查/问题清单.csv'),
           ('露天待补表','成果/02_补表/露天/补表说明.md'),('地下待补表','成果/02_补表/地下/补表说明.md'),
           ('四表数据出处','提取/追溯.json'),('项目文件','项目.json'),('本次状态','状态.json')]
    status={'study':'已生成供复核的方案','partial':'部分完成，请先处理缺项','blocked':'资料不足，已生成核查与补表'}[state]
    anchors=''.join('<a href="'+quote(u)+'">'+html.escape(t)+'</a>' for t,u in pages if (out/u).is_file())
    info=''.join('<p>'+html.escape(x)+'</p>' for x in warnings)
    (out/'index.html').write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>矿山设计工作目录</title><style>body{max-width:840px;margin:7vh auto;padding:0 4vw;font:16px/1.75 Microsoft YaHei,sans-serif;color:#17364a}h1{font-size:28px;border-top:6px solid #166b64;padding-top:1em}a{display:block;padding:9px;border-bottom:1px solid #ccd9df;color:#025e62}b{color:#963b16}p{overflow-wrap:anywhere}</style><body><h1>'+status+'</h1><p>主报告　'+html.escape(orig.name)+'</p><b>先核对出处、专业条件与问题清单。方案供工程复核，不能直接据此施工或签批。</b>'+info+anchors+'</body></html>',encoding='utf8')
    return dict(record,index=str(out/'index.html'))

def add_arguments(p, *, need_out=True):
    """Share a single set of report roles between the CLI and the project window."""
    p.add_argument('report',type=Path,help='地质报告文件')
    p.add_argument('--out',type=Path,required=need_out,help='新的工作目录')
    p.add_argument('--combined',action='store_true',help='报告同时含经核实的设计条件')
    for k,h in [('geo','地质附表'),('basis','设计条件'),('support','只索引的辅助资料')]:
        p.add_argument('--'+k,type=Path,action='append',help=h+'，可重复')
    p.add_argument('--mapping',type=Path,help='同一来源顺序的设计字段映射 JSON')
    p.add_argument('--tables',type=Path,help='已核实的钻孔附表映射 JSON')
    p.add_argument('--grade',help='H 版原块品位列名')
    p.add_argument('--systems',type=Path,help='工况 JSON')
    g=p.add_mutually_exclusive_group()
    g.add_argument('--road',type=Path,help='露天道路条件 JSON')
    g.add_argument('--drifts',type=Path,help='井巷断面 JSON')
    p.add_argument('--basic',action='store_true',help='不制作 Word 与 PDF 图册')
    return p

def main():
    p=add_arguments(argparse.ArgumentParser(description='直接从一份报告建项目，自动整理核查、建模、方案与工作稿。'))
    a=p.parse_args()
    try:
        result=assemble(a)
    except Exception as e:
        p.exit(2,'未生成完整结果。保留本次目录，在新目录重试。'+str(e)+'\n')
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return int(result['status']!='study')
if __name__=='__main__':sys.exit(main())
