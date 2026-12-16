"""Source-aligned point extraction for compressed ICU daily archives."""
from datetime import date, timedelta
import re

from archive_timed_series import NUMBER, TIME

# Only match complete labelled series. A label can include a source-stated unit/site.
SUBJECT = (r"(?:无创血压[：:](?:收缩压|舒张压)|无创血压|血糖监测|血糖|有创收缩压|无创收缩压|有创舒张压|无创舒张压|心率|HR|脉搏|"
           r"呼吸频率|中心静脉压|CVP|体温|脉搏血氧饱和度|SpO[₂2]|吸入氧浓度|FiO[₂2]|Flow氧流量|"
           r"尿量|尿液|大便|BIS|口服液体|胃液|声门下引流液|血流速|呼末CO2|支持压力|"
           r"气道压峰值|平台压|呼气末正压|氧流量|腹内压|潮气量|总呼吸频率|呼吸/通气模式|"
           r"心率/脉搏|气道平均压|血糖值|神志状况|神志|控制呼吸频率|呼吸机类型|模式|"
           r"呼吸气道方式|[左右]侧瞳孔(?:大小)?|[左右]侧光反(?:情况)?|温度|湿度|鼻饲|"
           r"气囊压力(?:初始值|目标值)(?:（单位未记录）)?)")
UNIT = r"(?:mmol/L|mmHg|mm|cmH[₂2]O|L/min|ml/min|ml/h|ml|bpm|b/min|次/min|次/分|℃|%|％)"
SITE = r"(?:[（(](?:膀胱|腋下|血温|实测|设定|实际)[）)])"
LABEL = rf"{SUBJECT}(?:\s*{SITE})?(?:\s*{UNIT})?(?:\s*{SITE})?"
SERIES = re.compile(rf"(?P<label>{LABEL})[：:]\s*(?P<body>.+)")
VALUE = rf"(?:{NUMBER}(?:/{NUMBER})?|SIMV\(PC\)\+PS|V-SIMV|P-SIMV|CPAP/PSV|V-A/C|HFNC|PSV|有创|高流量|吸氧|气管切开|气管插管|鼻导管|镇静|清醒|嗜睡|[浅中深]昏迷|\(\+\)|\(-\)|[+-])"
POINT = re.compile(rf"(?P<tomorrow>次日)?(?P<clock>{TIME})(?:\s*[-–—～]\s*(?:次日)?(?P<end>{TIME}))?(?:\s+|(?=起|均为|[\u4e00-\u9fff]))(?:起|均为)?(?P<value>{VALUE})\s*(?P<unit>{UNIT})?(?P<site>（(?:部位：)?(?:膀胱|腋下)）)?(?:（均备注继观）)?")
REVERSED = re.compile(rf"(?:最高|最低)?(?P<value>{NUMBER})\s*(?P<unit>{UNIT})?[（(](?P<clock>{TIME})(?:[-–—～](?P<end>{TIME})|起)?[)）]")
RANGE = re.compile(rf"(?P<label>{LABEL})[：:]?\s*{NUMBER}[-–—]{NUMBER}\s*(?P<unit>{UNIT})?（(?P<body>[^（）]+)）")
PEAK = re.compile(rf"(?P<before>最高|最低|峰值)?\s*(?P<clock>{TIME})\s*(?P<after>最高|最低|峰值|达)?\s*(?P<value>{NUMBER})\s*(?P<unit>{UNIT})?")
INSULIN = re.compile(rf"(?:[①-⑳])?(胰岛素泵)[：:](?:{NUMBER}→)+{NUMBER}iu/h（(.+)）")
TITRATION = re.compile(rf"(?P<clock>{TIME})(?:起|调)(?P<value>{NUMBER}iu/h)")
MED_LABEL = re.compile(r"【(?:血管活性药|镇痛镇静|血糖管理)】(去甲肾上腺素|瑞芬太尼|胰岛素)[：:](.+)")
MED_POINT = re.compile(rf"(?P<clock>{TIME})(?:起?(?:增至|降至|调至)|起){NUMBER}(?:μg/(?:kg/)?min|iu/h)(?:泵入)?|(?P<stop>{TIME})停泵")
INFUSION_START = re.compile(rf"([\u4e00-\u9fff]+(?:注射液)?|0\.9%氯化钠注射液)\s+({NUMBER}(?:μg/kg/h|iu/h|ml/h))\s*(?:持续泵入)?（({TIME})起，(?:多次)?续泵至({TIME})）")
NEB = re.compile(rf"(吸入用[\u4e00-\u9fff+]+)({TIME})及({TIME})各({NUMBER}g)")
RATE = rf"{NUMBER}(?:ml/h|mg/h|μg/min|μg/kg/min)"
START_RATE = re.compile(rf"(?:持续泵入：)?(丙泊酚|间羟胺|去甲肾上腺素)({RATE}(?:（{RATE}）)?)\s*({TIME})起")
CHANGE_RATE = re.compile(rf"({TIME})(?:降为|恢复|调至)({RATE}(?:（{RATE}）)?)")


def parameter_events(section, field, day, cutoff, classify_time):
    """Output only a measurement or rate at its own time, never a whole-day rank."""
    if field == "monitoring_data":
        subtotal = re.fullmatch(r"(.+)，(合计\s*\d+(?:\.\d+)?\s*ml)",section)
        if subtotal:
            points = parameter_events(subtotal[1],field,day,cutoff,classify_time)
            if points:
                points.append(dict(field=field,metric="",source=subtotal[2],source_group=section,
                                   status="unknown",reason="全天累计量未分配到单个时点"))
                return points
        if re.match(r"^(?:胃液|大便|尿液|口服液体)\s*\d",section):
            rows=[]
            for part in section.split("，"):
                series=re.fullmatch(r"(胃液|大便|尿液|口服液体)\s*(.+)",part)
                if not series:
                    break
                points=parameter_events(series[1]+"："+series[2],field,day,cutoff,classify_time)
                if not points:
                    break
                for event in points:
                    event["source_group"]=part
                rows.extend(points)
            else:
                return rows
        pair=re.fullmatch(rf"(体温（(?:膀胱|腋下)）)：({NUMBER})→({NUMBER})(℃)（({TIME})→({TIME})，进行性(?:升高|降低)）(?:，({TIME}起予冰袋降温))?",section)
        if pair and "07:00" <= pair[5] < pair[6]:
            rows=[]
            for value,clock in ((pair[2],pair[5]),(pair[3],pair[6])):
                state,reason=classify_time(day,clock,cutoff)
                rows.append(dict(field=field,metric=pair[1],source=clock,display=f"{clock} {value}℃",
                                 source_group=section,point_clock=clock,status=state,reason=reason))
            if pair[7]:
                state,reason=classify_time(day,pair[7][:5],cutoff)
                if pair[7][:5]<"07:00":
                    state,reason="unknown","降温日期待核"
                rows.append(dict(field=field,metric="",source=pair[7],source_group=section,
                                 point_clock=pair[7][:5],status=state,reason=reason))
            return rows
    matched = SERIES.fullmatch(section)
    ranked = RANGE.fullmatch(section)
    insulin = INSULIN.fullmatch(section) if field == "orders_execution" else None
    medication = MED_LABEL.fullmatch(section) if field == "orders_execution" else None
    clauses = section.split("，")
    start_rate = START_RATE.fullmatch(clauses[0]) if field == "orders_execution" else None
    if start_rate:
        label,_,clock = start_rate.groups()
        changes = [CHANGE_RATE.fullmatch(s) for s in clauses[1:]]
        if not all(changes):
            return None
        clocks = [clock]+[change[1] for change in changes]
        if clocks != sorted(set(clocks)) or clock < "07:00":
            return None
        rows = []
        for t,clause in zip(clocks,clauses):
            state,reason = classify_time(day,t,cutoff)
            source = clause.split(label,1)[1] if not rows else clause
            rows.append(dict(field=field,metric=label,source=source,status=state,reason=reason,
                             record_day=day,source_group=section,point_clock=t))
        return rows
    infusion = INFUSION_START.fullmatch(section) if field == "orders_execution" else None
    nebulizer = NEB.fullmatch(section) if field == "orders_execution" else None
    if infusion or nebulizer:
        if infusion:
            label, dose, start, end = infusion.groups()
            if end < start:
                return None
            clocks = [start]
        else:
            label,start,end,dose = nebulizer.groups()
            if end <= start:
                return None
            clocks = [start,end]
        rows = []
        for clock in clocks:
            state,reason = classify_time(day,clock,cutoff)
            if clock < "07:00":
                state,reason = "unknown","清晨执行日期待核"
            rows.append(dict(field=field,metric=label,source=section if infusion else clock,status=state,reason=reason,
                             display=f"{clock} {dose}",record_day=day,parameter_day=day,
                             source_group=section,point_clock=clock))
        return rows
    if medication:
        previous = ""
        rows = []
        for fragment in re.split("[，,]",medication[2]):
            onset, *end = fragment.split("持续至")
            point = MED_POINT.fullmatch(onset)
            if not point or (end and (len(end) != 1 or not re.fullmatch(TIME,end[0]))):
                return None
            clock = point["clock"] or point["stop"]
            if clock < "07:00" or clock <= previous:
                return None
            previous = end[0] if end else clock
            state, reason = classify_time(day,clock,cutoff)
            rows.append(dict(field=field,metric=medication[1],source=fragment,status=state,
                             reason=reason,display=onset,record_day=day,parameter_day=day,
                             source_group=section,point_clock=clock))
        return rows
    if field != "monitoring_data" and not insulin and not (
            field == "orders_execution" and matched and matched["label"] == "血糖监测"):
        return None
    if insulin:
        label, body = insulin.groups()
        pattern = TITRATION
    elif ranked:
        label, body = ranked["label"], ranked["body"]
        pattern = PEAK
    elif matched:
        label, body = matched["label"], matched["body"]
        if label == "血糖":
            return None  # The dedicated glucose rule owns date inference on these rows.
        pattern = REVERSED if REVERSED.fullmatch(re.split("[；;、，,→]", body)[0].strip()) else POINT
    else:
        return None
    items = [s.strip() for s in re.split("[；;、，,→]", body.rstrip("，, "))]
    points = [pattern.fullmatch(s) for s in items]
    if not all(points):
        return None
    units = [p.groupdict().get("unit") for p in points]
    # In a uniform numerical list a trailing unit can govern the entire list.
    unit = ranked["unit"] if ranked else None
    if not unit and units[-1] and all(u in (None, units[-1]) for u in units):
        unit = units[-1]
    previous = ""
    uncertain_day = False
    next_day = False
    rows = []
    for item, point in zip(items, points):
        g = point.groupdict()
        clock = g["clock"]
        if ranked or (pattern is REVERSED and item.startswith(("最高","最低"))):
            # Extremes can be listed by rank rather than chronologically.
            uncertain_day = clock < "07:00"
        elif g.get("tomorrow"):
            next_day = True
        elif not next_day and (clock < "07:00" or clock < previous):
            uncertain_day = True
        end = g.get("end")
        previous = end or clock
        event_day = (date.fromisoformat(day) + timedelta(days=int(next_day))).isoformat()
        state, reason = classify_time(event_day, clock, cutoff)
        if uncertain_day:
            state, reason = "unknown", "跨班记录的日期待核"
        if end and label.startswith(("尿量","尿液","胃液","大便","口服液体","声门下引流","鼻饲")):
            state, reason = "unknown", "区间出入量不能当作起点测量"
        if end and end < clock:
            uncertain_day = True  # The start is dated; subsequent unlabelled points are not.
        value = g["value"]
        if value in ("+","-") and "光反" not in label:
            return None
        declared = g.get("unit") or unit or ""
        if insulin:
            display = item
        else:
            display = f"{clock} {value}{declared}" + (g.get("site") or "")
        rows.append(dict(field=field,metric=label,source=item,status=state,reason=reason,
                         display=display,record_day=day,parameter_day=event_day,
                         source_group=section,point_clock=clock))
    return rows
