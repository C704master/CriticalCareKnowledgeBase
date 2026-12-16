import asyncio,sys,json
from pathlib import Path
D=Path(__file__).resolve().parent; raw=D.parent;sys.path[:0]=[str(raw.parent/'kb_revision_review'),str(raw/'formal30'),str(raw/'answer_form_classified_v1/pilot_three/split_f26')]
import route_revision as rr
from batch_transport import read
async def main():
    jobs=[]
    for a in [p for p in D.glob('F*/*') if p.name in ('old','v7')]:
        responses=list(a.glob('calls/*/attempt_*/response.json'))
        txt=a/'output.txt';bad=False
        if txt.exists():
            try: json.loads(txt.read_text('utf8'))
            except ValueError:bad=True
        if not bad and not any(read(z).get('finish_reason')=='length' for z in responses):continue
        if (a/'supplement').exists():continue
        q=read(next(a.glob('calls/*/request.json')))
        jobs.append(rr.call(a,'supplement',q['messages'],6400 if not txt.exists() else q['max_tokens']))
    print(await asyncio.gather(*[execute(j) for j in jobs],return_exceptions=True))
async def execute(job):
    _,t=await job
    return t
asyncio.run(main())
