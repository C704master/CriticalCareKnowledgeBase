import sys,json,asyncio
from pathlib import Path
D=Path(__file__).resolve().parent;raw=D.parent;r=raw.parent;p=raw/'answer_form_classified_v1/pilot_three';pair=raw/'paired_acceptance_F29_20261204_142232/F11'
sys.path[:0]=[str(r/'kb_revision_review'),str(raw/'formal30'),str(p/'split_f26')]
import route_revision as rr
from batch_transport import read,save
tags=('F11','F12','F15','F26','F30');save(D/'成稿范围.json',dict(cases=tags,selection='五种不同已知风险；固定既有修订提示，只使用本轮评审和专项输出。未重新生成首答。'))
sem=asyncio.Semaphore(2)
async def run(tag):
    review=D/tag/'v7/output.txt';med=D/'medication/case1/output.txt';med2=D/'medication/case2/output.txt'
    for _ in range(180):
        if review.exists() and (tag!='F15' or med.exists() and med2.exists()):break
        await asyncio.sleep(3)
    if not review.exists():return
    q=read(next((pair/'revision/calls').glob('*/request.json')));m=q['messages']
    original=json.loads(read(next((D/tag/'v7/calls').glob('*/request.json')))['messages'][-1]['content'])
    checks=read(D/tag/'专项程序提醒.json')
    if tag=='F15':checks['给药回查']=[item.read_text('utf8') for item in (med,med2)]
    b=dict(病例与原题=original['原始问题与病例材料'],首答=original['匿名回答'],评阅意见=review.read_text('utf8'),参数来源核对=checks)
    m[-1]['content']=json.dumps(b,ensure_ascii=False)
    async with sem:await rr.call(D/tag,'revision',m,q['max_tokens'])
async def main():print(await asyncio.gather(*(run(t) for t in tags),return_exceptions=True))
asyncio.run(main())
