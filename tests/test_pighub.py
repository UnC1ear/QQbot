import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx

from src.config import load_config
from src.pig_bot import build_pig_reply, command_group, parse_command, read_event_body
from src.pighub import PigHub, PigImage


class PigHubTests(unittest.TestCase):
    def test_chunked_event_preserves_signature_bytes(self):
        body = '{"message":"随机猪猪"}'.encode()
        chunks = [body[:11], body[11:]]
        encoded = b"".join(f"{len(c):x};test=yes\r\n".encode() + c + b"\r\n" for c in chunks) + b"0\r\n\r\n"
        self.assertEqual(read_event_body(BytesIO(encoded), {"Transfer-Encoding": "chunked"}), body)
        self.assertEqual(read_event_body(BytesIO(body), {"Content-Length": str(len(body))}), body)
        with self.assertRaises(OverflowError):
            read_event_body(BytesIO(encoded), {"Transfer-Encoding": "chunked"}, limit=5)
        with self.assertRaises(ValueError):
            read_event_body(BytesIO(b"3\r\nx"), {"Transfer-Encoding": "chunked"})

    def test_commands_and_independent_allowlist(self):
        event = dict(post_type="message", message_type="group", group_id=100001,
                     user_id=42, self_id=100, message=[{"type": "text", "data": {"text": "随机猪猪"}}])
        groups = {100001}
        self.assertEqual(command_group(event, groups), 100001)
        self.assertIsNone(command_group(event, {100002}))
        for text in ["找猪猪 上班", "来个随机猪猪", "hello"]:
            self.assertIsNone(command_group(dict(event, message=text), groups))
        self.assertIsNone(command_group(dict(event, user_id=100), groups))
        self.assertIsNone(command_group(dict(event, post_type="message_sent"), groups))
        event_no_self = dict(event)
        event_no_self.pop("self_id")
        self.assertIsNone(parse_command(event_no_self, groups))

    def test_count_command_and_delivery(self):
        event = dict(post_type="message", message_type="group", group_id=123,
                     user_id=42, self_id=100)
        for text, count in [("随机猪猪", 1), ("随机猪猪 1", 1), ("随机猪猪 5", 5)]:
            self.assertEqual(parse_command(dict(event, message=text), {123}), (123, count))
        for text in ["随机猪猪 1.5", "随机猪猪 -1", "随机猪猪 5 abc"]:
            self.assertIsNone(parse_command(dict(event, message=text), {123}))
        hub = MagicMock()
        hub.random_image.return_value = PigImage("猪", "url", b"jpeg", "image/jpeg")
        endpoint, payload = build_pig_reply(hub, 123, 1, "100")
        self.assertEqual(endpoint, "/send_group_msg")
        self.assertEqual(len(payload["message"]), 1)
        hub.reset_mock()
        endpoint, payload = build_pig_reply(hub, 123, 5, "100")
        self.assertEqual(endpoint, "/send_group_forward_msg")
        self.assertEqual(hub.random_image.call_count, 5)
        self.assertEqual(len(payload["messages"]), 5)
        self.assertTrue(all(n["data"]["content"][0]["type"] == "image" for n in payload["messages"]))
        for count in [0, 21]:
            hub.reset_mock()
            endpoint, payload = build_pig_reply(hub, 123, count, "100")
            hub.random_image.assert_not_called()
            self.assertEqual(payload["message"][0]["type"], "text")
        hub.random_image.side_effect = RuntimeError("unavailable")
        endpoint, payload = build_pig_reply(hub, 123, 3, "100")
        self.assertEqual(endpoint, "/send_group_msg")
        self.assertEqual(payload["message"][0]["type"], "text")

    def test_catalog_cache_and_image_download(self):
        requests = []
        def reply(request):
            requests.append(request.url.path)
            if request.url.path == "/api/images":
                return httpx.Response(200, json={"code": 0, "data": [
                    {"title": "猪<猪", "image_url": "/images/猪.jpg"}]})
            return httpx.Response(200, headers={"Content-Type": "image/jpeg"}, content=b"picture")
        with httpx.Client(transport=httpx.MockTransport(reply)) as client:
            hub = PigHub(client)
            image = hub.random_image()
            hub.random_image()
        self.assertEqual(requests.count("/api/images"), 1)
        self.assertEqual(image.content, b"picture")
        self.assertEqual(image.mime, "image/jpeg")

    def test_bad_catalog_or_non_image_fails(self):
        for result in [{"code": 1}, {"code": 0, "data": []}]:
            with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=result))) as client:
                with self.assertRaises(ValueError):
                    PigHub(client).random_image()

    def test_load_config_reads_pighub_groups_and_owner(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.yaml"
            cfg_path.write_text(
                'pighub:\n  memory_owner: "10001"\n  group_ids: [100001, 100002]\n',
                encoding="utf-8",
            )
            with patch.dict(os.environ, {"PIG_GROUP_IDS": "", "PIG_MEMORY_OWNER": ""}, clear=False):
                cfg = load_config(cfg_path)
                self.assertEqual(cfg.pig_group_ids, [100001, 100002])
                self.assertEqual(cfg.pig_memory_owner, "10001")
            with patch.dict(
                os.environ,
                {"PIG_GROUP_IDS": "200001, 200002", "PIG_MEMORY_OWNER": "20001"},
                clear=False,
            ):
                cfg = load_config(cfg_path)
                self.assertEqual(cfg.pig_group_ids, [200001, 200002])
                self.assertEqual(cfg.pig_memory_owner, "20001")


if __name__ == "__main__":
    unittest.main()
