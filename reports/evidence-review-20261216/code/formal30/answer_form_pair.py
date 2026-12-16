"""Prepare or use identical accepted F13 direct-arm inputs for the answer-form comparison."""
from pathlib import Path
from batch_transport import read, save, sha

def requests(formal):
    base = formal.parent
    folder = base / "answer_form_classified_v1"
    baseline = (base/"citation_rule_r1/system_prompt.txt").read_text("utf8")
    lines = baseline.splitlines(keepends=True)
    if not lines[1].startswith("先概括当前病情和近三天的重要变化"):
        raise ValueError("baseline prompt changed; review classification insertion")
    rule = (folder/"rule.txt").read_text("utf-8-sig").strip()
    examples = (folder/"examples.txt").read_text("utf-8-sig").strip()
    candidate = lines[0]+rule+"\n"+lines[1].split("。",1)[1]+"".join(lines[2:])+"\n"+examples+"\n"
    accepted = base/"archive_only_30"
    verdict = read(accepted/"program_acceptance.json")
    frozen = accepted/"F13/freeze.json"
    if verdict["status"]!="passed" or not any(r["case"]=="F13" and r["passed"] and r["freeze_sha"]==sha(frozen) for r in verdict["cases"]):
        raise ValueError("expected the accepted F13 input")
    historical = read(next((formal/"F13/direct/calls").glob("*_final/request.json")))
    if historical["messages"][0]["content"]!=baseline or read(formal/"F13/direct/evidence.json"):
        raise ValueError("expected original direct baseline and empty evidence")
    user = {"role":"user","content":read(frozen)["prefix"]}
    return {name:{**historical,"messages":[{"role":"system","content":prompt},user]}
            for name,prompt in (("baseline",baseline),("classified",candidate))}

if __name__=="__main__":
    formal=Path(__file__).resolve().parent
    pair=requests(formal)
    a,b=pair.values()
    assert a["messages"][0]!=b["messages"][0] and a["messages"][1:]==b["messages"][1:]
    assert {k:v for k,v in a.items() if k!="messages"}=={k:v for k,v in b.items() if k!="messages"}
    for version,request in pair.items():
        save(formal.parent/"answer_form_classified_v1"/f"F13_{version}_request.json",request)
    print("F13 paired requests prepared; accepted user inputs and model parameters identical")
