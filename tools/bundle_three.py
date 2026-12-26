"""Bundle the two pinned Three.js distribution modules locally for offline MCP Apps / WebView2."""
from pathlib import Path
import hashlib,re,sys,tarfile
SHA='ad66d724565ee29a2467277fa84daa5ed0211d6b8d446e9ef29f6bae0cd14144'
out=Path(__file__).resolve().parents[1]/"skills/mining-cad/scripts/vendor"
tar=Path(sys.argv[1])
if hashlib.sha256(tar.read_bytes()).hexdigest()!=SHA:raise ValueError("Use the original three-0.180.0.tgz distribution")
out.mkdir(exist_ok=True)
with tarfile.open(tar) as src:
    core,web,lic=[src.extractfile("package/"+n).read().decode('utf8') for n in ['build/three.core.min.js','build/three.module.min.js','LICENSE']]
def mapping(text,imports=False):
    fields=[]
    for pair in text.split(','):
        names=pair.split(' as ')
        assert 1<=len(names)<=2 and all(re.fullmatch(r'[\w$]+',name) for name in names)
        fields.append(':'.join(names if imports else names[::-1]) if len(names)>1 else names[0])
    return ','.join(fields)
def split(src):
    i=src.rindex('export{')
    assert src.rstrip().endswith('};')
    return src[:i],mapping(src[i+7:].rstrip()[:-2])
c,ce=split(core)
w,we=split(web)
imp=re.search(r'import\{([^{}]+)\}from"\./three\.core\.min\.js";export\{[^{}]+\}from"\./three\.core\.min\.js";',w)
w=w[:imp.start()]+'const {'+mapping(imp[1],True)+'}=__threeCore;'+w[imp.end():]
bundle='/* Three.js 0.180.0, MIT. See THREE-LICENSE.txt */\nwindow.THREE=(()=>{"use strict";const __threeCore=(()=>{'+c+';return {'+ce+'};})();return ((__threeCore)=>{'+w+';return Object.assign({},__threeCore,{'+we+'})})(__threeCore);})();\n'
assert '</script' not in bundle.lower()
(out/'three.min.js').write_text(bundle,encoding='utf8',newline='\n')
(out/'THREE-LICENSE.txt').write_text(lic,encoding='utf8',newline='\n')
print(len(bundle),hashlib.sha256((out/'three.min.js').read_bytes()).hexdigest())
