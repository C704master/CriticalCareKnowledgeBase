from pathlib import Path
import json,difflib
d=Path(__file__).resolve().parent
def txt(p):return (d/p).read_text('utf8')
a=txt('A/output.txt')
result=['# 实际成稿差异','空行及未修改行在此省略。完整答复分别见 A/output.txt 和各组 revision/output.txt。']
for g in ['B','C','probe_action','probe_condition']:
    result.extend(['','## A → '+g,'','```diff',*difflib.unified_diff(a.splitlines(),txt(g+'/revision/output.txt').splitlines(),fromfile='A',tofile=g,n=0,lineterm=''),'```'])
(d/'答句变化.md').write_text('\n'.join(result),'utf8')
