from base import *
from branches import context,plan,branch
from kb_adapter import fragment_payload
from evidence_selector import selection_messages,validate_selection,build_shortlist,candidate
from dataclasses import replace
from query_engine.sorter import rank_units_v2
def retrieval(k,q,i):
    start=time.monotonic()
    dest=D/'C'/f'query{i}'
    pool=Pool(k,q,dest)
    pool.retrieve(q)
    scores=k.data.l4_cosine_scores(pool.query_vector,list(pool.candidates))
    missing=sorted(set(pool.candidates)-set(scores))
    if missing:
        vectors=k.data._get_bge_model().encode([pool.candidates[u].unit_title+'。'+pool.candidates[u].content for u in missing],normalize_embeddings=True)
        scores.update({u:float(np.dot(v,pool.query_vector)) for u,v in zip(missing,vectors)})
    ordered=rank_units_v2([replace(pool.candidates[u],_semantic_score=scores[u],_reranker_score=None) for u in sorted(scores)])
    short=build_shortlist(ordered[:20],lambda frag:fragment_payload(k.data,frag))
    save(dest/'order.json',[u.unit_id for u in ordered])
    save(dest/'shortlist.json',short)
    save(dest/'time.json',time.monotonic()-start)
    return short
async def run():
    k,n=knowledge()
    first=await plan('C/plan0',[])
    ev=[]
    seen=set()
    queries=set()
    for i in range(1,3):
        if first['decision']=='stop' or first['query'] in queries:break
        q=first['query']
        queries.add(q)
        short=retrieval(k,q,i)
        choices=[candidate(j,s,s['bindings'][0]['L4规则']) for j,s in enumerate(short,1)]
        if choices:
            msg=selection_messages(dict(**context(),本轮查询=q,已有=ev),choices)
            msg[0]['content']=msg[0]['content'].replace('10 条',f'{7-len(ev)} 条')
            raw=await call(f'C/select{i}',msg,2400)
            rows=validate_selection(json.loads(raw.strip().removeprefix('```json').removesuffix('```')),choices)
            assert len(rows)<=7-len(ev)
            for row in rows:
                s=short[row['编号']-1]
                if s['raw_text'] not in seen:
                    seen.add(s['raw_text'])
                    ev.append(dict(编号='E'+str(len(ev)+1),选证=row,来源=s['bindings'],相邻原文=s['raw_text']))
        save(D/'C/evidence.json',ev)
        first=await plan(f'C/plan{i}',ev)
        if len(ev)>=7:break
    save(D/'C/end.json',dict(last=first,queries=len(queries),cap=2))
    await branch('C',ev)
if __name__=='__main__':asyncio.run(run())
