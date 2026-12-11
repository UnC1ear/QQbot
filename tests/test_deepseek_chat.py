import json
import unittest
from unittest.mock import patch

import httpx

from src.deepseek_chat import chat_reply, parse_mention, member_context


class DeepSeekTests(unittest.TestCase):
    def test_only_explicit_bot_mentions(self):
        event = dict(post_type="message", message_type="group", group_id=1,
                     user_id=2, self_id=3, message=[
                         {"type": "at", "data": {"qq": "3"}},
                         {"type": "text", "data": {"text": " 你好 "}}])
        self.assertEqual(parse_mention(event, {1}), "你好")
        self.assertIsNone(parse_mention(event, {4}))
        self.assertIsNone(parse_mention(dict(event, user_id=3), {1}))
        for message in ["你好", "[CQ:at,qq=4]你好", "[CQ:at,qq=all]你好"]:
            self.assertIsNone(parse_mention(dict(event, message=message), {1}))
        self.assertEqual(parse_mention(dict(event, message="[CQ:at,qq=3]你好"), {1}), "你好")

    @patch.dict("os.environ", {"DEEPSEEK_API_KEY": "test-key"})
    def test_api_payload_and_answer(self):
        def handle(request):
            self.assertEqual(request.headers["authorization"], "Bearer test-key")
            body = json.loads(request.content)
            self.assertEqual(body["messages"][-1], {"role": "user", "content": "你好"})
            return httpx.Response(200, json={"choices": [{"message": {"content": "你好呀"}}]})
        with httpx.Client(transport=httpx.MockTransport(handle)) as client:
            self.assertEqual(chat_reply(client, "你好"), "你好呀")

    def test_missing_key_empty_prompt_and_api_failure(self):
        with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503))) as client:
            with patch.dict("os.environ", {"DEEPSEEK_API_KEY": ""}):
                self.assertIn("尚未配置", chat_reply(client, "你好"))
            with patch.dict("os.environ", {"DEEPSEEK_API_KEY": "test-key"}):
                self.assertIn("稍后再试", chat_reply(client, "你好"))
                self.assertIn("带上", chat_reply(client, ""))
                self.assertIn("太长", chat_reply(client, "a" * 6001))

    def test_member_context_and_failure(self):
        def handle(request):
            self.assertEqual(request.url.path, "/get_group_member_list")
            self.assertEqual(json.loads(request.content)["group_id"], 123)
            return httpx.Response(200, json={"retcode": 0, "data": [
                {"user_id": 42, "nickname": "昵称", "card": "群名片", "role": "owner", "age": 25}]})
        with httpx.Client(transport=httpx.MockTransport(handle)) as client:
            context = member_context(client, "http://bot", "token", 123, "42")
        self.assertEqual(context["成员数"], 1)
        self.assertEqual(context["当前群成员"][0]["群名片"], "群名片")
        self.assertNotIn("age", context["当前群成员"][0])
        with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))) as client:
            self.assertIn("查询状态", member_context(client, "http://bot", "token", 123, "42"))

    @patch.dict("os.environ", {"DEEPSEEK_API_KEY": "test-key"})
    def test_member_context_reaches_model(self):
        def handle(request):
            messages = json.loads(request.content)["messages"]
            self.assertIn("群名片", messages[1]["content"])
            self.assertTrue(messages[-1]["content"].endswith("我是谁啊"))
            return httpx.Response(200, json={"choices": [{"message": {"content": "你是群名片"}}]})
        with httpx.Client(transport=httpx.MockTransport(handle)) as client:
            self.assertEqual(chat_reply(client, "我是谁啊", {"群名片": "群名片"}), "你是群名片")

    def test_plain_text_mentions(self):
        event = dict(post_type="message", message_type="group", group_id=1, user_id=2, self_id=3)
        for text, expected in [("@猪猪 卫戍之星神是谁", "卫戍之星神是谁"),
                               ("＠猪猪：你好", "你好"), ("@猪猪", ""),
                               (" @猪猪  第一行\n第二行", "第一行\n第二行")]:
            for message in [text, [{"type": "text", "data": {"text": text}}]]:
                with self.subTest(message=message):
                    self.assertEqual(parse_mention(dict(event, message=message), {1}), expected)
                    self.assertIsNone(parse_mention(dict(event, message=message), {4}))
                    self.assertIsNone(parse_mention(dict(event, message=message, user_id=3), {1}))
        for text in ["我刚刚@猪猪 了", "@猪猪侠 你好", "猪猪 你好", "@别人 你好"]:
            self.assertIsNone(parse_mention(dict(event, message=text), {1}))

    def test_identity_uses_current_sender_not_history(self):
        with httpx.Client() as client:
            for qq, name in [("111", "甲"), ("222", "乙")]:
                context = {"提问者QQ": qq, "当前提问者": {"QQ": qq, "群名片": name, "昵称": "昵称", "角色": "admin"}}
                answer = chat_reply(client, "我是谁", context, [{"role": "assistant", "content": "你是别人"}])
                self.assertIn(name, answer)
                self.assertIn(qq, answer)
                self.assertNotIn("别人", answer)
