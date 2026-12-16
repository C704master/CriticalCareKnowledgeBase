from start import *
import ast
src=(raw/'五例长答盲核_20261213/pilot.py').read_text('utf8')
ex=ast.literal_eval(next(t.value for t in ast.parse(src).body if isinstance(t,ast.Assign) and getattr(t.targets[0],'id',None)=='ex'))
ex+='\n优先选出最关键的4项，不足则按实际返回，最多4项。q必须是含数字或事实的原答连续片段，保留Markdown，不能含换行且应能独立替换。无患者事实返回[]。'
def parse(s):return json.loads(re.sub(r'^\x60{3}(?:json)?\s*|\s*\x60{3}$','',s.strip()))
async def extract(c):
    ans=await first(c)
    f=read(c/'input.json')
    text=await call(c,'extract',ex,f['question']+'\n'+ans,2304)
    rows=parse(text)
    result=[]
    for q,claim,keys,days in rows:
        if q and ans.count(q)==1 and isinstance(keys,list) and isinstance(days,list):
            result.append(dict(q=q,claim=claim,keys=keys,days=days,offset=ans.index(q)))
    save(c/'claims.json',result)
    print(c.name,'extracted',len(rows),len(result),flush=True)
if __name__=='__main__':asyncio.run(main(extract))
