from pathlib import Path
from collections import Counter
import json,re
out=Path(__file__).resolve().parent
def load(path):
    return json.loads(path.read_text("utf-8-sig"))
def decode(t):
    return json.loads(re.sub(r"^```(?:json)?\s*|\s*```$","",t.strip()))
items=[]
for p in sorted((out/"索引").glob("*/row*.json")):
    tag=p.parent.name
    r=load(p)
    idx=r["id"]
    original=out/tag/p.name
    serial=out/"串行"/tag/f"{idx:02}"/"结果.json"
    batch=out/"分组补验"/tag/"返回.json"
    if original.exists():
        reply=load(original)["reply"]
        mode="单项"
    elif serial.exists():
        reply=decode(load(serial)["content"])
        mode="串行单项"
    elif batch.exists():
        lookup={int(x[0]):x[1:] for x in load(batch)}
        if idx not in lookup:continue
        reply=dict(zip(("label","quote","reason"),lookup[idx]))
        mode="分组补验"
    else:continue
    items.append(dict(case=tag,**{**r,"reply":reply},mode=mode))
(out/"盲核逐项汇总.json").write_text(json.dumps(items,ensure_ascii=False,indent=2),"utf8")
print(len(items),Counter(x["mode"] for x in items),Counter(x["reply"]["label"] for x in items))
