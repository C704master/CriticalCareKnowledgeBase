import sys,asyncio
from pathlib import Path
D=Path(__file__).resolve().parent;raw=D.parent;p=raw/'answer_form_classified_v1/pilot_three';r=raw.parent
sys.path[:0]=[str(r/'kb_revision_review'),str(raw/'formal30'),str(p/'split_f26')]
import route_revision as rr
from batch_transport import read
async def run():
 dest=D/'unit/baseline/original'
 q=read(next((dest/'calls').glob('*/request.json')))
 await rr.call(dest,'long_budget',q['messages'],6400)
asyncio.run(run())
