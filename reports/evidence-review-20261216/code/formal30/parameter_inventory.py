"""Inventory source fragments and numerical tokens before consulting parser results."""
import json
import csv
from collections import Counter
from pathlib import Path
import re

FORMAL = Path(__file__).resolve().parent
OUT = FORMAL.parent / "archive_only_30"
FIELDS = ("monitoring_data","orders_execution","rounds_record","progress_record","abnormal_labs_summary")
TOKEN = re.compile(r"(?<!\d)(?:[01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.\d+)?)?|\d+(?:\.\d+)?")
HEAD = r"^【(?:摘要 (?:转入原因|转入后病情)|\d{4}-\d\d-\d\d [a-z_]+)】\n"
NAMES = re.compile(r"有创收缩压|无创收缩压|有创舒张压|无创舒张压|无创血压|有创血压|SBP|DBP|"
                   r"心率|HR|脉搏血氧饱和度|脉搏|SpO[2₂]|体温|血糖|CVP|中心静脉压|腹内压|"
                   r"气道压峰值|平台压|气道平均压|吸入氧浓度|FiO[2₂]|PEEP|呼气末正压|氧流量|"
                   r"潮气量|呼吸频率|气囊压力|神志|瞳孔|BIS|血流速|透析液|置换液|超滤率|尿量|尿液|"
                   r"去甲肾上腺素|胰岛素|丙泊酚|瑞芬太尼|布托啡诺|尼卡地平")

def read(path):
    return json.loads(path.read_text("utf8"))

def unique(text, needle):
    pos = text.find(needle)
    return pos if pos >= 0 and text.find(needle,pos+1) < 0 else None

def locate(text, event):
    source = event["source"]
    group = event.get("source_group",text)
    pos = unique(text,group)
    local = unique(group,source)
    if not source or pos is None or local is None:
        return None
    return pos+local, pos+local+len(source)

def inventory(tag):
    trial = read(OUT/tag/"freeze.json")
    src = read(FORMAL/tag/"source.json")["ds"][-1]
    day = src["archive_date"]
    trace = read(OUT/tag/"trace.json")
    blocks = re.findall(r"^【"+day+r" ([a-z_]+)】\n(.*?)(?="+HEAD+r"|\Z)",trial["patient"],re.M|re.S)
    fragments = []
    for field in FIELDS:
        raw = src[field] or ""
        spans = []
        for e in trace:
            if e["field"] != field or e.get("record_day",day) != day:
                continue
            span = locate(raw,e)
            if span is None:
                continue
            label = e["metric"]
            shown = (label+"：" if label else "") + e.get("display",e["source"])
            present = any(key==field and shown in body for key,body in blocks)
            state = e["status"]
            if state == "keep" and not present:
                # Recheck actual de-identified wording using the same project redactor.
                from prepare import clean
                sanitized = clean(shown,day+" "+field)
                state = "keep_redacted" if sanitized != shown and any(
                    key==field and sanitized in body for key,body in blocks) else "render_review"
            spans.append((*span,dict(parameter=label,decision=state,reason=e["reason"],display=shown,
                                     point_clock=e.get("point_clock",""))))
            if e.get("shared_interval"):
                start=unique(raw,e["source_group"])
                if start is not None:
                    spans.append((start,start+len(e["shared_interval"]),spans[-1][2]))
            if e.get("timing_header"):
                start = unique(raw,e["source_group"])
                if start is not None:
                    spans.append((start,start+len(e["timing_header"]),dict(parameter=label,
                                 decision="group_context",reason="组内共用的起始时刻",display="",point_clock="")))
            if not label and field == "orders_execution" and "、" in e["source"]:
                # Each explicitly dosed drug inherits the one verified clock of the list.
                clocks = re.findall(r"\d{1,2}:\d\d",e["source"])
                if len(clocks)==1:
                    for drug in re.finditer(r"(?:^\d{1,2}:\d\d(?:起持续泵入)?\s*|、)([\u4e00-\u9fff]+)\s*(\d+(?:\.\d+)?)(μg|mg|g|ml|iu)(?:/(?:kg/)?(?:min|h))?(?=、|$)",e["source"]):
                        spans.append((span[0]+drug.start(2),span[0]+drug.end(),dict(parameter=drug[1],
                                      decision=state,reason=e["reason"],display=shown,point_clock=clocks[0])))
        header = ""
        for m in re.finditer(r"[^。；;\n]+",raw):
            fragment = m[0]
            if not fragment.strip():
                continue
            if m.start()==0 or raw[m.start()-1] in "。\n":
                header = ""
            explicit = re.match(r"\s*(?:【([^】]+)】|([^，,。；;：:\n]{1,32})[：:](?!\d))",fragment)
            if explicit:
                header = explicit[1] or explicit[2]
            for token in TOKEN.finditer(fragment):
                pos = m.start()+token.start()
                links = [e for a,b,e in spans if a<=pos and pos+len(token[0])<=b]
                if ":" in token[0]:
                    links = [dict(e,decision="interval_end_withheld",reason="只呈现已知起点")
                             if e["point_clock"] and e["point_clock"]!=token[0] else e for e in links]
                # Only decisions scoped to this exact source location are evidence.
                local = list(NAMES.finditer(fragment[:token.start()]))
                hint = local[-1][0] if local else header
                fragments.append(dict(field=field,start=pos,end=pos+len(token[0]),source=fragment,
                    token=token[0],kind="clock" if ":" in token[0] else "number",
                    section_hint=hint,links=links))
            if not TOKEN.search(fragment):
                fragments.append(dict(field=field,start=m.start(),end=m.end(),source=fragment,
                    kind="text",section_hint=header,links=[e for a,b,e in spans if a<m.end() and b>m.start()]))
    counts = Counter()
    for item in fragments:
        decisions = {e["decision"] for e in item["links"]}
        item["status"] = next(iter(decisions)) if len(decisions)==1 else "review"
        counts[item["kind"],item["status"]] += 1
    (OUT/tag/"parameters.json").write_text(json.dumps(fragments,ensure_ascii=False,indent=1),"utf8")
    with (OUT/tag/"parameter_review.csv").open("w",encoding="utf-8-sig",newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["字段","原文起点","原文终点","规则确认对象","上下文候选（待核）","原始项",
                         "去向","理由","保留项对应的渲染文本","原句"])
        for item in fragments:
            links = item["links"]
            def joined(key, entries):
                return " | ".join(dict.fromkeys(x[key] for x in entries if x[key]))
            writer.writerow([item["field"],item["start"],item["end"],joined("parameter",links),
                             item["section_hint"],item.get("token",""),item["status"],
                             joined("reason",links) or "缺少唯一对应的事件位置，需回看原句",
                             joined("display",[x for x in links if x["decision"]=="keep"]),item["source"]])
    return {"case":tag,"counts":{" ".join(k):v for k,v in sorted(counts.items())}}

if __name__ == "__main__":
    cases = [inventory(f"F{i:02}") for i in range(1,31)]
    (OUT/"parameter_inventory.json").write_text(json.dumps(cases,ensure_ascii=False,indent=1),"utf8")
    total = Counter()
    for case in cases:
        total.update(case["counts"])
    print(sorted(total.items()))
