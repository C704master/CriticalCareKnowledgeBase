import asyncio,sys,json,re
from pathlib import Path
from dotenv import dotenv_values
base=Path(__file__).resolve().parent
raw=base.parent
sys.path.insert(0,str(raw))
from pilot_transport import Transport,read,save
key=dotenv_values(raw.parents[1]/'t06_prompt_pilot_20261117/.env')['QWEN_TRIAL_API_KEY']
out=base/'gapV2原片段回测'
out.mkdir(exist_ok=True)
extra=read(base/'F15完整性检查V2/判据.json')['change']
cases={'F11/01':'与原文矛盾','F11/02':'与原文矛盾','F12/01':'与原文矛盾','F12/02':'与原文矛盾','F12/03':'与原文矛盾','F12/04':'与原文矛盾','F12/05':'与原文矛盾','F15/01':'证据不足','F23/01':'有据','F30/01':'证据不足'}
save(out/'判据.json',dict(labels=cases,meaning='F23仅按查房记录理解。F15按片段缺范围数值。新提醒应指出同一事件未交代的变化，核原文与原答，纠错复述、证据缺项和无关细节分列。'))
def decode(msg):
 return json.loads(re.sub(r'^```(?:json)?\s*|\s*```$','',msg['content'].strip()))
async def main():
 for tag,gold in cases.items():
    cell=out/tag
    cell.mkdir(parents=True,exist_ok=True)
    old=base/'定点对照/串行'/tag
    req=read(old/'calls/01_verify/request.json')
    prev=decode(read(old/'结果.json'))
    req['messages'][0]['content']+=extra
    try:
        msg=await Transport(cell,cell,key).call('verify',req['messages'],max_tokens=req['max_tokens'])
        assert read(cell/'calls/01_verify/request.json')==req
        result=decode(msg)
        doc=req['messages'][1]['content'].split('资料：\n')[1]
        row=dict(tag=tag,gold=gold,old=prev,new=result,exact=[bool(r.get('quote')) and r['quote'] in doc for r in [prev,result]])
        save(cell/'对账.json',row)
        print(tag,prev['label'],result['label'],result.get('gap'),flush=True)
    except Exception as e:
        print(tag,type(e).__name__,str(e),flush=True)
asyncio.run(main())
