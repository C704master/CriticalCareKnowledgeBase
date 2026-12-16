from base import *
from branches import branch,plan
async def recover(group):
    # Retain the original physical attempt. Restore exactly the same review prompt.
    original=D/group/'review'
    req=read(original/'calls/01_call/request.json')
    body=json.loads(req['messages'][-1]['content'])
    status=read(original/'calls/01_call/attempt_01/status.json')
    if status['state']=='completed':
        text=read(original/'calls/01_call/attempt_01/response.json')['message']['content']
    else:
        resp=original/'calls/01_call/attempt_01/response.json'
        truncated=resp.exists() and read(resp)['finish_reason']=='length'
        assert truncated or status['state']=='cancelled'
        budget=6200 if truncated else req['max_tokens']
        try:
            text=await call(group+'/review_retry',req['messages'],budget)
        except Exception:
            path=D/group/'review_retry/calls/01_call/attempt_01/response.json'
            if budget==6200 or not path.exists() or read(path)['finish_reason']!='length':raise
            text=await call(group+'/review_extended',req['messages'],6200)
    from branches import messages
    revision=read(D/'probe_condition/revision/calls/01_call/request.json')
    msg=[revision['messages'][0],dict(role='user',content=json.dumps(dict(**body,评阅=text),ensure_ascii=False))]
    await call(group+'/revision',msg,revision['max_tokens'])
if __name__=='__main__':asyncio.run(recover(sys.argv[1]))
