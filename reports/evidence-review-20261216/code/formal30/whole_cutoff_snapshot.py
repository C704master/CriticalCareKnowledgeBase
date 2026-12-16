"""Read the source material needed for a single controlled cutoff replay."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from dotenv import dotenv_values

root = Path(__file__).resolve().parent
tag, = sys.argv[1:]
assert tag in {f"F{i:02d}" for i in range(1,31)}
data = (root/tag/"source.json").read_bytes()
case = json.loads(data)
days = [d["archive_date"] for d in case["ds"]]
pid = str(case["row"]["pid"]).encode().hex()
cfg = dotenv_values(root.parents[2]/"db_context_freshness_20261116/.env")
fields = ["date", "monitor", "doctor_advice", "operation_record", "inspection_visit", "checkout"]
columns = ",".join(f"'{k}',`{k}`" for k in fields)
sql = f"""SELECT JSON_OBJECT({columns}) FROM chat_history02.patient_info
WHERE patient_id=CONVERT(UNHEX('{pid}') USING utf8mb4)
AND date BETWEEN '{days[0]}' AND '{days[-1]}' ORDER BY date"""
proc = subprocess.run(["mysql","--protocol=TCP","--connect-timeout=10","--host="+cfg["DB_HOST"],
    "--port="+cfg["DB_PORT"],"--user="+cfg["DB_USER"],"--batch","--raw","--skip-column-names",
    "--default-character-set=utf8mb4"],input="START TRANSACTION READ ONLY;"+sql+";ROLLBACK;",
    env={**os.environ,"MYSQL_PWD":cfg["DB_PASSWORD"]},text=True,encoding="utf8",capture_output=True,timeout=60)
if proc.returncode:
    raise RuntimeError("read-only source query failed")
rows = [json.loads(z) for z in proc.stdout.splitlines()]
if [r["date"] for r in rows] != days:
    raise ValueError("missing or nonunique source dates")
out = root.parent/"cutoff_three_acceptance"/tag
out.mkdir(parents=True,exist_ok=True)
(out/"upstream.json").write_text(json.dumps(dict(case_sha=hashlib.sha256(data).hexdigest(),rows=rows),ensure_ascii=False),encoding="utf8")
print(tag,"three source days linked")
