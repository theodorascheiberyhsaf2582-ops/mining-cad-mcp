'use strict'

const app=require('./model.cjs')(require('./basis.json'))

function example() {
  const s=app.blank()
  s.active='underground'
  const u=s.underground
  u.stage='build'
  u.sheets.U02.receipt='missing'
  Object.assign(u.sheets.U04,{receipt:'partial',ref:'虚构教学 · 局部风网样稿',updated:'2026-11-05'})
  Object.assign(u.ventilation.items,{V01:'checked',V02:'issue',V03:'checked'})
  Object.assign(u.sheets.U06.parts,{U06P1:'collected',U06P2:'missing',U06P3:'collected'})
  u.sheets.U07.receipt='collected'
  u.marks.M01={status:'checked',evidence:'教学示例 · 虚构巷道标注'}
  return s
}

if(require.main===module) {
  const flags=process.argv.slice(2)
  if(flags.length!==1||!['--brief','--form'].includes(flags[0])) throw Error('使用 --brief 获取虚构摘要，或 --form 获取教学清单')
  const value=flags[0]==='--form'?example():app.summary(example())
  process.stdout.write(JSON.stringify(value,null,2)+'\n')
}
module.exports=example
