from pathlib import Path
import json,hashlib,re,statistics,collections
def rd(p):return json.loads(Path(p).read_text('utf8'))
tags=['B14','B21','B26']
def inputs(t):return rd('B/'+t+'/input.json')
def ans(t):return Path('B/'+t+'/first/answer.txt').read_text('utf8').splitlines()
def pat(t):return inputs(t)['patient'].splitlines()
root=Path('claim_reference_v1')
out=Path('name_A_1214')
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
v=model.encode([ix['B14'].chunks[0][2]+' '+ix['B14'].chunks[0][3]],normalize_embeddings=True,show_progress_bar=False)
assert v[0]@ix['B14'].vec[0]>.9999

previous=rd('single_evidence_v1/recall.json')
assert {r['key'] for r in previous}=={rid(r) for r in rows}
ranks={}
for t in tags:
 a=[r for r in previous if r['case']==t]
 idx=ix[t]
 for r in a:
  ids=idx.query(r['quote'],r['keys'],[],[],limit=10)
  assert ids[0]==r['chunk']
  ranks[r['key']]=ids
 print(t,'hybrid replay ok',len(a),flush=True)
(out/'baseline.json').write_text(json.dumps(ranks),'utf8')
from pathlib import Path
import json,hashlib,re,statistics,collections
def rd(p):return json.loads(Path(p).read_text('utf8'))
tags=['B14','B21','B26']
def inputs(t):return rd('B/'+t+'/input.json')
def ans(t):return Path('B/'+t+'/first/answer.txt').read_text('utf8').splitlines()
def pat(t):return inputs(t)['patient'].splitlines()
root=Path('claim_reference_v1')
out=Path('name_A_1214')
def jl(p):return [json.loads(x) for x in p.read_text('utf8').splitlines() if x]
rows=jl(Path('number_lines_v1/candidates.jsonl'))
def rid(x):return x['case']+'-'+str(x['line'])

import unicodedata
def norm(s):
 return ''.join(unicodedata.normalize('NFKC',s).casefold().split())
def names_from_row(header,s,lab):
 if 'monitoring_data' in header:
  m=re.match(r'^\s*([^：:]{1,42})[：:]\s*\d{1,2}:\d{2}',s)
  if m:
   yield re.sub(r'\s+[a-zA-Z%℃μ°/₂0-9]+$', '',m[1].strip())
 if lab and 'abnormal_labs_summary' in header:
  for f in re.split('[：；;，,]',s):
   m=re.match(r'^\s*([A-Za-z一-龥][A-Za-z一-龥0-9\-]{0,19})(?:[（(][^()（）]{1,16}[)）])?\s+(?=[<>≤≥]?\d)',f)
   if m:yield m[1]
def search(t,lab):
 chunks=rd(root/(t+'.chunks.json'))
 vocab=collections.defaultdict(set)
 for i,(_,n,h,s,*_) in enumerate(chunks):
  for name in names_from_row(h,s,lab):
   vocab[norm(name)].add(i)
 indexed=[norm(x[3]) for x in chunks]
 ret={}
 for x in rows:
  if x['case']!=t:continue
  q=norm(x['quote'])
  keys=[k for k in vocab if k in q]
  primary=set().union(*(vocab[k] for k in keys))
  ids=sorted(primary)+[i for i,s in enumerate(indexed) if i not in primary and any(k in s for k in keys)]
  ret[rid(x)]=dict(keys=keys,ids=ids)
 return ret,{k:sorted(v) for k,v in vocab.items()}
import csv
versions={'原混合':{k:dict(keys=[],ids=v) for k,v in rd(out/'baseline.json').items()}}
vocab={}
for variant,lab in [('A监测',False),('A监测加检验',True)]:
 versions[variant]={};vocab[variant]={}
 for t in tags:
  ret,v=search(t,lab)
  versions[variant].update(ret);vocab[variant][t]=v
assert all(set(z)=={rid(x) for x in rows} for z in versions.values())
gold=[x for x in jl(root/'reference.jsonl') if rid(x) in versions['原混合']]
assert len(gold)==83 and sum(len(set(x['evidence'])) for x in gold)==155
ch={t:rd(root/(t+'.chunks.json')) for t in tags}
def test(g,version,limit):
 r=versions[version][rid(g)]
 got={ch[g['case']][j][1] for j in r['ids'][:limit]}
 need=set(g['evidence'])
 return len(need&got),int(need<=got),sorted(need-got)
summary={}
for variant in versions:
 summary[variant]={}
 for k in [1,5,10]+([None] if variant!='原混合' else []):
  data=[test(g,variant,k) for g in gold]
  cur=[sum(x[j] for x in data) for j in range(2)]
  print(variant,k,cur)
  summary[variant][str(k)]=cur
for name,x in [('versions',versions),('summary',summary),('vocab',vocab)]:
 (out/(name+'.json')).write_text(json.dumps(x,ensure_ascii=False,indent=1),'utf8')
with (out/'逐项复核.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f)
 w.writerow(['编号','首答行','指标','登记行','监测命中名称','监测加检验命中名称','原混合前五缺行','监测前五缺行','监测加检验前五缺行','监测全部缺行','监测加检验全部缺行'])
 for g in gold:
  w.writerow([g['id'],rid(g),g['metric'],g['evidence']]+[versions[z][rid(g)]['keys'] for z in list(versions)[1:]]+[test(g,z,5)[2] for z in versions]+[test(g,z,None)[2] for z in list(versions)[1:]])
