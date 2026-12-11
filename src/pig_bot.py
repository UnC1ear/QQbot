"""OneBot HTTP event receiver for the exact 随机猪猪 command."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import queue
import re
import signal
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx

from src.config import RuntimeConfig, load_config
from src.pighub import PigHub
from src.deepseek_chat import parse_mention, chat_reply_with_status, member_context
from src.pig_memory import GroupMemory, MEMORY_OWNER
from src.onebot import post_onebot
from src.qq_text import plain_text
from src.qq_quote import reply_id, quote_context

logger = logging.getLogger(__name__)
MAX_TOTAL_PIG_BYTES = 24 * 1024 * 1024


def read_event_body(stream, headers, limit: int = 1024 * 1024) -> bytes:
    """Decode HTTP chunked bodies used by NapCat, preserving bytes for HMAC."""
    if headers.get("Transfer-Encoding", "").strip().lower() == "chunked":
        body = bytearray()
        while True:
            line = stream.readline(8193)
            if len(line) > 8192 or not line.endswith(b"\r\n"):
                raise ValueError("Invalid chunk header")
            size = int(line.split(b";", 1)[0].strip(), 16)
            if size < 0:
                raise ValueError("Invalid chunk size")
            if len(body) + size > limit:
                raise OverflowError("Event too large")
            if size == 0:
                trailer_bytes = 0
                while True:
                    trailer = stream.readline(8193)
                    trailer_bytes += len(trailer)
                    if trailer_bytes > 8192 or not trailer.endswith(b"\r\n"):
                        raise ValueError("Invalid chunk trailer")
                    if trailer == b"\r\n":
                        return bytes(body)
            chunk = stream.read(size)
            if len(chunk) != size or stream.read(2) != b"\r\n":
                raise ValueError("Incomplete chunk")
            body.extend(chunk)
    if headers.get("Transfer-Encoding"):
        raise ValueError("Unsupported transfer encoding")
    length = int(headers.get("Content-Length", "0"))
    if length > limit:
        raise OverflowError("Event too large")
    if length <= 0:
        raise ValueError("Empty event")
    body = stream.read(length)
    if len(body) != length:
        raise ValueError("Incomplete event")
    return body


def parse_command(event: dict, groups: set[int]) -> tuple[int, int] | None:
    if event.get("post_type") != "message" or event.get("message_type") != "group":
        return None
    group = event.get("group_id")
    if (
        group not in groups
        or event.get("self_id") is None
        or str(event.get("user_id")) == str(event.get("self_id"))
    ):
        return None
    message = event.get("message", "")
    if isinstance(message, list):
        if any(not isinstance(s, dict) or s.get("type") != "text" for s in message):
            return None
        message = "".join(str(s.get("data", {}).get("text", "")) for s in message)
    if not isinstance(message, str):
        return None
    match = re.fullmatch(r"随机猪猪(?:\s+([0-9]{1,3}))?", message.strip())
    if not match:
        return None
    return group, int(match.group(1)) if match.group(1) is not None else 1


def command_group(event: dict, groups: set[int]) -> int | None:
    command = parse_command(event, groups)
    return command[0] if command else None


def build_pig_reply(hub: PigHub, group: int, count: int, sender: str) -> tuple[str, dict]:
    if not 1 <= count <= 20:
        return "/send_group_msg", {"group_id": group, "message": [
            {"type": "text", "data": {"text": "猪蹄忙不过来啦，一次只能拱出1–20张！数量请输入 1–20，例如：随机猪猪 5"}}]}
    try:
        images = []
        total_bytes = 0
        for _ in range(count):
            picture = hub.random_image()
            if images and total_bytes + len(picture.content) > MAX_TOTAL_PIG_BYTES:
                logger.info("随机猪猪总图片大小达到上限 (%d MiB)，截断本次数量为 %d 张",
                            MAX_TOTAL_PIG_BYTES // (1024 * 1024), len(images))
                break
            total_bytes += len(picture.content)
            images.append({"type": "image", "data": {
                "file": "base64://" + base64.b64encode(picture.content).decode()}})
    except Exception:
        logger.warning("PigHub 取图失败", exc_info=True)
        return "/send_group_msg", {"group_id": group, "message": [
            {"type": "text", "data": {"text": "猪猪图库暂时访问不了，请稍后再试"}}]}
    if len(images) == 1:
        return "/send_group_msg", {"group_id": group, "message": images}
    return "/send_group_forward_msg", {"group_id": group, "messages": [
        {"type": "node", "data": {"name": "随机猪猪", "uin": sender, "content": [image]}}
        for image in images]}



def feature_help(prompt: str, owner: str = MEMORY_OWNER) -> str | None:
    if prompt.strip() not in {"功能", "帮助"}:
        return None
    owner_label = f"QQ {owner}" if owner else "饲养员（未配置）"
    return f"""猪猪功能：
• 随机猪猪 / 随机猪猪 1：直接发一张猪图
• 随机猪猪 5：合并发5张（1–20张）
• @猪猪 问题：聊天、查看群成员；支持手打 @猪猪
• 引用一条消息并 @猪猪：结合引用文字回答（不看图）
• @猪猪 查一下 公开问题：联网查询；最新消息、天气等也会启用搜索
• @猪猪 总结 https://网页链接：读取网页；联网结果附来源
• 每群共享最近40轮对话，不按时间自动清空
以下仅 {owner_label} 可用：
• @猪猪 记住：内容 — 保存本群长期记忆
• @猪猪 查看记忆 [页码] — 查看记忆编号
• @猪猪 删除记忆 编号 — 删除本群单条长期记忆
• @猪猪 重置 — 清空本群上下文，保留长期记忆"""


def build_chat_reply(
    client: httpx.Client,
    cfg: RuntimeConfig,
    memory: GroupMemory,
    group: int,
    sender: str,
    value: str,
    quoted_id: int | None,
) -> tuple[str, bool, str]:
    """Resolve local commands or DeepSeek reply and return (answer, save_turn, history_prompt)."""
    history_prompt = value
    answer = feature_help(value, owner=memory.owner)
    if answer is None:
        answer = memory.reset_context(group, sender, value)
    if answer is None:
        answer = memory.manage(group, sender, value)
    if answer is None:
        answer = memory.remember(group, sender, value)
    if answer is not None:
        return plain_text(answer), False, history_prompt

    context = member_context(client, cfg.qq_bot_api_url, cfg.qq_bot_token, group, sender)
    if quoted_id is not None:
        quoted = quote_context(client, cfg.qq_bot_api_url, cfg.qq_bot_token, group, quoted_id)
        context["本条引用消息"] = quoted
        history_prompt = "引用资料：" + json.dumps(quoted, ensure_ascii=False) + "\n本条问题：" + (value or "回应引用消息")
    context["本群长期记忆"] = memory.read(group)

    answer, should_save = chat_reply_with_status(
        client, value, context, memory.history(group), owner=memory.owner
    )
    save_turn = should_save and len(value) <= 6000
    return plain_text(answer), save_turn, history_prompt[:6000]


def _make_event_handler(
    secret: str,
    groups: set[int],
    job_queues: dict[str, queue.Queue],
    seen: dict[tuple, None],
    lock: threading.Lock,
    cooldown_seconds: float = 0.0,
) -> type[BaseHTTPRequestHandler]:
    last_trigger: dict[tuple, float] = {}

    class Handler(BaseHTTPRequestHandler):
        timeout = 15

        def do_GET(self):
            self.send_response(200 if self.path == "/health" else 404)
            self.end_headers()

        def do_POST(self):
            if self.path != "/events":
                self.send_error(404)
                return
            try:
                self.connection.settimeout(15)
                body = read_event_body(self.rfile, self.headers)
                expected = "sha1=" + hmac.new(secret.encode(), body, hashlib.sha1).hexdigest()
                if not hmac.compare_digest(expected, self.headers.get("X-Signature", "")):
                    self.send_error(403)
                    return
                event = json.loads(body)
                if not isinstance(event, dict):
                    raise ValueError("invalid event")
                command = parse_command(event, groups)
                mention = parse_mention(event, groups) if command is None else None
                if command is not None or mention is not None:
                    group = event["group_id"]
                    job = (
                        ("pig", group, command[1], str(event["self_id"]), None)
                        if command is not None
                        else ("chat", group, mention, str(event["user_id"]), reply_id(event.get("message")))
                    )
                    msg_id = event.get("message_id")
                    rate_key = (job[0], group, str(event.get("user_id", "")))
                    now = time.monotonic()
                    with lock:
                        if cooldown_seconds > 0 and now - last_trigger.get(rate_key, 0.0) < cooldown_seconds:
                            self.send_response(200)
                            self.end_headers()
                            self.wfile.write(b"{}")
                            return
                        if msg_id is None or (group, msg_id) not in seen:
                            job_queues[job[0]].put_nowait(job)
                            if cooldown_seconds > 0:
                                last_trigger[rate_key] = now
                                if len(last_trigger) > 2048:
                                    del last_trigger[next(iter(last_trigger))]
                            if msg_id is not None:
                                seen[(group, msg_id)] = None
                                if len(seen) > 2048:
                                    del seen[next(iter(seen))]
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"{}")
            except queue.Full:
                self.send_error(503)
            except OverflowError:
                self.send_error(413)
            except TimeoutError:
                self.send_error(408)
            except (ValueError, TypeError, KeyError):
                self.send_error(400)

    return Handler


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    cfg = load_config()
    groups = set(cfg.pig_group_ids)
    secret = os.environ.get("PIGHUB_WEBHOOK_SECRET", "")
    if not secret or not cfg.qq_bot_api_url or not groups:
        raise ValueError("缺少事件签名密钥、OneBot 地址或猪猪功能群配置")
    if not cfg.qq_bot_token:
        logger.warning("QQ_BOT_TOKEN 未配置，请确认 OneBot 接口鉴权安全")
    job_queues = {kind: queue.Queue(maxsize=32) for kind in ("pig", "chat")}
    seen: dict[tuple, None] = {}
    lock = threading.Lock()
    memory = GroupMemory(owner=cfg.pig_memory_owner)

    def worker(jobs: queue.Queue) -> None:
        with (
            httpx.Client(timeout=25, follow_redirects=False) as client,
            httpx.Client(timeout=25, follow_redirects=False) as hub_client,
        ):
            hub = PigHub(hub_client)
            while True:
                kind, group, value, sender, quoted_id = jobs.get()
                try:
                    save_turn = False
                    history_prompt = value
                    if kind == "pig":
                        endpoint, payload = build_pig_reply(hub, group, value, sender)
                    else:
                        endpoint = "/send_group_msg"
                        answer, save_turn, history_prompt = build_chat_reply(
                            client, cfg, memory, group, sender, value, quoted_id
                        )
                        payload = {"group_id": group, "message": [
                            {"type": "at", "data": {"qq": sender}},
                            {"type": "text", "data": {"text": " " + answer}}]}
                    post_onebot(client, cfg.qq_bot_api_url, cfg.qq_bot_token, endpoint, payload)
                    if save_turn:
                        memory.add_turn(group, sender, history_prompt, answer)
                    logger.info("群指令回复成功（%s）", kind)
                except Exception:
                    logger.exception("群指令回复失败（%s）", kind)
                finally:
                    jobs.task_done()

    for jobs in job_queues.values():
        threading.Thread(target=worker, args=(jobs,), daemon=True).start()
    host = os.getenv("PIG_BOT_HOST", "0.0.0.0").strip() or "0.0.0.0"
    port = int(os.getenv("PIG_BOT_PORT", "8088").strip() or "8088")
    server = ThreadingHTTPServer(
        (host, port),
        _make_event_handler(secret, groups, job_queues, seen, lock, cooldown_seconds=2.0),
    )

    def _handle_signal(signum, _frame):
        logger.info("收到终止信号 (%s)，正在优雅停止服务...", signum)
        threading.Thread(target=server.shutdown, daemon=True).start()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _handle_signal)
        except (ValueError, OSError):
            pass

    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
