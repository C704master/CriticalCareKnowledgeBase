from pathlib import Path
import sys,json,re,asyncio
from dotenv import dotenv_values
base=Path(__file__).resolve().parent
raw=base.parent
sys.path.insert(0,str(raw))
from pilot_transport import Transport,read,save
key=dotenv_values(raw.parents[1]/'t06_prompt_pilot_20261117/.env')['QWEN_TRIAL_API_KEY']
sem=asyncio.Semaphore(4)
async def call(c,stage,system,user,budget):
    d=c/stage
    d.mkdir(exist_ok=True,parents=True)
    msg=([dict(role='system',content=system)] if system else [])+[dict(role='user',content=user)]
    async with sem:
        ans=await Transport(d,d,key).call(stage,msg,max_tokens=budget)
    (d/'answer.txt').write_text(ans['content'],'utf8')
    return ans['content']
async def first(c):
    f=read(c/'input.json')
    assert not f['suspects']
    return await call(c,'first',None,f['user'],8192 if c.name=='B12' or (c/'first_truncated').exists() else 4096)
async def main(fn):
    async def safe(n):
        c=base/'B'/f'B{n:02}'
        try:await fn(c);print(c.name,'done',flush=True)
        except Exception as e:print(c.name,type(e).__name__,str(e)[:80],flush=True)
    await asyncio.gather(*(safe(n) for n in range(int(sys.argv[1]),int(sys.argv[2])+1)))
if __name__=='__main__':asyncio.run(main(first))
