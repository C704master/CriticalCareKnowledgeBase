import asyncio
from review import o,read,review
async def main():
 attempted=set()
 while len(attempted)<30:
  ready=[o/m['tag'] for m in read(o/'manifest.json') if m['tag'] not in attempted and all((o/m['tag']/a/'result.json').exists() for a in ('direct','static','loop'))]
  if not ready:await asyncio.sleep(6);continue
  for c in ready:
   try:await review(c);print('REVIEWED',c.name,flush=True)
   except Exception as e:print('REVIEW_FAIL',c.name,type(e).__name__,flush=True)
   attempted.add(c.name)
asyncio.run(main())
