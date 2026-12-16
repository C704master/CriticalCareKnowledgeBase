import asyncio,sys,json
from pathlib import Path
D=Path(__file__).resolve().parent;raw=D.parent;r=raw.parent;p=raw/'answer_form_classified_v1/pilot_three'
sys.path[:0]=[str(r/'kb_revision_review'),str(raw/'formal30'),str(p/'split_f26')]
import route_revision as rr
from batch_transport import read
v7=raw/'paired_acceptance_F29_20261204_142232/F11/prompt_v3_163647/v7/control'
def req(dir):return read(next((dir/'calls').glob('*/request.json')))
async def run(dest,q):
 dest.parent.mkdir(parents=True,exist_ok=True)
 await rr.call(dest.parent,dest.name,q['messages'],q['max_tokens'])
async def main():
 a=req(v7); b=req(v7);b['messages'][0]['content']=req(raw/'paired_acceptance_F29_20261204_142232/F11/review')['messages'][0]['content']
 f30=p/'综合题首答验收_20261203/冻结流程独立验收_F30/完整记录与时间回归/time_judge_0'
 print(await asyncio.gather(run(D/'F11_control/v7',a),run(D/'F11_control/old',b),run(D/'F30/specific_time',req(f30)),return_exceptions=True))
asyncio.run(main())
