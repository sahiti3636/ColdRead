"""What would each score be if the 9 boundaries the manifests call undeterminable were scored? In memory only: no manifest,
result file or scorer is changed. Usage: determinability_whatif.py  (Linux only, after determinability_check.py)
"""

import json,tempfile,copy 
from pathlib import Path
import coldread
from coldread.generate import generate_all
from coldread.recombine import generate_set,layout_f1,training_layouts
from coldread.pilot import grammar_of
from coldread.score import score_grammar
R=Path(__file__).resolve().parent.parent/'results'; root=Path(tempfile.mkdtemp())
generate_all(root/'frozen'); generate_all(root/'varied',coldread.VARIED_SEED,4,'var',True)
generate_set(root/'part1','part1',coldread.RECOMBINATION_SEEDS['part1'],coldread.RECOMBINATION_DRAWS)
chk=json.load(open(R/'determinability_check.json'))
bad={}
for b in chk['undeterminable_boundaries']: bad.setdefault(b['format'],[]).append((b['left'],b['right']))
where={'fmt':'frozen','var':'varied'}
def load(f):
    d=root/where.get(f[:3],'part1')/f; return d,json.loads((d/'manifest.json').read_text()),{p.stem:p for p in sorted((d/'samples').iterdir())}
def split(m):
    m=copy.deepcopy(m); F={f['id']:f for f in m['fields']}
    for s,spans in m['canonical_spans'].items():
        out=[]
        for x in spans:
            if len(x['fields'])==1: out.append(x); continue
            o=x['offset']
            for fid in x['fields']:
                n=next(l for a,l in F[fid]['spans'][s] if a==o)
                out.append(dict(offset=o,length=n,fields=[fid],is_giveaway=F[fid]['is_giveaway'],internally_ambiguous=F[fid]['is_free_integer'] and n>1)); o+=n
        m['canonical_spans'][s]=out
    return m
runs={'LoRA frozen':'kaggle_v10/lora_frozen_runs.jsonl','LoRA varied':'kaggle_v10/lora_varied_runs.jsonl','LoRA part1':'kaggle_recombination_v1/recombination_part1_runs.jsonl'}
def f1(ksy,m,p): return score_grammar(ksy,m,p)['scores']['earned']['f1']
for name,p in runs.items():
    rs=[r for r in map(json.loads,open(R/p)) if r['attempt']==1]; d=0
    for r in rs:
        if r['format'] in bad:
            _,m,q=load(r['format']); k=grammar_of(r['text'],r['prompt']); a,b=f1(k,m,q),f1(k,split(m),q); d+=b-a; print('  ',name,r['format'],round(a,3),'->',round(b,3), 'recorded',round(r['scores']['earned']['f1'],3))
    base=sum(r['scores']['earned']['f1'] for r in rs)/len(rs); print(name,round(base,4),'->',round(base+d/len(rs),4))
D=json.load(open(R/'differ_results.json'))['sets']
for s,v in D.items():
    d=0
    for r in v['rows']:
        if r['format'] in bad:
            _,m,q=load(r['format']); a,b=f1(r['ksy'],m,q),f1(r['ksy'],split(m),q); d+=b-a; print('  differ',r['format'],round(a,3),'->',round(b,3))
    print('differ',s,round(v['earned_f1'],4),'->',round(v['earned_f1']+d/len(v['rows']),4))
for file,f in (('fixed_answer_floor.json','fmt_0004'),('fixed_answer_floor_varied.json','var_0001')):
    _,m,q=load(f); A=json.load(open(R/file))['answers']; mg=', '.join(f'0x{b:02x}' for b in q['sample_00'].read_bytes()[:4])
    new=[]
    for a in A:
        k=a['ksy'].replace('MAGIC',f'[{mg}]').replace('endian: le',f"endian: {m['endian']}")
        new.append(a['by_idiom']['fixed_header']+(f1(k,split(m),q)-f1(k,m,q))/4)
    ids=A[0]['by_idiom']
    old=sum(max(a['by_idiom'][i] for a in A) for i in ids)/5
    print(file,'ceiling',round(old,4),'->',round(old+(max(new)-max(a['by_idiom']['fixed_header'] for a in A))/5,4))
info={r['format']:r for r in json.load(open(R/'recombination_formats.json'))['formats']}
generate_all(root/'train',coldread.TRAIN_SEED,coldread.TRAIN_PER_IDIOM,coldread.TRAIN_PREFIX); L=training_layouts(root/'train')
for f in bad:
    if f[:3]=='new':
        _,m,q=load(f); data=[p.read_bytes() for p in q.values()]
        c=[max(layout_f1(l,data,m['endian'],[s for _,s in sorted(x['canonical_spans'].items())]) for l in L) for x in (m,split(m))]
        print('ceiling',f,round(info[f]['ceiling'],3),[round(x,3) for x in c])
