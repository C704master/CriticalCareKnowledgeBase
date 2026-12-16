"""Conservative grammars for dated bedside settings and therapeutic interventions."""
import re

from archive_timed_series import NUMBER, TIME

MODE = r"(?:P-SIMV|V-SIMV|SIMV\(PC\)\+PS|V-A/C|CPAP/PSV|PSV|HFNC|外出|有创|高流量|吸氧|清醒|嗜睡|镇静|[浅中深]昏迷|冰袋降温|冰毯降温|气管切开|气管插管)"
SETTING = r"(?:模式|呼吸/通气模式|呼吸机类型|神志|温度措施|潮气量设定|气道方式)"
TIMED = re.compile(rf"(?P<t>{TIME})(?:[-–—～](?:次日)?(?P<end>{TIME}))?\s*(?:起|均为|持续|均)?\s*(?P<value>{MODE}(?:（高流量(?:，鼻导管)?）)?)(?P<next>（次日）)?")
POST = re.compile(rf"(?P<value>{MODE}|{NUMBER}ml)[（(](?P<t>{TIME})(?:[-–—～](?P<end>{TIME})|起)?[)）]")
NAMED = re.compile(rf"(?P<label>{SETTING})[：:]?(?P<body>.+)")
SHARED = re.compile(rf"(?P<start>{TIME})[-–—](?P<end>{TIME})\s+(?P<body>.+)")
VENT = re.compile(rf"(?:呼吸/通气模式(?:{MODE})|呼吸机类型(?:高流量|有创)|气道方式(?:气管切开|气管插管)|吸入氧浓度{NUMBER}%|Flow氧流量{NUMBER}L/min)")
CARE = re.compile(rf"(?P<value>冰袋降温|冰毯降温)（(?P<t>{TIME})[-–—](?P<end>{TIME})）")

def events(section, field, day, cutoff, check):
    if field != "monitoring_data":
        return None
    shared = SHARED.fullmatch(section)
    if shared:
        facts = shared["body"].split("，")
        if all(VENT.fullmatch(v) for v in facts) and shared["start"] >= "07:00":
            clock = shared["start"]
            status,reason=check(day,clock,cutoff)
            return [dict(field=field,metric="",source=fact,display=clock+" "+fact,
                         point_clock=clock,source_group=section,shared_interval=shared.group(0)[:shared.end("end")],
                         status=status,reason=reason) for fact in facts]
    care = CARE.fullmatch(section)
    named = NAMED.fullmatch(section)
    if care:
        label = care["value"]
        parts = [section]
        points = [care]
    elif named:
        label = named["label"]
        parts = re.split(r"→|，(?![^（）]*）)",named["body"])
        points = [TIMED.fullmatch(item) or POST.fullmatch(item) for item in parts]
        if not all(points):
            return None
    else:
        return None
    last = ""
    rolled = False
    rows=[]
    for item,p in zip(parts,points):
        clock=p["t"]
        rolled |= clock < last or clock < "07:00" or bool(p.groupdict().get("next"))
        status,reason=check(day,clock,cutoff)
        if rolled:
            status,reason="unknown","后续班次日期待核"
        rows.append(dict(field=field,metric=label,source=item,display=clock+" "+p["value"],
                         point_clock=clock,source_group=section,status=status,reason=reason))
        last=p["end"] or clock
        rolled |= last < clock
    return rows
