"""Print each wrong or suspicious answer with its signals. Args: results file, [all]."""
import json, sys
R=[json.loads(l) for l in open(sys.argv[1])]; n=k=0
for d in R:
    print(f"## {d['id']} read {d['read_s']}s page {d['seconds']}s")
    for r in d['fields']:
        absent=r['truth'] is None; said=r['label']>0 or r['thumb']!='none'
        bad = said and not r['correct']; n+=said; k+=bad
        if bad or len(sys.argv)>2 or (r['correct'] and (r['thumb']!='lifted' or r['label']<.5 or not r['reread_same'])):
            print(f"  {'WRONG' if bad else 'ok   ' if said else 'blank'} {r['name'][:20]:20} truth={str(r['truth'])[:14]:14} ans={r['answer'][:18]:18} p={r['prob']:.2f} thumb={r['thumb']:6} cov={r['covered'][:12]:12} {'printed' if r['printed'] else 'NOTPRNT'} label={r['label']:.2f} close={r['reread'][:14]:14}{'=' if r['reread_same'] else '!'} plain={r['plain'][:22]!r}")
print(n,'answers given,',k,'wrong')
