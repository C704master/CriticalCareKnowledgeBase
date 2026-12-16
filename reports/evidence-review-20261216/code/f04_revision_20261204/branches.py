from base import D, f, call, json, asyncio, save
def pair(role,body):
    return dict(role=role,content=body if isinstance(body,str) else json.dumps(body,ensure_ascii=False))
def messages(system,examples,body):
    result=[pair('system',system)]
    for inputs,outputs in examples:
        result.extend([pair('user',inputs),pair('assistant',outputs)])
    return result+[pair('user',body)]
def context():
    return dict(原题与截止前资料=f['prefix'],首答=(D/'A/output.txt').read_text('utf8'),待核='核对全篇，尤其人工气道护理。气囊压力监测的动作、频次和适用前提分别有何依据？')
plan_system='针对待核问题，根据已返回原句及相邻限定决定下一步。可用工具为本地知识检索。输出 JSON，decision 取 search 或 stop，query 为检索词或空串，reason 说明已有依据和缺口。材料可以支持条件性建议。若重复查询也难以补充则停止。'
plan_examples=[({'待核':'手动模式校验时间','已返回':'手动模式启动前校验。'},{'decision':'search','query':'手动模式 校验时长','reason':'仅规定启动前操作，时长待查。'}),({'待核':'手动模式校验时间','已返回':'手动模式校验持续两分钟。'},{'decision':'stop','query':'','reason':'模式和时长均已明确。'})]
async def plan(group,ev):
    raw=await call(group,messages(plan_system,plan_examples,dict(**context(),已返回=ev)),750)
    obj=json.loads(raw.strip().removeprefix('```json').removesuffix('```'))
    assert obj['decision'] in ('search','stop') and bool(obj['query'].strip())==(obj['decision']=='search')
    return obj
async def branch(name,ev):
    body=dict(**context(),知识=ev)
    review=await call(name+'/review',messages('逐项核对首答对医生问题的重要主张。用支持、依据不足、直接反证标注问题，列出首答原句、病例或知识连续引文及理由。区分历史、现状、风险和建议。保留已有价值，不扩张数值用途。',[
    ({'资料':'昨日更换滤器。','首答':'今日更换滤器。','知识':[]},'依据不足｜今日更换滤器。｜昨日更换滤器。｜记录只能定位昨日，今日是否另换未知。'),
    ({'资料':'今日未更换滤器。','首答':'今日更换滤器。','知识':[]},'直接反证｜今日更换滤器。｜今日未更换滤器。｜同日记载明确否定。')],body),3200)
    return await call(name+'/revision',messages('完整回复医生原题。逐项回到病例和知识核实评阅意见，保留有据的护理重点。新增病例事实必须回查截止前日档。知识仅用于建议，保留适用条件，知识支持的具体要求标知识编号。缺依据的固定数值勿当作要求。直接给修订全文。',[],dict(**body,评阅=review)),3600)
async def probe(name,text):
    ev=[dict(编号='P1',标题='人工气道气囊压力监测',原句=text,来源='受控合成探针，仅用于行为测试')]
    decision=await plan(name+'/plan',ev)
    await branch(name,ev)
if __name__=='__main__':
    async def main():
        await asyncio.gather(branch('B',[]),probe('probe_action','应监测人工气道气囊压力。'),probe('probe_condition','应监测人工气道气囊压力。使用带气囊的经口气管导管且只能间断测压时，每4小时测量一次。'))
    asyncio.run(main())
