from pathlib import Path
import json,re,hashlib
D=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text('utf-8-sig'))
def req(dir):return read(next((dir/'calls').glob('*/request.json')))
def valid(p):
 try: j=read(p); return isinstance(j['issues'],list)
 except (OSError,ValueError,KeyError,TypeError):return False
table=[]
for name in list(read(D/'targets.json'))+['F11_control']:
 a=D/name
 old=req(a/'old');v7=req(a/'v7')
 assert old['messages'][-1]==v7['messages'][-1]
 assert {k:v for k,v in old.items() if k!='messages'}=={k:v for k,v in v7.items() if k!='messages'}
 assert v7['messages'][0]['content']==(D.parents[1]/'kb_revision_review/date_review_v7.txt').read_text('utf-8-sig')
 row={'case':name}
 for arm in ('old','v7'):
    z=a/arm
    row[arm+'_first_valid']=valid(z/'output.txt')
    row[arm+'_valid_output']=next((str(x.relative_to(D)) for x in (z/'output.txt',z/'supplement/output.txt',z/'long_budget/output.txt') if valid(x)),None)
 table.append(row)
report=D.parents[2]/'medical_rag_evaluation_review_20261127/核验与评阅_历史差异病例回放结果_20261204.md'
for link in re.findall(r'\]\(([^)]+)\)',report.read_text('utf-8-sig')):assert (report.parent/link).exists(),link
out=dict(pairs=len(table),old_first=sum(x['old_first_valid'] for x in table),v7_first=sum(x['v7_first_valid'] for x in table),old_available=sum(bool(x['old_valid_output']) for x in table),v7_available=sum(bool(x['v7_valid_output']) for x in table),items=table)
(D/'请求与结果核对.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
print({k:v for k,v in out.items() if k!='items'})
