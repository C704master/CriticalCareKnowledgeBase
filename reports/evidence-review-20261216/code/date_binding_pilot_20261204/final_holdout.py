from run import *
from v2 import check as audit_v2
from guard import check as guard_check
from series import inspect
async def main():
    await run('F15')
    t='F15'
    f=read(raw/'archive_only_30'/t/'freeze.json')
    ans=(D/t/'first/output.txt').read_text('utf8')
    save(D/t/'规则全文提醒.json',guard_check(ans,f))
    save(D/t/'并列时间窗_冻结后.json',inspect(ans,f))
    await audit_v2(t)
asyncio.run(main())
