import re
from run import HEADER, normalize
def split(patient):
    chunks = []
    day = None
    subheading = ""
    for line_num, line in enumerate(patient.splitlines(), 1):
        line = line.strip()
        match = HEADER.fullmatch(line)
        if match:
            day, header = match[1], line
            subheading = ""
        elif line.startswith("【摘要"):
            day = None
        elif day and line:
            if re.fullmatch(r"【[^】]+】(?:[（(]注[：:].*[)）])?", line):
                subheading = line
                continue
            context = " ".join(filter(None, (header, subheading)))
            chunks.append((day, line_num, context, line, normalize(line)))
    return chunks
