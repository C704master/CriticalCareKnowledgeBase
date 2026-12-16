"""Offline pilot for explicitly timed events on the day of a question."""
from datetime import datetime, timedelta
import re
from archive_timed_series import timed_series, vital_series
from archive_execution_points import execution_events
from archive_parameter_points import LABEL, parameter_events
from archive_bedside_settings import events as bedside_settings


CLOCK = r"(?<![\d:])(?:[01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.\d{1,6})?)?(?![\d:.])"
LEADING_TIME = re.compile(rf"^(?:(\d{{4}}[-/]\d{{1,2}}[-/]\d{{1,2}})\s+)?({CLOCK})\s*(.*)$")
DATE_OR_RELATIVE = re.compile(r"\d{1,4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}月\d{1,2}日|昨日|昨天|明日|次日|次晨|翌日|跨夜")
METRIC = re.compile(r"^(血糖|尿液|心率|血压|体温|呼吸频率|SpO2|脉搏血氧饱和度[%％])[：:]\s*")


def glucose_events(day, entries, cutoff, unit=""):
    """Date one complete bedside series. Never infer across rows or fields."""
    points = [re.fullmatch(rf"({CLOCK})\s+(\d+(?:\.\d+)?)(?:\s*mmol/L)?", entry) for entry in entries]
    valid = bool(points) and all(points)
    clocks = [tuple(map(int, (p[1]+":00").split(":")[:3])) for p in points] if valid and all("." not in p[1] for p in points) else []
    turns = [i for i in range(1, len(clocks)) if clocks[i] < clocks[i-1]]
    # Pilot bounds cover the observed afternoon/evening -> 00:00–07:xx sequences.
    rollover = len(turns) == 1 and clocks[0][0] >= 7 and clocks[turns[0]-1][0] >= 12 and all(
        h[0] < 8 for h in clocks[turns[0]:])
    segments = (clocks[:turns[0]], clocks[turns[0]:]) if rollover else (clocks,)
    coherent = bool(clocks) and all(len(set(segment)) == len(segment) for segment in segments) and (
        rollover or (not turns and clocks[0][0] >= 7 and len(clocks) > 1))
    for i, entry in enumerate(entries):
        event_day = None
        reason = "血糖序列日期归属不明"
        status = "unknown"
        inferred = False
        if coherent:
            inferred = rollover and i >= turns[0]
            event_day = (datetime.fromisoformat(day) + timedelta(days=int(inferred))).date().isoformat()
            status, reason = classify(event_day, "monitoring_data", entry, cutoff, "血糖")
        yield dict(field="monitoring_data", metric="血糖", source=entry,
                   record_day=day, event_day=event_day, inferred=inferred, unit=unit,
                   status=status, reason=reason)


def classify(record_day, field, clause, cutoff, metric=""):
    match = LEADING_TIME.fullmatch(clause)
    if not match:
        return "unknown", "缺少可归属的起始时刻"
    date, clock, body = match.groups()
    if not body or re.search(CLOCK, body) or DATE_OR_RELATIVE.search(body):
        return "unknown", "时间与事件未能一一对应"
    if field == "abnormal_labs_summary":
        if not re.match(r"(?:已采血|已采样|已采集标本)(?:$|[。；])", body) and not re.match(
            r"(?:已发布检验结果|发布检验结果|检验结果已发布|报告已发布|结果已发布|已出报告)", body
        ):
            return "unknown", "化验时刻用途未确认"
    elif field == "monitoring_data":
        if not metric and not re.match(r"(?:已测量|测得|实测|监测到|测量)", body):
            return "unknown", "测量对象或测量时刻未确认"
    elif field != "orders_execution":
        return "unknown", "叙述时刻未确认是该事件时刻"
    if re.search(r"拟|计划|预计|待执行|将于|尚未发布", body):
        return "unknown", "计划或状态需核对"
    return classify_time(date or record_day, clock, cutoff)


def classify_time(day, clock, cutoff):
    try:
        stamp = datetime.strptime(day.replace("/", "-"), "%Y-%m-%d")
        parts = clock.split(":")
        second, _, fraction = (parts[2] if len(parts) == 3 else "0").partition(".")
        lower = stamp.replace(hour=int(parts[0]), minute=int(parts[1]), second=int(second),
                              microsecond=int(fraction.ljust(6, "0")))
    except ValueError:
        return "unknown", "时标无效"
    upper = lower.replace(second=59, microsecond=999999) if len(parts) == 2 else lower
    if upper <= cutoff:
        return "keep", "可见"
    if lower > cutoff:
        return "future", "晚于截止点"
    return "unknown", "同一分钟内先后未确认"


def filter_day(record, cutoff):
    """Return source-anchored audit rows and value-free notices for uncertain fields."""
    rows = []
    for field, value in record.items():
        if field == "archive_date" or not value:
            continue
        parts = []
        def extract_header(match):
            text = match[1] + "：" + match[2]
            parsed = parameter_events(text, field, record["archive_date"], cutoff, classify_time)
            if not parsed:
                return match[0]
            for event in parsed:
                event["source_group"] = match[0]
            rows.extend(parsed)
            return "\n"
        if field == "monitoring_data":
            value = re.sub(rf"(?m)^【({LABEL})】\s*\n([^\n]+)", extract_header, value)
        hold_section = False
        for sentence in re.split(r"([。\n])", value):
            if field == "orders_execution" and re.fullmatch(r"\s*(?:【(?:计划|拟执行|待执行|明日医嘱)】|(?:计划|拟执行|待执行|明日医嘱)[：:])\s*",sentence):
                hold_section = True
            elif re.match(r"^\s*(?:当日(?:执行|已执行治疗|单次给药)[：:]|【用药执行】)",sentence):
                hold_section = False
            if hold_section and sentence.strip() not in ("","。"):
                rows.append(dict(field=field,metric="",source=sentence,status="unknown",
                                 reason="标题限定为计划，尚未确认执行"))
                continue
            if field == "orders_execution" and re.search(r"(?:^|[；;，,])\s*(?:拟|待执行|计划|明日|暂缓|取消)",sentence):
                rows.append(dict(field=field,metric="",source=sentence,status="unknown",
                                 reason="计划、暂停或日期限定须结合整句确认"))
                continue
            vital = parameter_events(sentence.strip(), field, record["archive_date"], cutoff, classify_time)
            if not vital and field == "monitoring_data":
                vital = vital_series(sentence, record["archive_date"], cutoff, classify_time)
            if vital:
                rows.extend(vital)
            else:
                parts.extend(re.split(r"([；;])", sentence))
        for part in parts:
            if part in ("。", "\n", ";", "；"):
                continue
            section = part
            section = section.strip()
            if not section:
                continue
            if field == "rounds_record":
                opening = re.fullmatch(rf"({CLOCK})\s+(?:重点问题|(?:副主任医师|主任医师)?查房(?:记录)?)[：:]([^。；\n]+)",section)
                if opening:
                    # Keep the documented problem or bedside examination at rounds.
                    # Later undated narrative and unconfirmed laboratory results stay separate.
                    text = opening[2]
                    bedside = re.search(r"昏迷|瞳孔|光反射|GCS",text)
                    diagnosis = re.fullmatch(r"[\u4e00-\u9fff、/（）() ]{3,100}",text)
                    if (diagnosis or bedside) and not re.search(r"次|昨日|明日|随后|之后|最高|最低|趋势|拟|计划|检验|培养|血气|复查|\d:\d|→|…",text):
                        state,reason = classify_time(record["archive_date"],opening[1],cutoff)
                        if int(opening[1].split(":")[0]) < 7:
                            state,reason = "unknown","清晨查房日期待核"
                        rows.append(dict(field=field,metric="",source=section,source_group=section,
                                         point_clock=opening[1],status=state,reason=reason))
                        continue
            precise = parameter_events(section, field, record["archive_date"], cutoff, classify_time)
            if not precise:
                precise = bedside_settings(section, field, record["archive_date"], cutoff, classify_time)
            if precise:
                rows.extend(precise)
                continue
            series = timed_series(section, field, record["archive_date"], cutoff, classify_time) if (
                field in ("monitoring_data","orders_execution")
            ) else None
            if series is None and field == "orders_execution":
                series = execution_events(section, record["archive_date"], cutoff, classify_time, classify)
            if series is not None:
                rows.extend(series)
                continue
            if field == "orders_execution" and "→" in section:
                rows.append(dict(field=field, metric="", source=section, status="unknown",
                                 reason="调速串未完整定位，保留整段供核查"))
                continue
            metric = METRIC.match(section) if field == "monitoring_data" else None
            payload = section[metric.end():] if metric else section
            if metric and metric[1] == "血糖":
                entries = [part.strip() for part in re.split("[，,]", payload)]
                rows.extend(glucose_events(record["archive_date"], entries, cutoff))
                continue
            if DATE_OR_RELATIVE.search(payload) and re.search(r"[，,]", payload):
                rows.append(dict(field=field, metric="", source=section, status="unknown",
                                 reason="多分句日期归属待核"))
                continue
            previous_clock = None
            ambiguous_day = False
            for clause in re.split(r"[，,](?![^（）()]*[）)])(?![^\[\]]*\])", payload):
                clause = clause.strip()
                label = metric[1] if metric else ""
                status, reason = classify(record["archive_date"], field, clause, cutoff, label)
                point = LEADING_TIME.fullmatch(clause)
                if field == "orders_execution" and point and re.match(r"(?:起)?(?:降至|调至|增至|减至|调回|停泵)",point[3]):
                    status, reason = "unknown", "执行片段缺少药名"
                if field == "orders_execution" and point and not point[1] and int(point[2].split(":")[0]) < 7:
                    status, reason = "unknown", "清晨执行日期待核"
                if metric and point:
                    hh, mm = point[2].split(":")[:2]
                    minute = int(hh) * 60 + int(mm)
                    if previous_clock is not None and minute < previous_clock:
                        ambiguous_day = True
                    previous_clock = minute
                    if ambiguous_day:
                        status, reason = "unknown", "连续监测钟点回绕，日期待核"
                rows.append(dict(field=field, metric=label, source=clause, status=status, reason=reason,
                                 source_group=section))
    return rows
