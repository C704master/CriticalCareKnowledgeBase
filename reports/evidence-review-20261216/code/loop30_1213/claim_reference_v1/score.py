"""本地计算短引覆盖，不把位置命中计为语义正确。"""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parent


def read_rows(path):
    return [json.loads(s) for s in path.read_text(encoding="utf-8-sig").splitlines() if s.strip()]


def score(rows):
    answers = {r["case"]: r["answer"] for r in read_rows(ROOT / "inputs.jsonl")}
    gold = read_rows(ROOT / "reference.jsonl")
    controls = read_rows(ROOT / "exclude.jsonl")
    covered, excluded = set(), set()
    merged = invalid = 0
    for r in rows:
        case, snippet = r["case"], r["quote"]
        line, start = r["line"], r["start"]
        lines = answers[case].splitlines()
        end = start + len(snippet)
        if not (snippet.strip() and 1 <= line <= len(lines) and start >= 0
                and lines[line - 1][start:end] == snippet):
            invalid += 1
            continue

        def matches(items):
            return {x["id"] for x in items if x["case"] == case and x["line"] == line
                    and start <= x["start"] and x["end"] <= end}

        found = matches(gold)
        merged += len(found) > 1
        covered.update(found)
        excluded.update(matches(controls))
    return dict(predictions=len(rows), invalid=invalid, multi_item_quotes=merged,
                covered=len(covered), total=len(gold), control_overlap=sorted(excluded),
                missing=[x["id"] for x in gold if x["id"] not in covered])


if __name__ == "__main__":
    for name in sys.argv[1:] or ["historical.spans.jsonl", "rule.jsonl"]:
        print(name, json.dumps(score(read_rows(ROOT / name)), ensure_ascii=False))
