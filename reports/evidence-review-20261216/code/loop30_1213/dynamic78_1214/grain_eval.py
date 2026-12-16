from pathlib import Path
import json,hashlib,re,statistics,collections
def rd(p):return json.loads(Path(p).read_text('utf8'))
tags=['B14','B21','B26']
def inputs(t):return rd('B/'+t+'/input.json')
def ans(t):return Path('B/'+t+'/first/answer.txt').read_text('utf8').splitlines()
def pat(t):return inputs(t)['patient'].splitlines()
root=Path('claim_reference_v1')
out=Path('dynamic78_1214')
def jl(p):return [json.loads(x) for x in p.read_text('utf8').splitlines() if x]
rows=jl(Path('number_lines_v1/candidates.jsonl'))
def rid(x):return x['case']+'-'+str(x['line'])
pilot=['B14-9','B14-33','B21-7','B21-9','B26-12','B26-27','B26-32','B26-37','B26-60','B14-37']
out=out/'deepseek-v4-flash'
prev=rd(out/'full_rank.json')
dest=out/'budget'
dest.mkdir(exist_ok=True)
qs={x['key']:x for x in rd('single_evidence_v1/recall.json')}
assert len(prev)==78 and sum(len(r['plans']) for r in prev.values())==185
assert all(qs[rid(r)]['quote']==r['quote'].strip() for r in rows)
dst=out/'granularity'
dst.mkdir(exist_ok=True)
orig=rd(dest/'rank.json')
def dump(f,x):(dst/f).write_text(json.dumps(x,ensure_ascii=False),'utf8')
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
v=model.encode([ix['B14'].chunks[0][2]+' '+ix['B14'].chunks[0][3]],normalize_embeddings=True,show_progress_bar=False)
assert v[0]@ix['B14'].vec[0]>.9999


from loop import normalize,windows
import sys
def pieces(t,struct):
 cs=[]
 for n,(d,h) in {x[1]:(x[0],x[2]) for x in ix[t].chunks}.items():
  s=lines[t][n-1].strip()
  def put(prefix,start,end):
   for j,part in windows(s[start:end]):
    if part.strip():cs.append([d,n,h,prefix+part,normalize(prefix+part),start+j,start+j+len(part),prefix])
  m=None
  if struct and 'monitoring_data' in h:
   m=re.match(r'^[^；：]{1,80}：(?=\d\d:\d\d\s)',s)
   boundary=r'；(?=\d\d:\d\d\s)'
  if struct and 'abnormal_labs_summary' in h:
   m=re.match(r'^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d [^：；]{1,25}：',s)
   boundary=r'；(?=[^；：]{1,60}\s[<>≤≥↑↓+\-]?\d)'
  if m:
   a=m.end()
   for p in re.finditer(boundary,s):
    if p.start()>a:put(s[:m.end()],a,p.start());a=p.end()
   put(s[:m.end()],a,len(s))
  elif any(w in h for w in ['monitoring_data','orders_execution','abnormal_labs_summary']):
   put('',0,len(s))
  else:
   a=0
   for p in re.finditer('[。！？]+',s):
    if p.end()-a<12:continue
    put('',a,p.end());a=p.end()
   if a<len(s):put('',a,len(s))
 return cs
lines={t:pat(t) for t in tags}
for t in tags:
 for x in ix[t].chunks:
  assert lines[t][x[1]-1].strip()[x[5]:x[5]+len(x[3])]==x[3]
bank={'A':{t:ix[t].chunks for t in tags},'B':{t:pieces(t,False) for t in tags},'C':{t:pieces(t,True) for t in tags}}
dump('chunks.json',bank)
vecs={}
for m in 'BC':
 for t,c in bank[m].items():
  p=dst/(m+t+'.npy')
  if not p.exists():
   strings=[x[2]+' '+x[3] for x in c]
   idx=sorted(set(strings),key=len)
   vec=dict(zip(idx,model.encode(idx,normalize_embeddings=True,show_progress_bar=False,batch_size=32)))
   np.save(p,np.stack([vec[s] for s in strings]))
  vv=np.load(p)
  assert vv.shape==(len(c),512) and np.allclose(np.linalg.norm(vv,axis=1),1)
  vecs[m,t]=vv
  print(m,t,len(c),flush=True)
def merge(rs):return list(dict.fromkeys(i for row in zip(*rs) for i in row))
def rank(k):
 t=k[:3]
 plans=prev[k]['plans'] or [(qs[k]['quote'],qs[k]['keys'])]
 query=[(model.encode('为这个句子生成表示以用于检索相关文章：'+q,normalize_embeddings=True),[normalize(w) for w in keys]) for q,keys in plans]
 def scores(c,v):
  return [.5*(v@u)+.5*np.array([sum(w in x[4] for w in keys)/max(1,len(keys)) for x in c]) for u,keys in query]
 def top(sc,valid=None):
  return merge([[int(i) for i in np.argsort(-a,kind='stable') if valid is None or i in valid][:200] for a in sc])[:200]
 a=top(scores(ix[t].chunks,ix[t].vec))
 assert a[:20]==orig[k]['B20'],k
 b=scores(bank['B'][t],vecs['B',t])
 c=scores(bank['C'][t],vecs['C',t])
 pool=[ix[t].chunks[j] for j in a[:20]]
 valid={i for i,x in enumerate(bank['B'][t]) if any(x[1]==y[1] and x[5]>=y[5] and x[6]<=y[5]+len(y[3]) for y in pool)}
 return dict(A=a,B=top(b),C=top(c),D=top(b,valid))
pilotonly=len(sys.argv)==1
runs={} if pilotonly else rd(dst/'pilot.json')
for k in (pilot if pilotonly else prev):
 if k not in runs:runs[k]=rank(k)
dump('pilot.json' if pilotonly else 'all.json',runs)
