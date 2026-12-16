"""Parse complete, explicitly timed execution clauses without carrying names across clauses."""
import re

from archive_timed_series import TIME

HEADER = re.compile(r"^(?:(?:当日单次给药|当日执行|离散执行|单次/间歇执行|当日操作及会诊|当日执行药物|具体执行记录|具体执行|当日其他治疗|其他治疗|药物执行|④抗感染|⑩其他)[：:]|【(?:监测|其他药物|其他用药|抗感染|抗凝/纤溶抑制|操作/护理)】|另(?=电脑血糖监测))")
DOSE = r"\d+(?:\.\d+)?\s*(?:μg|mg|ml|g|AxaIU|iu|片|粒|包)(?:/(?:kg/)?(?:h|min))?"
NAME = r"(?:\d+(?:\.\d+)?%|[\[\(（\u4e00-\u9fff])[\u4e00-\u9fffA-Za-z0-9.%()（）\[\]+\- ]{1,70}?"
PROCEDURE = (r"腰椎穿刺术|胸腔穿刺术|肢体气压治疗|局部浸润麻醉|特殊物理降温|内分泌科会诊|电脑血糖监测|"
             r"暖风被升温|耳穴疗法|静脉输液|小换药|鼻饲流质|颈托固定|胸带外固定|保留肠管|"
             r"轮椅(?:功能)?锻炼|呼吸力学监测(?:\(床旁\))?|(?:中药贴敷-)?中药热奄包(?:\(扩展\))?|"
             r"百多邦鼻腔擦涂|造口/造瘘护理|输液港护理常规|胃造瘘护理常规|多频振动治疗|"
             r"接触隔离|流质饮食|电脑中频电治疗|低频脉冲神经肌肉电刺激治疗|红外线治疗|"
             r"枸橼酸体外抗凝|运动功能检查|脏器功能检查|(?:监测|测)上肢臂围|血糖监测|"
             r"尿液PH监测|粪便隐血试验|急诊胸水(?:常规|生化)|(?:急诊)?脑脊液(?:常规(?:检查\(CSF\))?|生化)")
DRUG_WITHOUT_DOSE = r"美罗培南|万古霉素|卡泊芬净|哌拉西林他唑巴坦钠|艾司奥美拉唑钠|人血白蛋白|石蜡油|头孢他啶阿维巴坦钠"
BODY = rf"(?:(?:{NAME})\s*{DOSE}|{PROCEDURE})"
SINGLE = re.compile(rf"(?:{NAME}\s+(?:(?P<date>\d\d-\d\d) )?{TIME}\s*(?:执行量[:：]?)?\s*{DOSE}|{BODY}\s*(?:\d\d-\d\d )?(?:（{TIME}）|{TIME}))")
EXECUTED_INFUSION = re.compile(rf"{NAME}\s+(?P<clock>{TIME})\s*(?:执行量[:：]?\s*)?{DOSE}[，, ]+液体流速[:：]?\s*{DOSE}(?:[，, ]+固体流速[:：]?\s*{DOSE})?")
DOSE_LIST = re.compile(rf"(?P<subject>{BODY})\s*(?:\d\d-\d\d )?(?:（(?P<paren>{TIME}(?:、{TIME})+)）|(?P<bare>{TIME}(?:、{TIME})+))")
SCHEDULED = re.compile(rf"(?P<label>{BODY}|{DRUG_WITHOUT_DOSE})\s*(?:[：:]|持续泵入)?\s*(?:（(?P<paren>{TIME}(?:[、及]{TIME})*)(?:各一轮|多次给药|多次)?）|(?P<bare>{TIME}(?:、{TIME})*)(?:执行)?)")
SINGLE_RATE = re.compile(rf"(?P<label>{NAME}\s*{DOSE})\s*[(（](?P<t>{TIME})(?:起持续|起)?[)）]")
BLOCKED = re.compile(r"未|拟|待|计划|预计|次日|次晨|翌日|昨日|明日|暂停|取消|医嘱|收费|建议|必要时")


def execution_events(section, day, cutoff, classify_time, classify):
    text = HEADER.sub("", section.strip(), count=1).strip()
    if BLOCKED.search(text):
        return None
    if text.startswith(day[5:]+" "):
        text=text[6:].lstrip()
    if section != text and re.match(rf"^{TIME}\s*[^\d\s]", text) and not re.search(r"[，,]|→",text):
        state, reason = classify(day, "orders_execution", text, cutoff)
        if text[:5] < "07:00":
            state, reason = "unknown", "清晨记录日期待核"
        return [dict(field="orders_execution",metric="",source=text,status=state,reason=reason)]
    dates = re.findall(r"(?<!\d)\d\d-\d\d(?= )",text)
    if dates and dates != [day[5:]]:
        return None
    infusion = EXECUTED_INFUSION.fullmatch(text)
    if infusion:
        clock = infusion["clock"]
        state,reason = classify_time(day,clock,cutoff)
        if clock < "07:00":
            state,reason = "unknown","清晨执行日期待核"
        return [dict(field="orders_execution",metric="",source=text,source_group=section,
                     point_clock=clock,status=state,reason=reason)]
    single = SINGLE.fullmatch(text)
    shared = DOSE_LIST.fullmatch(text)
    if single:
        clocks = re.findall(TIME,text)
        if len(clocks) != 1:
            return None
        points = [(clocks[0], "", text)]
    elif shared:
        clocks = (shared["paren"] or shared["bare"]).split("、")
        if clocks != sorted(set(clocks)):
            return None
        points = [(clock,shared["subject"].strip(),clock) for clock in clocks]
    else:
        series = SCHEDULED.fullmatch(text)
        rate = SINGLE_RATE.fullmatch(text)
        if series:
            clocks = re.split("[、及]",series["paren"] or series["bare"])
            if clocks != sorted(set(clocks)):
                return None
            points = [(clock,series["label"].strip(),clock) for clock in clocks]
        elif rate:
            points = [(rate["t"],rate["label"].strip(),rate["t"])]
        else:
            return None
    result = []
    for clock, subject, source in points:
        status, reason = classify_time(day,clock,cutoff)
        if clock < "07:00" and not dates:
            status, reason = "unknown", "清晨记录日期待核"
        result.append(dict(field="orders_execution", metric=subject, source=source,status=status,reason=reason,
                           source_group=section,point_clock=clock))
    return result
