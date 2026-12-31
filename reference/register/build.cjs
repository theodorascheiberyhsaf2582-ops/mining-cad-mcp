'use strict'

// Deterministic one-file offline reader. Node 20+ and no packages.
const fs=require('node:fs')
const path=require('node:path')
const {createHash}=require('node:crypto')

const source=name=>fs.readFileSync(path.join(__dirname,name),'utf8').replace(/\r\n?/g,'\n')
const hash=s=>createHash('sha256').update(s).digest('base64')
function make() {
  const basis=JSON.parse(source('basis.json'))
  for(const ref of Object.values(basis.sources)) {
    const url=new URL(ref.url)
    if(!['https://www.chinamine-safety.gov.cn','https://hbba.sacinfo.org.cn'].includes(url.origin)||
        url.username||url.password) throw Error('未知的依据链接')
  }
  const data=JSON.stringify(basis).replace(/</g,'\\u003c')
  const script=source('model.cjs')+'\n'+source('panel.js')+'\nstart(createRegister('+data+'))\n'
  const style=source('layout.css')
  if(/<\/script/i.test(script)||/<\/style/i.test(style)) throw Error('模板存在结束标签冲突')
  return source('template.html')
    .replace('STYLE_HASH',()=>hash(style)).replace('SCRIPT_HASH',()=>hash(script))
    .replace('REG_STYLE',()=>style).replace('REG_SCRIPT',()=>script)
}
if(require.main===module) {
  const out=process.argv[2]
  if(!out||process.argv.length!==3||!out.toLowerCase().endsWith('.html')) throw Error('请指定新的 HTML 输出路径')
  fs.writeFileSync(out,make(),{encoding:'utf8',flag:'wx'})
}
module.exports=make
