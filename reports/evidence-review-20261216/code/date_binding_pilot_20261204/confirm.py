import asyncio
from run import run
from v2 import check
async def main():
    await run('F14')
    await check('F14')
asyncio.run(main())
