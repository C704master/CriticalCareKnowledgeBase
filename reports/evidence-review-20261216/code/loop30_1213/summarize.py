from pathlib import Path
from collections import Counter
import json,re,statistics,hashlib
root=Path(__file__).resolve().parent
b=root/'B'
def rd(p):return json.loads(p.read_text('utf8'))
def save(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=False),'utf8')
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
template=rd(root.parent/'五例长答盲核_20261213/gapV3标签末位/V3冻结清单_20261213.json')['request_template']
cases=[]
for c in sorted(b.glob('B??')):
 f=rd(c/'input.json')
 assert not f['suspects']
 trace=rd(c/'trace.json')
 t=f['cutoff']
 src=rd(c/'source.json')
 assert t==src['row']['t'] and src['ss'][0]['summary_through_date']==t[:10]
 neg=next((x for x in trace if x['status']=='future' and x['source'] not in f['patient']),None)
 if not neg:neg=next((x for x in trace if x['status']=='unknown' and x['source'] not in f['patient'] and len(x['source'])>8),None)
 anchor=next((x for x in trace if x['status']=='keep' and x.get('display',x['source']) in f['patient']),None)
 if not anchor:
    anchor=next((l[:50] for l in f['patient'].splitlines() if len(l)>20 and not l.startswith('【') and l[:50] in json.dumps(src,ensure_ascii=False)),None)
 stat=dict(tag=c.name,cutoff=t,prior=src['row']['in_prior'],input_hash=digest(c/'input.json'),keep=anchor,exclude=neg,omitted=f['omitted'])
 cases.append(stat)
 requests=list(c.glob('*/calls/*/request.json'))
 responses=[rd(p) for p in c.glob('*/calls/*/*/response.json')]
 stat.update(calls=len(requests),finish=dict(Counter(r['finish_reason'] for r in responses)),input_tokens=sum((x.get('usage') or {}).get('prompt_tokens',0) for x in responses),output_tokens=sum((x.get('usage') or {}).get('completion_tokens',0) for x in responses))
 for p in requests:
    req=rd(p)
    if p.parent.name=='01_first':assert req['messages']==[dict(role='user',content=f['user'])],c.name
    if p.parent.name.startswith('01_v3_'):
        assert dict(req,messages=req['messages'][:1])==template,c.name
 if not (c/'results.json').exists():continue
 rows=rd(c/'results.json')
 ans=(c/'first/answer.txt').read_text('utf8')
 final=(c/'final.txt').read_text('utf8')
 copy=ans
 for x in sorted(rows,key=lambda x:ans.index(x['q']),reverse=True):
    pos=ans.index(x['q'])
    if 'patch' in x:copy=copy[:pos]+x['patch']+copy[pos+len(x['q']):]
 assert copy==final
 stat.update(done=True,n=len(rows),judgments=[x['judge']['label'] for x in rows],calls_to_search=sum(len(x['history'])-1 for x in rows),edited=sum('patch' in x for x in rows),controls=[x['i'] for x in rows if 'patch' not in x],first_hash=digest(c/'first/answer.txt'),final_hash=digest(c/'final.txt'))
save(root/'checks.json',cases)
print('done',sum(bool(x.get('done')) for x in cases),'missing anchors',[(x['tag'],bool(x['keep']),bool(x['exclude'])) for x in cases if not x['keep'] or not x['exclude']])
print(Counter(j for x in cases for j in x.get('judgments',[])))
print({k:sum(x.get(k,0) for x in cases) for k in ('calls','input_tokens','output_tokens','calls_to_search','edited')})
