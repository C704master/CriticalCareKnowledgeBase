"""Additive, offline review of medication administration across a complete first answer."""
import json
import re

HEADER = re.compile(r'^【(\d{4}-\d{2}-\d{2}) (\w+)】')
TRIGGER = re.compile(r'曾予|已予|执行|给药|注射|输注|口服|泵入|泵速|停泵|服用|使用.{0,8}(?:药|素)|\d\s*(?:mg|mcg|μg|µg|ug|iu|u\b|ml|毫克|微克|片|粒)',re.I)
SYSTEM = """核验首答中的患者给药陈述。逐句读，每种实际执行药物分别核对药名、日期、钟点、剂量和速率；分清建议、计划、化验、操作以及已执行。共用日期按句法理解；跨日执行看正文。先找所称日期，再比对其他日期。不得用别日同药同剂量同钟点替本日作证。仅看到别日一致条目，写日期待复核，不声称当天从未用药。匹配只判断给药时间与剂量，途径等额外推论在理由中注明。每个片段返回一个对象，输出JSON数组，字段 id、药物（列表）。每种药字段 药名、标签、证据行（编号列表）、理由；标签仅限 支持、日期待复核、其他待复核。每项风险单独记录。无实际给药返回空列表。"""
EXAMPLE_INPUT = {'截止':'6月2日下午','执行记录':[{'行':1,'日档':'6月1日','原文':'甲药5mg（08:00）。'},{'行':2,'日档':'6月2日','原文':'09:00 乙药2mg。'}],'待审':[{'id':1,'答句':'6月2日09:00已予乙药2mg。'},{'id':2,'答句':'6月2日08:00曾予甲药5mg，必要时再评估。'}]}
EXAMPLE_OUTPUT = [{'id':1,'药物':[{'药名':'乙药','标签':'支持','证据行':[2],'理由':'日期、时刻及剂量一致。'}]},{'id':2,'药物':[{'药名':'甲药','标签':'日期待复核','证据行':[1],'理由':'唯一同药同量同刻记录属于6月1日，6月2日执行未获支持。'}]}]

def collect(answer,patient):
    orders=[]
    day=None
    for index,line in enumerate(patient.splitlines(),1):
        header=HEADER.match(line)
        if header:
            day=header[1] if header[2]=='orders_execution' else None
        elif day and line.strip():
            orders.append({'行':index,'日档':day,'原文':line})
    claims=[]
    for line in answer.splitlines():
        for sentence in re.split(r'[。；;]',line):
            if TRIGGER.search(sentence):
                claims.append({'id':len(claims)+1,'答句':sentence.strip(),'所在原行':line})
    return orders,claims

async def review(answer,source,folder,call,save):
    orders,claims=collect(answer,source['patient'])
    save(folder/'queue.json',{'执行记录':orders,'待审':claims})
    lines={r['行']:r for r in orders}
    results=[]
    for start in range(0,len(claims),6):
        batch=claims[start:start+6]
        body={'截止':source['cutoff'],'执行记录':orders,'待审':batch}
        def msg(role,value):
            return {'role':role,'content':value if isinstance(value,str) else json.dumps(value,ensure_ascii=False)}
        messages=[msg('system',SYSTEM),msg('user',EXAMPLE_INPUT),msg('assistant',EXAMPLE_OUTPUT),msg('user',body)]
        raw=await call(folder/f'batch_{start//6+1}',messages,3500)
        rows=json.loads(re.sub(r'^\s*```(?:json)?\s*|\s*```\s*$','',raw))
        if sorted(row['id'] for row in rows)!=[b['id'] for b in batch]:
            raise ValueError('给药核验存在漏项或重复')
        for row in rows:
            for drug in row['药物']:
                if drug['标签'] not in {'支持','日期待复核','其他待复核'} or any(i not in lines for i in drug['证据行']):
                    raise ValueError('无效给药判定或来源')
                if drug['标签']=='支持' and not drug['证据行']:
                    raise ValueError('支持判定缺少证据行')
                drug['来源']=[lines[i] for i in drug['证据行']]
        results.extend(rows)
    save(folder/'results.json',results)
