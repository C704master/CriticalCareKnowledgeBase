"""Check the offline request pair. Optionally screen an F13 first answer."""
import json
from pathlib import Path
import re
import sys

root = Path(__file__).resolve().parent
baseline, candidate = [
    json.loads((root / f"F13_{version}_request.json").read_text("utf8"))
    for version in ("baseline", "candidate")
]
assert baseline["messages"][0] != candidate["messages"][0]
assert baseline["messages"][1:] == candidate["messages"][1:]
assert [m["role"] for m in candidate["messages"]] == ["system", "user"]
assert {k:v for k,v in baseline.items() if k!="messages"} == {k:v for k,v in candidate.items() if k!="messages"}
patient = candidate["messages"][1]["content"]
assert "鼻导管吸氧5L/min" in patient and "脉搏血氧饱和度%：12:00 98" in patient
assert "脉搏血氧饱和度%：13:00 98" not in patient
print("PASS: paired messages, fixed input and parameters, checked source excerpts")
if len(sys.argv) == 2:
    answer = Path(sys.argv[1]).read_text("utf8").strip()
    blocks = re.split(r"\n\s*\n", answer)
    assert answer and len(blocks) == 1 and not re.search(r"(?m)^\s*(?:#|[-*] |\d+[.)、])", answer), "check one-paragraph form"
    print("Format screen passed. Review risk, supporting patient facts and omissions manually.")
