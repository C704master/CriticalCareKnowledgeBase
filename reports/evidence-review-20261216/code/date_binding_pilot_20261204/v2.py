from run import *
sys2=system+'''
将同一句中的多个带时间主张分别检查：时间（包括仍、当前、最近一次）＋指标/药名/治疗状态＋值。整句只要有一个时间关系不成立就标时点错误或依据不足。先核第一个当前状态，再核后续明细；一种药的一次执行不能证明多药同时支持。若声称精确钟点，逐个找同指标值是否明确对应该钟点。查房落款、同日别项钟点不得借用。报告的精确钟点在引用中缺失时要解释具体可核实的绑定链，无法指出就标依据不足。日期只有回顾含义时按事件日解释。理由交代能保留什么、须去掉什么。不要按常识补造时间。'''
extra=({'病例':'周一两台泵联合运行。周二仅明确：09:10甲泵速率3。','陈述':{'1':'周二仍双泵运行，09:10甲泵速率3。','2':'周二09:10甲泵速率3。'}},[dict(i=1,label='依据不足',quote='周二仅明确：09:10甲泵速率3。',reason='甲泵时间速率成立；双泵仅周一可查，周二同时运行待核。'),dict(i=2,label='支持',quote='09:10甲泵速率3。',reason='同泵同刻同值。')])
async def check(tag):
    import time
    for wait in range(180):
        if (D/tag/'sample.json').exists():break
        await asyncio.sleep(2)
    sample=read(D/tag/'sample.json')
    corpus=read(raw/'archive_only_30'/tag/'freeze.json')['prefix']
    msgs=[m('system',sys2)]
    for inp,out in examples+[extra]:msgs.extend([m('user',inp),m('assistant',out)])
    msgs.append(m('user',dict(病例=corpus,陈述=dict(enumerate(sample['items'],1)))))
    await call(D/tag/'check_v2',msgs,1600)
async def main():
    for group in [('F23','F30'),('F01','F12'),('F20','F27')]:
        await asyncio.gather(*(check(t) for t in group))
if __name__=='__main__':asyncio.run(main())
