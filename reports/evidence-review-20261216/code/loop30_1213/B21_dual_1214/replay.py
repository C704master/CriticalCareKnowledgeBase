from pathlib import Path
import json,hashlib,re,statistics,collections
def rd(p):return json.loads(Path(p).read_text('utf8'))
tags=['B21']
def inputs(t):return rd('B/'+t+'/input.json')
def ans(t):return Path('B/'+t+'/first/answer.txt').read_text('utf8').splitlines()
def pat(t):return inputs(t)['patient'].splitlines()
root=Path('claim_reference_v1')
out=Path('single_evidence_v1')
def jl(p):return [json.loads(x) for x in p.read_text('utf8').splitlines() if x]
rows=jl(Path('number_lines_v1/candidates.jsonl'))
def rid(x):return x['case']+'-'+str(x['line'])
pilot=['B14-9','B14-33','B21-7','B21-9','B26-12','B26-27','B26-32','B26-37','B26-60','B14-37']
from loop import Index,model,np
from time import perf_counter
out.mkdir(exist_ok=True)
for s in (root/'SHA256SUMS.txt').read_text('utf8').splitlines():
 checksum,f=s.split('  ');assert hashlib.sha256((root/f).read_bytes()).hexdigest()==checksum
ix={}
for t in tags:
 i=Index.__new__(Index);i.chunks=rd(root/(t+'.chunks.json'));i.vec=np.load(root/(t+'.npy'))
 assert i.vec.shape==(len(i.chunks),512) and np.allclose(np.linalg.norm(i.vec,axis=1),1)
 assert all(x[3] in pat(t)[x[1]-1] for x in i.chunks)
 ix[t]=i
v=model.encode([ix['B21'].chunks[0][2]+' '+ix['B21'].chunks[0][3]],normalize_embeddings=True,show_progress_bar=False)
assert v[0]@ix['B21'].vec[0]>.9999

from datetime import date,timedelta
q=ans('B21')[8].strip()
cutoff=inputs('B21')['cutoff']
idx=ix['B21']
results={}
def key_terms(q):
 keys=[]
 for m in re.finditer(r'\d{1,2}:\d\d|\d+(?:\.\d+)?|[A-Za-z]+\d*|(?=([一-龥]{2}))',q):
  k=m[1] or m[0]
  if k not in keys:keys.append(k)
 return keys
def compare(q):
 keys=key_terms(q)
 hits=idx.query(q,keys,[],[],limit=None)
 dt=re.search(r'\d{4}-\d\d-\d\d',q)
 day=date.fromisoformat(dt[0] if dt else cutoff[:10])
 days=[str(day-timedelta(days=1)),str(day)]
 names=re.findall(r'[一-龥]+|[A-Za-z]+',q.split('**')[1])
 metric='(?:'+'|'.join(map(re.escape,names))+')'
 label=re.compile('^'+metric+r'\s*[^：]{0,16}：',re.I)
 event=re.compile(metric+r'\s*[:：]?\s*\d',re.I)
 selected=[]
 for j in hits:
  d,n,h,s,*_=idx.chunks[j]
  if d not in days:continue
  item=dict(date=d,line=n,rank=hits.index(j)+1,header=h)
  if 'monitoring_data' in h and label.match(s):
   selected.append(dict(item,kind='监测',text=s))
  elif 'progress_record' in h or 'rounds_record' in h or '摘要' in h:
   for part in re.split('[。\\n]',s):
    if event.search(part) and re.search(r'\d\d:\d\d',part):
     selected.append(dict(item,kind='事件',text=part))
 return dict(query=q,terms=keys,days=days,origin='主张' if dt else '截止日仅作检索起点',top=[idx.chunks[j][1] for j in hits[:5]],per_day=[next((idx.chunks[j][1] for j in hits if idx.chunks[j][0]==d),None) for d in days],selected=selected)
results['original']=compare(q)
results['dated']=compare(q.replace('监测值',cutoff[:10]+'上午监测值'))
for k,x in results.items():
 print(k,x['top'],x['per_day'],[(e['line'],e['rank'],e['text'][:22]) for e in x['selected']])
dest=Path('B21_dual_1214')
dest.mkdir(exist_ok=True)
(dest/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),'utf8')
