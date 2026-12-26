"""Lossless GLB packing for the Windows NavigateToString size limit.

Only the teaching scene is packed. Viewer logic stays in the normal skill source tree.
No executable strings or user workspaces are loaded from a model.
"""
import argparse, base64, gzip, struct, json, hashlib
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bundle

# Each view is tightly packed and contains one accessor without interleaving.
TYPES = [(5126,12),(5123,1),(5125,4)]


def lanes(block, stride, inverse=False):
    n=len(block)
    assert n%stride==0
    if not inverse:return b''.join(block[i::stride] for i in range(stride))
    data=bytearray(n)
    for i in range(stride):
        data[i::stride]=block[i*(n//stride):(i+1)*(n//stride)]
    return bytes(data)


def pack(glb):
    u=lambda p:struct.unpack_from("<I",glb,p)[0]
    base=28+u(12)
    hdr=json.loads(glb[20:base-8])
    one=hdr["accessors"];buffers=hdr["bufferViews"]
    assert len(one)==len(buffers) and len(glb)==u(8) and u(base-8)+base==len(glb)
    assert all(a["bufferView"]==i and not a.get("byteOffset") and not buffers[i].get("byteStride") for i,a in enumerate(one))
    output=bytearray(glb[:base])
    restored=bytearray(len(glb))
    restored[:base]=output
    for tag,step in TYPES:
        spans=[(base+b["byteOffset"],b["byteLength"]) for a,b in zip(one,buffers) if a["componentType"]==tag]
        raw=b''.join(glb[p:p+n] for p,n in spans)
        folded=lanes(raw,step)
        data=lanes(folded,step,True)
        assert data==raw
        offset=0
        for p,n in spans:
            restored[p:p+n]=data[offset:offset+n]
            offset+=n
        output.extend(folded)
    assert bytes(restored)==glb and len(output)==len(glb)
    compact=gzip.compress(bytes(output),compresslevel=9,mtime=0)
    assert gzip.decompress(compact)==output
    return dict(sha256=hashlib.sha256(glb).hexdigest(),length=len(glb),blocks=TYPES,
                glb=base64.b64encode(compact).decode("ascii"))


def write(out,target):
    info=bundle.stats(out,target.resolve().parents[3] if target.parent.name=="yunxiu" else None)
    data=pack((out/'设计文件/云岫铜矿.glb').read_bytes())
    data["info"]=info
    text=bundle.encode(data)
    assert len(text.encode('utf-8'))<890000
    target.write_bytes((text+'\n').encode('utf-8'))
    print("Embedded",target.name,len(text.encode('utf8')),data["sha256"])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("out",type=Path)
    parser.add_argument("--target",type=Path,default=bundle.ui/'scene.json')
    a=parser.parse_args()
    write(a.out,a.target)
