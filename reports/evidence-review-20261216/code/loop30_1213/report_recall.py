from pathlib import Path
import json,collections
root=Path(__file__).resolve().parent
out=root/'recall_ab1214'
def read(p):return json.loads(p.read_text('utf-8-sig'))
rs=read(out/'results.json')
scores={s['key']:s for s in read(out/'scores.json')}
assert len(rs)==17 and len(scores)==10
text=['# 去除重复尾片与多目标首轮检索 · 2026-12-14','','10 处已知误改中，固定只交付前 5 片，原版、仅修切片、多目标轮流取片、再把缺少的关键词补回查询短句，关键证据覆盖分别为 3、3、4、5 处。按前 10 片分别为 5、5、6、7 处。没有重跑 V3 或修订。','',
'原始 17 条来自上轮所有实际改写。先修整行滑窗，末片已经覆盖行尾就停止。30 例共减少 76 个完全重复的尾片。旧排名用 rank1214.json，修复后实际重建涉及的病例索引，本地 BGE 与关键词各占一半。保持原日期约束。校内 Qwen3.8-27B 每次只收到一条脱敏待核主张。16 条生成非空查询，去重后 10 条为多目标，6 条为单目标。B23-1 空数组回退原查询。没有人工补检索词。B17 有一条生成三个词，保留模型原输出。','',
'多目标依次取每条查询的第 1 名，再依次取第 2 名，按片段 ID 去重。补词版将每组关键词中未出现在短句的词加在句首再算向量。另试先保留修复后单查询前 2 条再接多目标，前 5 片覆盖 5 处，前 10 片覆盖 6 处。补词和保留两条是探索性变体。固定片数不代表 token 数和计算成本相等。','',
'## 十处误改的证据何时齐全','','数字是首次覆盖既定关键证据所需的最少片数。按实际切片和原文定位核对，不能将排名当作正确率。B04 允许当天摘要或检验。B10 要求跨夜序列、次日同钟点和日档统计，仍保留数据冲突。B18 需同片出现上调 5 与回调 3。B21 瞳孔检查双侧前后读数，氧疗核对方式和各指标。B29 核对当日流量和氧浓度。逐项条件见 eval_recall.py。','',
'|编号|原始短引|原版|仅修切片|多目标|多目标补词|','|---|---|---:|---:|---:|---:|']
refs={r['tag']+'-'+str(r['i']):r for r in read(root/'rank1214.json')}
for k,s in scores.items():
    text.append('|'+k+'|'+refs[k]['original']+'|'+'|'.join(str(max(s[g])) for g in ('A','B','merged','anchored'))+'|')
text+=['','## 17 条查询及首轮返回','','下列序号是各病例 input.json 的 patient 文本行号。长行可能对应多个片段。点击请求和结果可查系统提示、示例、实际输入和输出。完整排序见 [results.json](results.json)，片段 ID 仍以原 chunks.json 为准。','','|编号|小模型查询短句（相同查询合并）|仅修切片前5行号|多目标前5行号|补词前5行号|模型记录|','|---|---|---|---|---|---|']
for x in rs:
    k=x['key']
    p=next(a/k/'plan' for a in [out,out/'retry',out/'retry2'] if (a/k/'plan/answer.txt').exists())
    req=p/'calls/01_plan/request.json'
    assert read(req)['messages'][-1]['content']==refs[k]['claim']['claim']
    response=next(f for f in req.parent.glob('*/response.json') if read(f)['finish_reason']=='stop')
    ch=read(root/'B'/k[:3]/'chunks.json')
    cols=['、'.join(str(ch[j][1]) for j in x[g][:5]) for g in ['B','merged','anchored']]
    links=f'[请求]({req.relative_to(out).as_posix()}) · [响应]({response.relative_to(out).as_posix()})'
    text.append('|'+k+'|'+(' / '.join(q for q,_ in x['plans']) or '无查询，回退原检索')+'|'+'|'.join(cols)+'|'+links+'|')
text+=['','## 可复查的成功与退步','','B14 收缩压和舒张压各自排第 1。B06 需取到第 3 片才补齐三时点。B18 首片原为 46 字符冗余尾片；删除后完整记录仅从 16 到 15。短句补入药名后到第 4。B21 瞳孔双侧比较由第 9 退至第 11。B10 和 B04 也分别由 3、7 退到 5、10。','',
'只有重复尾片修复进入本地实验入口。新查询策略作为单独回放保留。原 30 例冻结数据未覆盖。']
(out/'切片与多目标检索_20261214.md').write_text('\n'.join(text)+'\n','utf8')
print('verified',len(rs),len(scores))
