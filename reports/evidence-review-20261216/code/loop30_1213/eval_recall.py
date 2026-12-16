from pathlib import Path
import json
b=Path(__file__).resolve().parent/'B'
out=b.parent/'recall_ab1214'
def rd(p):return json.loads(p.read_text('utf8'))
groups={'B02-0':[[50],[69],[71]],'B04-3':[[4],[21,51]],'B06-1':[[74],[76],[78]],'B10-2':[[156],[24],[50]],'B14-3':[[232],[240]],'B18-3':[[209,210]],'B21-0':[[250],[254],[256],[260]],'B21-1':[[336,338,340,366],[342,344],[346],[348,350],[352],[312,314,316]],'B21-3':[[282],[284],[286]],'B29-0':[[203,205],[251]]}
tests=['A','B','merged','mix','anchored']
counts={k:[] for k in tests}
details=[]
for r in rd(out/'results.json'):
    key=r['key']
    if key not in groups:continue
    ch=rd(b/key[:3]/'chunks.json')
    def valid(i,g):
        x=ch[i]
        if x[1] not in g:return False
        if key=='B18-3':return '至5μg/min' in x[3] and '回调至3μg/min' in x[3]
        return True
    def score(ids):return [next((j for j,i in enumerate(ids,1) if valid(i,g)),999) for g in groups[key]]
    d={k:score(r[k]) for k in tests}
    for k in tests:counts[k].append(max(d[k]))
    d.update(key=key,per2=score(r['C2']),equal=score(r['B'][:len(r['C2'])]),size=len(r['C2']))
    print(key,*[max(d[k]) for k in tests],d['size'],d['per2'],d['equal'])
    details.append(d)
for k in tests:print(k,[sum(z<=n for z in counts[k]) for n in [2,5,10]])
(out/'scores.json').write_text(json.dumps(details,ensure_ascii=False,indent=1),'utf8')
