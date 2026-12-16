import asyncio,sys,json
from pathlib import Path
D=Path(__file__).resolve().parent;raw=D.parent;p=raw/'answer_form_classified_v1/pilot_three';r=raw.parent;old=raw/'historical_review_20261204_175219'
sys.path[:0]=[str(r/'kb_revision_review'),str(raw/'formal30'),str(p/'split_f26')]
import route_revision as rr
from batch_transport import read
version=sys.argv[1]; dest=D/version/(sys.argv[2] if len(sys.argv)>2 else 'challenge');dest.mkdir(parents=True,exist_ok=True)
q=read(next((old/'F26/revision/calls').glob('*/request.json')));m=q['messages'];m[0]['content']=(D/(version+'.txt')).read_text('utf-8-sig');b=json.loads(m[-1]['content']);x=json.loads(read(next((old/'F26_rev/v7/calls').glob('*/request.json')))['messages'][-1]['content'])
b.update(首答=x['匿名回答'],评阅意见=(old/'F26_rev/v7/output.txt').read_text('utf8'),参数来源核对=read(old/'F26_rev/专项程序提醒.json'));m[-1]['content']=json.dumps(b,ensure_ascii=False)
if version.startswith('r5'):
 from layout import format_material
 m[-1]['content']=format_material(m[-1]['content'])
tail=D/(version+'_tail.txt')
if tail.exists():m[-1]['content']+='\n\n'+tail.read_text('utf-8-sig')
asyncio.run(rr.call(dest,'F26_rev',m,q['max_tokens']))
