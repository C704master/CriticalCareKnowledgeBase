from v2 import *
async def main():
    tag='F12'
    s=(D/tag/'first/output.txt').read_text('utf8')
    excerpt=next(part for part in re.split('[。；]',s) if '18:30–18:33' in part)
    context=read(raw/'archive_only_30'/tag/'freeze.json')['prefix']
    msgs=[m('system',sys2)]
    for inp,out in examples+[extra]:msgs.extend([m('user',inp),m('assistant',out)])
    msgs.append(m('user',dict(病例=context,陈述={1:excerpt})))
    await call(D/tag/'事后定位复核',msgs,1600)
asyncio.run(main())
