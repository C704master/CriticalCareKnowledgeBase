import unittest

from evidence_selector import validate_selection


def validate_quote(source, quote):
    row = {"编号": 1, "原句": quote, "子问题": "测试", "支持程度": "充分", "理由": "测试"}
    return validate_selection({"选择": [row]}, [{"L5原文": source}])[0]


class SourceQuoteTests(unittest.TestCase):
    def test_original_and_restored_quotes(self):
        for newline in ("\n", "\r\n", "\r"):
            source = "甲气管切" + newline + "开管乙"
            exact = source[1:-1]
            self.assertEqual(validate_quote(source, exact)["原句"], exact)
            restored = validate_quote(source, "气管切开管")
            self.assertEqual(restored["原句"], exact)
            self.assertEqual(restored["模型原句"], "气管切开管")

    def test_reject_changes_and_ambiguous_restoration(self):
        cases = [
            ("需3～5分钟", "需3～6分钟"), ("每次3 mg", "每次3 ml"),
            ("操作时不得拔管", "操作时得拔管"), ("如有低氧则监测", "如有则监测"),
            ("每4\n6小时", "每46小时"), ("甲\n\n乙", "甲乙"), ("呼 吸", "呼吸"),
            ("甲\n甲\n甲\n甲", "甲甲甲"),
        ]
        for source, quote in cases:
            with self.subTest(source=source, quote=quote), self.assertRaises(ValueError):
                validate_quote(source, quote)
