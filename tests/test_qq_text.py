import unittest

from src.qq_text import plain_text


class PlainTextTests(unittest.TestCase):
    def test_escaped_qq_markdown(self):
        text = r"\### 关键机制" + "\\\n" + r"\- \*\*优先踩红区\*\*" + "\n" + r"https\://example.com/a?x=1&y=2#1"
        self.assertEqual(plain_text(text), "关键机制\n• 优先踩红区\nhttps://example.com/a?x=1&y=2#1")

    def test_links_code_and_normal_text(self):
        self.assertEqual(plain_text('[官网](https://example.com) 和 `print(1)`'), '官网：https://example.com 和 print(1)')
        self.assertEqual(plain_text('```python\nprint(1)\n```'), 'print(1)')
        self.assertEqual(plain_text('一加一等于2。\n来源：https://example.com'), '一加一等于2。\n来源：https://example.com')
