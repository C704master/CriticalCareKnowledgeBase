from pathlib import Path
import json
root=Path(__file__).resolve().parent
for tag in ['B12','B18']:
 c=root/'B'/tag
 dst=root/'quarantine'/tag
 assert dst.is_dir() and (dst/'previous_input.json').exists()
 for status in c.glob('*/calls/*/*/status.json'):assert json.loads(status.read_text('utf8'))['state']!='in_flight'
 for q in c.iterdir():
    if q.name in ['source.json','trace.json','freeze.json','repeat.json','input.json']:continue
    assert q.resolve().parent==c.resolve() and dst.resolve().is_relative_to(root.resolve())
    assert not (dst/q.name).exists()
    q.rename(dst/q.name)
 print(c.name,'isolated')
