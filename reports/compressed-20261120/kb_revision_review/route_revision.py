"""Offline experiment: route the doctor question after releasing the archived first answer."""
import asyncio
import json
import sys
from pathlib import Path
from time import perf_counter

out = Path(__file__).resolve().parent
pilot = out.parent
sys.path.insert(0, str(pilot / "split_f26"))
from pilot import Transport, key, read
from gcs_source_review import audit

def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")

async def call(folder, name, messages, budget):
    dest = folder / name
    dest.mkdir(exist_ok=True)
    start = perf_counter()
    response = await Transport(dest, dest, key).call(name, messages, max_tokens=budget)
    log = next(dest.glob("calls/*/checkpoint.json"))
    selected = read(log)["selected_attempt"]
    assert read(log.parent / selected / "response.json")["finish_reason"] == "stop"
    text = response["content"].strip()
    (dest / "output.txt").write_text(text, encoding="utf8")
    return text, round(perf_counter() - start, 2)

def messages(system, body):
    return [{"role":"system","content":system},{"role":"user","content":body}]

async def run(case):
    dest = out / case
    dest.mkdir(exist_ok=True)
    base = pilot / case / "classified"
    first = (base / "first_answer.md").read_text("utf8")
    source = read(base / "calls/01_final/request.json")["messages"][-1]["content"]
    question = source.splitlines()[0].split("原问题：",1)[1]
    rules = (pilot.parent / "rule.txt").read_text("utf8")
    start = perf_counter()
    route, seconds = await call(dest,"route",messages(rules+"\n本步骤仅分类。只输出交接、单项事实、评分、综合判断、其他明确任务之一。示例：请简述转运风险→交接；请结合病情变化评估当前状况和治疗方向→综合判断。",question),100)
    assert route in {"交接","单项事实","评分","综合判断","其他明确任务"},route
    result = dict(case=case,question=question,route=route,route_seconds=seconds)
    if route == "综合判断":
        old = pilot / "split_f26/blind_review/review/1_逐项/pass1/calls/01_review/request.json"
        system = read(old)["messages"][0]["content"]
        body = json.dumps({"原始问题与病例材料":source,"匿名回答":first},ensure_ascii=False)
        checks = audit(first,source)
        save(dest/"参数回查.json",checks)
        (review,rt),(logic,lt) = await asyncio.gather(
            call(dest,"review",messages(system,body),3800),
            call(dest,"consistency",messages("核对回答中概括与细节是否相容，独立定位同一事项的原句并回查病例。只报告会影响原题的矛盾或依据不足，区分直接反证与依据不足；若无发现就写无。",body),1600))
        payload = dict(病例与原题=source,首答=first,评阅意见=review,一致性意见=logic,参数来源核对=checks)
        draft,wt = await call(dest,"revision",messages("依据实际病例材料对首答进行二次修订，完整回答医生原题。评阅意见可能有误，只采纳经原文核实的纠错。保留有据内容及原有格式；原文只记分项而未给总分时保留分项，不另推总分。不要把建议写成已执行。仅输出完整修订答复。",json.dumps(payload,ensure_ascii=False)),4800)
        result.update(review_seconds=rt,consistency_seconds=lt,revision_seconds=wt)
    result["after_first_seconds"] = round(perf_counter()-start,2)
    save(dest/"结果.json",result)
    print(result,flush=True)

async def main():
    await asyncio.gather(run("F13"),run("F26"))
if __name__=="__main__":
    asyncio.run(main())
