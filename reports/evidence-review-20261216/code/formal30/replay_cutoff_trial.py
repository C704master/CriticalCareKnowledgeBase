"""Run with the LLM_lesson_customer_service2 Python from the project workspace."""
import ast
from collections import Counter
import datetime
import json
from pathlib import Path
import re
import socket
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))


def offline(*args, **kwargs):
    raise RuntimeError("network disabled during cutoff trial")


socket.socket.connect = offline
from freeze import count, read, save, sha, redact
from clinical_redaction import STRUCTURED, staff_names
from cutoff_trial import filter_day

cut = datetime.datetime.fromisoformat("2026-12-02 14:42:12")
fixture = {"archive_date": "2026-12-02", "orders_execution": "09:00 已执行甲；15:00 已执行乙",
           "monitoring_data": "10:00 测得指标甲",
           "abnormal_labs_summary": "09:00 已采血，14:42:55 发布检验结果甲；14:42 发布检验结果乙；14:42:11 发布检验结果丙；14:42:12 发布检验结果丁；09:30 检验项目甲"}
expected = ["keep", "future", "keep", "keep", "future", "unknown", "keep", "keep", "unknown"]
assert [r["status"] for r in filter_day(fixture, cut)] == expected
overnight = {"archive_date": "2026-12-02", "monitoring_data": "血糖：10:00 7，23:00 8，00:00 9，02:00 10"}
assert [r["status"] for r in filter_day(overnight, cut)] == ["keep", "future", "future", "future"]
boundary = datetime.datetime.fromisoformat("2026-12-03 02:00:12")
assert [r["status"] for r in filter_day(overnight, boundary)] == ["keep","keep","keep","unknown"]
repeat_clock = dict(overnight, monitoring_data="血糖：07:00 8，22:00 9，01:00 7，07:00 8")
assert [r["event_day"] for r in filter_day(repeat_clock,cut)] == ["2026-12-02"]*2+["2026-12-03"]*2
for invalid in ("06:00 9", "23:00 8，01:00 9，00:30 10", "15:00 7，14:00 8",
                "22:00 7，次日或昨日 02:00 8", "22:00 7，02:00 8，02:00 9"):
    assert all(r["status"]=="unknown" for r in filter_day(dict(overnight,monitoring_data="血糖："+invalid),cut))
oximetry = {"archive_date": "2026-12-02", "monitoring_data": "脉搏血氧饱和度%：12:00 98，15:00 96"}
oxygen_events = filter_day(oximetry, cut)
assert [(r["metric"], r["status"]) for r in oxygen_events] == [
    ("脉搏血氧饱和度%", "keep"), ("脉搏血氧饱和度%", "future")
]

# prepare.py starts a 30-case job at module scope. Execute only its original
# function bodies against the frozen source; the trial path disallows DB reads.
tag = "F04"
source_path = HERE/tag/"source.json"
history_path = HERE/tag/"freeze.json"
hashes = [sha(source_path), sha(history_path)]
source = read(source_path)
manifest = next(m for m in read(HERE/"manifest.json") if m["tag"] == tag)
env = dict(globals(), o=HERE, rows={manifest["index"]: source["row"]})
path = HERE/"prepare.py"
nodes = [n for n in ast.parse(path.read_text("utf8")).body if isinstance(n, ast.FunctionDef) and n.name in {"prepare", "clean"}]
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), env)
out = HERE.parent/"cutoff_trial_F04"
out.mkdir(exist_ok=True)
trace = []
raw = read(out/"glucose_source.json")
env["prepare"]((tag, manifest["index"], manifest["group"]), cutoff_trace=trace, trial_output=out/"freeze.json",glucose_source=raw)
save(out/"trace.json", trace)
trial = read(out/"freeze.json")
historical = read(history_path)
day = source["row"]["d"]
assert hashes == [sha(source_path), sha(history_path)]
assert trial["patient"] in trial["prefix"] and trial["cutoff"] == source["row"]["t"]
for r in trace:
    if r["status"] == "keep":
        if r.get("record_day"):
            assert r["source"] in raw["days"][r["record_day"]]["entries"]
        else:
            assert r["source"] in source["ds"][-1][r["field"]]
        assert r["source"] in trial["prefix"]
tails = [r for r in trace if r.get("inferred")]
accepted = [r for r in tails if r["status"]=="keep"]
excluded = [r for r in tails if r["status"]=="future"]
assert [r["source"].split()[0] for r in accepted]==["00:30","02:30","04:00","06:00"]
assert [r["source"].split()[0] for r in excluded]==["00:00","02:00","04:00","05:00","06:00"]
assert all(r["event_day"]==day for r in accepted)
for r in tails:
    line=f"血糖：{r['source']} {r['unit']}（按跨午夜序列推定，源记录行日期 {r['record_day']}）"
    assert trial["prefix"].count(line)==int(r["status"]=="keep")
print("inferred glucose: kept",len(accepted),"future",len(excluded))
print("synthetic:", len(expected)+4+len(oxygen_events), "F04 cutoff:", trial["cutoff"])
for field in fixture.keys() | source["ds"][-1].keys():
    group = [r for r in trace if r["field"] == field]
    if group:
        print(field, dict(Counter(r["status"] for r in group)),
              "old frozen blocks:", historical["kept"].count(day+" "+field))
print("unknown reasons:", dict(Counter(r["reason"] for r in trace if r["status"] == "unknown")))
