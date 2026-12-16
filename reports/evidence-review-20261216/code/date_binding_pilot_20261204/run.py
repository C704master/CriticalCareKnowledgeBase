from pathlib import Path
import asyncio,sys,json,re
from dotenv import dotenv_values
from medication_review import review as review_medications
D=Path(__file__).resolve().parent
raw=D.parent
formal=raw/'formal30'
sys.path.insert(0,str(formal))
from batch_transport import read,save,sha,Transport
from answer_form_pair import requests
key=dotenv_values(raw.parents[1]/'t06_prompt_pilot_20261117/.env')['QWEN_TRIAL_API_KEY']
async def call(folder,msg,budget):
    reply=await Transport(folder,folder,key).call('audit',msg,max_tokens=budget)
    (folder/'output.txt').write_text(reply['content'],'utf8')
    return reply['content']
def m(role,content):
    return dict(role=role,content=content if isinstance(content,str) else json.dumps(content,ensure_ascii=False))
system='核验日期、钟点与患者参数或治疗状态的绑定。输入给病例原文和编号陈述，每条给一个JSON对象，组成数组。字段 i, label, quote, reason。label为支持、时点错误、依据不足、无绑定主张。选择最重要时间断言；若一行还有其他不同结论，理由列出。定位事件日和测量时刻；日档标题下可能记昨日、跨午夜。相邻项目不能借钟点，同日出现不证明同次；分别看医嘱和测量。当前仍用某支持不能只凭昨天。概括一段期间或按最后已知状态描述不必强求分钟。建议不算执行。quote从病例摘一小段连续原句，若无写空串。只报告日期/钟点与参数关系，其他问题不评。'
examples=[({'病例':'周二查房：压力8。周二10:10流量4。','陈述':{'1':'周二10:10压力8。','2':'周二10:10流量4。'}},[dict(i=1,label='依据不足',quote='周二查房：压力8。',reason='同日压力有据，钟点属于流量。'),dict(i=2,label='支持',quote='周二10:10流量4。',reason='同项同刻。')])]
async def run(tag):
    fp=raw/'archive_only_30'/tag/'freeze.json'
    f=read(fp)
    assert any(x['case']==tag and x['freeze_sha']==sha(fp) for x in read(fp.parents[1]/'program_acceptance.json')['cases'])
    hist=raw/'answer_form_classified_v1/pilot_three/综合题首答验收_20261203'
    if tag=='F23':
        ans=(hist/'首答日期版/F23/首答.md').read_text('utf8')
        items=[next(s for s in ans.split('。') if '08:03记录Scr 149' in s)]
    elif tag=='F30':
        ans=(hist/'冻结流程独立验收_F30/首答原稿.md').read_text('utf8')
        items=[next(s for s in ans.splitlines() if '仍依赖多泵' in s)]
    else:
        template=requests(formal)['classified']
        ans=await call(D/tag/'first',[template['messages'][0],m('user',f['prefix'])],template['max_tokens'])
        # Sample three distinct passages across the answer, chosen before viewing the outputs.
        sentences=[s.strip() for s in re.split(r'[。；;\n]',ans) if re.search(r'\d',s) and re.search(r'\d\s*月|\d[-/.]\d|\d[:：]\d|今日|昨日|当日|目前|当前|今晨',s)]
        items=[sentences[i] for i in dict.fromkeys([0,len(sentences)//2,len(sentences)-1])] if sentences else []
    save(D/tag/'sample.json',dict(case=tag,question=f['question'],freeze_sha=sha(fp),items=items))
    await review_medications(ans,f,D/tag/'medication_review',call,save)
    if items:
        msgs=[m('system',system)]
        for inp,out in examples:msgs.extend([m('user',inp),m('assistant',out)])
        msgs.append(m('user',dict(病例=f['prefix'],陈述=dict(enumerate(items,1)))))
        await call(D/tag/'check',msgs,1600)
async def main():
    results=await asyncio.gather(*(run(t) for t in ['F23','F30','F01','F12','F20','F27']),return_exceptions=True)
    for x in results:
        if isinstance(x,Exception):raise x
if __name__=='__main__':asyncio.run(main())
