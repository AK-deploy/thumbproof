"""Copy chosen pages and Patram's recorded answers into web/. Args: results file, then page ids."""
import json, shutil, sys
from pathlib import Path
sys.path.insert(0,'.')
from thumbproof.match import is_absent
src=Path(sys.argv[1]); rows={json.loads(l)['id']:json.loads(l) for l in src.open()}
labels={m['id']:m for m in json.load(open(f'data/{src.stem}/labels.json'))}
ALT={'electricity':'Electricity bill','school_fee':'School fee receipt','marksheet':'Mark sheet','invoice':'Tax invoice','ration':'Ration shop receipt'}
def state(r):   # provisional until eval/policy.json is frozen on the calibration pages
    if is_absent(r['answer']): return 'blank'
    return 'stamped' if r['thumb']=='lifted' and r['printed'] and r['reread_same'] else 'check'
out=[]
for i in sys.argv[2:]:
    d,m=rows[i],labels[i]; shutil.copy(f'data/{src.stem}/{m["image"]}',f'web/pages/{i}.jpg')
    out.append({'id':i,'image':f'pages/{i}.jpg','alt':ALT[m['kind']],'condition':m['condition'],'w':1240,'h':1500,
        'fields':[{'name':r['name'],'answer':r['answer'],'covered':r['covered'],'thumb':r['thumb'],'box':r['boxes'][0] if r['boxes'] else None,
                   'at':f['box'],'state':state(r),'truth':r['truth']} for r,f in zip(d['fields'],m['fields'])]})
Path('web/pages.json').write_text(json.dumps(out)); print(len(out),'pages')
