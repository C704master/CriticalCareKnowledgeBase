"""Run locally against one previously snapshotted case; never import batch main."""
import ast
import datetime
import json
from pathlib import Path
import re
import socket
import sys

def offline(*args,**kwargs):
    raise RuntimeError("offline cutoff replay")
socket.socket.connect=offline
formal=Path(__file__).resolve().parent
sys.path.insert(0,str(formal.parent))
from freeze import count,read,save,sha,redact
from clinical_redaction import STRUCTURED,staff_names

tag,=sys.argv[1:]
out=formal.parent/"cutoff_three_acceptance"/tag
f=read(formal/tag/"source.json")
m=next(x for x in read(formal/"manifest.json") if x["tag"]==tag)
path=formal/"prepare.py"
nodes=[n for n in ast.parse(path.read_text("utf8")).body if isinstance(n,ast.FunctionDef) and n.name in {"clean","prepare"}]
scope=dict(globals(),o=formal,rows={m["index"]:f["row"]})
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),"exec"),scope)
trace=[]
scope["prepare"]((tag,m["index"],m["group"]),trial_output=out/"freeze.json",cutoff_trace=trace,whole_source=read(out/"upstream.json"))
save(out/"audit.json",trace[0])
print(tag,"blocks",sum(x["status"]=="keep" for x in trace[0]["events"]),"tokens",read(out/"freeze.json")["patient_question_tokens"])
