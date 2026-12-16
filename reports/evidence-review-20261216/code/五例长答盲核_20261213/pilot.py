import asyncio,json,re,sys,time
from pathlib import Path
import numpy as np
import torch
from dotenv import dotenv_values
from sentence_transformers import SentenceTransformer
out=Path(__file__).resolve().parent
raw=out.parent
sys.path.insert(0,str(raw))
from pilot_transport import Transport,read,save
sys.path.insert(0,str(raw/"跨日重复切片小试_20261213"))
from run import normalize,HEADER
sys.path.append(str(raw/"整行证据配对复核_20261213"))
from split_snapshot import split
h="answer_form_classified_v1/pilot_three/综合题首答验收_20261203/"
sources={"F12":"date_binding_pilot_20261204/F12/first/output.txt","F30":h+"冻结流程独立验收_F30/首答原稿.md","F15":"date_binding_pilot_20261204/F15/no_system_pair/output.txt","F11":"paired_acceptance_F29_20261204_142232/F11/first/output.txt","F23":h+"首答日期版/F23/首答.md"}
ex="""你是临床回答核验的主张抽取员。读医生原题和既有完整答复，选取最多16条最值得核对的患者事实。优先覆盖日期、时间窗、数值、范围、持续状态及变化，兼顾全文。并列指标分别成条，保留共同时间窗、上文日期与动作；不能替原答纠错。输出JSON数组，每项为[q,c,k,d]。q是原答连续短引，c是包含上下文的完整待核主张，k是1至3个可跨日匹配的检索词，d仅在明确对比两个日期时填两个YYYY-MM-DD，否则空数组。例 输入：3月2日 8时至10时脉搏80→86，体温37→38。输出：[["脉搏80→86","3月2日8至10时脉搏80→86",["脉搏","80"],[]],["体温37→38","3月2日8至10时体温37→38",["体温","37"],[]]]。"""
judge=read(raw/"历史错项迁移复核_摘要与跨日覆盖_20261213/预登记.json")["prompt"]
key=dotenv_values(raw.parents[1]/"t06_prompt_pilot_20261117/.env")["QWEN_TRIAL_API_KEY"]
torch.set_num_threads(4)
model=SentenceTransformer(str(next((Path.home()/".cache/huggingface/hub/models--BAAI--bge-small-zh-v1.5/snapshots").iterdir())),device="cpu",local_files_only=True)
sem=asyncio.Semaphore(4)
def parse(t):
 return json.loads(re.sub(r"^```(?:json)?\s*|\s*```$","",t.strip()))
async def call(cell,stage,system,user,budget):
 async with sem:
    addr=out/cell
    addr.mkdir(parents=True,exist_ok=True)
    msg=await Transport(addr,addr,key).call(stage,[{"role":"system","content":system},{"role":"user","content":user}],max_tokens=budget)
    return parse(msg['content'])
async def case(tag,src):
 freeze=read(raw/"archive_only_30"/tag/"freeze.json")
 ans=(raw/src).read_text("utf-8-sig")
 claims=await call(tag+"/extract","extract",ex,freeze["question"]+"\n"+ans,4000)
 chunks=split(freeze["patient"])
 sh=None
 for n,l in enumerate(freeze["patient"].splitlines(),1):
    if HEADER.fullmatch(l.strip()):sh=None
    elif l.startswith("【摘要"):sh=l
    elif sh and l.strip():
        dt=re.match(r"(\d{4}-\d{2}-\d{2})",l)
        chunks.append((dt[1] if dt else "",n,sh,l,normalize(l)))
 vec=model.encode([c[2]+" "+c[3] for c in chunks],normalize_embeddings=True)
 assert np.isfinite(vec).all()
 async def one(i,item):
    q,c,k,d=item
    v=model.encode("为这个句子生成表示以用于检索相关文章："+c,normalize_embeddings=True)
    rank=np.argsort(-(.5*(vec@v)+.5*np.array([sum(normalize(w) in x[4] for w in k)/max(len(k),1) for x in chunks])),kind="stable")
    ids=[]
    for day in d[:2]:
        hit=next((j for j in rank if chunks[j][0]==day),None)
        if hit is not None and hit not in ids:ids.append(hit)
    ids.extend(j for j in rank if j not in ids)
    hits=[chunks[j] for j in ids[:2]]
    mat="\n\n".join(x[2]+"\n"+x[3] for x in hits)
    reply=await call(f"{tag}/{i:02}","verify",judge,f"提问截止点：{freeze['cutoff']}\n待核主张：{c}\n资料：\n{mat}",512)
    row=dict(id=i,anchor=q in ans,q=q,c=c,terms=k,days=d,lines=[x[1] for x in hits],reply=reply)
    save(out/tag/f"row{i:02}.json",row)
    return row
 rows=await asyncio.gather(*(one(i,item) for i,item in enumerate(claims,1)))
 save(out/tag/"结果.json",rows)
 print(tag,len(rows),flush=True)
async def main():
 save(out/"来源.json",sources)
 results=await asyncio.gather(*(case(t,s) for t,s in sources.items()),return_exceptions=True)
 print([repr(x) for x in results])
asyncio.run(main())
