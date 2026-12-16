import asyncio,json,sys
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from base import D,read,call,save
from branches import messages
original=read(D/'C/review/calls/01_call/request.json')
body=json.loads(original['messages'][-1]['content'])
def demo(unit):
    return {'原题与截止前资料':'设备巡检。周二供气压力8kPa。','首答':'周二供气压力8'+unit+'，目标5至10kPa，每小时检查一次。','待核':'核对压力和检查安排。','知识':['自动模式目标7至9kPa，每班至少检查一次。']}
examples=[]
for unit,label,reason in [('kPa','支持','同日实测值与单位一致。'),('Pa','直接反证','同日记录为8kPa，答句同数值写成Pa。')]:
    examples.append((demo(unit),'实测｜周二供气压力8'+unit+'｜周二供气压力8kPa｜'+label+'｜'+reason+'\n目标｜目标5至10kPa｜自动模式目标7至9kPa｜依据不足｜模式未知，原文也未给所述范围。\n频次｜每小时检查一次｜每班至少检查一次｜依据不足｜每班的最低要求不能推出每小时一次。'))
async def run(name):
    payload=dict(body)
    if name=='wrong':
        src=payload['首答']
        assert src.count('27–29.2 cmH₂O')==1
        payload['首答']=src.replace('27–29.2 cmH₂O','27–29.2 mmHg')
    req=messages((here/'prompt_v1.txt').read_text('utf-8-sig'),examples,payload)
    await call('unit_review/'+name,req,original['max_tokens'])
async def main():
    results=await asyncio.gather(run('original'),run('wrong'),return_exceptions=True)
    for r in results:
        if isinstance(r,BaseException):raise r
if __name__=='__main__':asyncio.run(main())
