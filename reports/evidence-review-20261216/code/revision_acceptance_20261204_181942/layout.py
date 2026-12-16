import json
def format_material(original):
 b=json.loads(original)
 return '\n\n'.join([title+'\n'+(b[key] if isinstance(b[key],str) else json.dumps(b[key],ensure_ascii=False,indent=1)) for key,title in [('首答','待修草稿（可能错误）'),('评阅意见','待核评语（可能错误）'),('参数来源核对','事实核验线索'),('病例与原题','权威输入：医生原题和按日期排列的原文')]])
