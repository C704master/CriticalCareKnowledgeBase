import sys,asyncio,json
from pathlib import Path
D=Path(__file__).resolve().parent;raw=D.parent;r=raw.parent;p=raw/'answer_form_classified_v1/pilot_three';old=raw/'historical_review_20261204_175219'
sys.path[:0]=[str(r/'kb_revision_review'),str(raw/'formal30'),str(p/'split_f26')]
import route_revision as rr
from batch_transport import read
version,trial,*tags=sys.argv[1:]; sem=asyncio.Semaphore(3)
async def run(tag):
 q=read(next((old/tag/'revision/calls').glob('*/request.json')));m=q['messages'];m[0]['content']=(D/(version+'.txt')).read_text('utf-8-sig'); dest=D/version/trial;dest.mkdir(parents=True,exist_ok=True)
 if version.startswith('r5'):
  from layout import format_material
  m[-1]['content']=format_material(m[-1]['content'])
 tail=D/(version+'_tail.txt')
 if tail.exists():m[-1]['content']+='\n\n'+tail.read_text('utf-8-sig')
 async with sem:
    _,t=await rr.call(dest,tag,m,q['max_tokens']);print(tag,t,flush=True)
async def main():
 res=await asyncio.gather(*(run(t) for t in tags),return_exceptions=True)
 for x in res:
    if x:print(repr(x),flush=True)
asyncio.run(main())
