import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';

const src = readFileSync(new URL('../skills/mining-cad/scripts/desk.js', import.meta.url),'utf8');
const begin = src.indexOf('const child=!snapshot');
const end = src.indexOf('let hostContext=', begin);
assert.ok(begin >= 0 && end > begin);
const decide = new vm.Script(src.slice(begin, end) +
  "native?'desktop':side?'panel':child?'app':'offline'");
function environment({href='http://127.0.0.1:53100/', frame=false, snapshot=null,
  webview=true, panel={connect(){},call(){}}}={}){
  const window = {chrome:webview?{webview:{}}:{},MiningPanel:panel};
  return decide.runInNewContext({window,parent:frame?{}:window,snapshot,location:new URL(href)});
}
test('local authenticated panel works in a WebView2 shell and standalone browsers',()=>{
  assert.equal(environment(),'panel');
  assert.equal(environment({webview:false}),'panel');
});
test('the desktop channel is reserved for the top-level NavigateToString document',()=>{
  assert.equal(environment({href:'about:blank',panel:null}),'desktop');
  assert.equal(environment({href:'about:blank',webview:false}),'offline');
  for(const href of ['file:///C:/lesson.html','http://localhost:53100/','http://example.com/','https://127.0.0.1/']){
    assert.equal(environment({href}),'offline');
  }
  assert.equal(environment({panel:null}),'offline');
  assert.equal(environment({panel:{call(){}}}),'offline');
});
test('an MCP iframe always uses the app channel, even if its host exposes both interfaces',()=>{
  assert.equal(environment({frame:true}),'app');
  assert.equal(environment({href:'about:blank',frame:true}),'app');
});
test('read-only exports do not enable any application transport',()=>{
  for(const frame of [true,false])for(const href of ['about:blank','http://127.0.0.1:53100/']){
    assert.equal(environment({href,frame,snapshot:{example:true}}),'offline');
  }
});
