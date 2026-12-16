from extract import *
import numpy as np,torch
from sentence_transformers import SentenceTransformer
sys.path.insert(0,str(raw/'跨日重复切片小试_20261213'))
from run import normalize,HEADER
sys.path.append(str(raw/'整行证据配对复核_20261213'))
from split_snapshot import split
torch.set_num_threads(3)
model=SentenceTransformer(str(next((Path.home()/'.cache/huggingface/hub/models--BAAI--bge-small-zh-v1.5/snapshots').iterdir())),device='cpu',local_files_only=True)
v3=read(raw/'五例长答盲核_20261213/gapV3标签末位/V3冻结清单_20261213.json')['request_template']
judge=v3['messages'][0]['content']
agent="""任务是对照患者资料复核首答，每项独立决定动作。输入含截止点、首答片段及上下文、自动审核意见、可见资料、剩余查询次数。自动审核可能错误。只按原文裁定，核实日期、单位、事件和语境。输出JSON数组，每项[i,动作,内容,理由]。动作取保留、补查、改写、未决。资料不足且仍能查时补查，内容填检索关键词字符串，不能把猜测当证据。原句正确保留。仅当明确冲突或原句断言超出依据时改写，内容只填替换q的短语，保持句法、单位、其他正确事实，不引入建议。仍无法确定则未决。保留和未决内容为空。例输入：截止3月3日，i=0，q=3月2日步行20米，意见有据，资料3月2日昨日步行20米，余1。输出：[[0,"改写","3月1日步行20米","记录日回顾昨日"]]。例输入：截止3月3日，i=1，q=3月2日首次步行，意见证据不足，资料3月2日步行，余1。输出：[[1,"补查","首次步行 3月1日","需查之前记录"]]。例输入：截止3月3日，i=1，q=3月2日首次步行，资料3月2日步行，余0。输出：[[1,"未决","","无法确定首次日期"]]。"""
def windows(line, width=820, step=700):
    """Keep the overlap only when the next window adds new characters."""
    if not 0 < step <= width:
        raise ValueError("expected 0 < step <= width")
    for start in range(0, len(line), step):
        yield start, line[start:start+width]
        if start + width >= len(line):
            break

class Index:
 def __init__(self,patient):
    chunks=split(patient)
    sh=None
    for n,l in enumerate(patient.splitlines(),1):
        if HEADER.fullmatch(l.strip()):sh=None
        elif l.startswith("【摘要"):sh=l
        elif sh and l.strip():
            dt=re.match(r"(\d{4}-\d{2}-\d{2})",l)
            chunks.append((dt[1] if dt else "",n,sh,l,normalize(l)))
    self.chunks=[]
    for d,n,h,l,_ in chunks:
        for j,part in windows(l):
            self.chunks.append((d,n,h,part,normalize(part),j))
    self.vec=model.encode([x[2]+' '+x[3] for x in self.chunks],normalize_embeddings=True,show_progress_bar=False)
    assert np.isfinite(self.vec).all() and self.vec.shape[1]==512
 def query(self,q,keys,days,seen,limit=2):
    v=model.encode('为这个句子生成表示以用于检索相关文章：'+q,normalize_embeddings=True)
    scores=.5*(self.vec@v)+.5*np.array([sum(normalize(w) in x[4] for w in keys)/max(1,len(keys)) for x in self.chunks])
    rank=[int(i) for i in np.argsort(-scores,kind='stable') if i not in seen]
    hits=[]
    for day in days[:2]:
        j=next((i for i in rank if self.chunks[i][0]==day),None)
        if j is not None and j not in hits:hits.append(j)
    return (hits+[i for i in rank if i not in hits])[:limit]
 def material(self,hits):
    return '\n\n'.join(self.chunks[j][2]+'\n'+self.chunks[j][3] for j in hits)
async def run_case(c):
    await extract(c)
    rows=read(c/'claims.json')
    ans=(c/'first/answer.txt').read_text('utf8')
    f=read(c/'input.json')
    idx=Index(f['patient'])
    save(c/'chunks.json',idx.chunks)
    async def audit(i,x):
        ids=idx.query(x['claim'],x['keys'],x['days'],[])
        mat=idx.material(ids)
        u=f"提问截止点：{f['cutoff']}\n待核主张：{x['claim']}\n资料：\n{mat}"
        try:reply=await call(c,f'v3_{i}',judge,u,512)
        except Exception:
            responses=list((c/f'v3_{i}').glob('calls/*/*/response.json'))
            if not responses or read(responses[-1])['finish_reason']!='length':raise
            reply='{}'
        try:j=parse(reply);assert j['label'] in ('有据','与原文矛盾','证据不足')
        except Exception:j={'label':'截断' if reply=='{}' else '解析失败'}
        k=x['offset']
        return dict(i=i,q=x['q'],context=ans[max(0,k-80):k+len(x['q'])+80],judge=j,ids=ids,material=mat,history=[])
    items=await asyncio.gather(*(audit(i,x) for i,x in enumerate(rows)))
    save(c/'audit.json',items)
    pending=items.copy()
    for r in range(3):
        if not pending:break
        u=json.dumps(dict(cutoff=f['cutoff'],remaining=2-r,items=pending),ensure_ascii=False)
        reply=parse(await call(c,'action'+str(r),agent,u,1800))
        if isinstance(reply,list) and len(reply)==4 and isinstance(reply[0],int):reply=[reply]
        if isinstance(reply,dict):reply=reply.get('actions',[reply])
        reply=[[a.get('i'),a.get('动作'),a.get('内容',''),a.get('理由','')] if isinstance(a,dict) else a for a in reply]
        reply=[a for a in reply if isinstance(a,list) and len(a)==4 and a[1] in ('改写','保留','补查','未决') and isinstance(a[2],str)]
        nxt=[]
        for x in pending:
            acts=[a for a in reply if len(a)==4 and a[0]==x['i']]
            a=acts[0] if len(acts)==1 else [x['i'],'未决','','动作缺失']
            x['history'].append(a)
            if a[1]=='补查' and r<2 and a[2]:
                ids=idx.query(a[2],re.split(r'[,，、\s]+',a[2]),[],x['ids'])
                x['ids']+=ids
                x['material']=idx.material(x['ids'])
                nxt.append(x)
        pending=nxt
        save(c/'actions.json',items)
    final=ans
    end=len(ans)
    for x in sorted(items,key=lambda x:ans.index(x['q']),reverse=True):
        _,act,text,_=x['history'][-1]
        start=ans.index(x['q'])
        if act=='改写' and text and text!=x['q'] and start+len(x['q'])<=end:
            final=final[:start]+text+final[start+len(x['q']):]
            x['patch']=text
            end=start
    (c/'final.txt').write_text(final,'utf8')
    save(c/'results.json',items)
if __name__=='__main__':asyncio.run(main(run_case))
