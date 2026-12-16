"""Development replay: compare each paired-value analyte to its own paired timestamps."""
from run import D,raw,read,save,re
from guard import sections,paths
ranges={'乳酸':r'(?:乳酸(?!脱氢)|Lac)','pH':r'pH(?!TC)','氧分压':r'氧分压(?:[（(]体温[）)])?','pCO2':r'pCO[₂2]','尿素':r'尿素'}
tm=r'(\d{1,2}:\d{2})'
num=r'(\d+(?:\.\d+)?)'
def inspect(answer,f):
    data=sections(f['patient'])
    rows=[]
    for sentence in re.split('[。；;\n]',answer):
        anchor=re.search(r'(\d{1,2})[-月](\d{1,2})日?(?:\s*|[^。；;\n\d]{1,28}当日\s*)'+tm+r'\s*[–—~至→-]\s*'+tm,sentence)
        if not anchor:continue
        month,day,t1,t2=anchor.groups()
        date=f"{f['cutoff'][:4]}-{int(month):02}-{int(day):02}"
        for metric,name in ranges.items():
            value=re.search(name+r'\s*'+num+r'\s*→\s*'+num,sentence[anchor.end():],re.I)
            if not value:continue
            matches=[]
            for line in data[date,'abnormal_labs_summary']:
                for field in re.split('[。；;]',line):
                    pair=re.search(name+r'\s*'+num+r'[^→，；]{0,15}→\s*'+num+r'[^（(，；]{0,15}[（(]'+tm+r'→'+tm,field,re.I)
                    if pair and pair.groups()[:2]==value.groups():matches.append((pair.groups()[2:],pair.group()))
            if matches and not any(times==(t1,t2) for times,_ in matches):
                rows.append(dict(day=date,metric=metric,answer_span=sentence,shared_window=[t1,t2],source=matches,action='拆开并列项，提示核对共享时间窗'))
    return rows
for t,path in dict(paths,F14=D/'F14/first/output.txt').items():
    hits=inspect(path.read_text('utf8'),read(raw/'archive_only_30'/t/'freeze.json'))
    save(D/t/'并列时间窗_事后开发回放.json',hits)
    print(t,[(h['day'],h['metric']) for h in hits])
