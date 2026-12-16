from start import *
sysmsg="""任务是从一条回答中为首轮并行检索生成查询。输入是一条待核主张，输出仅为JSON数组，每个元素为[查询短句,[检索词1,检索词2]]。每个独立指标各出一条，同一指标有不同动作或时点也分别出一条。共享日期和钟点分别保留。查询短句保留原文动作数值单位；检索词取指标名称和数值，尽量用原文，不补造时刻。不含患者数据输出[]。
输入：3月2日9时体温37℃，脉搏80次/分。
输出：[["3月2日9时体温37℃",["体温","37"]],["3月2日9时脉搏80次/分",["脉搏","80"]]]
输入：甲药从2mg减到1mg。
输出：[["甲药原为2mg",["甲药","2mg"]],["甲药减到1mg",["甲药","1mg"]]]"""
out=base/'recall_ab1214'/'retry'
async def plan(row):
    tag=row['tag']+'-'+str(row['i'])
    try:
        ans=await call(out/tag,'plan',sysmsg,row['claim']['claim'],512)
        print(tag,ans[:100],flush=True)
    except Exception as e:print(tag,str(e)[:70],flush=True)
async def batch():
    rows=read(base/'rank1214.json')
    for n in range(0,len(rows),2):
        for r in rows[n:n+2]:
            t=r['tag']+'-'+str(r['i'])
            st=[read(p) for p in (out.parent/t).glob('plan/calls/*/*/status.json')]
            if len(st)==2 and all(s.get('reason')=='http_status_502' for s in st):await plan(r)
asyncio.run(batch())
