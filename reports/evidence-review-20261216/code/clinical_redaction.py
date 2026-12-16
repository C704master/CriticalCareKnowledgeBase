"""Local redaction for frozen clinical input. Ambiguous labelled values need review."""
import re

STAFF_ROLE = r"(?:副主任医师|主任医师|主治医师|住院医师|进修医师|责任护士|管床护师|管床医生|管床医师|护士长|医师|医生|护士|主任)"
NAME = r"(?:[\u3400-\u9fff·]{2,4}|[A-Za-z][A-Za-z.'-]*(?:[ \t]+[A-Za-z][A-Za-z.'-]*)*)"
NAME_LABEL = r"(?:患者家属姓名|患者姓名|姓名|签名|签字|参加人员|查房人员|操作人员|记录者|" + STAFF_ROLE + ")"
ID_LABEL = r"(?:住院号|病案号|身份证号|床号|联系方式|联系电话|家庭住址)"
STRUCTURED = re.compile(rf"(?:{NAME_LABEL}|{ID_LABEL})")
CLOCK = r"(?=\d{1,2}:\d{2})"
BOUNDARY = rf"(?=[，,。；;（）()\n【】]|$)|{CLOCK}"
LABELLED = re.compile(
    rf"(?P<label>{NAME_LABEL}|{ID_LABEL})[ \t]*[：:][ \t]*"
    r"|(?P<legacy>患者姓名|姓名|住院号|病案号|身份证号|床号|签名|记录者)"
    r"[ \t]*(?=[A-Za-z0-9\u3400-\u9fff])"
)
# Keep annotation words next to an unlabelled staff title.
ROLE_PREFIX = re.compile(
    rf"(?P<lead>^|[\s，,。；;：:、（(【]|跟随|随同|邀请|以及|由|随|与|和|今)"
    r"(?P<action>(?:已)?授权)?"
    rf"(?P<name>[\u3400-\u9fff]{{2,4}}?)(?P<role>{STAFF_ROLE})"
)
NON_NAMES = set("主治 副主任 主任 进修 住院 上级 下级 值班 管床 主管 临床 责任 会诊 查房 记录 请示 联系 通知 咨询 经治 接诊 专科 上报 报告 核片 授权 已授权".split())
FIELD_VALUE = {
    "床号": r"[A-Za-z0-9-]+(?:床)?",
    "身份证号": r"[0-9A-Za-z-]+",
    "病案号": r"[0-9A-Za-z-]+",
    "住院号": r"[0-9A-Za-z-]+",
    "联系方式": r"\+?[\d()-]+(?:[ -]\d+)*",
    "联系电话": r"\+?[\d()-]+(?:[ -]\d+)*",
    "家庭住址": r"[^，,。；;（）()\n【】]+?(?:室|号|村|栋|楼|小区)",
}


def staff_names(text):
    """Collect names in staff-title mentions for this case's selected input."""
    names = set()
    for match in ROLE_PREFIX.finditer(text):
        name = match["name"]
        if (match["role"] not in {"副主任医师", "主任医师", "主治医师", "住院医师", "进修医师", "管床护师"}
                or name in NON_NAMES or name.startswith(("未", "无"))):
            continue
        names.add(name[1:] if len(name) == 4 and name.startswith("今") else name)
    return names


def redact_text(text, *, record_day=None, known_staff=()):
    def hide_value(match):
        label = match["label"] or match["legacy"]
        tail = text[match.end():]
        if match["legacy"] and tail.startswith(("确认", "已完成", "未完成", "后复查", "前复核")):
            return 0, ""
        if tail.startswith("[隐去]"):
            return len("[隐去]"), "[隐去]"
        if re.fullmatch(STAFF_ROLE, label) and tail.startswith(("建议", "认为", "未见", "继续", "暂缓", "复查", "考虑", "同意", "已停用")):
            return 0, ""
        if label in FIELD_VALUE:
            value = FIELD_VALUE[label]
        else:
            value = rf"{NAME}(?:{STAFF_ROLE})?(?:[、/](?:{NAME}(?:{STAFF_ROLE})?|{STAFF_ROLE}))*?"
        end = re.match(rf"(?:{value})(?:{BOUNDARY}|(?=[ \t]+(?:\d{1,2}:|[，。；）]|$))|(?=[ \t]*(?:{LABELLED.pattern})))", tail)
        if not end:
            raise ValueError(f"需复核身份字段边界（{label}）")
        value_text = tail[:end.end()]
        if label in FIELD_VALUE:
            return end.end(), "[隐去]"
        if re.search("未恢复|已停|停药|复查|建议|未见", value_text):
            raise ValueError(f"需复核姓名与临床事件边界（{label}）")
        # A list of staff can contain named or role-only entries.
        def mask_person(part):
            role = re.search(STAFF_ROLE + "$", part)
            if role:
                return ("[隐去]" if role.start() else "") + role.group()
            return "[隐去]"

        entries = re.split(r"([、/])", value_text)
        return end.end(), "".join(mask_person(p) if i % 2 == 0 else p for i, p in enumerate(entries))

    chunks = []
    pos = 0
    for match in LABELLED.finditer(text):
        if match.start() < pos:
            continue
        size, replacement = hide_value(match)
        chunks.extend((text[pos:match.start()], match.group(), replacement))
        pos = match.end() + size
    chunks.append(text[pos:])
    text = "".join(chunks)

    def hide_staff(match):
        name = match["name"]
        if name.startswith(("未", "无", "建议", "已联系", "已通知")) or name in NON_NAMES:
            return match.group()
        # "今某某某副主任医师查房" also carries a time qualifier.
        prefix = "今" if len(name) == 4 and name.startswith("今") else ""
        return match["lead"] + (match["action"] or "") + prefix + "[隐去]" + match["role"]

    text = ROLE_PREFIX.sub(hide_staff, text)
    if known_staff:
        # A department can sign a consultation as “科（姓名）”.
        text = re.sub(r"(科[（(])([\u3400-\u9fff]{2,4})([）)])",
                      lambda m: m[1] + ("[隐去]" if m[2] in known_staff else m[2]) + m[3],
                      text)
    # Keep times before bedside events (e.g. 09:00 床旁监测).
    text = re.sub(r"(?<![\d:])\d+[ \t]*床(?!旁|边|上|头|位)", "该床", text)
    text = re.sub(r"([（(]查房)[\u3400-\u9fff]{0,4}\d{3,}(?=[）)])", r"\1[隐去]", text)
    def hide_number(match):
        # A lab explicitly followed by this record's date in parentheses.
        if (record_day and match.group() == record_day.replace("-", "")
                and re.search(r"(?:CRP|测定|全套|检查|检验|检测)[（(]$", text[:match.start()], re.I)
                and text[match.end():].startswith((")", "）"))):
            return match.group()
        return "[编号隐去]"

    return re.sub(r"(?<!\d)\d{8,}(?!\d)", hide_number, text)
