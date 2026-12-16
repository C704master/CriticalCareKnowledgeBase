from pathlib import Path
import asyncio,json,sys
D=Path(__file__).resolve().parent;raw=D.parent;r=raw.parent;p=raw/'answer_form_classified_v1/pilot_three'
sys.path[:0]=[str(r/'kb_revision_review'),str(raw/'formal30'),str(p/'split_f26')]
import route_revision as rr
from batch_transport import read
q=read(next((D/'r2/challenge/F26_rev/calls').glob('*/request.json')));m=q['messages'];b=json.loads(m[-1]['content'])
b['参数来源核对']['分项逐条回查']=read(p/'题型分流两例小试/F26/修订新增分项来源复核.json')
m[-1]['content']=json.dumps(b,ensure_ascii=False)
asyncio.run(rr.call(D/'r2','challenge_with_prior_audit',m,q['max_tokens']))
