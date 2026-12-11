import json
import unittest
from unittest.mock import patch

import httpx

from src.deepseek_chat import chat_reply
from src.pig_bot import feature_help
from src.pig_web import web_tools, web_answer, WEB_ERROR


class WebTests(unittest.TestCase):
    def test_routing_and_help(self):
        for prompt in ['今天不想上班', '你好', '别联网查一下', '查一下群主', '查一下123456789']:
            self.assertEqual(web_tools(prompt), [])
        self.assertEqual(web_tools('查一下小明', {'当前群成员': [{'昵称': '小明'}]}), [])
        self.assertEqual(web_tools('最新科技新闻')[0]['type'], 'deepseek_web_search')
        self.assertEqual(web_tools('总结 https://example.com')[0]['type'], 'deepseek_read_url')
        self.assertIn('删除记忆', feature_help('功能'))
        self.assertIsNone(feature_help('有什么好玩的'))

    @patch.dict('os.environ', {'DEEPSEEK_API_KEY': 'test'})
    def test_search_excludes_private_context_and_has_sources(self):
        def handle(request):
            body = json.loads(request.content)
            self.assertNotIn('秘密', str(body))
            self.assertEqual(body['thinking']['type'], 'disabled')
            self.assertEqual(body['tools'][0]['type'], 'deepseek_web_search')
            return httpx.Response(200, json={'choices': [{'message': {
                'content': '结果', 'annotations': [{'type': 'url_citation', 'url_citation': {
                    'url': 'https://example.com', 'title': '来源'}}]}}]})
        with httpx.Client(transport=httpx.MockTransport(handle)) as client:
            answer = chat_reply(client, '查一下最新天气', {'本群长期记忆': ['秘密']},
                                [{'role': 'user', 'content': '秘密历史'}])
            self.assertIn('https://example.com', answer)
        self.assertEqual(web_answer({'content': '猜测'}), WEB_ERROR)

    def test_fetch_sources(self):
        answer = web_answer({'content': '网页摘要', 'server_tool_calls': [{'calls': [
            {'status': 'completed', 'page': {'url': 'https://example.com'}}]}]})
        self.assertIn('https://example.com', answer)

    def test_null_tool_calls_and_annotations(self):
        self.assertEqual(
            web_answer({'content': 'ok', 'server_tool_calls': None, 'annotations': None}),
            WEB_ERROR,
        )
