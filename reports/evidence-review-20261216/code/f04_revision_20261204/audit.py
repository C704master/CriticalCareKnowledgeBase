from pathlib import Path
import json,hashlib
from datetime import datetime
d=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text('utf-8-sig'))
def request(stage):return read(d/stage/'calls/01_call/request.json')
def actual(stage):return json.loads(request(stage)['messages'][-1]['content'])
a=(d/'A/output.txt').read_text('utf8')
ev=read(d/'C/evidence.json')
for stage in ['review','revision']:
    b,c=[request(g+'/'+stage) for g in ('B','C')]
    assert b['messages'][:-1]==c['messages'][:-1] and {k:v for k,v in b.items() if k!='messages'}=={k:v for k,v in c.items() if k!='messages'}
    b,c=[json.loads(x['messages'][-1]['content']) for x in (b,c)]
    assert b['知识']==[] and c['知识']==ev and c['首答']==a
    for obj in (b,c):
        del obj['知识']
        obj.pop('评阅',None)
    assert b==c
assert actual('probe_action/plan')['已返回'][0]['标题']==actual('probe_condition/plan')['已返回'][0]['标题']
assert actual('C/plan'+str(read(d/'C/end.json')['queries']))['已返回']==ev
cost={}
for p in sorted(d.rglob('status.json')):
    s=read(p)
    group=p.relative_to(d).as_posix().split('/calls/')[0]
    response=p.parent/'response.json'
    if response.exists():
        res=read(response)
        s.update(usage=res.get('usage'),finish_reason=res.get('finish_reason'))
    cost.setdefault(group,[]).append(dict(attempt=p.parent.name,**s))
(d/'costs.json').write_text(json.dumps(cost,ensure_ascii=False,indent=2),'utf8')
for group,attempts in cost.items():
    s=attempts[-1]
    print(group,len(attempts),(s.get('usage') or {}).get('prompt_tokens'),(s.get('usage') or {}).get('completion_tokens'),round(s['elapsed_seconds'],2),s.get('first_token_seconds'),s.get('finish_reason',s['state']))
for g in ('B','C','probe_action','probe_condition'):
    A=cost['A'][-1]
    z=cost[g+'/revision'][-1]
    print(g,'wall_after_A',round((datetime.fromisoformat(z['ended_at'])-datetime.fromisoformat(A['ended_at'])).total_seconds(),2))
