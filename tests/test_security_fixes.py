import tempfile
import unittest
from pathlib import Path

import httpx

from src.deepseek_chat import (
    _trim_context_memories,
    _trim_history_to_budget,
    build_system_prompt,
    member_context,
    parse_mention,
)
from src.pig_bot import MAX_TOTAL_PIG_BYTES, build_pig_reply, parse_command
from src.pig_memory import GroupMemory
from src.pig_web import web_answer
from src.pighub import PigImage, _is_safe_image_path
from src.qq_quote import quote_context


class SecurityAndReliabilityFixTests(unittest.TestCase):
    def test_onebot_runtime_error_degrades_gracefully(self):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"status": "failed", "retcode": 100, "data": None})

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            mc = member_context(client, "http://onebot.local", "tok", 123, "456")
            qc = quote_context(client, "http://onebot.local", "tok", 123, 789)

        self.assertIn("查询状态", mc)
        self.assertIn("查询状态", qc)

    def test_cq_at_with_trailing_params_and_self_id_type_safety(self):
        event = {
            "post_type": "message",
            "message_type": "group",
            "group_id": 100,
            "self_id": 999,
            "user_id": 888,
            "message": "[CQ:at,qq=999,name=猪猪] 你好",
        }
        self.assertEqual(parse_mention(event, {100}), "你好")

        self_event = dict(event, user_id="999", message="随机猪猪")
        self.assertIsNone(parse_command(self_event, {100}))
        self.assertIsNone(parse_mention(self_event, {100}))

    def test_bare_memory_prefix_does_not_false_trigger(self):
        with tempfile.TemporaryDirectory() as tmp:
            mem = GroupMemory(path=str(Path(tmp) / "m.sqlite3"), owner="10001")
            self.assertIsNone(mem.remember(100, "20002", "记忆力不好怎么办"))
            self.assertIsNotNone(mem.remember(100, "10001", "记住：周六开会"))
            self.assertIsNotNone(mem.remember(100, "10001", "记忆：周日休息"))

    def test_context_budget_trims_memories_and_history(self):
        ctx = {"本群长期记忆": ["a" * 5000, "b" * 5000, "c" * 5000]}
        trimmed = _trim_context_memories(ctx, max_chars=11000)
        self.assertEqual(len(trimmed["本群长期记忆"]), 2)

        hist = [{"role": "user", "content": "x" * 10000} for _ in range(5)]
        kept = _trim_history_to_budget(hist, max_chars=25000)
        self.assertEqual(len(kept), 2)

    def test_build_system_prompt_uses_dynamic_owner(self):
        prompt = build_system_prompt("777888")
        self.assertIn("QQ 777888", prompt)

    def test_build_pig_reply_respects_aggregate_byte_budget(self):
        class FakeHub:
            def random_image(self):
                return PigImage("p", "https://pighub.top/images/1.jpg", b"x" * (10 * 1024 * 1024), "image/jpeg")

        endpoint, payload = build_pig_reply(FakeHub(), 100, 5, "999")
        self.assertEqual(endpoint, "/send_group_forward_msg")
        self.assertEqual(len(payload["messages"]), MAX_TOTAL_PIG_BYTES // (10 * 1024 * 1024))

    def test_pighub_path_traversal_and_web_answer_non_dict_source(self):
        self.assertTrue(_is_safe_image_path("/images/a.png"))
        self.assertFalse(_is_safe_image_path("/images/../../etc/passwd"))
        self.assertFalse(_is_safe_image_path("http://127.0.0.1/images/a.png"))

        ans = web_answer({
            "content": "测试回答",
            "server_tool_calls": [{"calls": [{"status": "completed", "sources": [None, "bad", {"url": "https://example.com"}]}]}],
        })
        self.assertIn("https://example.com", ans)


if __name__ == "__main__":
    unittest.main()
