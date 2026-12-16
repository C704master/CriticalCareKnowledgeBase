from pathlib import Path
import re,json,shutil,ast,datetime,hashlib
base=Path(__file__).resolve().parents[1]
formal=base/"formal30"
audit=base/"redaction_review_20261202"
import sys
sys.path.insert(0,str(base))
from clinical_redaction import STRUCTURED, redact_text, staff_names
def loadfunc(path,name,scope):
    node,=[n for n in ast.parse(path.read_text('utf8')).body if isinstance(n,ast.FunctionDef) and n.name==name]
    exec(compile(ast.Module(body=[node],type_ignores=[]),str(path),'exec'),scope)
    return scope[name]
import socket
def offline(*args, **kwargs):
    raise RuntimeError("Network disabled during regression")
socket.socket.connect=offline
import freeze
assert freeze.redact is redact_text
new=loadfunc(formal/'prepare.py','clean',{'STRUCTURED':STRUCTURED,'redact':freeze.redact})
oldscope={'re':re}
loadfunc(audit/'freeze_before.py','redact',oldscope)
old=loadfunc(audit/'prepare_before.py','clean',oldscope)
cases=[
("签名：测试人甲。09:00 已复查","签名：[隐去]。09:00 已复查"),
("08:00 已停用某项支持，签名：测试人甲。09:00 未恢复","08:00 已停用某项支持，签名：[隐去]。09:00 未恢复"),
("记录（医生：测试人甲，会诊意见：继续观察，暂未恢复）。","记录（医生：[隐去]，会诊意见：继续观察，暂未恢复）。"),
("病案号：12345678。09:00 已复查","病案号：[隐去]。09:00 已复查"),
("10:00床旁复查，转入12床。","10:00床旁复查，转入该床。"),
("（10:47查房记录）","（10:47查房记录）"),
("签名：测试人甲09:00 未恢复","签名：[隐去]09:00 未恢复"),
("参加人员：测试人甲、测试人乙。11:00 未恢复","参加人员：[隐去]、[隐去]。11:00 未恢复"),
("联系方式：13800000000；家庭住址：测试路1号。","联系方式：[隐去]；家庭住址：[隐去]。"),
("测试甲副主任医师查房。","[隐去]副主任医师查房。"),
("未见医生查房记录。","未见医生查房记录。"),
("今测试甲副主任医师查房。","今[隐去]副主任医师查房。"),
("医生：建议复查。","医生：建议复查。"),
("姓名 测试人甲。病案号12345678。","姓名 [隐去]。病案号[隐去]。"),
("记录医师：测试甲主治医师、测试乙进修医师、责任护士。","记录医师：[隐去]主治医师、[隐去]进修医师、责任护士。"),
("未经集体讨论和核片医师审核","未经集体讨论和核片医师审核"),
("同意操作，授权医师对切除标本进行处置","同意操作，授权医师对切除标本进行处置"),
("同意操作，授权测试甲医师处置。","同意操作，授权[隐去]医师处置。"),
]
for v,w in cases:
    got=new(v);assert got==w,(got,w)
assert new('测试人甲','患者姓名')=='[隐去]'
assert new("超敏CRP(20261202)", "2026-12-02 rounds_record")=="超敏CRP(20261202)"
try:
    new("签名：测试人甲未恢复")
except ValueError:
    pass
else:
    raise AssertionError("ambiguous signature released")
assert new("某科（测试甲）。", known_staff=staff_names("测试甲副主任医师查房。"))=="某科（[隐去]）。"
assert new("某科（建议复查）。", known_staff={"测试甲"})=="某科（建议复查）。"
print('pilot passed',len(cases)+5)
def read(p):return json.loads(p.read_text('utf8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
manifest=read(formal/'manifest.json')
fields=[]; records=[]; failures=[]
for item in manifest:
 tag=item['tag'];src=read(formal/tag/'source.json');hist=read(formal/tag/'freeze.json')
 for label,fn,path in [('old',old,audit/'prepare_before.py'),('new',new,formal/'prepare.py')]:
  captured={};local=[]
  def clean(raw,*args,**kwargs):
   result=fn(raw,*args,**kwargs)
   local.append(dict(raw=raw,result=result))
   return result
  scope=dict(staff_names=staff_names,o=formal,rows={item['index']:src['row']},read=read,sha=sha,count=freeze.count,clean=clean,datetime=datetime,re=re,save=lambda p,obj:captured.update(obj))
  prepare=loadfunc(path,'prepare',scope)
  try:prepare((tag,item['index'],item['group']))
  except ValueError as exc:
   failures.append((tag,str(exc)));break
  if label=='old':
   assert captured==hist,tag
   before=local
  else:
   assert all(captured[k]==hist[k] for k in ['source_sha','kept','dropped','cutoff']),tag
   assert len(before)==len(local)
   for a,b,k in zip(before,local,[*captured['kept'],'question']):
    assert a['raw']==b['raw']
    fields.append(dict(tag=tag,key=k,raw=a['raw'],old=a['result'],new=b['result']))
   records.append(dict(tag=tag,fields=len(local),changed=sum(a['result']!=b['result'] for a,b in zip(before,local))))
assert not failures and len(records)==30
for tag, phrase in [
    ("F04", "未经集体讨论和核片医师审核"),
    ("F28", "同意操作，授权医师对切除标本进行处置"),
]:
    affected = [f for f in fields if f["tag"] == tag and phrase in f["raw"]]
    assert affected and all(f["new"].count(phrase) == f["raw"].count(phrase) for f in affected), tag
(audit/'fields.json').write_text(json.dumps(fields,ensure_ascii=False),encoding='utf8')
print('cases',len(records),'fields',len(fields),'changes',[(r['tag'],r['changed']) for r in records if r['changed']],'failures',failures)
from collections import Counter,defaultdict
from clinical_redaction import ROLE_PREFIX, NON_NAMES
fs=json.loads((audit/'fields.json').read_text('utf8'))
anchor=re.compile(r'(?<!\d)\d{1,2}:\d{2}(?::\d{2})?(?!\d)|未恢复|未见|未|无|停用|查房|会诊|审核|复查|床旁|监测|执行|建议|否认|拒绝|继续|下降|上升|给药|停药')
stats=Counter(); ids=defaultdict(set); missing=[]; tally=Counter()
for f in fs:
 for m in ROLE_PREFIX.finditer(f['raw']):
  a=m['name']
  if a not in NON_NAMES and not a.startswith(('未','无')) and m['role'] in ['副主任医师','主治医师','进修医师','管床护师']:
   ids[f['tag']].add(a[1:] if len(a)==4 and a.startswith('今') else a)
 for label in ['old','new']:
  lost=Counter(anchor.findall(f['raw']))-Counter(anchor.findall(f[label]))
  for t,n in lost.items():
   stats[(label,'时间' if ':' in t else t)]+=n
   if label=='new':missing.append((f['tag'],t,n))
 for t in ['床旁','查房记录','普会诊','住院急会诊','胃肠外科','重症医学科三','未见医生查房记录','管床护师','责任护士','进修医师','副主任医师']:
  delta=f['new'].count(t)-f['old'].count(t)
  if delta:tally[t]+=delta
print('losses',stats,'new lost',missing,'recovery',tally)
for tag,names in ids.items():
 for a in names:
  hits=[f['key'].split()[-1] for f in fs if f['tag']==tag and a in f['new']]
  if hits:print('possible residual',tag,len(a),hits)
print('candidates',sum(map(len,ids.values())))
print('untouched',sum(f['raw']==f['new'] for f in fs),'changed from old',sum(f['old']!=f['new'] for f in fs),'restored fields',sum(f['old']!=f['raw'] and f['new']==f['raw'] for f in fs))

assert not missing
assert all(not any(name in f['new'] for name in names for f in fs if f['tag']==tag) for tag,names in ids.items())
numeric = re.compile(r'\d+(?:\.\d+)?')
for f in fs:
    without_beds = re.sub(r"(?<![\d:])\d+[ \t]*床(?!旁|边|上|头|位)", "该床", f['raw'])
    assert numeric.findall(without_beds)==numeric.findall(f['new']), (f['tag'],f['key'])
    assert not re.search(r'1[3-9]\d{9}|(?<!\d)\d{17}[\dXx](?!\w)',f['new'])
print('time occurrences',sum(len(re.findall(r'(?<!\d)\d{1,2}:\d{2}(?::\d{2})?(?!\d)',f['raw'])) for f in fs))
print('time affected cases',sum(any(Counter(anchor.findall(f['raw']))-Counter(anchor.findall(f['old'])) for f in fs if f['tag']==item['tag']) for item in manifest))
for tag in ['F04','F28']:
    matches=[]
    for f in fs:
        if f['tag']==tag:
            for m in ROLE_PREFIX.finditer(f['raw']):
                if m['role']=='医师' and m['name'] not in NON_NAMES and len(m['name'])==2:
                    matches.append({'key':f['key'],'offset':m.start('name'),'context':f['raw'][max(0,m.start()-25):m.end()+25]})
    (audit/(tag+'_需复核.json')).write_text(json.dumps(matches,ensure_ascii=False),encoding='utf8')
