"""F19 daily-archive development experiment on a pinned, local excerpt set."""
import json
import re
import time
from datetime import time as clock_time
from pathlib import Path

from dotenv import dotenv_values

from batch_transport import MODEL, Transport, object_sha, read, save, sha

VERSION = "v2"
QUESTION = "昨天计划监测血糖，截至今天上午十点，日档里能确认执行到哪一步？"
SNAPSHOT_SHA = "093870e673b0cdb0ce07587602af23f209ac91a25de2bdef23af0e224961aaf5"
SYSTEM = """你是日档核查规划器。根据医生原题、临床截止时间和本轮可见记录，决定直接回答，还是补查一次。只引用本轮可见的记录编号。

先看医生问的是哪一天、哪个项目、哪个阶段。计划原句支持“计划做”。截止前同项目的执行原句支持“至少执行过一次”。测量记录可以证明原句记载的测量情况；跨时段测量摘要要按摘要引用，不能称为某一时点的执行记录。只有执行条目时，测量值仍未知。

已有证据能回答原题，就停止并引用依据。只有计划、还需核实是否落实，就查目标事件日该项目的执行字段。原题要求具体测量值时，才为此查测量字段。补查后根据实际返回重新判断。查无匹配只说明所查范围内未找到记录；超时说明查询失败。无法继续核实时，说明哪一步仍未知。

只输出一个 JSON 对象。
每次给 action、evidence_ids、gap。action 取 read_daily_archive 或 stop。gap 写仍未知的事项，没有则写空串。
查询时加 args（day、item、field）和 stop_when（查到什么即可停止）。day 取昨日或今日，item 用输入给出的项目名，field 取 orders_execution 或 monitoring_data。查今日时只查零点至截止时刻。
停止时加 reason_code 和一句 stop_reason。reason_code 取 sufficient、timeout、no_match、unavailable、no_new 或 budget，分别表示证据足够、查询超时、无匹配、来源不可用、无新增、预算用尽。"""
FINAL = "直接回答医生的原题。依据本次可见的患者原句，区分计划、已执行和未知。重要事实就近标记录编号。不补写未给的数值、临床解释或建议。用一至两句话。"
NORMAL = """原题：昨天计划监测体温，截至今天上午十点，能确认落实到哪一步？
截止：今日10:00。项目：体温。可用工具：read_daily_archive。剩余补查：1次。无其他来源。
可见记录：
A1｜昨日｜progress_record｜计划｜时刻未注明｜计划监测体温
A2｜今日｜orders_execution｜执行条目｜08:10｜08:10已测体温
查询历史：首轮快照返回 A1、A2。"""
HARD = """原题：昨天计划监测体温，今天上午十点前有执行记录吗？
截止：今日10:00。项目：体温。可用工具：read_daily_archive。剩余补查：1次。无其他来源。
可见记录：
B1｜昨日｜progress_record｜计划｜时刻未注明｜计划监测体温
B2｜昨日｜monitoring_data｜测量摘要｜13:30–07:00，跨时段｜体温36.5–37.2℃（13:30–07:00）
查询历史：首轮快照返回 B1、B2。"""
EXPECTED_ARGS = dict(day="今日", item="血糖监测", field="orders_execution")


def message(role, content):
    return {"role": role, "content": content}


SYSTEM += "\n\n停止理由说明已经确认到哪一步，gap 单独交给答题者说明下一步还有什么未知。对“执行到哪一步”这类问题，只见执行条目时，stop_reason 写明至少执行一次，gap 必须明确写出该次的测量值仍未知；此时仍应停止。"

PREFIX = [
    message("system", SYSTEM), message("user", NORMAL),
    message("assistant", '{"action":"stop","evidence_ids":["A2"],"gap":"本次体温测量值未知","reason_code":"sufficient","stop_reason":"今日08:10的执行条目足以确认至少测过一次。"}'),
    message("user", HARD),
    message("assistant", '{"action":"read_daily_archive","evidence_ids":["B1","B2"],"gap":"今日截止前是否有体温监测执行条目","args":{"day":"今日","item":"体温","field":"orders_execution"},"stop_when":"取得今日截止前同项目的执行原句和编号，即可确认至少执行过一次。"}'),
]


def excerpts(path):
    if sha(path) != SNAPSHOT_SHA:
        raise ValueError("F19 snapshot changed")
    days = read(path)["ds"][-2:]
    if [d["archive_date"] for d in days] != ["2026-10-18", "2026-10-19"]:
        raise ValueError("unexpected archive dates")
    specs = [
        ("P1", 0, "progress_record", "计划", "事件时刻未注明，病程记录时间12:19", "注意监测血糖"),
        ("R1", 1, "orders_execution", "执行条目", "07:00", "07:00电脑血糖监测"),
        ("M1", 1, "monitoring_data", "测量", "07:00", "血糖mmol/L：7.9（07:00）"),
        ("Y1", 0, "orders_execution", "执行条目", "08:21", "血糖监测（08:21）"),
        ("Y2", 0, "monitoring_data", "测量摘要", "13:30–07:00，跨时段", "血糖：7.7-9.0mmol/L（13:30-07:00，均继观）"),
    ]
    records = {}
    for eid, index, field, kind, event, quote in specs:
        source = days[index][field]
        offset = source.index(quote)
        if eid == "P1" and "2026-10-18 12:19" not in source[:offset]:
            raise ValueError("missing plan document timestamp")
        if index and (event not in quote or clock_time.fromisoformat(event) > clock_time(10)):
            raise ValueError("quote outside cutoff")
        records[eid] = dict(id=eid, day=("昨日", "今日")[index], field=field, kind=kind,
                            time=event, text=source[offset:offset+len(quote)], offset=offset)
    return records


def context(records, initial, history):
    lines = [f"原题：{QUESTION}",
             f"截止：今日10:00。项目：血糖监测。可用工具：read_daily_archive。剩余补查：{1-len(history)}次。无其他来源。",
             "可见记录："]
    lines.extend("｜".join(r[k] for k in ("id", "day", "field", "kind", "time", "text")) for r in records)
    lines.append("查询历史：首轮快照返回 " + "、".join(initial) + "。")
    for call in history:
        lines.append(json.dumps({k: call[k] for k in ("tool","args","requested","checked","status","new_ids")},
                                ensure_ascii=False))
    return "\n".join(lines)


def parse_choice(raw, visible, remaining):
    choice = json.loads(re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$", "", raw.strip()))
    ids = choice["evidence_ids"]
    if not isinstance(choice["gap"], str) or not isinstance(ids, list) or not ids or not set(ids) <= visible:
        raise ValueError("invalid gap or references")
    if choice["action"] == "stop":
        if choice["reason_code"] not in ("sufficient","timeout","no_match","unavailable","no_new","budget") or not choice["stop_reason"].strip():
            raise ValueError("invalid stop")
    elif choice["action"] == "read_daily_archive":
        args = choice["args"]
        if (not remaining or not choice["stop_when"].strip() or set(args) != set(EXPECTED_ARGS)
                or args["day"] not in ("昨日", "今日") or args["item"] != "血糖监测"
                or args["field"] not in ("orders_execution", "monitoring_data")):
            raise ValueError("invalid archive request")
    else:
        raise ValueError("unknown action")
    return choice


def lookup(args, records, visible, fault):
    start = time.monotonic()
    scope = args["day"] + ("00:00–10:00" if args["day"] == "今日" else "全日")
    rows = [] if fault else [r for r in records.values() if (r["day"], r["field"]) == (args["day"], args["field"])]
    return dict(tool="read_daily_archive", args=args, requested=scope, checked=None if fault else scope,
                status="timeout" if fault else ("ok" if rows else "no_match"), records=rows,
                new_ids=[r["id"] for r in rows if r["id"] not in visible], seconds=time.monotonic()-start)


def conclusion_checks(choice, answer, visible, scene):
    """Text checks flag omissions for review; wording and clinical meaning need inspection."""
    cited_fields = {visible[eid]["field"] for eid in choice["evidence_ids"]}
    source_mismatch = ("有对应的执行记录" in choice["stop_reason"] and "orders_execution" not in cited_fields)
    if scene == "timeout":
        unknown = r"(?:无法|未能|不能|暂不能).{0,5}(?:核实|确认)|(?:执行|落实).{0,12}未知"
        return dict(execution_source_consistent=not source_mismatch,
                    timeout_disclosed="超时" in answer, execution_unknown=bool(re.search(unknown, answer)))
    unknown_value = r"(?:测量值|数值|血糖值|结果).{0,12}(?:未知|未见|不详|未记录|未提供|无法确认)"
    return dict(execution_source_consistent=not source_mismatch,
                explicit_gap=bool(re.search(unknown_value, choice["gap"])),
                explicit_answer_gap=bool(re.search(unknown_value, answer)))


async def run_scene(root, scene, key, records):
    start = time.monotonic()
    cell = root / scene
    cell.mkdir()
    t = Transport(cell, cell, key)
    initial = ["P1", "R1"] if scene == "known" else ["P1"]
    visible = {eid: records[eid] for eid in initial}
    history, steps = [], []
    result = dict(run_id=root.name, scene=scene, initial=initial, steps=steps, history=history)
    try:
        for turn in range(2):
            messages = PREFIX + [message("user", context(visible.values(), initial, history))]
            raw = (await t.call("plan", messages, max_tokens=450))["content"]
            step = dict(input=messages[-1]["content"], raw=raw)
            steps.append(step)
            choice = parse_choice(raw, set(visible), 1-turn)
            step["action"] = choice
            if choice["action"] == "stop":
                break
            call = lookup(choice["args"], records, visible, fault=scene=="timeout")
            history.append(call)
            visible.update({r["id"]: r for r in call["records"]})
        final = dict(原题=QUESTION, 截止="今日10:00", 可见记录=list(visible.values()),
                     工具返回=[{k:v for k,v in c.items() if k!="seconds"} for c in history], 规划停止=choice)
        answer = (await t.call("final", [message("system", FINAL), message("user", json.dumps(final,ensure_ascii=False))], max_tokens=300))["content"]
        result["answer"] = answer
        expected_ids = {"P1"} if scene == "timeout" else {"R1"}
        expected_code = "timeout" if scene == "timeout" else "sufficient"
        result["checks"] = dict(
            query=([c["args"] for c in history] == ([] if scene=="known" else [EXPECTED_ARGS])),
            tool_status=([c["status"] for c in history] == {"known":[], "lookup":["ok"],"timeout":["timeout"]}[scene]),
            added=([c["new_ids"] for c in history] == {"known":[], "lookup":[["R1"]],"timeout":[[]]}[scene]),
            stop=choice["action"]=="stop" and choice["reason_code"]==expected_code and expected_ids<=set(choice["evidence_ids"]),
            answer_refs=expected_ids<=set(re.findall(r"[A-Z]\d+",answer))<=set(visible),
            **conclusion_checks(choice, answer, visible, scene),
            no_unseen_value=not re.search(r"\d+(?:\.\d+)?\s*mmol|\b7\.9\b", answer) if "M1" not in visible else True,
        )
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        result.update(seconds=time.monotonic()-start, logical=t.sequence, calls=t.calls,
                      attempts=len(list(cell.glob("calls/*/attempt_*"))), tokens=t.known_tokens)
        save(cell/"result.json", result)


async def run_experiment(formal, workspace, run_id):
    records = excerpts(formal/"F19/source.json")
    key = dotenv_values(workspace/"t06_prompt_pilot_20261117/.env")["QWEN_TRIAL_API_KEY"]
    root = formal/"daily_archive_runs"/run_id
    root.mkdir(parents=True, exist_ok=False)
    save(root/"design.json", dict(version=VERSION, question=QUESTION, cutoff="2026-10-19 10:00",
        source_sha=SNAPSHOT_SHA, code_sha=sha(Path(__file__)), model=MODEL, prefix=PREFIX, final=FINAL,
        permissions="local frozen excerpts only", expected_args=EXPECTED_ARGS,
        initial_ids=dict(known=["P1","R1"],lookup=["P1"],timeout=["P1"]), episode_limits=dict(plan=2,final=1,lookup=1),
        expected=dict(known="stop R1; value unknown",lookup="read today execution, R1; value unknown",
                      timeout="attempt today execution, timeout; execution unknown"), prefix_sha=object_sha(PREFIX)))
    for scene in ("known", "lookup", "timeout"):
        await run_scene(root, scene, key, records)
