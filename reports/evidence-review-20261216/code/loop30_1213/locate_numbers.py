"""从首答 JSONL 提取含数字的原文行。只定位，不判断事实。"""
import argparse
import json
import re
from pathlib import Path

LIST_PREFIX = re.compile(r"^\s*(?:#+\s*)?\d+[.、]\s*")
DIGIT = re.compile(r"[0-9]")


def locate_numbers(case, answer):
    for line_no, line in enumerate(answer.splitlines(), 1):
        # 序号只在判断时去掉，输出保留 Markdown 和缩进，便于回查原文。
        if DIGIT.search(LIST_PREFIX.sub("", line, count=1)):
            yield {"case": case, "line": line_no, "start": 0, "quote": line}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.inputs.resolve() == args.output.resolve():
        parser.error("输入与输出须为不同文件")
    results = []
    for line in args.inputs.read_text(encoding="utf-8-sig").splitlines():
        if line.strip():
            row = json.loads(line)
            results.extend(locate_numbers(row["case"], row["answer"]))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in results),
        encoding="utf-8",
    )
    print(f"候选行数 {len(results)}")


if __name__ == "__main__":
    main()
