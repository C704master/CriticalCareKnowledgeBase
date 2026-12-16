import asyncio,sys,json,re
from pathlib import Path
from dotenv import dotenv_values
base=Path(__file__).resolve().parent
raw=base.parent
sys.path.insert(0,str(raw))
from pilot_transport import Transport,read,save
key=dotenv_values(raw.parents[1]/'t06_prompt_pilot_20261117/.env')['QWEN_TRIAL_API_KEY']
old=base/'gapV2原片段回测'
out=base/'gapV3标签末位'
out.mkdir(exist_ok=True)
criteria=read(old/'判据.json')
criteria['order']=['timeline','gap','quote','reason','label']
save(out/'判据.json',criteria)
def reorder(match):
    item=json.loads(match[0])
    return json.dumps({k:item[k] for k in criteria['order'] if k in item},ensure_ascii=False,separators=(',',':'))
async def main():
 for tag,gold in criteria['labels'].items():
    cell=out/tag
    cell.mkdir(parents=True,exist_ok=True)
    req=read(old/tag/'calls/01_verify/request.json')
    prev=read(old/tag/'对账.json')['new']
    system=req['messages'][0]['content']
    assert '最后给label、quote、reason。' in system
    system=system.replace('最后给label、quote、reason。','最后依次给quote、reason、label。JSON字段顺序固定为timeline、gap、quote、reason、label，label必须最后输出。')
    req['messages'][0]['content']=re.sub(r'\{"label":[^{}]*\}',reorder,system)
    try:
        msg=await Transport(cell,cell,key).call('verify',req['messages'],max_tokens=req['max_tokens'])
        assert read(cell/'calls/01_verify/request.json')==req
        result=json.loads(re.sub(r'^```(?:json)?\s*|\s*```$','',msg['content'].strip()))
        doc=req['messages'][1]['content'].split('资料：\n')[1]
        row=dict(tag=tag,gold=gold,old=prev,new=result,order=list(result),exact=[bool(r.get('quote')) and r['quote'] in doc for r in [prev,result]])
        save(cell/'对账.json',row)
        print(tag,prev['label'],result['label'],list(result)[-1],result.get('reason'),flush=True)
    except Exception as e:
        print(tag,type(e).__name__,str(e),flush=True)
asyncio.run(main())
