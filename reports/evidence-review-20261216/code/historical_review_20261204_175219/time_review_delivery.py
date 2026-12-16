import asyncio,json,sys
from pathlib import Path
D=Path(__file__).resolve().parent;raw=D.parent
sys.path[:0]=[str(raw.parent/'kb_revision_review'),str(raw/'formal30'),str(raw/'answer_form_classified_v1/pilot_three/split_f26')]
import route_revision as rr
from batch_transport import read
dst=D/'F30'
q=read(next((dst/'revision/calls').glob('*/request.json'))); m=q['messages']; b=json.loads(m[-1]['content']); b['参数来源核对']['目标时点可见用药']=read(dst/'specific_time/output.txt');m[-1]['content']=json.dumps(b,ensure_ascii=False)
asyncio.run(rr.call(dst,'revision_with_time_review',m,q['max_tokens']))
