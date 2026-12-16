import sys,tempfile,shutil,json,re,collections
from pathlib import Path
base=Path(__file__).resolve().parent
raw=base.parent
formal=raw/'formal30'
sys.path.insert(0,str(formal))
import prepare as p, accept_formal30_program as a, cutoff_trial as ct
from freeze import read,save,sha
orig_clean=p.clean
def clean(v,field=None,known_staff=()):
    if field is None:
        v=re.sub(r'(?m)^.*(?:患者姓名|床号|签字及时间|签名|住院号|病案号).*$','[身份栏隐去]',v)
        v=re.sub(r'患者[\u4e00-\u9fff]{2,4}(?=[，,]\s*[男女])','患者[隐去]',v)
    return orig_clean(v,field,known_staff)
p.clean=clean
original_filter=ct.filter_day
def filter_headers(record,cut):
    rec=record.copy()
    if rec.get('monitoring_data'):
        rec['monitoring_data']=re.sub(r'(【气囊压力】初始值：[^。\n]+。)目标值：',r'\1气囊压力目标值：',rec['monitoring_data'])
    return original_filter(rec,cut)
ct.filter_day=filter_headers
original=ct.vital_series
def extended(sentence,day,cutoff,fn):
    old=original(sentence,day,cutoff,fn)
    if old:return old
    m=re.fullmatch(r'([^\d：:，,；;\n]{1,32}(?:[₂2]0|[₂2]O)?)[：:]\s*(.+)',sentence.strip())
    if not m or re.search('计划|次日|昨日|明日|拟|目标|估计|预计|合计|总量|最高|最低|平均值|待查',m[1]):return
    parts=re.split('[；;，,、]',m[2])
    if len(parts)<2 or not all(re.fullmatch(r'(?:次日)?(?:[01]\d|2[0-3]):[0-5]\d\s+\d+(?:\.\d+)?(?:\s*(?:ml|mmHg|mmol/L|℃|%))?',z.strip()) for z in parts):return
    events=[]
    prev=''
    amb=parts[0].strip()[:5]<'07:00'
    for z in parts:
        amb |= z.strip().startswith('次日')
        clock=z.strip().removeprefix('次日')[:5]
        amb |= clock<=prev
        prev=clock
        status,reason=('unknown','跨日待核') if amb else fn(day,clock,cutoff)
        events.append(dict(field='monitoring_data',metric=m[1],source=z.strip(),source_group=sentence,status=status,reason=reason))
    return events
ct.vital_series=extended
orig_exec=ct.execution_events
def execution(section,*args):
    result=orig_exec(section,*args)
    if result is None and section.startswith('- ') and not re.search('拟|计划|停止|暂停|取消|次日|明日',section):
        result=orig_exec(section[2:],*args)
        if result:
            for v in result:
                v['source_group']=section
                if v.get('metric'):v['metric']='- '+v['metric']
                else:v['display']='- '+v.get('display',v['source'])
    if result is None and section.startswith(args[0][5:]+' ') and re.fullmatch(r'\d\d-\d\d \d\d:\d\d [\d.%]+[\u4e00-\u9fff]+[\d.]+(?:ml|mg|g) [\d.]+(?:ml|mg|g)',section) and not re.search('未|拟|取消|计划|待|暂停|停止|建议|明日|次日',section):
        status,reason=args[2](args[0],section[6:11],args[1])
        return [dict(field='orders_execution',metric='',source=section,status=status,reason=reason)]
    return result
ct.execution_events=execution
def check(folder,letter,count):
    for name in ('series','executions'):
        path=formal/('accept_discovered_'+name+'.py')
        code=path.read_text('utf8').replace('range(1,31)',f'range(1,{count+1})').replace('f"F{i','f"'+letter+'{i').replace('formal.parent / "archive_only_30"','formal').replace('root.parent/"archive_only_30"','root')
        assert 'archive_only_30' not in code
        try:exec(code,{'__file__':str(folder/path.name)})
        except SystemExit:pass
def build(folder,items,letter,source=None):
    folder.mkdir(exist_ok=True)
    p.o=a.FORMAL=folder
    p.rows=items
    manifest=[]
    for i,r in enumerate(items):
        tag=f'{letter}{i+1:02}'
        c=folder/tag
        c.mkdir(exist_ok=True)
        if source:shutil.copyfile(source/tag/'source.json',c/'source.json')
        item=(tag,i,r.get('group','regression'))
        m=p.prepare(item)
        s=read(c/'source.json')
        assert s['row']==r
        f=read(c/'freeze.json')
        assert f['cutoff']==r['t'] and f['source_sha']==sha(c/'source.json')
        if letter=='B':assert len(s['ss'])==1 and s['ss'][0]['summary_through_date']==r['d']==r['t'][:10]
        with tempfile.TemporaryDirectory(dir=folder) as temp:a.verify_boundaries(m,Path(temp))
        try:a.historical_clock_check(f)
        except AssertionError as e:print(tag,'clock',e);m['check_clock']=False
        trace=[]
        p.prepare(item,cutoff_trace=trace,trial_output=c/'repeat.json')
        assert read(c/'repeat.json')==f
        save(c/'trace.json',trace)
        if source:
            ref=(raw/'archive_only_30' if letter=='F' else source)/tag/'freeze.json'
            if read(ref)['prefix']!=f['prefix']:print(tag,'changed')
        manifest.append(m)
        save(folder/'manifest.json',manifest)
    check(folder,letter,len(items))
if __name__=='__main__':
    if 'reg' in sys.argv:
        for letter,source in [('N',raw/'扩样首答基线_20261213/按原30例重建'),('F',formal)]:
            build(base/letter,[read(x)['row'] for x in sorted(source.glob(letter+'??/source.json'))],letter,source)
    else:build(base/'B',read(base/'selection.json')[:int(sys.argv[1])],'B')
