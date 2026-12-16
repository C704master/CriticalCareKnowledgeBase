from pathlib import Path
import sys,re,json,datetime,subprocess,os,concurrent.futures
from dotenv import dotenv_values
o=Path(__file__).resolve().parent;sys.path.insert(0,str(o.parent))
from freeze import read,save,count,sha,redact,W
from clinical_redaction import STRUCTURED, staff_names
d=W/'archive_three_case_20261118/controlled_raw';rows=read(d/'metadata.json')
groups={'护理重点':[3,21,43,50,51,88,64,71,74,75],'病程与交接':[67,68,69,58,87,95,98,139,113,114,115,123],'具体判断与方案':[53,57,81,92,104,120,127,134]}
e=dotenv_values(W/'db_context_freshness_20261116/.env')
def query(sql):
 r=subprocess.run(['mysql','--connect-timeout=15','--host='+e['DB_HOST'],'--port='+e['DB_PORT'],'--user='+e['DB_USER'],'--protocol=TCP','--default-character-set=utf8mb4','--batch','--raw','--skip-column-names'],input='SET SESSION TRANSACTION READ ONLY;START TRANSACTION READ ONLY;'+sql+';ROLLBACK;',capture_output=True,text=True,encoding='utf8',env={**os.environ,'MYSQL_PWD':e['DB_PASSWORD']},timeout=80)
 if r.returncode:raise RuntimeError('read_only_query_failed')
 return [json.loads(z) for z in r.stdout.splitlines()]
def cols(keys):return ','.join("'"+k+"',"+k for k in keys)

def clean(v, field=None, known_staff=()):
 if field and STRUCTURED.fullmatch(field):
  return '[隐去]'
 day, _, key = (field or '').partition(' ')
 if key and STRUCTURED.fullmatch(key):
  return '[隐去]'
 return redact(v, record_day=day, known_staff=known_staff)

def prepare(item, *, cutoff_trace=None, trial_output=None, glucose_source=None, whole_source=None):
 if (cutoff_trace is None) != (trial_output is None):
  raise ValueError('cutoff trial requires both a trace and a separate output file')
 tag,i,g=item;r=rows[i];day=r['d'];cut=r['t'];clock=cut[11:16];lit="CONVERT(UNHEX('"+str(r['pid']).encode().hex()+"') USING utf8mb4)";c=o/tag
 if trial_output is not None:
  if trial_output.resolve() == (c/'freeze.json').resolve():
   raise ValueError('cutoff trial must preserve the historical freeze')
 src=c/'source.json'
 if not src.exists() or read(src)['row']['id']!=r['id']:
  if trial_output is not None:
   raise ValueError('cutoff trial requires a matching frozen source')
  fields=['archive_date','rounds_record','progress_record','abnormal_labs_summary','monitoring_data','orders_execution']
  ds=query('SELECT JSON_OBJECT('+cols(fields)+') FROM chat_history02.icu_daily_archive WHERE origin=\'daily_job\' AND patient_id='+lit+" AND archive_date BETWEEN DATE_SUB('"+day+"',INTERVAL 2 DAY) AND '"+day+"' ORDER BY archive_date")
  ss=query('SELECT JSON_OBJECT('+cols(['summary_through_date','transfer_before_or_reason','post_transfer_condition'])+') FROM chat_history02.icu_disease_summary WHERE patient_id='+lit)
  save(src,dict(row=r,ds=ds,ss=ss))
 x=read(src);ds=x['ds'];ss=x['ss'][0];assert [a['archive_date'] for a in ds]==[(datetime.date.fromisoformat(day)-datetime.timedelta(days=n)).isoformat() for n in (2,1,0)]
 if whole_source is not None:
  from whole_cutoff import render_source
  if trial_output is None or whole_source['case_sha']!=sha(src):
   raise ValueError('whole-input trial requires an isolated output and a matching source')
  p,audit=render_source(x,whole_source['rows'],clean,staff_names)
  q=clean(r['q'])
  prefix='临床截止点 '+cut+'。原问题：'+q+'\n患者概要及三日日档：\n'+p+'\n知识库证据：\n'
  save(trial_output,dict(question=q,cutoff=cut,patient=p,prefix=prefix,source_sha=sha(src),patient_question_tokens=count(p+q)))
  cutoff_trace.append(audit)
  return
 parts=[];kept=[];dropped=[]
 if glucose_source is not None and (trial_output is None or glucose_source['source_sha']!=sha(src)):
  raise ValueError('bedside source must match this frozen case and trial')
 if cutoff_trace is None:
  cutoff_trace=[]
 def add(k,v):
  if v and v.strip():parts.append((k, v));kept.append(k)
 shown_glucose=set()
 def add_glucose(event):
  cutoff_trace.append(event)
  if event['status']=='keep':
   key=(event['event_day'],event['source'],event['unit'])
   if key in shown_glucose:return
   shown_glucose.add(key)
   basis='按跨午夜序列推定' if event['inferred'] else '按源记录行日期'
   add(event['event_day']+' monitoring_data',f"血糖：{event['source']} {event['unit']}（{basis}，源记录行日期 {event['record_day']}）")
 if ss['summary_through_date']<=day:add('摘要 转入原因',(ss['transfer_before_or_reason'] or '').split('注：')[0])
 add('摘要 转入后病情','\n'.join(s for s in (ss['post_transfer_condition'] or '').splitlines() if re.match(r'^20\d\d-\d\d-\d\d',s) and s[:10]<day and not re.search(r'次晨|次日|翌日|附晨|跨夜',s)))
 for a in ds:
  date=a['archive_date']
  raw_series=glucose_source['days'].get(date) if glucose_source else None
  if raw_series and date in (ds[1]['archive_date'],day):
   from cutoff_trial import glucose_events
   unknown=False
   for event in glucose_events(date,raw_series['entries'],datetime.datetime.fromisoformat(cut),raw_series['unit']):
    add_glucose(event)
    unknown |= event['status']=='unknown'
   if unknown:add(date+' monitoring_data','部分床旁血糖测量日期或截止时可见性待核')
  if date==day:
   from cutoff_trial import filter_day
   notices=set()
   for event in filter_day(a, datetime.datetime.fromisoformat(cut)):
    if event['metric']=='血糖' and 'event_day' in event:
     if not raw_series:
      add_glucose(event)
      if event['status']=='unknown' and '血糖' not in notices:
       add(date+' monitoring_data','部分床旁血糖测量日期或截止时可见性待核');notices.add('血糖')
     continue
    cutoff_trace.append(event)
    field=event['field']
    if event['status']=='keep':
     add(date+' '+field, (event['metric']+'：' if event['metric'] else '')+event.get('display',event['source']))
    elif event['status']=='unknown' and field not in notices:
     add(date+' '+field,'截止时是否可见未确认（该字段部分记录）')
     notices.add(field)
   continue
  for k,v in a.items():
   if k=='archive_date' or not v:continue
   if date<day:
    if k=='monitoring_data' and date==ds[1]['archive_date']:
     from cutoff_trial import filter_day
     # Route timestamped glucose sections through the cutoff too, so raw
     # supplementation cannot leave an unfiltered duplicate in yesterday's text.
     for sec in re.findall(r'(?:^|(?<=[。；;\n]))\s*血糖[：:][^。；;\n]+',v):
      if not re.search(r'\d{1,2}:\d{2}',sec):continue
      if not raw_series:
       for ev in filter_day({'archive_date':date,k:sec},datetime.datetime.fromisoformat(cut)):
        if ev['metric']=='血糖' and 'event_day' in ev:add_glucose(ev)
      v=v.replace(sec,'（逐时血糖另按截止点筛选）',1)
    if date==ds[1]['archive_date'] and clock<'08:00' and re.search('次日|次晨|翌日|跨日|跨夜|附晨',v):dropped.append([date,k,'跨日归属']);continue
    add(date+' '+k,v);continue
 names = staff_names(r['q'])
 for _, value in parts:
  names.update(staff_names(value))
 p='\n'.join('【'+key+'】\n'+clean(value, key, names) for key, value in parts)
 q=clean(r['q'], known_staff=names)
 prefix='临床截止点 '+cut+'。原问题：'+q+'\n患者概要及三日日档：\n'+p+'\n知识库证据：\n'
 out=trial_output or c/'freeze.json'
 save(out,dict(question=q,cutoff=cut,patient=p,prefix=prefix,patient_question_tokens=count(p+q),kept=kept,dropped=dropped,source_sha=sha(src),group=g))
 return dict(tag=tag,index=i,group=g,question=q,cutoff=cut,tokens=count(p+q),sha=sha(out),current_fields=sum(k.startswith(day) for k in kept))
if __name__ == '__main__':
 items=[('F%02d'%n,i,g) for n,(g,i) in enumerate(((g,i) for g,ids in groups.items() for i in ids),1)]
 old={str(read(d/(t+'.json'))['row']['pid']) for t in 'C8 C11 C35 C17 C27 C13 C31 C47 C12 C30 C32 C45 C46 C38 C49 C9 C48 T01 T09 T10'.split()};pids={str(rows[i]['pid']) for _,i,_ in items};assert len(pids)==30 and not pids&old
 with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:manifest=list(ex.map(prepare,items))
 save(o/'manifest.json',manifest)
 for x in manifest:print(x['tag'],x['cutoff'],x['tokens'],x['current_fields'],x['question'][:50])
