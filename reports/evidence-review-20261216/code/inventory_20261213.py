from pathlib import Path
import subprocess,json,os,collections
from dotenv import dotenv_values
b=Path(__file__).resolve().parent
w=b.parents[1]
a=w/'archive_three_case_20261118/controlled_raw'
def read(f):return json.loads(f.read_text('utf-8-sig'))
old={str(read(p)['row']['pid']) for p in (b/'formal30').glob('F??/source.json')}
dev={str(read(a/(t+'.json'))['row']['pid']) for t in 'C8 C11 C35 C17 C27 C13 C31 C47 C12 C30 C32 C45 C46 C38 C49 C9 C48 T01 T09 T10'.split()}
prior={str(r['pid']) for r in read(a/'metadata.json')}
assert len(old)==30
e=dotenv_values(w/'db_context_freshness_20261116/.env')
sql="""SELECT DISTINCT JSON_OBJECT('pid',a.patient_id,'id',h.id,'d',a.archive_date,'s',s.summary_through_date,'q',trim(h.question),'t',h.create_time,'summary',length(trim(coalesce(s.post_transfer_condition,'')))>0)
FROM icu_daily_archive a JOIN icu_disease_summary s ON a.patient_id=s.patient_id
JOIN chat_history h ON a.patient_id=h.patient_id AND h.create_time>=a.archive_date AND h.create_time<a.archive_date+interval 1 day
WHERE a.origin='daily_job' AND a.archive_date>='2026-10-18' AND trim(h.question)<>''
AND EXISTS(SELECT 1 FROM icu_daily_archive b WHERE b.patient_id=a.patient_id AND b.archive_date=a.archive_date-interval 1 day AND b.origin='daily_job')
AND EXISTS(SELECT 1 FROM icu_daily_archive b WHERE b.patient_id=a.patient_id AND b.archive_date=a.archive_date-interval 2 day AND b.origin='daily_job');"""
r=subprocess.run(['mysql','--connect-timeout=12','--host='+e['DB_HOST'],'--port='+e['DB_PORT'],'--user='+e['DB_USER'],'--protocol=TCP','--default-character-set=utf8mb4','--batch','--raw','--skip-column-names','chat_history02'],input='START TRANSACTION READ ONLY;'+sql+'ROLLBACK;',capture_output=True,text=True,encoding='utf8',env={**os.environ,'MYSQL_PWD':e['DB_PASSWORD']},timeout=60)
if r.returncode:sys.exit(r.stderr[:12])
rows=[json.loads(line) for line in r.stdout.splitlines()]
result={}
def stats(name,rs):
 val=dict(records=len(rs),persons=len({str(i['pid']) for i in rs}),patient_days=len({(str(i['pid']),i['d']) for i in rs}),unique_questions=len({i['q'] for i in rs}),latest=max([i['d'] for i in rs],default=None))
 print(name,val)
 result[name]=val
print('prev',len(old),len(dev),len(prior))
stats('all',rows)
stats('legacy',[i for i in rows if i['s']==i['d'] or i['d']=='2026-11-01'])
strict=[i for i in rows if i['s']==i['d']]
stats('strict',strict)
stats('excluding30',[i for i in strict if str(i['pid']) not in old])
new=[i for i in strict if str(i['pid']) not in old|dev and i['summary']]
stats('new',new)
fresh=[i for i in new if str(i['pid']) not in prior]
stats('outside_prior',fresh)
stats('after_nov20',[i for i in fresh if i['d']>'2026-11-20'])
for term in ['护理','病程|交接|转出|抢救|checklist','变化|趋势|相比|昨日|较前|近三|恶化|改善|升高|下降','原因|考虑|判断|分析|评估|治疗方案']:
 import re
 stats(term,[i for i in fresh if re.search(term,i['q'],re.I)])
(b/'扩样只读盘点_20261213.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8')
stats('excluding_dev',[i for i in strict if str(i['pid']) not in old|dev])
stats('legacy_excluding_dev',[i for i in rows if str(i['pid']) not in old|dev and (i['s']==i['d'] or i['d']=='2026-11-01')])
print("old_without_match",len(old-{str(i['pid']) for i in rows}),"old_with_new_summary",len({str(i['pid']) for i in rows if str(i['pid']) in old and i['s']!=i['d']}-{str(i['pid']) for i in strict}))
def category(i):
 q=i['q']
 if re.search('变化|趋势|相比|昨日|较前|近三|恶化|改善|升高|下降|原因|考虑|判断|分析|评估|治疗方案',q):return 'reasoning'
 if re.search('病程|交接|转出|抢救|checklist',q,re.I):return 'record'
 if '护理' in q:return 'nursing'
 return 'other'
picked={}
for cat in ['reasoning','record','nursing']:
 for i in sorted(fresh,key=lambda x:(x['t'],x['id']),reverse=True):
    if category(i)==cat and str(i['pid']) not in picked and sum(v['group']==cat for v in picked.values())<3:
        picked[str(i['pid'])]=dict(group=cat,id=i['id'],date=i['d'])
print('first pilot',collections.Counter(i['group'] for i in picked.values()))
file=b/'首批扩样候选定位_20261213.json'
if not file.exists():file.write_text(json.dumps(list(picked.values()),indent=2),'utf8')
(b/'扩样只读盘点_20261213.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8')
