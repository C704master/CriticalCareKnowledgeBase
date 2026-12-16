"""Run the formal30 research-input acceptance suite offline, including the ordinary entry point."""
from collections import Counter
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from unittest.mock import patch
import prepare as builder
from freeze import read, save, sha

FORMAL = Path(__file__).resolve().parent
OUT = FORMAL.parent / "archive_only_30"
CASES = [f"F{i:02}" for i in range(1,31)]
REPORT = OUT/"program_acceptance.json"

def report(data):
    path = REPORT.with_suffix(".tmp")
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),"utf8")
    path.replace(REPORT)

def verify_boundaries(case, temp):
    tag = case["tag"]
    record = read(FORMAL/tag/"source.json")
    cutoff = datetime.fromisoformat(record["row"]["t"])
    day = cutoff.date()
    source = record["ds"][-1]
    before = (cutoff-timedelta(seconds=1)).strftime("%H:%M:%S")
    after = (cutoff+timedelta(seconds=1)).strftime("%H:%M:%S")
    minute = cutoff.strftime("%H:%M")
    # Mutate a private copy so all sentinels traverse preparation, redaction and assembly.
    source["abnormal_labs_summary"] = (source["abnormal_labs_summary"] or "")+(
        f"。{before} 发布检验结果边界甲；{after} 发布检验结果边界乙；"
        f"{minute} 发布检验结果边界丙；{before} 检验项目边界丁。")
    source["orders_execution"] = (source["orders_execution"] or "")+(
        f"。{(day+timedelta(days=1)).isoformat()} {before} 执行边界戊。"
        f"计划：{before} 执行边界己；{before} 执行边界庚。\n【拟执行】\n{before} 执行边界辛。")
    local = temp/tag
    local.mkdir()
    save(local/"source.json",record)
    with patch.object(builder,"o",temp):
        builder.prepare((tag,case["index"],case["group"]))
    prefix=read(local/"freeze.json")["prefix"]
    assert "发布检验结果边界甲" in prefix,tag
    assert all(("边界"+v) not in prefix for v in "乙丙丁戊己庚辛"),tag

def historical_clock_check(freeze):
    cutoff=datetime.fromisoformat(freeze["cutoff"])
    header=r"^【(?:摘要 (?:转入原因|转入后病情)|\d{4}-\d\d-\d\d [a-z_]+)】"
    stamped=r"(?<!\d)(20\d\d[-/]\d{2}[-/]\d{2})(?:\s+([0-2]?\d:\d\d(?::\d\d)?))?"
    text=freeze["patient"]
    for ds,clock in re.findall(stamped,re.sub(header,"",text,flags=re.M)):
        day=date.fromisoformat(ds.replace("/","-"))
        assert day<=cutoff.date(),(ds,clock)
        if clock and day==cutoff.date():
            t=datetime.strptime(ds.replace("/","-")+" "+clock,"%Y-%m-%d %H:%M"+(":%S" if clock.count(":")==2 else ""))
            if clock.count(":")==1:
                t+=timedelta(seconds=59,microseconds=999999)
            assert t<=cutoff,(ds,clock)

def run():
    if not __debug__:
        raise RuntimeError("acceptance requires assertions enabled")
    OUT.mkdir(exist_ok=True)
    report({"status":"running"})
    for script in ("replay_archive_only","accept_archive30","accept_archive_series","accept_parameter_points",
                   "accept_discovered_series","accept_discovered_executions","parameter_inventory"):
        subprocess.run([sys.executable,"-X","utf8",str(FORMAL/(script+".py")),"--all"],check=True)
    matched=read(OUT/"entrypoint_checks.json")
    checks=read(OUT/"checks.json")
    inv={x["case"]:x["counts"] for x in read(OUT/"parameter_inventory.json")}
    mono=read(OUT/"discovered_series_checks.json")
    execution=read(OUT/"discovered_execution_checks.json")
    cases={case["tag"]:case for case in read(FORMAL/"manifest.json")}
    assert sorted(cases)==CASES and [x["case"] for x in checks]==CASES
    examples=read(OUT/"parameter_checks.json")["examples"]
    rows=[]
    with tempfile.TemporaryDirectory(dir=FORMAL.parent) as tmp, patch.object(builder,"query",side_effect=AssertionError("offline check attempted DB read")):
        for tag in CASES:
            verify_boundaries(cases[tag],Path(tmp))
            historical_clock_check(read(OUT/tag/"freeze.json"))
            independent=[r for r in mono+execution if r["case"]==tag]
            assert independent and all(r["expected"]==r["actual"] for r in independent),tag
            required=sum(r["expected"] for r in independent)
            extra_keep,extra_exclude=examples.get(tag,([],[]))
            # Each patient has actual-source positive and negative checks in addition
            # to the universal cutoff controls. The original paired test adds one each.
            assert required+len(extra_keep)+1>=2 and len(independent)-required+len(extra_exclude)+1>=2,tag
            assert any(x["case"]==tag and x["freeze_sha"]==sha(OUT/tag/"freeze.json") for x in matched)
            assert not (inv[tag].get("clock render_review") or inv[tag].get("clock review")),tag
            rows.append(dict(case=tag,passed=True,independent_comparisons=len(independent),
                             required=required,case_positive_checks=required+len(extra_keep)+1,
                             case_negative_checks=len(independent)-required+len(extra_exclude)+1,
                             source_clock_unknown=inv[tag].get("clock unknown",0),
                             freeze_sha=sha(OUT/tag/"freeze.json")))
    report(dict(status="passed",scope="ordinary research input preparation; declared cutoff benchmarks",
                actual_patient_cases=len(rows),boundary_controls_per_case=8,cases=rows))
    print("PASS: 30 ordinary-entry cases, 240 boundary controls")
if __name__=="__main__":
    try:
        run()
    except Exception as exc:
        report(dict(status="failed",error=str(exc)))
        raise
