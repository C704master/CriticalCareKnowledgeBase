from run import *
hist=raw/'answer_form_classified_v1/pilot_three/综合题首答验收_20261203'
files={'F23':hist/'首答日期版/F23/首答.md','F30':hist/'冻结流程独立验收_F30/首答原稿.md'}
async def scan(tag,path):
    src=read(raw/'archive_only_30'/tag/'freeze.json')['prefix']
    ans=path.read_text('utf8')
    items=[s.strip() for s in re.split(r'[。；;\n]',ans) if re.search(r'\d月|\d[-/.]\d|\d[:：]\d|今日|昨日|当日|目前|当前|今晨|仍依赖',s)]
    dest=D/tag/'全文扫描'
    save(dest/'items.json',items)
    for start in range(0,len(items),8):
        msgs=[m('system',system)]
        for inp,out in examples:msgs.extend([m('user',inp),m('assistant',out)])
        msgs.append(m('user',dict(病例=src,陈述=dict(enumerate(items[start:start+8],start+1)))))
        await call(dest/str(start),msgs,2600)
async def main():
    await asyncio.gather(*(scan(t,p) for t,p in files.items()))
asyncio.run(main())
