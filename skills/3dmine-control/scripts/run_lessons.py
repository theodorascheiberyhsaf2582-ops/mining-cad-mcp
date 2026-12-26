"""Search and reproduce the teaching datasets. Does not launch 3DMine."""
from __future__ import annotations
import argparse,csv,hashlib,importlib,json,re,shutil,tempfile
from pathlib import Path
from html import escape as e
from urllib.parse import quote
import bundle_dxf,view_dxf
A=Path(__file__).resolve().parent.parent/'assets'
MODULES='terrain geo pit plan extra detail mining'.split()
def load(f):return json.loads(Path(f).read_text('utf-8-sig'))
def save(f,data):
    with f.open('x',encoding='utf8',newline='\n') as h:json.dump(data,h,ensure_ascii=False,indent=1,allow_nan=False)
def require(ok,msg):
    if not ok:raise ValueError(msg)
def digest(f):
    h=hashlib.sha256()
    with f.open('rb') as s:
        for batch in iter(lambda:s.read(131072),b''):h.update(batch)
    return h.hexdigest()
def inventory(root):
    found={}
    for p in sorted(root.rglob('*')):
        require(not p.is_symlink() and not getattr(p,'is_junction',lambda:False)() and p.resolve().is_relative_to(root.resolve()),'路径重定向')
        if p.is_file() and p!=root/'manifest.json':
            require(p.stat().st_size>0,'空文件 '+p.name)
            found[p.relative_to(root).as_posix()]=digest(p)
    return found
def getbook():
    book=load(A/'curriculum.json')
    codes={f'{k}{i:02}' for k,n in [('V',80),('P',47)] for i in range(1,n+1)}
    require(book['schema']=='3dmine-lessons/2' and set(book['items'])==codes,'目录缺漏')
    return book
def terms(r,book):
    return ' '.join([r['code'],r['group'],r['title'],r.get('goal',''),r.get('bridge',''),r['spot'],*r['menus'],*[book['lessons'][str(n)]['title'] for n in r['lessons']]])
def find(book,q):
    for r in book['items'].values():
        if all(w.casefold() in terms(r,book).casefold() for w in q.split()):yield r
def describe(r,book,full=True):
    a=[r['code']+'  '+r['group']+' · '+r['title']+'    '+r['duration']]
    if not full:return a[0]
    a.append(r['url'])
    if r['stamp']:a.append('原片  '+r['stamp']+'  '+r['spot'])
    if r['menus']:a+=['菜单  '+x.replace('/',' → ') for x in r['menus']]
    if r['series']=='P':
        a.append(r['goal'])
        a.extend(f'{i}. {x}  {y}' for i,(x,y) in enumerate(r['steps'],1))
        a+=['核对  '+r['verify'],'排错  '+r['pitfall']]
        if r.get('bridge'):a.append('深入练习  '+r['bridge'])
    for n in r['lessons']:
        l=book['lessons'][str(n)]
        a.append(f'主册 {n:02}  '+l['title'])
        for t,*row in l['parts']:
            if t=='tab':a+=['  |  '.join(x) for x in row[0]]
            else:a.append('  '.join(row))
    a.append('本机核验范围  '+r['native'])
    return '\n'.join(a)
def labname(i):
    return f'V{i:02}' if i<=80 else (f'P{i-100:02}' if i<200 else f'P{i-200:02} 深入练习')
def generate(root,book):
    lab={}
    shutil.copytree(A/'safe',root/'safe')
    shutil.copytree(A/'practice',root/'跟做练习')
    for mod in MODULES:
        arg={'terrain':{'contour_dir':str(root/'跟做练习/01_等高线')},'pit':{'volume_dir':str(root/'跟做练习/02_两期方量')}}.get(mod)
        res=importlib.import_module('lab_'+mod).run(root/mod,arg)
        for k,v in res.items():
            require(str(k) not in lab and set(v)=={'check','limit','effect','files'},'练习编号重复或格式不符 '+str(k))
            lab[str(k)]=dict(**v,mod=mod)
    lab.update(load(A/'safe.json'))
    required={str(k) for r in book['items'].values() for k in r['labs']}
    require(set(lab)==required,'课程与练习不符 '+','.join(set(lab)^required))
    views={}
    paths=sorted(root.rglob('*.dxf'),key=lambda p:p.relative_to(root).as_posix())
    for f in paths:
        p=f.with_suffix('.view.html')
        stats=view_dxf.build(f,p)
        require(not stats['skipped'],f'预览有漏项 {f.name} {stats}')
        views[f.relative_to(root).as_posix()]=dict(view=p.relative_to(root).as_posix(),**stats)
    pack=bundle_dxf.pack(root/'all.dxf',paths,gap=20,skip_text=True,relative_sources=True)
    for i in pack['items']:
        views[i['source']].update(slot=i['id'],sha256=i['sha256'])
    save(root/'previews.json',views);save(root/'labs.json',lab);save(root/'courses.json',book)
    with (root/'课程清单.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow('编号 主题 项目 片长 画面定位 抽看记录 主册课号 程序核对 H版核验范围 原片 配套相对路径'.split())
        for k,r in book['items'].items():
            xs=[lab[str(i)] for i in r['labs']]
            files=list(dict.fromkeys(v['mod']+'/'+s for v in xs for s in v['files']))
            w.writerow([k,r['group'],r['title'],r['duration'],r['stamp'],r['spot'],'、'.join(map(str,r['lessons'])),' / '.join(x['check'] for x in xs),r['native'],r['url'],' | '.join(files)])
    page(root,book,lab,views)
    summary=dict(courses=len(book['items']),tasks=len(lab),previews=len(paths),geometry=pack['counts'],meshes=pack['meshes'],layers=pack['layers'],omitted_texts=pack['omitted_texts'])
    save(root/'manifest.json',dict(schema='3dmine-rehearsal/2',summary=summary,files=inventory(root)))
    return summary
def build(out):
    out=Path(out).absolute()
    if out.exists() or out.is_symlink():raise ValueError('只接受尚不存在的输出目录')
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.lesson-',dir=out.parent) as td:
        r=Path(td)/'work';r.mkdir()
        generate(r,getbook())
        a=verify(r)
        if out.exists() or out.is_symlink():raise ValueError('目录已占用')
        r.rename(out)
    return a
def verify(root):
    root=Path(root)
    m=load(root/'manifest.json')
    require(m['schema']=='3dmine-rehearsal/2','目录版本不符')
    real=inventory(root);expected=m['files']
    changed=[p for p in sorted(set(real)|set(expected)) if real.get(p)!=expected.get(p)]
    if changed:raise ValueError('文件缺失或变动 '+'、'.join(changed[:8]))
    book=load(root/'courses.json');lab=load(root/'labs.json');views=load(root/'previews.json');idx=load(root/'all.json')
    require(len(book['items'])==127 and set(lab)=={str(i) for c in book['items'].values() for i in c['labs']},'课程或练习不全')
    require(len(views)==len(idx['items'])==m['summary']['previews'],'拼图大小不符')
    for row in idx['items']:
        p=row['source'];v=views[p]
        require(real[p]==row['sha256']==v['sha256'] and v['view'] in real and not v['skipped'] and row['id']==v['slot'],'错误的预览或源 '+p)
    require('index.html' in real and '课程清单.csv' in real,'索引缺失')
    for v in lab.values():
        for path in v['files']:require(v['mod']+'/'+path in real,'缺少示例文件 '+path)
    check=bundle_dxf.check(root/'all.json',[root/'all.dxf'])
    require(check['strict_ok'] and check['mesh_grouping_preserved'],'拼图复读存在差异')
    return dict(files=len(real),**m['summary'])
def action(path,title,cl=''):
    return '<a class="'+cl+'" target="_blank" rel="noopener" href="'+quote(path,safe='/._-')+'">'+e(title)+'</a>'
def detail(r,book):
    s=[]
    if r['series']=='P':
        s+=['<p class="lead">'+e(r['goal'])+'</p>','<ol>']
        for title,body in r['steps']:s+=['<li><b>'+e(title)+'</b>'+e(body)+'</li>']
        s+=['</ol><p class="pass"><b>检查结果</b>'+e(r['verify'])+'</p><p><b>排错</b>'+e(r['pitfall'])+'</p>']
        if r.get('bridge'):s.append('<p class="lead"><b>深入练习</b>'+e(r['bridge'])+'</p>')
    for i,n in enumerate(r['lessons']):
        l=book['lessons'][str(n)]
        s+=['<details'+(' open' if not i else '')+'><summary>主册 '+f'{n:02}'+'　'+e(l['title'])+'</summary>']
        for t,*q in l['parts']:
            if t=='tab':
                s.append('<div class="table"><table>'+''.join('<tr>'+''.join('<td>'+e(cell)+'</td>' for cell in row)+'</tr>' for row in q[0])+'</table></div>')
            elif t=='intro':s.append('<p class="lead">'+e(q[0])+'</p>')
            else:s.append('<p><b>'+e(q[0])+'</b>'+e(q[-1])+'</p>')
        s.append('</details>')
    return ''.join(s)
def page(root,book,lab,views):
    nav=[];sections=[]
    for code,r in book['items'].items():
        labs=[lab[str(k)] for k in r['labs']]
        term=' '.join([terms(r,book),*[x['effect'] for x in labs],*[s for x in labs for s in x['files']]])
        nav.append(f'<a href="#{code}" data-term="{e(term.lower())}"><em>{code}</em>{e(r["title"])}</a>')
        s=[f'<article id="{code}" hidden><div class="topic">{code}　 {e(r["group"])}</div><div class="row"><h1>{e(r["title"])}</h1>',
           '<a class="video" href="'+e(r['url'])+'" target="_blank" rel="noopener noreferrer">原课　'+e(r['duration'])+' ↗</a></div>']
        if r['stamp']:s+=['<p class="spot"><strong>'+e(r['stamp'])+'</strong>　'+e(r['spot'])+'</p>']
        s+=['<section class="native"><b>本机核验范围</b>'+e(r['native'])+'</section>']
        if r['menus']:s+=['<div class="menus">'+''.join('<span>'+e(x.replace('/',' › '))+'</span>' for x in r['menus'])+'</div>']
        s+=['<h2>操作与判读</h2>',detail(r,book),'<h2>练习文件与复算</h2>']
        for key,x in zip(r['labs'],labs):
            s+=['<section class="sample"><div class="topic">'+e(labname(key))+'　 /　'+e(x['mod'])+'</div><h3>'+e(x['effect'])+'</h3><div class="files">']
            for f in x['files']:
                file=x['mod']+'/'+f
                if file in views:
                    a=views[file]
                    s+=['<span>'+action(a['view'],'查看 '+Path(f).stem,'model')+action(file,'DXF · '+str(a['slot']))+'</span>']
                else:s.append(action(file,f,'other'))
            s+=['</div><p><b>应得到</b>'+e(x['check'])+'</p><small>'+e(x['limit'])+'</small></section>']
        s+=['<footer><span>本页使用合成数据。预览可能不含全部样式与注记。</span><a href="#'+code+'" class="up">回到开头 ↑</a></footer></article>']
        sections.append(''.join(s))
    with (root/'index.html').open('x',encoding='utf-8',newline='\n') as f:
        f.write(PAGE.replace('@@list@@',''.join(nav)).replace('@@course@@',''.join(sections)))
PAGE="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>3DMine 跟做工作台 · 127 讲</title>
<style>
:root{--ink:#122e41;--fg:#223e50;--sea:#046c64;--muted:#496472;--line:#d9e1e4;--bg:#f6f8f8}*{box-sizing:border-box}
body{margin:0;color:var(--fg);font:16px/1.82 "Microsoft YaHei","Noto Sans CJK SC",sans-serif;background:var(--bg)}
[hidden]{display:none!important}a{color:#075d77;text-decoration:none}a:hover{text-decoration:underline}button,input{font:inherit}
header{background:var(--ink);color:white;display:flex;padding:16px 3vw;align-items:center;gap:1.5em}
header b{font-size:19px}header a{color:#cff5ee;font-size:14px}header a:nth-child(2){margin-left:auto}
main{display:grid;grid-template-columns:minmax(279px,315px) minmax(0,1fr);max-width:1330px;margin:auto;gap:28px;padding:26px 3vw}
aside{position:sticky;top:20px;height:calc(100vh - 48px);display:flex;flex-direction:column;gap:11px;align-self:start}
aside input{padding:6px 11px;border:1px solid #adc5c7;border-radius:5px;width:100%;color:var(--ink)}
.tabs{display:flex;gap:3px;align-items:center;font-size:14px}.tabs button{border:1px solid var(--line);padding:3px 8px;background:white;color:var(--ink);cursor:pointer;border-radius:4px}
.tabs button[aria-pressed=true]{background:var(--sea);color:white}.tabs span{margin-left:auto;color:var(--muted)}
nav{overflow:auto;scrollbar-width:thin}nav a{display:flex;padding:8px 10px;gap:10px;font-size:14.5px;line-height:1.55;color:var(--ink);border-bottom:1px solid #dae6e7}
nav em{font-style:normal;font-family:Consolas,monospace;color:var(--sea)}nav a[aria-current=true]{background:#d6efec;font-weight:bold;border-left:3px solid var(--sea)}
article{background:white;border:1px solid var(--line);padding:clamp(16px,3.4vw,46px);border-radius:5px}
.topic,.spot strong{font-weight:bold;color:var(--sea);font-size:14px;letter-spacing:.05em}
.row,footer{display:flex;justify-content:space-between;align-items:center;gap:12px}
h1,h2,h3{margin:0;color:var(--ink);line-height:1.4}h1{font-size:clamp(24px,2.25vw,34px);margin-top:7px}h2{margin:32px 0 12px;font-size:20px;border-bottom:1px solid var(--line);padding-bottom:7px}h3{margin:3px 0 13px;font-size:17px}
p{margin:12px 0;overflow-wrap:anywhere}b{color:var(--ink);margin-right:10px}header b{color:white}.video{background:var(--sea);color:white;padding:5px 13px;border-radius:5px;white-space:nowrap;font-size:14px}
.spot{font-size:15px;color:var(--muted)}.native{margin:16px 0;padding:14px;background:#fff6e6;border-left:3px solid #c18829;color:#614821;font-size:15px}
.menus{display:flex;gap:4px;flex-wrap:wrap}.menus span{padding:2px 8px;font-size:13px;color:#2b5869;background:#edf3f6;border-radius:4px}
ol{padding-left:24px}li{margin-bottom:14px;overflow-wrap:anywhere}li::marker{color:var(--sea);font-weight:bold}.pass{background:#eaf6f1;padding:13px 16px}.lead{color:#1d4c59}
details{border-bottom:1px solid var(--line);padding:9px 0}summary{color:var(--sea);font-weight:bold;cursor:pointer}.table{overflow:auto}table{border-collapse:collapse;font-size:14px;width:100%}td{padding:6px 8px;border:1px solid var(--line)}tr:first-child{font-weight:bold;background:#edf3f6}
.sample{border-bottom:1px solid var(--line);padding:12px 0 18px}.files{display:flex;gap:8px;flex-wrap:wrap;font-size:14px}.files span,.files>a{overflow-wrap:anywhere}.files a{padding:4px 9px;display:inline-block;border:1px solid #cddfe2;border-radius:4px;background:#fbfdfd}.files .model{background:#12465c;color:white;border-color:#12465c}.files span{border-radius:3px;display:inline-flex;flex-wrap:wrap}
small,footer{color:var(--muted);font-size:14px}footer{margin-top:22px}.up{white-space:nowrap}
@media(max-width:850px){header{flex-wrap:wrap;gap:6px 16px}header b{width:100%}header a:nth-child(2){margin-left:0}main{display:block;padding:13px}aside{position:relative;top:auto;height:250px;margin-bottom:12px}.row{align-items:flex-start;flex-wrap:wrap}nav a{padding:5px 10px}.tabs button{padding:4px 8px}}
@media print{aside,header,.up{display:none}main,article{display:block;padding:0;border:0}body{background:white;font-size:11pt}.files,li,.native{break-inside:avoid}.sample{page-break-inside:avoid}summary{list-style:none}}
</style><header><b>3DMine　跟做工作台</b><a href="课程清单.csv">127 讲目录</a><a href="跟做练习/">五组基础数据</a><a href="all.dxf">拼图 DXF</a><a href="all.json">拼图清单</a></header>
<main><aside><input type="search" aria-label="检索课程" placeholder="输入课号、命令或文件名"><div class="tabs"><button data-g="" aria-pressed="true">全部</button><button data-g="V">阿德 80</button><button data-g="P">补充 47</button><span id="count"></span></div><nav aria-label="课程">@@list@@</nav></aside>
<div id="reader"><p id="empty" hidden>没有符合条件的课程。可以试试“块体”“巷道”或完整课号。</p>@@course@@</div></main>
<script>
const input=document.querySelector('input'),links=[...document.querySelectorAll('nav a')],tabs=[...document.querySelectorAll('button')];
let series='',active=null;
function openPage(a,scroll=false){
 if(active){active.removeAttribute('aria-current');document.getElementById(active.hash.slice(1)).hidden=true}
 active=a||null;document.getElementById('empty').hidden=!!active;
 if(active){active.setAttribute('aria-current','true');let el=document.getElementById(active.hash.slice(1));el.hidden=false;
 document.title=a.textContent+' · 3DMine';if(scroll)el.scrollIntoView({block:'start'})}
}
function run(){
 let words=input.value.toLowerCase().trim().split(/\\s+/);
 let rows=links.filter(a=>{a.hidden=!(a.hash.slice(1).startsWith(series)&&words.every(t=>a.dataset.term.includes(t)));return !a.hidden});
 document.getElementById('count').textContent=rows.length+' 讲';
 let cur=rows.find(a=>a.hash===location.hash)||rows[0];openPage(cur);
}
input.addEventListener('input',run);
tabs.forEach(b=>b.onclick=()=>{series=b.dataset.g;tabs.forEach(x=>x.setAttribute('aria-pressed',String(x===b)));run()});
links.forEach(a=>a.onclick=ev=>{if(!ev.ctrlKey&&!ev.metaKey&&!ev.shiftKey)openPage(a,true)});
window.addEventListener('hashchange',()=>{let x=links.find(a=>a.hash===location.hash);if(!x)return;if(x.hidden){input.value='';tabs[0].click()}openPage(x,true);x.scrollIntoView({block:'nearest'})});
run();if(location.hash&&active)active.scrollIntoView({block:'nearest'});
</script></html>"""
def main():
    import sys
    if sys.argv[1:2]==['practice']:
        import practice
        return practice.cli(sys.argv[2:])
    p=argparse.ArgumentParser(description='查询课程，生成一套可离线使用的练习，或校核其完整性')
    sub=p.add_subparsers(required=True,dest='cmd')
    sub.add_parser('practice',help='练习助手。用 practice --help 查看选题、作答和回导核对')
    l=sub.add_parser('list');l.add_argument('query',nargs='?',default='')
    l=sub.add_parser('show');l.add_argument('code')
    for mode in ['build','verify']:
        l=sub.add_parser(mode);l.add_argument('folder',type=Path)
    opt=p.parse_args()
    try:
        if opt.cmd in ('build','verify'):
            print(json.dumps((build if opt.cmd=='build' else verify)(opt.folder),ensure_ascii=False));return 0
        book=getbook()
        if opt.cmd=='show':
            q=opt.code.upper()
            if re.fullmatch('[PV][0-9]',q):q=q[0]+'0'+q[1:]
            require(q in book['items'],'需要完整的课号，例如 V06 或 P12')
            print(describe(book['items'][q],book))
        else:print('\n'.join(describe(r,book,False) for r in find(book,opt.query)))
    except (OSError,ValueError,ImportError,KeyError,TypeError,ArithmeticError,RuntimeError) as exc:p.exit(2,'未完成。'+str(exc)+'\n')
if __name__=='__main__':raise SystemExit(main())
