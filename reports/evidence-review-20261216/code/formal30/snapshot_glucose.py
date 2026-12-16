"""Save just the two raw glucose series for a controlled formal30 cutoff replay."""
import argparse
from datetime import date, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from dotenv import dotenv_values

base = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("case", choices=[f"F{i:02d}" for i in range(1, 31)])
tag = parser.parse_args().case
source = (base/tag/"source.json").read_bytes()
case = json.loads(source)["row"]
day = date.fromisoformat(case["d"])
pid_hex = str(case["pid"]).encode().hex()
query = f"""SELECT JSON_OBJECT('day', date, 'monitor', monitor)
FROM chat_history02.patient_info
WHERE patient_id=CONVERT(UNHEX('{pid_hex}') USING utf8mb4)
AND date BETWEEN '{day-timedelta(days=1)}' AND '{day}' ORDER BY date"""
env = dotenv_values(base.parents[2]/"db_context_freshness_20261116/.env")
result = subprocess.run(["mysql", "--protocol=TCP", "--connect-timeout=10",
    "--host="+env["DB_HOST"], "--port="+env["DB_PORT"], "--user="+env["DB_USER"],
    "--batch","--raw","--skip-column-names","--default-character-set=utf8mb4"],
    input="START TRANSACTION READ ONLY;"+query+";ROLLBACK;", capture_output=True,
    text=True, encoding="utf8", env={**os.environ,"MYSQL_PWD":env["DB_PASSWORD"]},timeout=45)
if result.returncode:
    raise RuntimeError("read-only glucose query failed")
days = {}
seen = set()
for line in result.stdout.splitlines():
    row = json.loads(line)
    key = row["day"]
    if key in seen:
        raise ValueError("multiple source rows for one date; review before merging")
    seen.add(key)
    series = re.findall(r"血糖值\s*mmol/L[，,：:]([^;；\n]+)", row["monitor"] or "")
    if len(series) > 1:
        raise ValueError("multiple blood glucose series; review boundaries")
    if series:
        days[key] = dict(entries=[s.strip() for s in re.split("[，,]",series[0].strip().rstrip(",，"))],unit="mmol/L")
out = base.parent / ("cutoff_trial_"+tag)
out.mkdir(exist_ok=True)
snapshot = dict(source_sha=hashlib.sha256(source).hexdigest(),days=days)
(out/"glucose_source.json").write_text(json.dumps(snapshot,ensure_ascii=False,indent=2),encoding="utf8")
print(tag,"source days",len(days))
