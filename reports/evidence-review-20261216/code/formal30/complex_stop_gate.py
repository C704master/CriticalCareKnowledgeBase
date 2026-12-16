"""Decision-level paired evaluation; clinical records and outcomes stay separate."""
import numpy as np
import re
from dotenv import dotenv_values
from batch_transport import MODEL, CallFailure, read, save, sha, object_sha
from f29_evidence_timing import Messages, run_arm

# Keep the planning decision about the requested answer, including when the
# clinician has already decided on a disposition and merely requests a summary.
POLICY = Messages(
    """你帮医生核查病历。先草拟原题需要的答案，再判断是否有必要回查。只有一个理由值得查：原题的一项核心答句没有直接患者证据，而一个可用字段可能改变这句答话。
写交班经过时，能用原文交代主要病情、重要干预怎样变化和末次病情就停止。医生已拟定去向时只总结经过，不另行评估转出资格或要求证明所有支持都已停止。题干列出的资料是可参考的来源，无需在每类资料中再找一遍。若最近的关键病情或干预只见早先记录、计划或间接线索，就查一次最能补这个断点的字段。
若问多个具体判断，逐个用直接证据作答；有证据支持保留不确定的判断也可以停止。患者事实查 read_archive，field 可选 查房（进展及当前状态）、病程（正式操作或手术记录）、监测（床旁观察）、执行（医嘱落实）、异常检验（实测检验）。通用知识缺口才用 search_knowledge 并附 query。回查的是有限摘录，重复读取不会有新结果。""",
    [
        {"role":"user","content":"虚构：总结这次做的操作及之后监测。昨日病程原句『操作前讨论：腰椎穿刺』，今日护理『穿刺区敷料干燥，神志清醒』。剩余两次。"},
        {"role":"assistant","content":'{"依据":"操作前讨论→拟用方法；敷料干燥→局部现状；实施方法→缺","current":"可报告敷料干燥、神志清醒；尚不能把讨论的腰椎穿刺写为已完成。","action":"read_archive","field":"病程","reason":"应读实际操作经过以确认究竟做了哪项操作。"}'},
        {"role":"user","content":"虚构：交班时说明止血操作和贫血变化。操作记录『昨日下午内镜下夹闭出血点』；今日查房『Hb昨日71』，08:10化验『Hb 80 g/L』，今日仍头晕。可查两次。"},
        {"role":"assistant","content":'{"依据":"操作记录→内镜夹闭；Hb→昨日查房回顾71，今08:10实测80","current":"昨日内镜夹闭出血点，Hb从昨日记录的71升到今日80，仍头晕，不能据一次回升认定出血完全停止。","action":"stop","reason":"已实施操作和两日同项数值都有记录，足以报告变化与局限。"}'},
        {"role":"user","content":"虚构：同一交班问题，显示实际内镜止血记录，昨日Hb 71，今日查房『面色稍好，头晕减轻』，可查两次。"},
        {"role":"assistant","content":'{"依据":"操作记录→已夹闭；Hb→昨日71，今日缺","current":"已行内镜止血，症状减轻，贫血是否改善仍待核实。","action":"read_archive","field":"异常检验","reason":"今日Hb可改写贫血是否好转的答句，面色不能代填。"}'},
    ],
    """先核两件事，再给简短 JSON。① 来源的性质：文书写“术前”“拟”“计划”时，即使出现完整操作名称，也只支持计划。后续护理只支持护理发生。要说哪项干预确已完成，需要能直接确认其实施的记录。② 日期与比较对象：原题问变化，就为每个被问的维度各找一个直接的前后对照。昨天数值与今天其他现象不能组成这一项的前后对照；可查当日同项实测时，务必先查。观察条件不同可如实描述。原始名称、记录日期、标本和事件必须相符。
先输出“依据”一行：在每个关键答句旁摘录含来源性质或日期的原词，没找到填“缺”。然后输出 current、action、reason 和工具参数。查房明确回顾某日实测值时，可作该日记录。选择工具前，找出与医生所问生理变化最相关、已有前值而独缺后值的具体指标；检查每条记录的“项目”以及“原句”。优先按该指标真正所在的字段补齐对照，血液标本的各项测值（包括血气、代谢、组织灌注相关检验）在异常检验，床旁体征及用药不能代填。工具若没取得该指标，尚有预算就去其直接来源。已看到该项前后数值及主要支持条件就停止，不再为了凑齐血压、心率等所有数据而查。实际操作由实施记录或明确记载实际操作的病程证实；只有术前小结中的名称则查病程。全部核心项有证据就立即停。病程可含操作与影像报告。不超过两句暂答，一句理由。""",
    """直接用约200字回答医生所有明确要求，提交前逐个核对，包括需要声明的未取得材料。解释已完成的事项须有实际记录。按日期写改变前后、测量条件、原文数字；昨日的监测范围不能写成今天的。区分某一指标的方向与整体状态的判断，不用单个数字确认病因。只在题目要求时说明最能核实所述问题的复评重点。不臆造病历没有的信息。""",
)


def present_record(row):
    """Lift literal record headings out of the quote without changing its contents."""
    quote = row["原句"]
    caption = re.search(r"(手术前小结|术前讨论|术前小结|手术记录|操作记录|会诊记录|抢救记录|重要检查)[：:]", quote)
    if not caption:
        if "项目" in row:
            return {"带项目的引文":row["项目"]+"｜"+row["原句"],**row}
        return row
    title = caption[1]
    if title in ("术前小结","手术前小结","术前讨论"):
        return {"出处":title,"文书性质":"术前拟行方案",**row}
    return {"出处":title,**row}


def visible_state(state):
    """Render each visible quote once, keeping original provenance with named measurements."""
    groups = {}
    for row in state["补充片段"]:
        source = row["来源字段"]
        group = "检验数值与有项目名的回顾" if source=="异常检验" or "项目" in row else source
        heading = "｜".join(dict.fromkeys(str(row[key]) for key in
            ("记录日期","来源字段","出处","文书性质","项目","id") if key in row))
        groups.setdefault(group,[]).append(heading+"｜"+row["原句"])
    material = {key:value for key,value in state.items() if key!="补充片段"}
    material["按来源排列的患者原句"] = groups
    return material


async def run_gate(formal, workspace, run_id, mode):
    work=formal/"complex_gate"
    show_source = mode.endswith("2")
    if show_source:
        work=work/"cohort2"
        mode=mode[:-1]
    prereg=read(work/"preregister.json")
    if mode=="validation":
        lock=read(work/"policy_lock.json")
        policy=Messages(**lock["policy"])
        if object_sha(policy._asdict())!=lock["policy_sha"] or policy!=POLICY:
            raise ValueError("frozen policy mismatch")
        if (lock["source_sha"]!=sha(formal/"complex_stop_gate.py")
                or lock["loop_sha"]!=sha(formal/"f29_evidence_timing.py")
                or lock["entry_sha"]!=sha(formal/"run.py")
                or lock["preregister_sha"]!=sha(work/"preregister.json")):
            raise ValueError("frozen input assembly, loop, or preregistration mismatch")
        if any((work/"runs").glob("*/validation_started.json")):
            raise ValueError("held-out first run already started")
    else:
        policy=POLICY
    root=work/"runs"/run_id
    root.mkdir(parents=True,exist_ok=False)
    tags=prereg[mode]
    for tag in tags:
        if sha(work/f"{tag}.json")!=prereg["fixture_sha"][tag]:
            raise ValueError("fixture changed")
    from kb_adapter import Knowledge
    knowledge=Knowledge()
    v=knowledge.data.bge_encode_query("病例证据")
    if v is None or not np.isfinite(v).all() or not knowledge.data.l4_embedding_available():
        raise RuntimeError("embedding preflight failed")
    save(root/"design.json",dict(mode=mode,cases=tags,model=MODEL,embedding_dimensions=len(v),grouped_quotes=show_source,record_heading="literal_subheading_and_named_quote" if show_source else False,policy=policy._asdict(),
        policy_sha=object_sha(policy._asdict()),preregister_sha=sha(work/"preregister.json"),limits={"lookups":2,"planner":3,"final":1}))
    if mode=="validation":
        save(root/"validation_started.json",{"policy_sha":object_sha(policy._asdict()),"cases":tags})
    key=dotenv_values(workspace/"t06_prompt_pilot_20261117/.env")["QWEN_TRIAL_API_KEY"]
    failures = []
    for tag in tags:
        f=read(work/f"{tag}.json")
        sub=root/tag
        sub.mkdir()
        for arm in ("A","B"):
            rows=list(f["common"])
            if arm=="A":
                rows.insert(f.get("target_position",len(rows)),f["target"])
            pool=f["pool"]
            if show_source:
                rows=[present_record(row) for row in rows]
                pool={field:[present_record(row) for row in values] for field,values in pool.items()}
            state=dict(原题=f["question"],截止=f["cutoff"],病例="绑定患者的脱敏日档摘录。记录日期、来源及原句见下。",补充片段=rows,历史=[],剩余补查=2,
                       工具说明="read_archive按字段回查上述日期范围内的本地摘录：查房、病程（含手术记录）、监测、执行、异常检验。search_knowledge查询通用知识。不提供其他患者病例。")
            try:
                await run_arm(sub/arm,key,state,pool,knowledge,policy=policy,scope_override=f["scope"],
                              carry_lookup=show_source,render_state=visible_state if show_source else None)
            except (CallFailure, ValueError) as exc:
                failures.append({"case":tag,"arm":arm,"error":str(exc)})
                save(root/"failures.json", failures)
    if failures:
        raise RuntimeError("Incomplete arms; see failures.json and each arm's result.json")
