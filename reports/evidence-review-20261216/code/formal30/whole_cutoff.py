"""Source-linked, local cutoff trial. Raw timestamps retain their source precision."""
from collections import defaultdict
from datetime import date, datetime, timedelta
import re

from cutoff_trial import CLOCK, glucose_events

VITALS = {"有创收缩压 mmHg","有创舒张压 mmHg","心率 bpm","脉搏血氧饱和度 %","呼吸频率 bpm","体温 ℃"}
FULL = r"20\d\d[-/]\d{1,2}[-/]\d{1,2}"
NOTE = re.compile(rf"(?:^|[\n；;。])\s*([\u4e00-\u9fff]{{2,15}}(?:记录|小结|病历|评估))\s*({FULL})\s+({CLOCK})")
ORDER = re.compile(rf"(?<![\d/-])(\d{{1,2}})-(\d{{1,2}})\s+({CLOCK})")
RELATIVE = re.compile(r"次晨|次日|翌日|明日|明晨|跨夜|跨日")


def status(day, clock, cutoff):
    stamp = datetime.fromisoformat(day+" "+clock.zfill(5) if len(clock)<=5 else day+" "+clock.rjust(8,"0"))
    if stamp > cutoff:
        return "future"
    if clock.count(":")==1 and stamp.replace(second=59,microsecond=999999)>cutoff:
        return "unknown"
    return "keep"


def temporal_conflict(text, cutoff):
    for m in re.finditer(rf"({FULL})(?:[ T]+({CLOCK}))?",text):
        try:
            day=datetime.strptime(m[1].replace("/","-"),"%Y-%m-%d").date()
            if day>cutoff.date() or (m[2] and status(day.isoformat(),m[2],cutoff)!="keep"):
                return True
        except ValueError:
            return True
    return False


def execution_pieces(clause):
    """Retain the named subject when consecutive clock entries share a label."""
    if len(re.findall(CLOCK,clause))<=1:
        return [clause]
    # A common medication/dose can precede a list of dated administrations.
    # Parse only if every list item is a bare clock or has its own measured amount.
    first=re.search(CLOCK,clause)
    prefix=clause[:first.start()]
    tail=clause[first.start():]
    if prefix.endswith("（") and tail.endswith("）"):
        prefix=prefix[:-1].rstrip()+" ";tail=tail[:-1]
    items=tail.split("、")
    if prefix.strip() and len(items)>1 and all(re.fullmatch(rf"{CLOCK}(?:（执行量[^（）]+）)?",s) for s in items):
        return [prefix+s for s in items]
    labelled=re.match(rf"^(.*?)[：:]\s*(?={CLOCK})",clause)
    subject=labelled[1]+"：" if labelled else ""
    rest=clause[labelled.end():] if labelled else clause
    if re.fullmatch(rf"{CLOCK}(?:、{CLOCK})+(?:执行|给药)",rest) and subject:
        return [subject+t+"执行" for t in re.findall(CLOCK,rest)]
    parts=re.split(rf"[，,→]\s*(?={CLOCK})",rest)
    if not subject and len(parts)>1:
        first=re.search(CLOCK,parts[0])
        if first:subject=parts[0][:first.start()].strip()
    if not subject or len(parts)==1:
        return [clause]
    return [(subject+p if not p.startswith(subject) else p) for p in parts]


def execution_state(piece, day, cutoff, dated_orders):
    clocks=re.findall(CLOCK,piece)
    if len(clocks)!=1 or RELATIVE.search(piece) or "→" in piece or "至次日" in piece:
        return "unknown"
    clock=clocks[0];st=status(day,clock,cutoff)
    for month,dd in re.findall(r"(?<![\d/-])(\d{1,2})-(\d{1,2})\s+(?=\d{1,2}:)",piece):
        if (int(month),int(dd))!=(int(day[5:7]),int(day[8:])):return "unknown"
    if st!="keep":return st
    candidates=dated_orders.get((day,clock.zfill(5)),[])
    generic={"泵入","注射","静滴","口服","执行","给药","持续","单位未记录","氯化钠"}
    def matches(action):
        terms=re.findall(r"[\u4e00-\u9fff]{2,}",action)
        return any(t not in generic and t in token for token in candidates for t in terms)
    actions=[s for s in re.split("[、，,]",piece) if s.strip()]
    return "keep" if actions and all(matches(s) for s in actions) else "unknown"


def render_source(src, upstream, clean, staff_names):
    row=src["row"]; cutoff=datetime.fromisoformat(row["t"]); today=cutoff.date().isoformat()
    days=[d["archive_date"] for d in src["ds"]]
    if [d["date"] for d in upstream]!=days:
        raise ValueError("upstream days must match all three archive dates")
    names=set()
    for d in src["ds"]:
        for value in d.values():
            if value: names.update(staff_names(value))
    events=[]; index=defaultdict(list); blocks=[]; seen={}
    def record(field,source,state,why,heading="",text=""):
        event=dict(field=field,source=source,status=state,reason=why)
        if state=="keep":
            safe=clean(text,None,names)
            block="【"+heading+"】\n"+safe
            if block not in seen:
                seen[block]=len(blocks);blocks.append(block)
            event["block"]=seen[block]
        index[field].append(len(events));events.append(event)

    record("question",row["q"],"input","原题")
    summary=src["ss"][0]
    for key in ("transfer_before_or_reason","post_transfer_condition"):
        index[key]
        for line in (summary.get(key) or "").splitlines():
            dates=re.match(r"(20\d\d-\d\d-\d\d)",line)
            dated=dates and dates[1]<today
            historic=key=="transfer_before_or_reason" and summary["summary_through_date"]<today
            if (dated or historic) and not temporal_conflict(line,cutoff) and not RELATIVE.search(line):
                record(key,line,"keep","明确的历史日期","历史摘要",line)
            else:
                record(key,line,"unknown","摘要无法完整锚定在截止前")

    notes=[]; dated_orders=defaultdict(list); glucose_seen=set()
    for raw in upstream:
        day=raw["date"]
        note=raw["operation_record"] or ""
        headers=list(NOTE.finditer(note))
        for j,h in enumerate(headers):
            note_day=datetime.strptime(h[2].replace("/","-"),"%Y-%m-%d").date().isoformat()
            body=note[h.end():headers[j+1].start() if j+1<len(headers) else len(note)]
            notes.append((note_day,h[3],h[1],body))
            # Source date belongs to the document, never to an arbitrary test inside it.
            for sentence in re.split(r"[。；;\n]",body):
                sentence=sentence.strip()
                if not (4<=len(sentence)<=170 and re.search(
                        r"目前|查体|意识|瞳孔|神志|呼吸音|鼻导管|机械通气|血管活性|泵入|撤机|停用|转出|尿量|SpO2",sentence,re.I)):
                    continue
                if re.search(r"姓名|签名|床号|医师|医生|护士|身份证|住院号|家属|主任|教授|电话",sentence):continue
                st=status(note_day,h[3],cutoff)
                if temporal_conflict(sentence,cutoff) or RELATIVE.search(sentence):st="unknown"
                if re.search(CLOCK,sentence) or re.search(r"[（(]\d{8}[）)]",sentence):st="unknown"
                record(day+" operation_record",sentence,st,"按原文书时刻，计划和否定保留",
                       note_day+" "+h[3]+" "+h[1],sentence)
        for token in re.split("[;；\n]",raw["doctor_advice"] or ""):
            token=token.strip()
            hits=list(ORDER.finditer(token))
            if not token:continue
            key=day+" doctor_advice"
            if len(hits)!=1 or len(re.findall(CLOCK,token))!=1:
                record(key,token,"unknown","医嘱时点未唯一定位");continue
            m=hits[0]
            # Resolve month/day from the actual three-day calendar, including New Year.
            dates=[d for d in days if tuple(map(int,d[5:].split("-")))==(int(m[1]),int(m[2]))]
            if len(dates)!=1:
                record(key,token,"unknown","日期不在核验窗口");continue
            event_day=dates[0]; st=status(event_day,m[3],cutoff)
            if temporal_conflict(token,cutoff):st="unknown"
            dated_orders[(event_day,m[3][:5].zfill(5))].append(token)
            measured=re.search(r"执行量[：:]\s*(\d+(?:\.\d+)?)\s*(?:ml|mg|g|片|支|单位|iu)\b",token,re.I)
            performed=bool(measured and float(measured[1])>0 and not re.search("未执行|取消|退药",token))
            heading=" 源记录执行量" if performed else " 医嘱（执行待核）"
            reason="源记录带正执行量，仅确认该笔" if performed else "医嘱时标；不能据此确认执行"
            record(key,token,st,reason,event_day+heading,token)

        for part in re.split("[;；\n]",raw["monitor"] or ""):
            label,sep,values=part.removeprefix("###监测:").strip().partition("，")
            label=label.strip()
            if not sep or label not in VITALS|{"血糖值 mmol/L"}:continue
            entries=[s.strip() for s in re.split("[,，]",values.rstrip(" ,，"))]
            key=day+" monitor"
            if label=="血糖值 mmol/L":
                for e in glucose_events(day,entries,cutoff,"mmol/L"):
                    identity=(e["event_day"],e["source"])
                    if e["status"]=="keep" and identity in glucose_seen:
                        record(key,e["source"],"duplicate","同日同刻同值已保留");continue
                    if e["status"]=="keep":glucose_seen.add(identity)
                    basis="按跨午夜序列推定" if e["inferred"] else "按源记录行日期"
                    record(key,e["source"],e["status"],e["reason"],str(e["event_day"])+" 血糖",
                           e["source"]+" mmol/L（"+basis+"，行日期 "+day+"）")
                continue
            last=None;wrapped=False
            for entry in entries:
                m=re.fullmatch(rf"({CLOCK})\s+(-?\d+(?:\.\d+)?)",entry)
                if not m:
                    record(key,entry,"unknown","指标数值或时标未定位");continue
                clock=m[1];ordered=tuple(map(int,(clock+":00").split(":")[:3]))
                if last is not None and ordered<last:wrapped=True
                last=ordered
                st="unknown" if wrapped else status(day,clock,cutoff)
                record(key,entry,st,"回绕日期待核" if wrapped else "按床旁记录行日期",day+" 床旁测量",label+"："+entry)

    for d in src["ds"]:
        day=d["archive_date"]
        for field,v in d.items():
            if field=="archive_date":continue
            key=day+" "+field
            index[key]  # retain even empty source fields
            for clause in re.split(r"[。；;\n]",v or ""):
                clause=clause.strip()
                if not clause:continue
                if temporal_conflict(clause,cutoff):
                    record(key,clause,"unknown","含截止后日期或时间");continue
                if field=="monitoring_data":
                    record(key,clause,"source_checked","逐时测值另查床旁源；整段范围不作当前值");continue
                if field=="abnormal_labs_summary":
                    record(key,clause,"unknown","组套时刻缺少发布时间语义");continue
                if field=="orders_execution":
                    for piece in execution_pieces(clause):
                        state=execution_state(piece,day,cutoff,dated_orders)
                        record(key,clause,state,"执行日档拆分；保留须有同刻项目佐证",day+" 日档执行",piece)
                    continue
                # Match complete archived clauses to a dated source document.
                # Boundaries prevent matching a positive statement inside a negation.
                excerpt=re.sub(rf"^(?:{FULL}\s+)?{CLOCK}\s*","",clause)
                if len(excerpt)<4 or RELATIVE.search(excerpt):
                    record(key,clause,"unknown","短句或相对日期待核");continue
                match=None
                for nd,nt,kind,body in notes:
                    if nd!=day or status(nd,nt,cutoff)!="keep":continue
                    if re.search(r"(?:^|[。；;：:\n])\s*"+re.escape(excerpt)+r"(?=$|[。；;\n])",body):
                        match=(nd,nt,kind);break
                if match:
                    record(key,clause,"keep","截止前文书连续原句"," ".join(match),excerpt)
                else:
                    record(key,clause,"unknown","未定位于截止前的独立文书")
    # Group repeated source labels; preserve each original item and its ledger index.
    grouped=defaultdict(list)
    for i,block in enumerate(blocks):
        heading,body=block.split("\n",1)
        grouped[heading].append((i,body))
    for e in events:
        if "block" in e:
            heading,text=blocks[e.pop("block")].split("\n",1)
            e.update(heading=heading,rendered=text)
    blocks=[heading+"\n"+"\n".join(body for _,body in items) for heading,items in grouped.items()]
    for key, ids in index.items():
        if any(events[i]["status"]=="unknown" for i in ids):
            blocks.append("【"+key+"】部分材料截止时可见性或事件归属未确认。")
    return "\n".join(blocks),dict(fields=dict(index),events=events)
