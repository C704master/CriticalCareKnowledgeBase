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


from loop import normalize
import sys
bank=rd(dst/'chunks.json')
bank['E']={}
vs={}
for t in tags:
 bank['E'][t]=[]
 v=[]
 for m in 'BC':
  arr=np.load(dst/(m+t+'.npy'))
  for i,x in enumerate(bank[m][t]):
   if ('abnormal_labs_summary' in x[2])==(m=='C'):
    bank['E'][t].append(x);v.append(arr[i])
 vs[t]=np.stack(v)
 assert np.allclose(np.linalg.norm(vs[t],axis=1),1)
dump('chunks.json',bank)
def merge(rs):return list(dict.fromkeys(i for row in zip(*rs) for i in row))
def rank(k):
 t=k[:3]
 plans=prev[k]['plans'] or [(qs[k]['quote'],qs[k]['keys'])]
 query=[(model.encode('为这个句子生成表示以用于检索相关文章：'+q,normalize_embeddings=True),[normalize(w) for w in keys]) for q,keys in plans]
 def scores(c,v):
  return [.5*(v@u)+.5*np.array([sum(w in x[4] for w in keys)/max(1,len(keys)) for x in c]) for u,keys in query]
 def top(sc,valid=None):
  return merge([[int(i) for i in np.argsort(-a,kind='stable') if valid is None or i in valid][:200] for a in sc])[:200]

 return top(scores(bank['E'][t],vs[t]))
for mode in ('pilot','all'):
 runs=rd(dst/(mode+'.json'))
 for k in runs:
  runs[k]['E']=pilotrun[k]['E'] if mode=='all' and k in pilot else rank(k)
 dump(mode+'.json',runs)
 if mode=='pilot':
  pilotrun=runs
  assert all(len(x['E'])==200 for x in runs.values())
