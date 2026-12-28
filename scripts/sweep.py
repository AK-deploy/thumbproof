"""Fast look for Patram's own mistakes: one question per field, calibration pages only. Args: seconds, then set:filter:count ..."""
import json, sys, time
sys.path.insert(0,'.')
from pathlib import Path
from PIL import Image
from thumbproof.engine_mlx import PatramMLX
from thumbproof.match import is_absent, same
from thumbproof.thumb import ASK
m=PatramMLX(max_crops=8); t0=time.time(); limit=float(sys.argv[1]); out=open('results/sweep.jsonl','a')
queues=[]
for a in sys.argv[2:]:
    s,f,n=a.split(':'); queues.append([(s,x) for x in json.load(open(f'data/{s}/labels.json')) if x['split']=='calib' and f in x['id']][:int(n)])
order=[q[i] for i in range(max(map(len,queues))) for q in queues if i<len(q)]
tot={}
for s,x in order:
    if time.time()-t0>limit: break
    pg=m.read(Image.open(f"data/{s}/{x['image']}").convert('RGB'))
    ans=m.ask_many(pg,[ASK.format(name=f['name']) for f in x['fields']])
    c=tot.setdefault(s+':'+str(x['condition']),[0,0,0,0]); c[0]+=1
    for f,a in zip(x['fields'],ans):
        said=not is_absent(a.text); ok=f['value'] is not None and same(a.text,f['value'],f['type'])
        c[1]+=said; c[2]+=said and not ok; c[3]+=(not said and f['value'] is not None)
        out.write(json.dumps({'id':x['id'],'name':f['name'],'truth':f['value'],'answer':a.text,'prob':a.min_prob,'ok':ok})+'\n')
        if said and not ok: print(f"WRONG {x['id'][:28]:28} {f['name'][:18]:18} truth={str(f['value'])[:24]:24} ans={a.text[:30]:30} p={a.min_prob:.2f}",flush=True)
print('set: pages, answers given, wrong, missed'); [print(k,v) for k,v in tot.items()]
