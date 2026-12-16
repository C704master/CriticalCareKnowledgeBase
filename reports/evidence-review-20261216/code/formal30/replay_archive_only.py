"""Replay the ordinary formal30 input builder and compare it with its traced output."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from shutil import copyfile
import sys
import prepare as builder
from freeze import count, read, save, sha

formal = Path(__file__).resolve().parent
all_cases = "--all" in sys.argv
selected = {f"F{i:02d}" for i in range(1,31)} if all_cases else {"F04","F23","F24","F25","F26","F27"}
out = formal.parent / ("archive_only_30" if all_cases else "archive_only_series_replay")
rows = []
with TemporaryDirectory(dir=formal.parent) as sandbox, patch.object(builder,"query",side_effect=AssertionError("offline replay attempted DB read")):
    for case in read(formal/"manifest.json"):
        tag = case["tag"]
        if tag not in selected:
            continue
        item = tag,case["index"],case["group"]
        src = formal/tag/"source.json"
        dest = out/tag
        dest.mkdir(parents=True, exist_ok=True)
        local = Path(sandbox)/tag
        local.mkdir()
        copyfile(src,local/"source.json")
        with patch.object(builder,"o",Path(sandbox)):
            builder.prepare(item)
        trace = []
        builder.prepare(item,cutoff_trace=trace,trial_output=dest/"freeze.json")
        frozen = read(dest/"freeze.json")
        assert (local/"freeze.json").read_bytes() == (dest/"freeze.json").read_bytes(), tag
        assert frozen["source_sha"]==sha(src) and frozen["question"]==read(formal/tag/"freeze.json")["question"]
        assert count(frozen["patient"]+frozen["question"])==frozen["patient_question_tokens"]
        save(dest/"trace.json",trace)
        rows.append(dict(case=tag,prefix_equal=True,freeze_sha=sha(dest/"freeze.json"),source_sha=sha(src)))
assert {r["case"] for r in rows} == selected
save(out/"entrypoint_checks.json",rows)
print(len(rows),"ordinary and traced input files byte-identical")
