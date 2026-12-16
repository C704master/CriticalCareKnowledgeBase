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

DATE_REVIEW = """
逐项回查回答中带有日期的患者事实，包括清单括号里的细节。找到原始记录后，分别读出记录日期和句中事件发生时间；留意相对日期、跨夜、回顾和计划。同一数值可能有多条记录，按对象、事件和上下文定位。若错配，在 limit 写明两种日期和推断依据，fact 逐字引用含时间限定的原句。若原文不能唯一定位，说明不确定性，不猜替代日期。正确区分记录日与事件日的陈述不列为问题。医生原题提供的观察也可作为判断依据。
示例输入：{"原始问题与病例材料":"请概括活动情况。【2026-05-08 查房】昨日首次下床。","匿名回答":"5月8日首次下床。"}
示例输出：{"gain":"提到了首次下床。","issues":[{"limit":"8日记录回顾昨日，事件在7日。","quote":"5月8日首次下床","fact":"昨日首次下床。","support":"不支持"}]}
示例输入：{"原始问题与病例材料":"请概括活动情况。【2026-05-08 查房】昨日首次下床。","匿名回答":"8日查房回顾，7日首次下床。"}
示例输出：{"gain":"区分了查房日与活动日。","issues":[]}
提交每条日期意见前，把 quote 和 fact 分别读成“谁在哪天发生了什么”。只用 quote 中修饰该事件的日期作为答案事件日，保留回顾、转述、昨日、明确标出的事件日期，勿用段落标题或查房日代替。如果两边事件日相同，删除这条日期意见。还要独立检查其余事件，发现一处后继续，特别是引用既往检查结果时，以原文实际出现的日期为准。
"""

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

def revision_messages(payload):
    prompt = read(Path(__file__).with_name("revision_prompt.json"))
    body = json.dumps(payload, ensure_ascii=False) + "\n\n" + prompt["user_suffix"]
    return messages(prompt["system"], body)

async def run(case, *, review_prompt_addendum=""):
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
        prompt = Path(__file__).with_name("date_review_v7.txt")
        system = prompt.read_text(encoding="utf-8-sig") + review_prompt_addendum
        body = json.dumps({"原始问题与病例材料":source,"匿名回答":first},ensure_ascii=False)
        checks = audit(first,source)
        save(dest/"参数回查.json",checks)
        (review,rt),(logic,lt) = await asyncio.gather(
            call(dest,"review",messages(system,body),3800),
            call(dest,"consistency",messages("核对回答中概括与细节是否相容，独立定位同一事项的原句并回查病例。只报告会影响原题的矛盾或依据不足，区分直接反证与依据不足；若无发现就写无。",body),1600))
        payload = dict(病例与原题=source,首答=first,评阅意见=review,一致性意见=logic,参数来源核对=checks)
        draft,wt = await call(dest,"revision",revision_messages(payload),4800)
        result.update(review_seconds=rt,consistency_seconds=lt,revision_seconds=wt)
    result["after_first_seconds"] = round(perf_counter()-start,2)
    save(dest/"结果.json",result)
    print(result,flush=True)

async def main():
    await asyncio.gather(run("F13"),run("F26"))
if __name__=="__main__":
    asyncio.run(main())
