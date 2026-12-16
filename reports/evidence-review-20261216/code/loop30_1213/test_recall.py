from loop import *
from collections import defaultdict
out=base/'recall_ab1214'
out.mkdir(exist_ok=True)
for n in [0,1,699,700,701,746,819,820,821,1400,1520,1521,2220,2221,9000]:
    line='测'*n
    end=0
    for j,s in windows(line):
        assert j<=end<j+len(s)
        end=j+len(s)
    assert end==n
print('boundaries passed',flush=True)
stats={}
for c in sorted((base/'B').glob('B??')):
    old=read(c/'chunks.json')
    byline=defaultdict(list)
    for i,(d,n,h,t,_,j) in enumerate(old):
        byline[n].append((i,j,t))
    keep=[]
    for n,parts in byline.items():
        line=''
        for i,j,t in parts:
            assert j<=len(line)
            line=line[:j]+t
        assert [(j,t) for i,j,t in parts]==[(k,line[k:k+820]) for k in range(0,len(line),700)]
        valid=dict(windows(line))
        for i,j,t in parts:
            if j in valid:
                assert t==valid[j]
                keep.append(i)
            else:assert j==parts[-1][1] and t==parts[-2][2][700:]
    stats[c.name]=dict(before=len(old),after=len(keep),keep=keep)
save(out/'coverage.json',stats)
print('all chunks',sum(x['before'] for x in stats.values()),sum(x['after'] for x in stats.values()),flush=True)
refs=read(base/'rank1214.json')
for tag in sorted({r['tag'] for r in refs}):
    c=base/'B'/tag
    idx=Index(read(c/'input.json')['patient'])
    old=read(c/'chunks.json')
    keep=stats[tag]['keep']
    assert [list(x) for x in idx.chunks]==[old[i] for i in keep]
    assert np.allclose(np.linalg.norm(idx.vec,axis=1),1,atol=1e-5)
    np.save(out/(tag+'.npy'),idx.vec,allow_pickle=False)
    for r in refs:
        if r['tag']!=tag:continue
        key=tag+'-'+str(r['i'])
        q=r['claim']
        ids=idx.query(q['claim'],q['keys'],q['days'],[],limit=None)
        fixed=[keep[j] for j in ids]
        assert set(fixed)==set(keep)
        save(out/(key+'.json'),dict(A=r['ids'],B=fixed))
        print(key, [old[i][1] for i in fixed[:5]],flush=True)
