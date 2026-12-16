import asyncio
import sys
from review import o,read,review
async def main():
 attempted=set()
 parity=int(sys.argv[1])
 while len(attempted)<15:
  ready=[o/m['tag'] for m in read(o/'manifest.json') if int(m['tag'][1:])%2==parity and m['tag'] not in attempted and all((o/m['tag']/a/'result.json').exists() for a in ('direct','static','loop'))]
  if not ready:await asyncio.sleep(6);continue
  for c in ready:
   try:await review(c);print('REVIEWED',c.name,flush=True)
   except Exception as e:print('REVIEW_FAIL',c.name,type(e).__name__,flush=True)
   attempted.add(c.name)
asyncio.run(main())
