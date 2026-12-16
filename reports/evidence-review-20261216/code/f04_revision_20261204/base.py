from pathlib import Path
import sys,os,json,asyncio,time
import numpy as np
from dotenv import dotenv_values
D=Path(__file__).resolve().parent
raw=D.parent
W=raw.parents[1]
root=W.parents[1]
formal=raw/'formal30'
R=next(W.glob('case10_acceptance*/outputs/case12_acceptance/qwen38_matched_abc12_20261112'))
sys.path[:0]=list(map(str,[formal,raw,R,R/'dependencies',root/'knowledge_reorg',root]))
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',SEPSIS_LOG_DIR=str(D/'logs'),SEPSIS_TRACE_DIR=str(D/'trace'),TOKENIZERS_PARALLELISM='false')
from batch_transport import Transport,read,save,sha
from answer_form_pair import requests
from kb_adapter import Knowledge,Pool
fpath=raw/'archive_only_30/F04/freeze.json'
f=read(fpath)
assert any(x['case']=='F04' and x['freeze_sha']==sha(fpath) for x in read(fpath.parents[1]/'program_acceptance.json')['cases'])
key=dotenv_values(W/'t06_prompt_pilot_20261117/.env')['QWEN_TRIAL_API_KEY']
async def call(stage,msg,budget):
    dest=D/stage
    t=Transport(dest,dest,key)
    reply=await t.call('call',msg,max_tokens=budget)
    (dest/'output.txt').write_text(reply['content'],'utf8')
    return reply['content']
def knowledge():
    k=Knowledge()
    v=k.data.bge_encode_query('人工气道 按需吸痰 护理指征 频次')
    assert v is not None and np.isfinite(v).all() and k.data.l4_embedding_available()
    return k,len(v)
if __name__=='__main__':
    save(D/'registration.json',dict(request_id=D.name,case='F04',freeze_sha=sha(fpath),cutoff=f['cutoff'],question=f['question'],comparison='B/C从同一A独立复审成稿，三类主错误按陈述去重；另列误删和有据补充',probe='同标题的动作或条件与频次；比较查停和修订',max_sources=7))
    k,n=knowledge()
    save(D/'preflight.json',dict(dim=n,l4_available=True,snapshot={str(p.relative_to(root)):sha(p) for p in sorted((root/'knowledge_reorg/data').rglob('*.jsonl'))}))
    req=requests(formal)['classified']
    asyncio.run(call('A',[req['messages'][0],dict(role='user',content=f['prefix'])],req['max_tokens']))
