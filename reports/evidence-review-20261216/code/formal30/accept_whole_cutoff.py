"""Check the entire rendered payload and compare time-labelled items to source rows."""
from collections import Counter,defaultdict
from datetime import datetime,time,timedelta
from pathlib import Path
import hashlib,json,re,sys

here=Path(__file__).resolve().parent
tag,=sys.argv[1:]
work=here.parent/"cutoff_three_acceptance"/tag
def read(p):return json.loads(p.read_text("utf8"))
src=read(here/tag/"source.json"); snap=read(work/"upstream.json")
audit=read(work/"audit.json");result=read(work/"freeze.json")
c=datetime.fromisoformat(src["row"]["t"]);today=str(c.date())
assert result["prefix"]=="临床截止点 "+src["row"]["t"]+"。原问题："+result["question"]+"\n患者概要及三日日档：\n"+result["patient"]+"\n知识库证据：\n"
assert result["source_sha"]==snap["case_sha"]==hashlib.sha256((here/tag/"source.json").read_bytes()).hexdigest()
fields={"question","transfer_before_or_reason","post_transfer_condition"}|{r["archive_date"]+" "+k for r in src["ds"] for k in r if k!="archive_date"}
assert fields<=audit["fields"].keys() and len(fields)==18

items=defaultdict(set)
for e in audit["events"]:
    if e["status"]=="keep":items[e["heading"]].add(e["rendered"])
# The complete final text is reconstructed independently of the freeze writer.
body=result["patient"]; actual={}
for m in re.finditer(r"^【([^】\n]+)】\n(.*?)(?=^【[^】\n]+】(?:\n|部分材料截止时可见性或事件归属未确认。)|\Z)",body,re.S|re.M):
    actual["【"+m[1]+"】"]=set(m[2].rstrip().split("\n"))
for k,values in items.items():
    assert set("\n".join(values).splitlines())==actual[k],k
known_lines={s for k,vals in items.items() for v in vals for s in v.splitlines()}|set(items)
assert all(line in known_lines or re.fullmatch("【[^】]+】部分材料截止时可见性或事件归属未确认。",line) for line in body.splitlines())

vital_names={"体温 ℃","心率 bpm","有创收缩压 mmHg","有创舒张压 mmHg","脉搏血氧饱和度 %","呼吸频率 bpm"}
expected=set(); later=set()
row=snap["rows"][-1]
def at(clock):
    values=[int(z) for z in clock.split(":")]
    return c.replace(hour=values[0],minute=values[1],second=values[2] if len(values)==3 else 59,
                     microsecond=0 if len(values)==3 else 999999)
for section in re.split("[;；\n]",row["monitor"] or ""):
    label,_,samples=section.removeprefix("###监测:").strip().partition("，")
    if label.strip() not in vital_names:continue
    previous=None
    for entry in re.split("[,，]",samples.rstrip(",， ")):
        m=re.fullmatch(r"\s*(\d{1,2}:\d\d(?::\d\d)?)\s+(-?\d+(?:\.\d+)?)\s*",entry)
        if not m:continue
        ts=at(m[1])
        if previous and ts<previous:break
        previous=ts
        (expected if ts<=c else later).add(label.strip()+"："+entry.strip())
vital=actual.get("【"+today+" 床旁测量】",set())
assert expected and expected==vital and not vital&later

dates={r["date"] for r in snap["rows"]}
expected_orders=defaultdict(set);future_orders=set()
for raw in snap["rows"]:
    for s in re.split("[;；\n]",raw["doctor_advice"] or ""):
        times=re.findall(r"\b\d{1,2}:\d{2}(?::\d{2})?",s)
        m=re.search(r"(?<![\d/-])(\d{1,2})-(\d{1,2})\s+(\d{1,2}:\d\d(?::\d\d)?)",s)
        if not m or len(times)!=1:continue
        ds=[d for d in dates if datetime.fromisoformat(d).strftime("%m-%d")==f"{int(m[1]):02d}-{int(m[2]):02d}"]
        if not ds:continue
        ts=at(m[3]).replace(year=int(ds[0][:4]),month=int(m[1]),day=int(m[2]))
        if ts<=c:expected_orders[ds[0]].add(s.strip())
        else:future_orders.add(s.strip())
for d,order_set in expected_orders.items():
    groups={"【"+d+" 医嘱（执行待核）】","【"+d+" 源记录执行量】"}
    got=set().union(*(actual.get(g,set()) for g in groups))
    # Identifiers can legitimately be redacted; resolve through audited source text.
    traced={e["source"] for e in audit["events"] if e.get("heading") in groups}
    assert order_set==traced and got, (d,len(order_set),len(traced))
assert not any(s in body for s in future_orders if s)
assert later or future_orders
exec_lines=actual.get("【"+today+" 日档执行】",set())
for line in exec_lines:
    ticks=re.findall(r"\d{1,2}:\d\d(?::\d\d)?",line)
    assert len(ticks)==1 and at(ticks[0])<=c
    assert any(ticks[0] in s for s in expected_orders[today])
quantified=actual.get("【"+today+" 源记录执行量】",set())
for s in quantified:
    amount=re.search(r"执行量[：:]\s*([\d.]+)",s)
    assert amount and float(amount[1])>0
if expected_orders[today] and re.search(r"\d{1,2}:\d\d",src["ds"][-1].get("orders_execution") or ""):
    assert exec_lines or quantified, "no same-day execution recovered: must inspect case"
bad=[]
for m in re.finditer(r"(20\d\d)[-/](\d{1,2})[-/](\d{1,2})(?:[ T](\d{1,2}):(\d\d)(?::(\d\d))?)?",body):
    ts=datetime(*[int(v or 0) for v in m.groups()])
    if ts>c:bad.append(m.start())
assert not bad, "later absolute time survived"
for e in audit["events"]:
    if e.get("heading","").endswith(("记录】","小结】","病历】","评估】")):
        m=re.search(r"(\d{4}-\d\d-\d\d) (\d{1,2}:\d\d(?::\d\d)?)",e["heading"])
        assert m and datetime.fromisoformat(m[1]+" "+m[2].zfill(5))<=c
    if e["field"].endswith("abnormal_labs_summary"):
        assert e["status"]!="keep"
assert any(e["status"]=="unknown" for e in audit["events"]) and "未确认" in body
summary=dict(case=tag,source_fields=len(fields),cutoff=c.isoformat(),same_day_vitals=len(vital),
             future_first_run_vitals=len(later),same_day_orders=len(expected_orders[today]),future_orders=len(future_orders),
             dated_note_excerpts=sum(len(v) for k,v in actual.items() if re.search(r"\d:\d\d(?::\d\d)? .*】$",k)),
             same_day_execution_lines=len(exec_lines),source_execution_amounts=len(quantified),
             checked_rendered_groups=len(items),tokens=result["patient_question_tokens"])
(work/"checks.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf8")
print(summary)
