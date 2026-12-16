"""Discover simple numerical monitoring series independently of the extraction grammar."""
from collections import Counter
import json
from pathlib import Path
import re

formal = Path(__file__).resolve().parent
out = formal.parent / "archive_only_30"
read = lambda p: json.loads(p.read_text("utf8"))
rows = []
for i in range(1,31):
    tag=f"F{i:02}"
    src=read(formal/tag/"source.json")
    f=read(out/tag/"freeze.json")
    day=f["cutoff"][:10]
    shown=re.findall(r"^【"+day+r" monitoring_data】\n([^\n]+)",f["prefix"],re.M)
    monitor=src["ds"][-1]["monitoring_data"] or ""
    monitor=re.sub(r"(?m)^【([^】\n]+)】\n",r"\1：",monitor)
    for sentence in re.split(r"[。\n]",monitor):
        match=re.fullmatch(r"([^：:，,；;\n]{1,35})[：:]\s*(.+)",sentence.strip())
        if not match:
            continue
        label,data=match.groups()
        points=[]
        for item in re.split(r"[；;，,、]",data):
            point=re.fullmatch(r"\s*(次日)?(\d\d:\d\d)\s+(\d+(?:\.\d+)?)(?:\s*(ml|mmHg|mmol/L|℃|%))?\s*",item)
            if not point:
                break
            points.append(point.groups())
        else:
            if len(points)<2 or points[0][1]<"07:00":
                continue
            prev=""
            after_midnight=False
            same_day_values=set()
            for tomorrow,clock,value,unit in points:
                after_midnight |= bool(tomorrow) or clock<prev
                prev=clock
                expected=not after_midnight and clock<f["cutoff"][11:16]
                # Repeated next-day clock/value could equal a legitimate same-day value.
                if after_midnight and (clock,value) in same_day_values:
                    continue
                if not after_midnight:
                    same_day_values.add((clock,value))
                actual=any(re.match(re.escape(label+"："+clock+" "+value+(unit or ""))+r"(?![.\d])",line) for line in shown)
                rows.append(dict(case=tag,label=label,clock=clock,value=value,expected=expected,actual=actual))
(out/"discovered_series_checks.json").write_text(json.dumps(rows,ensure_ascii=False,indent=1),"utf8")
bad=[r for r in rows if r["expected"]!=r["actual"]]
print(len(rows),"points",sum(r["expected"] for r in rows),"due",len({r["case"] for r in rows}),"cases",len(bad),"mismatches")
print(Counter((r["case"],r["label"]) for r in bad))
if bad:
    raise SystemExit(1)
