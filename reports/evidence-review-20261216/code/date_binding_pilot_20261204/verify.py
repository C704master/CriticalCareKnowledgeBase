import json,re
from pathlib import Path
from collections import Counter
from run import D,raw,read,save
def audit():
    output={}
    for t in ('F01','F12','F14','F15','F20','F23','F27','F30'):
        source=read(raw/'archive_only_30'/t/'freeze.json')['prefix']
        for p in sorted((D/t).rglob('output.txt')):
            if p.parent.name=='first':continue
            obj=read(next((p.parent/'calls').glob('*/request.json')))
            expected=json.loads(obj['messages'][-1]['content'])['陈述']
            rows=json.loads(re.sub(r'^\s*```(?:json)?\s*|\s*```\s*$','',p.read_text('utf8')))
            assert len(rows)==len(expected) and set(str(z['i']) for z in rows)==set(expected)
            for z in rows:
                assert z['label'] in ('支持','时点错误','依据不足','无绑定主张')
                z['quote_ok']=not z['quote'] or z['quote'] in source
                z['item']=expected[str(z['i'])]
            output[str(p.relative_to(D))]=rows
    save(D/'引文与覆盖检查.json',output)
    for k,v in output.items():
        if '全文扫描' in k:
            for z in v:
                if '08:03记录Scr 149' in z['item'] or '仍依赖多泵' in z['item']:print(k,z['label'],z['reason'])
        else:print(k,[(z['label'],z['quote_ok']) for z in v])
    for category in ('first','check','check_v2','全文扫描','事后定位复核'):
        files=[p for p in D.rglob('status.json') if category in p.relative_to(D).parts]
        times=[];p_in=p_out=0
        for path in files:
            s=read(path)
            if s['state']=='completed':
                times.append(s['elapsed_seconds'])
                p_in+=s['usage']['prompt_tokens'];p_out+=s['usage']['completion_tokens']
        print(category,len(files),len(times),p_in,p_out,round(sum(times),2))
if __name__=='__main__':audit()
