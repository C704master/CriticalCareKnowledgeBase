"""Local source check for dated GCS statements in the answer-form pilot."""
import re

HEADER = re.compile(r"【(\d{4}-\d{2}-\d{2}) ([^】]+)】")
PARTS = r"E[1-4]\s*V(?:[1-5]|T)\s*M[1-6](?!\d)"
RECORD = re.compile(r"GCS\s*(?:评分|总分)?\s*[:：为]?\s*(?:(?P<parts>" + PARTS + r")|(?P<total>\d{1,2})\s*分)")
DATE = r"(?<![\d-])(?:\d{4}-)?\d{2}-\d{2}(?![\d-])"
DATED = re.compile(r"(?P<date>" + DATE + r")(?:\s+(?P<time>\d{2}:\d{2}))?")
TOTAL = re.compile(r"(?P<date>" + DATE + r")\s*(?:为|是|[:：])\s*(?P<value>\d{1,2})\s*分")


def source_index(text):
    header = None
    records = []
    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith("【"):
            header = HEADER.fullmatch(line)
            continue
        if not header:
            continue
        clock = re.match(r"\s*(\d{2}:\d{2})", line)
        for match in RECORD.finditer(line):
            records.append(dict(date=header[1], section=header[2], line=number,
                                time=clock[1] if clock else None,
                                column=match.start()+1, quote=match[0],
                                kind=match.lastgroup, value=match[match.lastgroup]))
    return records


def audit(answer, source):
    records = source_index(source)
    checks = []
    def check(date, time, kind, value, quote):
        nearby = [r for r in records if (r["date"] == date or r["date"][5:] == date)
                  and (not time or r["time"] == time)]
        matches = [r for r in nearby if r["kind"] == kind
                   and r["value"].replace(" ", "") == value.replace(" ", "")]
        checks.append(dict(claim=quote, date=date, time=time, kind=kind, value=value,
                           status="来源已定位" if matches else "未定位同项来源",
                           evidence=matches or nearby))
    for sentence in re.split(r"[。！？\n]", answer):
        for clause in sentence.split("；"):
            for match in RECORD.finditer(clause):
                dates = list(DATED.finditer(clause, 0, match.start()))
                if dates:
                    date = dates[-1]
                    check(date["date"], date["time"], match.lastgroup,
                          match[match.lastgroup], clause[date.start():match.end()])
            heading = re.search(r"GCS\s*总分", clause)
            if heading:
                for match in TOTAL.finditer(clause, heading.end()):
                    check(match["date"], None, "total", match["value"], match[0])
    return checks
