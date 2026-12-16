"""Narrow grammars for observed temperature trends and single-drug pump series."""
import re

TIME = r"(?:[01]\d|2[0-3]):[0-5]\d"
NUMBER = r"\d+(?:\.\d+)?"
RATE = rf"{NUMBER}(?:μg|mg|iu|ml)/(?:kg/)?(?:min|h)"
DRUG = r"去甲肾上腺素|丙泊酚(?:乳状注射液)?|瑞芬太尼|胰岛素|布托啡诺|(?:盐酸)?右美托咪定(?:注射液)?|尼卡地平(?:\(佩尔\)注射液|注射液)?|哌拉西林他唑巴坦钠(?:\(特治星\))?"
TEMP = re.compile(rf"体温({TIME}\s+{NUMBER}℃)(?:升至|降至)({TIME}\s+{NUMBER}℃(?:（(?:膀胱温|腋温|血温)）)?)")
PUMP = re.compile(rf"(?:【(?:血管活性药|降糖|镇痛)】|持续泵入(?:/输注|（剂量变化）)?[：:])?({DRUG})\s*[：:]?\s*(.+)")
PREFIX = re.compile(rf"({TIME})(?:起|增至|减至|调至|调回|重启){RATE}|({TIME})停")
SUFFIX = re.compile(rf"{RATE}\s*(?:（({TIME})(?:起)?）|\(({TIME})(?:起)?\))")
VITALS = re.compile(r"(心率bpm|无创(?:收缩压|舒张压)mmHg|呼吸频率bpm|中心静脉压mmHg|体温℃（膀胱）|脉搏血氧饱和度%|尿量ml)[：:](.+)")


def vital_series(sentence, day, cutoff, classify_time):
    match = VITALS.fullmatch(sentence.strip())
    if not match or "；" not in match[2]:
        return None
    parts = [p.strip() for p in match[2].split("；")]
    if not all(re.fullmatch(rf"{TIME}\s+{NUMBER}", p) for p in parts):
        return None
    rows = []
    ambiguous = parts[0][:5] < "07:00"
    previous = ""
    for part in parts:
        clock = part[:5]
        ambiguous |= clock <= previous
        previous = clock
        state, reason = classify_time(day, clock, cutoff)
        if ambiguous:
            state, reason = "unknown", "测量日期待核"
        rows.append(dict(field="monitoring_data", metric=match[1], source=part, status=state, reason=reason))
    return rows


def timed_series(section, field, day, cutoff, classify_time):
    """Return None for unsupported grammar. Keep exact spans and shared subject."""
    if field == "monitoring_data":
        first, *tail = re.split("[，,]", section, maxsplit=1)
        match = TEMP.fullmatch(first)
        if not match:
            return None
        if tail and not re.fullmatch(
            rf"后(?:降至|升至){TIME}\s+{NUMBER}℃(?:，{TIME}起冰毯降温，{TIME}改冰袋)?", tail[0]
        ):
            return None
        subject = "体温"
        points = [(s[:5], s) for s in match.groups()]
    elif field == "orders_execution":
        content = re.sub(rf"^持续泵入（{TIME}起始，速率有调整）：[①-⑳]","",section)
        match = PUMP.fullmatch(content)
        if not match or "→" not in match[2]:
            return None
        subject = match[1]
        points = []
        tail = []
        for item in match[2].split("→"):
            item = item.strip()
            bounded = re.fullmatch(rf"({RATE})（({TIME})[-–—]({TIME})）",item)
            point = PREFIX.fullmatch(item) or SUFFIX.fullmatch(item)
            if bounded and bounded[2] <= bounded[3]:
                points.append((bounded[2],item))
                continue
            if not point:
                return None
            points.append((next(s for s in point.groups() if s), item))
    else:
        return None
    results = []
    previous = ""
    ambiguous = points[0][0] < "07:00"
    for clock, source in points:
        ambiguous |= clock <= previous
        previous = clock
        status, reason = classify_time(day, clock, cutoff)
        if ambiguous:
            status, reason = "unknown", "日期归属不明确"
        results.append(dict(field=field, metric=subject, source=source, status=status, reason=reason,
                            source_group=section,point_clock=clock))
        if field == "orders_execution" and len(re.findall(TIME,source))==2:
            results[-1]["display"]=clock+" "+source.split("（",1)[0]
    if field == "orders_execution" and content != section:
        results[0]["timing_header"] = section[:len(section)-len(content)]
    for remainder in tail:
        results.append(dict(field=field, metric="", source=remainder, status="unknown",
                            reason="其余分句未逐项确认"))
    return results
