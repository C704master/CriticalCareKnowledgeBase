"""Offline alerts on source granularity; retain original answers. Rules cover two families only."""
from run import D,raw,read,save,re
from pathlib import Path
from collections import defaultdict
import unicodedata
def normalize(s):
    return unicodedata.normalize('NFKC',s).lower().replace(' ','')
def sections(patient):
    data=defaultdict(list)
    key=None
    for line in patient.splitlines():
        header=re.fullmatch(r'【(\d{4}-\d{2}-\d{2}) (\w+)】',line)
        if header:key=header.groups()
        elif line.startswith('【'):key=None
        elif key and line.strip():data[key].append(line)
    return data
metrics={'肌酐':r'肌酐|(?<![a-z])scr(?![a-z])','乳酸':r'乳酸(?!脱氢)|(?<![a-z])lac(?![a-z])','降钙素原':r'降钙素原|(?<![a-z])pct(?![a-z])','血红蛋白':r'血红蛋白|(?<![a-z])hb(?![a-z])'}
def check(answer,source):
    data=sections(source['patient'])
    alerts=[]
    for sentence in re.split(r'[。；;\n]',answer):
        for phrase in re.split(r'[,，]',sentence):
            p=normalize(phrase)
            clock=re.search(r'(?<!\d)([0-2]?\d:[0-5]\d)(?!\d)',p)
            date=re.search(r'(\d{1,2})[月/-](\d{1,2})(?:日|\b|(?=\d{2}:))',phrase)
            if not clock or not date or re.search('查房.{0,3}(?:提及|记载|记录)|文书',phrase):continue
            day=f"{source['cutoff'][:4]}-{int(date[1]):02}-{int(date[2]):02}"
            for metric,pattern in metrics.items():
                mv=re.search('(?:'+pattern+r')[：:=约为]*(\d+(?:\.\d+)?)',p)
                if not mv:continue
                number=mv[1]
                reason='测量或结果字段未能局部绑定指标、数值和钟点'
                direct=[]
                for field in ('abnormal_labs_summary','monitoring_data'):
                    for line in data[day,field]:
                        for segment in re.split('[；;。\n]',line):
                            s=normalize(segment)
                            if re.search(pattern,s) and re.search(r'(?<![\d.])'+re.escape(number)+r'(?![\d.])',s) and clock[1] in s:direct.append(segment)
                if not direct:alerts.append(dict(quote=phrase,reason=reason,metric=metric,day=day,clock=clock[1],value=number))
        if re.search(r'(仍|持续|当前|目前|继续).{0,10}(多泵|双泵|双升压药|双循环药)',sentence):
            # Named agent and point-in-time overlap still require semantic review.
            alerts.append(dict(quote=sentence,reason='当日多药同时支持声明，须逐一核实药名及同期时段；只提示复核'))
    return alerts
hist=raw/'answer_form_classified_v1/pilot_three/综合题首答验收_20261203'
paths={'F23':hist/'首答日期版/F23/首答.md','F30':hist/'冻结流程独立验收_F30/首答原稿.md'}
paths.update({t:D/t/'first/output.txt' for t in ['F01','F12','F20','F27']})
for tag,path in paths.items():
    a=check(path.read_text('utf8'),read(raw/'archive_only_30'/tag/'freeze.json'))
    save(D/tag/'规则全文提醒.json',a)
    print(tag,[(x['quote'][:90],x['reason']) for x in a])
