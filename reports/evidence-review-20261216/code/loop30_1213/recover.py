from loop import *
import shutil
from datetime import datetime
from start import sem
async def batch(low,high):
    tasks=[]
    for n in range(low,high+1):
        c=base/'B'/f'B{n:02}'
        if (c/'results.json').exists():continue
        assert not read(c/'input.json')['suspects']
        responses=list(c.glob('first/calls/*/*/response.json'))
        if responses and read(responses[-1])['finish_reason']=='length' and not (c/'first_truncated').exists():
            (c/'first').rename(c/'first_truncated')
        for d in c.iterdir():
            if not d.is_dir():continue
            stats=[read(p) for p in d.glob('calls/*/*/status.json')]
            assert not any(s['state']=='in_flight' for s in stats),c.name
            if len(stats)==2 and all(s.get('reason') in ('http_status_502','http_status_503','http_status_504') for s in stats):
                dest=base/'failed_gateway'/c.name/d.name
                dest.parent.mkdir(parents=True,exist_ok=True)
                if not dest.exists() and d.resolve().parent==c.resolve() and dest.resolve().is_relative_to(base.resolve()):
                    d.rename(dest)
        tasks.append(c)
    async def safe(c):
        try:await run_case(c);print(c.name,'done',flush=True)
        except Exception as e:print(c.name,type(e).__name__,str(e)[:90],flush=True)
    await asyncio.gather(*(safe(c) for c in tasks))
async def restore():
    for low,high in [(4,10),(11,20),(21,30)]:
        print('batch',low,high,flush=True)
        await batch(low,high)
if __name__=='__main__':asyncio.run(restore())
