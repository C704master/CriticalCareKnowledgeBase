from loop import *
out=base/'recall_ab1214'
results=[]
for r in read(base/'rank1214.json'):
 tag=r['tag'];key=tag+'-'+str(r['i'])
 p=out/(key+'.json')
 files=[s/key/'plan/answer.txt' for s in (out,out/'retry',out/'retry2')]
 ans=next((x for x in files if x.exists()),None)
 if not ans or not p.exists():print('missing',key);continue
 plans=parse(ans.read_text('utf8'))
 assert all(len(t)==2 and isinstance(t[0],str) and isinstance(t[1],list) and all(isinstance(a,str) for a in t[1]) for t in plans)
 plans=list({(q,tuple(k)):(q,k) for q,k in plans}.values())
 ref=read(p)
 keep=read(out/'coverage.json')[tag]['keep']
 old=read(base/'B'/tag/'chunks.json')
 idx=Index.__new__(Index)
 idx.chunks=[old[i] for i in keep]
 idx.vec=np.load(out/(tag+'.npy'),allow_pickle=False)
 assert len(idx.chunks)==len(idx.vec) and np.allclose(np.linalg.norm(idx.vec,axis=1),1,atol=1e-5)
 def search(q,k):
    return [keep[i] for i in idx.query(q,k,r['claim']['days'],[],limit=None)]
 ranks=[search(q,k) for q,k in plans]
 fallback=not ranks
 if fallback:ranks=[ref['B']]
 def pool(n):return list(dict.fromkeys(j for row in ranks for j in row[:n]))
 order=list(dict.fromkeys(j for group in zip(*ranks) for j in group))
 def anchor(q,k):
    return ' '.join([w for w in k if w not in q]+[q])
 extra=[search(anchor(q,k),k) for q,k in plans] or ranks
 anchored=list(dict.fromkeys(j for group in zip(*extra) for j in group))
 mix=list(dict.fromkeys(ref['B'][:2]+order))
 result=dict(anchored=anchored,mix=mix,extra=extra,fallback=fallback,key=key,plans=plans,outcome=r['outcome'],**ref,C1=pool(1),C2=pool(2),merged=order,ranks=ranks)
 results.append(result)
 def show(ids):return [old[j][1] for j in ids]
 print(key,'B',show(ref['B'][:2]),'C1',show(pool(1)),'C2',show(pool(2)),'C5',show(order[:5]),flush=True)
save(out/'results.json',results)
