import sys,re
from pathlib import Path
D=Path(__file__).resolve().parent
patterns=dict(F12=r'7\.311|7\.278|46\.0|52\.4|9\.3|18:47|18:30',F26=r'GCS|VT|意识.{0,12}(改善|恶化)|[数总]分',F26_rev=r'GCS|VT|意识.{0,12}(改善|恶化)|[数总]分',F11=r'130\s*m[lL]|CT|部分好转',F15=r'呋塞米',F30=r'多泵|双泵|尼卡地平')
for path in sorted((D/sys.argv[1]).glob('*/*/output.txt')):
 tag=path.parent.name
 print(path.parent.parent.name,tag)
 for line in path.read_text('utf8').splitlines():
    hits=list(re.finditer(patterns[tag],line))
    if hits:print(' ',line[:850])
