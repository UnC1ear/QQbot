import json
import unittest
from unittest.mock import patch

import httpx

from src.deepseek_chat import parse_mention, chat_reply
from src.qq_quote import reply_id, quote_context


class QuoteTests(unittest.TestCase):
    def test_array_and_cq_reply_mentions(self):
        for message in [
            [{"type": "reply", "data": {"id": "-123"}},
             {"type": "text", "data": {"text": "@猪猪 这话什么意思"}}],
            "[CQ:reply,id=-123]@猪猪 这话什么意思",
            "[CQ:reply,id=-123][CQ:at,qq=3]这话什么意思",
        ]:
            event = dict(post_type="message", message_type="group", group_id=1,
                         user_id=2, self_id=3, message=message)
            self.assertEqual(reply_id(message), -123)
            self.assertEqual(parse_mention(event, {1}), "这话什么意思")
        self.assertIsNone(reply_id("无引用"))

    def test_quote_content_and_scope(self):
        def handle(request):
            self.assertEqual(json.loads(request.content), {"message_id": 42})
            return httpx.Response(200, json={"retcode": 0, "data": {
                "group_id": 1, "sender": {"user_id": 5, "card": "甲"},
                "message": [{"type": "text", "data": {"text": "周五见"}},
                            {"type": "image", "data": {"url": "private-image"}}]}})
        with httpx.Client(transport=httpx.MockTransport(handle)) as client:
            result = quote_context(client, "http://bot", "token", 1, 42)
            self.assertEqual(result["作者QQ"], "5")
            self.assertIn("周五见", result["文字"])
            self.assertNotIn("private-image", str(result))
            self.assertIn("查询状态", quote_context(client, "http://bot", "token", 2, 42))
        with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))) as client:
            self.assertIn("查询状态", quote_context(client, "http://bot", "token", 1, 42))

    @patch.dict('os.environ', {'DEEPSEEK_API_KEY': 'test'})
    def test_quote_without_extra_question_and_search_word_preserves_context(self):
        def handle(request):
            body = json.loads(request.content)
            self.assertNotIn('tools', body)
            self.assertIn('天空为什么是蓝色', body['messages'][-1]['content'])
            return httpx.Response(200, json={'choices': [{'message': {'content': '因为散射。'}}]})
        context = {'本条引用消息': {'作者QQ': '42', '文字': '天空为什么是蓝色？'}}
        with httpx.Client(transport=httpx.MockTransport(handle)) as client:
            for prompt in ['', ' ', '查一下这句话是什么意思']:
                self.assertEqual(chat_reply(client, prompt, context), '因为散射。')
            self.assertIn('读不到', chat_reply(client, '', {'本条引用消息': {'查询状态': '失败'}}))
        event = dict(post_type='message', message_type='group', group_id=1,
                     user_id=2, self_id=3, message=[{'type':'reply','data':{'id':'42'}},
                     {'type':'at','data':{'qq':'3'}}])
        self.assertEqual(parse_mention(event, {1}), '')
        self.assertEqual(reply_id(event['message']), 42)

    def test_image_only_quote_admits_no_vision(self):
        with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={
            'retcode': 0, 'data': {'group_id': 1, 'sender': {'user_id': 2},
            'message': [{'type': 'image', 'data': {'url': 'private-image'}}]}}))) as client:
            quoted = quote_context(client, 'http://bot', 'token', 1, 42)
            self.assertFalse(quoted['含文字'])
            self.assertIn('看不见图', chat_reply(client, '评价一下', {'本条引用消息': quoted}))

    def test_malformed_quote_segment_and_empty_failed_quote_short_circuits(self):
        from pathlib import Path
        import tempfile
        from src.config import load_config
        from src.pig_bot import build_chat_reply
        from src.pig_memory import GroupMemory

        def handle(request):
            if request.url.path == '/get_group_member_list':
                return httpx.Response(200, json={'retcode': 0, 'data': []})
            if request.url.path == '/get_msg':
                return httpx.Response(200, json={'retcode': 0, 'data': {
                    'group_id': 1, 'sender': {'user_id': 5},
                    'message': ['bad-segment', {'type': 'text', 'data': {'text': ''}}]}})
            raise AssertionError(f'Unexpected external request: {request.url}')

        with tempfile.TemporaryDirectory() as tmp:
            memory = GroupMemory(str(Path(tmp) / 'm.sqlite3'))
            cfg = load_config()
            with httpx.Client(transport=httpx.MockTransport(handle)) as client:
                quoted = quote_context(client, 'http://bot', 'token', 1, 42)
                self.assertFalse(quoted['含文字'])
                answer, save_turn, _ = build_chat_reply(client, cfg, memory, 1, '99', '', 42)
                self.assertIn('读不到', answer)
                self.assertFalse(save_turn)
