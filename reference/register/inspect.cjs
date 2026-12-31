'use strict'

const {blank,decode,summary}=require('./model.cjs')(require('./basis.json'))
const mode=process.argv.slice(2)

async function main() {
  if(mode.length===1 && mode[0]==='--blank') return blank()
  if(mode.length!==1 || mode[0]!=='--brief' || process.stdin.isTTY) {
    throw Error('用 --blank 创建空清单，或 --brief 通过标准输入读取完整 JSON')
  }
  const chunks=[]
  let length=0
  for await(const chunk of process.stdin) {
    length+=chunk.length
    if(length>65536) throw Error('清单超过 64 KiB')
    chunks.push(chunk)
  }
  let source
  try { source=new TextDecoder('utf-8',{fatal:true}).decode(Buffer.concat(chunks)) }
  catch { throw Error('请提供 UTF-8 JSON') }
  return summary(decode(source))
}
main().then(data=>process.stdout.write(JSON.stringify(data,null,2)+'\n'))
  .catch(e=>{console.error(e.message);process.exitCode=1})
