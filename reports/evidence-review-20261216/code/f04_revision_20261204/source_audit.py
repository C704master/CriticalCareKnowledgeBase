from pathlib import Path
import json,re,hashlib
d=Path(__file__).resolve().parent
def get(p):return json.loads(p.read_text('utf-8-sig'))
ev=get(d/'C/evidence.json')
ledger=[]
for dest in sorted((d/'C').glob('query*')):
    i=dest.name[5:]
    ranking=get(dest/'order.json')
    sl=get(dest/'shortlist.json')
    out=(d/f'C/select{i}/output.txt').read_text('utf8').strip().removeprefix('```json').removesuffix('```')
    picked={x['编号']:x for x in json.loads(out)['选择']}
    for num,s in enumerate(sl,1):
        row=picked.get(num)
        if row:
            reason=row['理由']
        elif '气囊' not in s['title'] and '套囊' not in s['title']:
            reason='研究侧复核：非气囊测压主题或未直接回答监测间隔；模型未返回单项排除理由。'
        else:
            reason='研究侧复核：主题相关；留查全文。模型未返回单项排除理由。'
        ledger.append(dict(query=i,rank=ranking.index(s['uid'])+1,number=num,uid=s['uid'],fid=s['fragment_id'],selected=bool(row),reason=reason))
(d/'候选去向.json').write_text(json.dumps(ledger,ensure_ascii=False,indent=2),'utf8')
for e in ev:
    assert e['选证']['原句'] in e['相邻原文']
print('核对',len(ev),'条，候选挂载行',len(ledger))
