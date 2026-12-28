"""Do batched answers equal one-at-a-time answers? Where does the time go?"""
import json, sys, time
sys.path.insert(0,'.')
from PIL import Image
from thumbproof.engine_mlx import PatramMLX
from thumbproof.thumb import ASK, Boxes
m=PatramMLX(max_crops=8); meta=[x for x in json.load(open('data/stress/labels.json')) if x['id'].startswith('invoice') and x['condition']=='blur'][0]
im=Image.open('data/stress/'+meta['image']); pg=m.read(im); print('first read',round(pg.seconds,2),flush=True)
t=time.time(); b=m.processor(text='<|image|>',images=[im],return_tensors='pt'); print('processor',round(time.time()-t,2),flush=True)
qs=[ASK.format(name=f['name']) for f in meta['fields']]
t=time.time(); one=[m.ask(pg,q) for q in qs]; print('one by one',round(time.time()-t,1),flush=True)
t=time.time(); many=m.ask_many(pg,qs); print('batched',round(time.time()-t,1),flush=True)
print('same text',sum(a.text==b.text for a,b in zip(one,many)),'of',len(qs),'| max prob gap',round(max(abs(a.min_prob-b.min_prob) for a,b in zip(one,many)),3))
t=time.time(); Boxes()(im); print('box finder',round(time.time()-t,1))
