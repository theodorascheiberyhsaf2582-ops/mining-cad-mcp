"""Read saved Ventsim DESIGN airways, export their saved results, or launch a native static scenario."""
import argparse
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import uuid

COLUMNS = ['Unique No','Branch Name','Entry Node','Exit Node','X1','Y1','Z1','X2','Y2','Z2',
           'Length','Width','Height','Area','Quantity','Resistance Total','Pressure Branch',
           'Pressure Fan','Calc NVP Pressure','Dry Massflow','Fan Power']
REQUIRED = ('Unique No','Branch Name','Quantity','Length')


def read_model(path):
    # Stream the MAIN table; adjacent tables can contain unrelated project metadata.
    source = path.open('rb')
    with source:
        compressed = source.read(2) == b'\x1f\x8b'
        source.seek(0)
        with gzip.GzipFile(fileobj=source) if compressed else source as unpacked:
            def lines():
                for line in unpacked:
                    yield line.rstrip(b'\r\n').decode('utf-8-sig')
            stream = lines()
            info = next(stream,'').split('\t')
            for line in stream:
                if line.startswith('MAIN\t'):
                    fields = line.split('\t')
                    break
            else:
                raise ValueError('VSM has no tab-separated MAIN table in this encoding.')
            for field in REQUIRED:
                if fields.count(field)!=1:
                    raise ValueError(f'Missing or ambiguous MAIN field: {field}')
            indexes = {name:fields.index(name) for name in COLUMNS if name in fields}
            rows = []
            identifiers = set()
            for line in stream:
                if line=='END\tMAIN':
                    break
                row = line.split('\t')
                if len(row)<=max(indexes.values()):
                    raise ValueError('Truncated MAIN data row')
                values = {key:row[index] for key,index in indexes.items()}
                identity = values['Unique No']
                if not identity or identity in identifiers:
                    raise ValueError('Missing or duplicate airway identity')
                identifiers.add(identity)
                rows.append(values)
            else:
                raise ValueError('Missing END MAIN marker')
    return {'format':info[0], 'title':info[1] if len(info)>1 else '', 'compressed':compressed}, list(indexes), rows


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def copy_input(src, dst):
    with src.open('rb') as source, dst.open('xb') as output:
        shutil.copyfileobj(source,output)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='action',required=True)
    for name in ['inspect','report','static']:
        cmd=sub.add_parser(name)
        cmd.add_argument('model',type=Path)
        if name=='inspect':
            cmd.add_argument('--airway',help='Exact Unique No to display')
        elif name=='report':
            cmd.add_argument('out',type=Path,help='New UTF-8 CSV of saved results')
        else:
            cmd.add_argument('--exe',type=Path,required=True)
            cmd.add_argument('--input',type=Path,required=True)
            cmd.add_argument('--work',type=Path,required=True,help='New output directory')
            cmd.add_argument('--timeout',type=int,default=90)
            cmd.add_argument('--result-ext',choices=['csv','txt','xlsx'],default='csv')
    a=p.parse_args()
    src=a.model.resolve(strict=True)
    if src.suffix.lower()!='.vsm':
        raise ValueError('Expected a .vsm model')
    if a.action=='static':
        from native_desktop import run_private
        exe=a.exe.resolve(strict=True)
        if exe.name.casefold()!='vventsim.exe' or a.timeout<=0:
            raise ValueError('Expected VVentsim.exe and a positive timeout')
        script=a.input.resolve(strict=True)
        if script.suffix.lower() not in ['.csv','.txt','.xlsx']:
            raise ValueError('Expected .csv, .txt or .xlsx input')
        directory=a.work.resolve()
        directory.mkdir(parents=True,exist_ok=False)
        model=directory/'model.vsm'
        copy_input(src,model)
        input_copy=directory/('input'+script.suffix.lower())
        copy_input(script,input_copy)
        result=directory/('results.'+a.result_ext)
        state=run_private(exe,[str(model),'/staticin',str(input_copy),'/staticout',str(result)],directory,a.timeout)
        state.update(source=str(src),source_sha256=sha256(src),result=str(result))
        state['nonempty_output']=result.is_file() and result.stat().st_size>0
        if state['nonempty_output']:
            state['result_sha256']=sha256(result)
        (directory/'run.json').write_text(json.dumps(state,indent=2,ensure_ascii=False),encoding='utf-8')
        print(json.dumps(state,ensure_ascii=False))
        return 0 if state['nonempty_output'] and state.get('exit_code')==0 else 2
    info,fields,rows=read_model(src)
    info.update(source=str(src),sha256=sha256(src),airways=len(rows),fields=fields,result_type='saved model state')
    if a.action=='report':
        out=a.out.resolve()
        out.parent.mkdir(exist_ok=True,parents=True)
        # Publish an entire completed file without replacing an existing report.
        with tempfile.NamedTemporaryFile(dir=out.parent,delete=False,mode='w',newline='',encoding='utf-8-sig') as f:
            tmp=Path(f.name)
            try:
                writer=csv.DictWriter(f,fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
                f.close()
                os.rename(tmp,out) if os.name == "nt" else os.link(tmp,out)
            finally:
                f.close()
                tmp.unlink(missing_ok=True)
        info.update(output=str(out),output_sha256=sha256(out))
    elif a.airway:
        info['airway']=next((row for row in rows if row['Unique No']==a.airway),None)
        if info['airway'] is None:
            raise ValueError('Airway Unique No not found')
    print(json.dumps(info,ensure_ascii=False,indent=2))
    return 0


if __name__=='__main__':
    try:
        sys.exit(main())
    except (OSError,ValueError,UnicodeError) as exc:
        sys.exit(str(exc))

