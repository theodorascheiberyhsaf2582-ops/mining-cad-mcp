'use strict';
// Compare checked drawing sheets. All returned indices refer to the original
// model.items arrays, including when intervening items are omitted from paths.
module.exports=function compare(c,meters){
  'use strict';
  const gridM=1e-6;
  const maxItems=65000,maxPoints=250000;
  const cross=/^RD-02(?:-\d{4,8})?$/;
  const requireThat=(ok,reason)=>{if(!ok)throw new Error(reason);};
  const label=v=>typeof v==='string'&&v.trim().length>0;
  const one=(items,reason)=>{
    requireThat(items.length===1,reason);
    return items[0];
  };
  function validate(s){
    const m=s.model;
    requireThat(s.code!=='RD-03','纵断面横纵比例分别标注，不支持等比叠图。');
    requireThat(s.code!=='UG-04','通风复核图未声明平面基准，不能据此叠图比较风路。');
    requireThat(m?.unit==='m'&&m.box?.length===4&&m.box.every(Number.isFinite)&&
      m.box[2]>m.box[0]&&m.box[3]>m.box[1]&&m.scale>0&&Number.isFinite(m.scale)&&
      Number.isFinite(m.view?.cx)&&Number.isFinite(m.view?.cy)&&Array.isArray(m.items),
      '仅支持带等比米制主图的图纸。');
    requireThat(m.items.length<=maxItems,'单张图元过多，请缩小出图范围。');
    let points=0;
    for(const item of m.items){
      points+=item.points?.length||0;
      requireThat(points<=maxPoints,'单张图纸超过 250,000 个顶点，请缩小出图范围。');
    }
  }

  // Read individual declarations, including secondary fields on the same
  // printed line. A prose mention such as “原点附近” is not a field.
  function coordinates(m){
    const fields=new Map();
    const marker=new RegExp([
      /(?:平面|高程|垂直|水平|局部|大地|坐标|投影|断面)?基准(?:面)?/,
      /坐标(?:系统|系方向|系|原点|单位|方向|轴方向|轴向|轴顺序|约定)/,
      /(?:局部|断面|模型|平面|高程)?原点(?:坐标)?/,
      /(?:断面|坐标)?轴向(?:约定)?|方向(?:向量|约定)|偏距(?:方向|约定|正向)/,
      /[XYUV] ?轴(?:正方向|正向|方向)?|(?:东|北|横|纵)轴|[XYUV](?:正向|方向|(?=向[东南西北上下左右]))/,
      /(?:平面|模型空间(?:量距)?|高程|模型|偏距)单位/
    ].map(r=>r.source).join('|'),'gi');
    const unknown=/未知|不(?:明|详|确定)|未(?:指定|声明|提供|定义|说明|知|确认|标注|注明|标明|明确|设置|填写|给出|确定)|待(?:定|核|确认|补)|^无$|^缺失$|^(?:N\s*\/?\s*A|TBD|NONE|NULL|UNKNOWN)(?:\s|$)|^[\s.·…?？＿_—–\-\/]+$/i;
    function put(k,v){
      requireThat(v&&!unknown.test(v),'图纸「'+(k==='偏距方向'?'左右偏距方向':k)+'」未明确声明。');
      if(k.endsWith('单位'))requireThat(/^(?:米|m|米 ?[（(]m[）)])$/i.test(v),'图纸「'+k+'」与米制主图不符或不明确。');
      requireThat(!fields.has(k)||fields.get(k)===v,'图纸内的「'+k+'」声明相互冲突。');
      fields.set(k,v);
    }
    for(const t of m.items){
      if(t.kind!=='TEXT'||!['NOTES','TITLE','TABLE_TEXT','PANEL_TEXT'].includes(t.layer))continue;
      if(t.layer==='PANEL_TEXT'&&t.value.trim()==='局部坐标基准')continue; // Section panel heading.
      for(const raw of t.value.split(/[。；;\r\n]/)){
        const line=raw.trim().replace(/\s+/g,' ');
        if(!line)continue;
        const hits=Array.from(line.matchAll(marker)).filter(h=>{
          const tail=line.slice(h.index+h[0].length);
          const standalone=h.index===0||/[\s,，:：]/.test(line[h.index-1]);
          if(!tail)return standalone;
          if(/^基准/.test(h[0])&&!standalone)return false;
          return /^(?:[ :：=＝/（(?？A-Za-z0-9+-]|为|采用|设为|取自|指向|朝|向[东南西北上下左右]|未知|不明|未|待)/.test(tail);
        });
        for(let i=0;i<hits.length;i++){
          const h=hits[i],key=h[0].toUpperCase().replace(' ','');
          const value=line.slice(h.index+h[0].length,hits[i+1]?.index).trim()
            .replace(/^(?:[:：=＝/]|设为|为|采用|取自)\s*/,'').replace(/[,，、]\s*$/,'').trim();
          const normalized=key==='坐标系统'?'坐标系':/^(坐标原点|原点坐标)$/.test(key)?'原点':
            key.replace(/^([XYUV])(?:轴)?(?:正方向|正向|方向)?$/,'$1轴');
          put(normalized,value);
        }
        const local=/使用教学模型局部([^。]+?坐标[^。]*)/.exec(line);
        if(local)put('教学模型坐标',local[1].split(/[,，]以米为单位/)[0]);
        const axes=/沿用断面的局部\s*(.+?)\s*轴/.exec(line);
        if(axes)put('断面局部轴',axes[1].replace(/\s+/g,''));
        for(const offset of line.matchAll(/([左右])侧(?:偏距)?为([正负])/g))
          put(offset[1]+'侧偏距',offset[2]);
      }
    }
    return fields;
  }

  // Read only coordinate declarations and section identity from the checked
  // sheet. The viewport centre is a framing choice, not a coordinate datum.
  function reference(s,fields){
    const {model:m,code}=s;
    const rows=layer=>m.items.filter(t=>t.layer===layer&&t.kind==='TEXT'&&label(t.value));
    const title=rows('TITLE').map(t=>t.value.replace(/\s+/g,''));
    const notes=rows('NOTES');
    const declarations=notes.map(t=>t.value.trim().replace(/\s+/g,' '));
    const plane=declarations.some(t=>/^平面基准[ :：=＝]/.test(t))&&fields.get('平面基准');
    const frame=expected=>requireThat(title.includes(expected)&&
      title.every(t=>!(/^(?:平面坐标|局部坐标|偏距、高程|剖面E、Z|桩号、高程)\//.test(t))||t===expected),
      '图签中的坐标轴和米制单位缺失或相互冲突。');
    // Pair fields by their printed row so file order is immaterial.
    function field(items,key){
      const message='无法唯一确认图中「'+key+'」的读数。';
      const a=one(items.filter(t=>t.value.trim()===key),message);
      const [x,y]=a.points[0];
      const right=items.filter(t=>t.points[0][0]>x&&Math.abs(t.points[0][1]-y)<.4);
      return one(right,message).value.trim();
    }
    if(/^UG-0[123]$/.test(code)){
      const tag=c.airwayTag(m,code);
      requireThat(tag,'图中缺少唯一的重点巷段编号。');
      const airway=Number(tag.slice(1));
      if(code==='UG-03'){
        frame('局部坐标/m');
        const origin=one(m.items.filter(o=>o.layer==='SECTION_ORIGIN'&&o.kind==='CIRCLE'),'无法确认断面局部原点。');
        const p=c.world(m,origin.points[0]);
        requireThat(p&&p.every(v=>Math.abs(v)<=gridM),'断面局部原点与 U、V 零点不一致。');
        requireThat(declarations.some(t=>t.replace(/\s+/g,'')==='方向向量/东、北、高程'),'断面轴方向的分量顺序不明确。');
        const vectors=['U','V'].map(k=>{
          const a=field(notes,k).split(/\s+/).map(Number);
          requireThat(a.length===3&&a.every(Number.isFinite)&&Math.abs(Math.hypot(...a)-1)<.001,'断面轴方向读数无效。');
          return a;
        });
        const [u,v]=vectors;
        requireThat(Math.abs(u[0]*v[0]+u[1]*v[1]+u[2]*v[2])<.001,'无法确认断面 U、V 轴正交。');
        return {airway,basis:JSON.stringify(vectors)};
      }
      frame('平面坐标/m');
      requireThat(plane,'无法确认井巷图的平面基准。');
      return {airway,basis:plane};
    }
    if(code==='OP-02'){
      frame('剖面E、Z/m');
      requireThat(c.pitFrame(m)&&declarations.some(t=>t.startsWith('局部教学坐标，单位为米。')),
        '无法核对剖切位置或局部 E、Z 坐标。');
      return {basis:'局部教学坐标 E、Z · N=1000 m'};
    }
    if(code==='OP-01'||code==='RD-01'){
      frame('平面坐标/m');
      const local='使用教学模型局部东、北坐标，以米为单位。';
      if(code==='OP-01'&&!plane&&declarations.some(t=>t.startsWith(local)))return {basis:local};
      requireThat(plane,'图纸缺少可核对的平面坐标基准。');
      if(code==='RD-01')requireThat(label(s.road?.name),'缺少可与图签核对的路线名称，不能叠图。');
      return {basis:plane};
    }
    if(cross.test(code)){
      frame('偏距、高程/m');
      const table=rows('TABLE_TEXT');
      const station=/^(-?K\d+\+\d{3}\.\d{3})\s/.exec(s.title)?.[1];
      requireThat(station&&station===field(table,'桩号'),'无法核对横断面桩号。');
      requireThat(declarations.some(t=>t.includes('左侧偏距为负，右侧为正')),'横断面左右偏距约定不明确。');
      const eastNorth=['东坐标 / m','北坐标 / m'].map(k=>{
        const value=field(table,k);
        requireThat(/^[+-]?\d+(?:\.\d+)?$/.test(value)&&Number.isFinite(Number(value)),'中桩东、北坐标不明确。');
        return Number(value);
      });
      const center=one(m.items.filter(t=>t.layer==='CENTER'&&t.kind==='CIRCLE'),'无法唯一确认中桩零偏距。');
      const p=c.world(m,center.points[0]);
      requireThat(p&&Math.abs(p[0])<=gridM,'中桩与零偏距不一致。');
      const r=s.road;
      requireThat(label(r?.name)&&Number.isSafeInteger(r.index)&&r.index>=0&&
        [r.station,r.east,r.north].every(Number.isFinite),
        '无法从清单和图签确认路线、原始桩号、断面序号及中桩坐标。可查看和量距，请用完整清单比图。');
      requireThat(Math.abs(r.east-eastNorth[0])<=.00050001&&Math.abs(r.north-eastNorth[1])<=.00050001,
        '清单中桩坐标与图面读数不一致。');
      return {basis:JSON.stringify([station,eastNorth])};
    }
    throw new Error('此图号没有可核对的主图坐标约定。');
  }

  // Linear-time minimum rotation, even if the same vertex occurs many times.
  function canonical(sequence,closed){
    if(!closed)return sequence.join(';');
    const n=sequence.length;
    let a=0,b=1,k=0;
    while(a<n&&b<n&&k<n){
      const x=sequence[(a+k)%n],y=sequence[(b+k)%n];
      if(x===y){k++;continue;}
      if(x>y){a+=k+1;if(a===b)a++;}
      else {b+=k+1;if(b===a)b++;}
      k=0;
    }
    const start=Math.min(a,b);
    return sequence.slice(start).concat(sequence.slice(0,start)).join(';');
  }
  function grid(x){
    // Fixed component grid, not a radial proximity test. Coordinates outside
    // this range cannot reliably resolve this grid in a floating point number.
    requireThat(Number.isFinite(x)&&Math.abs(x)<=1e9,'模型坐标超出可比较的精度范围。');
    return Math.round(x*1e6);
  }
  function key(model,path){
    const vertices=[];
    for(const p of path.points){
      const xy=c.world(model,p);
      requireThat(xy,'图线存在主图范围外的顶点。');
      const v=grid(xy[0])+','+grid(xy[1]);
      if(vertices.at(-1)!==v)vertices.push(v);
    }
    if(path.closed&&vertices.length>1&&vertices[0]===vertices.at(-1))vertices.pop();
    requireThat(vertices.length>=2,'图线过短，无法在当前坐标精度下比较。');
    const forward=canonical(vertices,path.closed),reverse=canonical(vertices.reverse(),path.closed);
    return path.layer+'|'+(path.closed?'C':'O')+'|'+(forward<reverse?forward:reverse);
  }
  function compareSheets(before,after){
    const empty={ok:false,reason:'',beforeOnly:[],afterOnly:[],pairs:[],beforeCount:0,afterCount:0,gridM};
    try{
      requireThat(label(before?.project)&&before.project===after?.project,'请选择同一项目的图纸。');
      requireThat(label(before.code)&&before.code===after.code,'两张图纸的图号不一致。');
      requireThat(label(before.title)&&before.title===after.title,cross.test(before.code)?'横断面桩号或图名不一致。':'两张图纸的图名不一致。');
      validate(before);validate(after);
      const leftFields=coordinates(before.model),rightFields=coordinates(after.model);
      const a=reference(before,leftFields),b=reference(after,rightFields);
      if(before.code==='RD-01'||cross.test(before.code)){
        const l=before.road,r=after.road;
        requireThat(l.name===r.name,'路线名称不一致，请选择同一路线的两次出图。');
        // A revision may change the design height and file digest. A matching
        // three-decimal station or coordinate on the printed sheet is not unique.
        if(cross.test(before.code)){
          requireThat(l.station===r.station,'原始桩号不同（'+l.station+' m 和 '+r.station+' m），不能叠图。');
          requireThat(l.index===r.index,'断面序号不同，无法确认是同一断面。');
          requireThat(l.east===r.east&&l.north===r.north,'原始中桩东、北坐标不同，不能叠图。');
        }
      }
      requireThat(a.airway===b.airway,'重点巷段编号不一致。');
      for(const k of new Set([...leftFields.keys(),...rightFields.keys()]))
        requireThat(leftFields.get(k)===rightFields.get(k),'两张图纸的「'+k+'」声明不一致或有一张缺少声明。');
      requireThat(a.basis===b.basis,cross.test(before.code)?'桩号、中桩坐标或坐标基准不一致。':
        before.code==='UG-03'?'断面 U、V 轴方向不一致。':'平面坐标基准不一致。');
      const left=meters.paths(before.model),right=meters.paths(after.model);
      requireThat(left.length&&right.length,'主图缺少可复核的二维图线。');
      // A queue per geometry preserves duplicate counts without repeated shifts.
      const queues=new Map();
      for(const item of right){
        const k=key(after.model,item);
        if(!queues.has(k))queues.set(k,{indices:[],next:0});
        queues.get(k).indices.push(item.index);
      }
      const beforeOnly=[],afterOnly=[],pairs=[],used=new Set();
      for(const item of left){
        const q=queues.get(key(before.model,item));
        if(!q||q.next===q.indices.length){beforeOnly.push(item.index);continue;}
        const index=q.indices[q.next++];
        pairs.push([item.index,index]);used.add(index);
      }
      for(const item of right)if(!used.has(item.index))afterOnly.push(item.index);
      return {ok:true,reason:'',beforeOnly,afterOnly,pairs,beforeCount:left.length,afterCount:right.length,gridM};
    }catch(e){
      return {...empty,reason:/[\u3400-\u9fff]/.test(e?.message)?e.message:'无法确认图纸坐标与图线数据。'};
    }
  }
  return {compareSheets};
};
