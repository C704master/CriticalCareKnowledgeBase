from pathlib import Path
from collections import Counter
import json,statistics
root=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text('utf8'))
def load(name):return read(root/(name+'.json'))
rows=load('pair_review')
cases=load('case_metrics')
stats=load('checks')
assert len(stats)==len(cases)==30 and all(x['keep'] and x['exclude'] for x in stats)
assert all(x['label']!='未复核' for x in rows)
labels=Counter(x['label'] for x in rows)
outcomes=Counter(x['outcome'] for x in rows)
t=lambda x:str(x).replace('|','｜').replace('\n',' ')
def n(k):return sum(x[k] for x in cases)
def sel(tag):return [x for x in rows if x['tag']==tag]
def filelink(tag,name,desc):return f'[{desc}](B/{tag}/{name})'
def query(x):return len(x['actions'])>1
def fmt(v):return '、'.join(str(k)+' '+str(a) for k,a in v.items())
text=['# 新30例首答与纠错逐项实验账','',f"在 {n('edited')} 份被改写的回答中，共有 {sum(x['edited'] for x in stats)} 个实际变动片段。{fmt(outcomes)}。不能把改写次数当成纠正数。",'',
'## 计分口径','',
'30 位患者每人一题。按旧候选池标记分层，未以答题成败选例。首答无系统消息。抽取上限从历史脚本的 16 条收窄到每题 4 条，优先患者数字和时点，原句必须唯一定位。仅把输入中的患者摘要和日档建索引，医生问题本身也可能含证据。按整行切分，超长行按 820 字、步幅 700 切开。关键词与本地 BGE 各占一半，仅在模型给出两个日期时优先分日取。V3 请求模板逐项校验，最长 512 tokens。Agent 每轮自行选择保留、补查、改写或未决，每次补查追加两片，最多两轮。判断依据不充分时的误改也计入。所有病例仍是离线回放。','',
f"抽取 {n('extracted')} 条，定位 {n('located')} 条。附加 B07 两条和 B26 一条定向人工选句，标为未抽取，单列于正式模型分母外。研究侧由 Codex 对照实际输入复读，对原答连续短引计分。{fmt(labels)}。待定包括语境、单位、统计范围、推断和建议，不能当作已证实错误。没有医生盲评，不能估计整篇回答错误率。",'',
'定位列使用 input.json 的 patient 文本行号，从 1 开始。Q 表示医生原题。首答与终稿为模型实验记录，含错误，禁止临床使用。每例 first、extract、v3_*、action* 目录的 calls 子目录保存消息及原始响应。','',
'## 逐例结果','','|病例|提问时间|旧候选池|抽取/定位|V3 矛盾/不足/截断|补查次数|实际修改|证据|','|---|---|---|---|---|---|---|---|']
for m,s in zip(cases,stats):
    tag=m['tag']
    assert tag==s['tag']
    v=Counter(s['judgments'])
    links=' · '.join(filelink(tag,k,d) for k,d in [('input.json','输入'),('first/answer.txt','首答'),('results.json','动作'),('final.txt','终稿')])
    text.append(f"|{tag}|{s['cutoff'][:19]}|{'是' if s['prior'] else '否'}|{m['extracted']}/{m['located']}|{v['与原文矛盾']}/{v['证据不足']}/{v['截断']}|{m['queries']}|{s['edited']}|{links}|")
text+=['','## 逐条核对','','|病例/序号|首答短引|研究复读|V3|动作|修改后|结果|原文行号|判断依据|','|---|---|---|---|---|---|---|---|---|']
for x in rows:
    act=' → '.join(a[1] for a in x['actions'])
    text.append('|'+ '|'.join(t(v) for v in [x['tag']+'/'+x['i'],x['quote'],x['label'],x['v3'],act,x['final'] if x['outcome']!='未改' else '',x['outcome'],x['anchors'],x['reason']])+'|')
text+=['','## 独立定位实验','','[B07 手工选句后的两条动作](diagnostic_B07/results.json)。相同首答，人工指定引流量与体温，仅诊断抽取环节，不计入正式纠正。','',
'## 排除与异常','','本地保留旧请求与网络失败记录。B09、B10、B12、B18、B20 旧请求存在医务人员姓名漏遮，已提交校内接口，补遮重跑后仅计新版本。B12 初次生成长度不足，正式首答上限为 8192，其余默认 4096。网关失败后按阶段恢复。此处只统计正式链路。']
(root/'逐项实验账.md').write_text('\n'.join(text)+'\n','utf8')
print('stats',Counter(x['v3'] for x in rows),Counter(x['outcome'] for x in rows))
print('tokens',sum(x['input_tokens'] for x in stats),sum(x['output_tokens'] for x in stats))
print('queries',sum(query(x) for x in rows),n('queries'),sum(bool(x['queries']) for x in cases))
print('controls',sum(any(x['label']=='支持' and x['outcome']=='未改' for x in sel(c['tag'])) for c in cases))
