from pathlib import Path
import json,re
root=Path(__file__).resolve().parent
b=root/'B'
pat=r'(?:手术记录|查房记录|病程记录|抢救记录|会诊记录|操作记录|交班记录|接班记录|转科记录)([\u4e00-\u9fff]{2,3})(?=[。；，\n])|(?:术者|手术者|助手|麻醉者|签署人|会诊者|记录人)[：: ]+([\u4e00-\u9fff]{2,4})'
for c in sorted(b.glob('B??')):
 p=c/'input.json'
 s=p.read_text('utf8')
 names={a or x for a,x in re.findall(pat,s)}-{'核实'}
 if not names:continue
 dst=root/'quarantine'/c.name
 dst.mkdir(exist_ok=True)
 assert not (dst/'input.json').exists()
 for status in c.glob('*/calls/*/*/status.json'):assert json.loads(status.read_text('utf8'))['state']!='in_flight'
 for q in c.iterdir():
    if q.name in ['source.json','trace.json','freeze.json','repeat.json']:continue
    assert q.resolve().parent==c.resolve() and dst.resolve().is_relative_to(root.resolve())
    q.rename(dst/q.name)
 for name in names:s=s.replace(name,'[隐去]')
 p.write_text(s,'utf8')
 print(c.name,len(names))
