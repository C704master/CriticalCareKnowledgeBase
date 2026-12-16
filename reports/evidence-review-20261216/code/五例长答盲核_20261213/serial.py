import asyncio,json,sys,time
from pathlib import Path
from dotenv import dotenv_values
out=Path(__file__).resolve().parent
raw=out.parent
sys.path.insert(0,str(raw))
from pilot_transport import Transport,read,save
key=dotenv_values(raw.parents[1]/"t06_prompt_pilot_20261117/.env")["QWEN_TRIAL_API_KEY"]
async def main():
 dirs=[out/"证据包"/f"{case}/{n}.json" for case,n in [("F12","14"),("F11","16"),("F23","10")]]
 dirs+=sorted((out/"定点对照/证据包").glob("*/*.json"))
 dirs+=sorted((out/"证据包").glob("*/*.json"))
 for p in dict.fromkeys(dirs):
    base=p.parents[2]
    tag=p.parent.name
    num=p.stem
    addr=base/"串行"/tag/num
    orig=base/tag/f"row{num}.json"
    if orig.exists() or (addr/"结果.json").exists():continue
    payload=read(p)
    messages=[dict(role=k,content=payload[k]) for k in ("system","user")]
    try:
        ans=await Transport(addr,addr,key).call("verify",messages,max_tokens=512)
        save(addr/"结果.json",ans)
        print(tag,num,flush=True)
    except Exception as e:
        print(type(e).__name__,str(e),flush=True)
        if not (addr/"结果.json").exists():break
asyncio.run(main())
