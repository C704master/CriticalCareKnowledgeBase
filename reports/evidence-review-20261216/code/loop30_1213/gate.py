from pathlib import Path
import json,re,sys,datetime
base=Path(__file__).resolve().parent/'B'
def read(p):return json.loads(p.read_text('utf8'))
for c in sorted(base.glob('B??')):
 f=read(c/'freeze.json')
 cut=datetime.datetime.fromisoformat(f['cutoff'])
 today=cut.date().isoformat()
 yesterday=(cut.date()-datetime.timedelta(days=1)).isoformat()
 clock=cut.strftime('%H:%M')
 def mask(s):
    s=re.sub(r'(?:[\u4e00-\u9fff]{2,16}医院|(?:患者|病人)[\u4e00-\u9fff]{2,4}(?=[，,]\s*[男女])|(?:遵|医嘱|请示|经|通知|汇报|遵医嘱|告知|联系)[（(][\u4e00-\u9fff/、 ]{2,18}[）)]|[（(][\u4e00-\u9fff]{2,4}[/、][\u4e00-\u9fff]{2,4}[）)]|[\u4e00-\u9fff]{2,4}(?=主任医师|副主任医师|主治医师|医生|医师)|(?<!\d)\d{8,})','[隐去]',s)
    s=re.sub(r'[\u4e00-\u9fff]{2,4}(?=主任查房|主任指示|教授查房|护士长查房)','[隐去]',s)
    return re.sub(r'(?m)^.*(?:操作者|操作人员|参加人员|记录者|研究生|住址|联系电话|联系人|患者家属姓名|签字).*$','[身份栏隐去]',s)
 q=mask(f['question'])
 omitted=[]
 parts=[]
 for j,section in enumerate(re.split(r'(?m)(?=^【(?:摘要 |20\d\d-\d\d-\d\d [a-z_]+】))',f['patient'])):
    if not section:continue
    h,_,body=section.partition('\n')
    if yesterday in h and clock<'07:00' and any(k in h for k in ['monitoring_data','orders_execution']) and re.search(r'0[0-6]:\d\d|全天|24h',body):
        omitted.append(h);continue
    if today in h and any(t>=clock for t in re.findall(r'(?<!\d)([012]\d:\d\d)',body)):
        omitted.append(h);continue
    parts.append(mask(section))
 patient=''.join(parts)
 s='临床截止点 '+f['cutoff']+'。原问题：'+q+'\n患者概要及三日日档：\n'+patient
 suspects=re.findall(r'(?:姓名|病案号|住院号|床号|电话|联系人|身份证|患者ID)[：:]\s*[^【\[\s_]|医院|(?<!\d)\d{8,}|遵[（(][^\]）)]{2,12}[）)]|患者[\u4e00-\u9fff]{2,4}[，,][男女]',s)
 t=read(c/'trace.json')
 keep=[v for v in t if v['status']=='keep' and v.get('display',v['source']) in patient]
 neg=[v for v in t if v['status']=='future' and v['source'] not in patient]
 entry=dict(cutoff=f['cutoff'],question=q,patient=patient,user=s,omitted=omitted,keep=keep[:1] or [next(l[:72] for l in patient.splitlines() if l and not l.startswith('【'))],excluded=neg[:1],suspects=suspects)
 role=r'([\u4e00-\u9fff]{2,4})(?=管床护士|责任护士|规培生|实习生|实习医师|进修医师|住院医师|主治医生|副主任|管床医生|规培医师|住院医生|主刀|管床护师|主任查房|主任指示|麻醉师|护士长|医师查房|医师签字|医师会诊|副教授|教授查房)'
 extra=r'(?:手术记录|查房记录|病程记录|抢救记录|会诊记录|操作记录|交班记录|接班记录|转科记录)([\u4e00-\u9fff]{2,3})(?=[。；，\n])|(?:术者|手术者|助手|麻醉者|签署人|会诊者|记录人)[：: ]+([\u4e00-\u9fff]{2,4})'
 for pat in (extra,role):
    serialized=json.dumps(entry,ensure_ascii=False)
    names={next(v for v in a.groups() if v) for a in re.finditer(pat,serialized)}-{'核实'}
    for name in names:serialized=serialized.replace(name,'[隐去]')
    entry=json.loads(serialized)
 print(c.name,len(s),omitted,len(keep),len(neg),len(suspects))
 path=c/'input.json'
 if path.exists() and (c/'first').exists():assert read(path)==entry
 else:path.write_text(json.dumps(entry,ensure_ascii=False),'utf8')
