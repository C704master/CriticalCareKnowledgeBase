import json,sys,re
from pathlib import Path
d=Path(__file__).parent
for name in sys.argv[1:]:
 print(name)
 for arm in ('old','v7'):
    p=d/name/arm/'output.txt'
    if not p.exists():print(arm,'pending');continue
    t=p.read_text('utf8')
    try:j=json.loads(t)
    except ValueError:
        print('invalid JSON',end=' ');
        try:j=json.loads(t.strip().strip(chr(96)).removeprefix('json'))
        except ValueError:continue
    print(arm, ' | '.join(str(i.get('limit',''))[:62] for i in j['issues']) or 'no issues')
