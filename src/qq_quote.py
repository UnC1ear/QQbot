"""Resolve the single message explicitly quoted by a group mention."""
from __future__ import annotations

import logging
import re

import httpx

from src.onebot import post_onebot

logger = logging.getLogger(__name__)


def reply_id(message) -> int | None:
    if isinstance(message, str):
        match = re.search(r"\[CQ:reply,id=(-?[0-9]{1,18})(?:,[^\]]*)?\]", message)
        return int(match.group(1)) if match else None
    if isinstance(message, list):
        for segment in message:
            if isinstance(segment, dict) and segment.get("type") == "reply":
                value = str(segment.get("data", {}).get("id", ""))
                if re.fullmatch(r"-?[0-9]{1,18}", value):
                    return int(value)
    return None


def quote_context(client: httpx.Client, base_url: str, token: str, group: int,
                  message_id: int) -> dict:
    try:
        result = post_onebot(
            client, base_url, token, "/get_msg", {"message_id": message_id}, timeout=10
        )
        data = result.get("data") or {}
        if str(data.get("group_id")) != str(group):
            raise ValueError("Quote unavailable in this group")
        sender = data.get("sender") or {}
        message = data.get("message", [])
        if isinstance(message, str):
            has_text = bool(re.sub(r"\[CQ:[^\]]*\]", "", message).strip())
            has_media = bool(re.search(r"\[CQ:[^\]]*\]", message))
            text = re.sub(r"\[CQ:[^\]]*\]", "[非文字消息段]", message)
        elif isinstance(message, list):
            parts = []
            has_text = False
            has_media = False
            for segment in message:
                if not isinstance(segment, dict):
                    continue
                kind = segment.get("type")
                detail = segment.get("data") or {}
                if kind == "text":
                    has_text = has_text or bool(str(detail.get("text", "")).strip())
                    parts.append(str(detail.get("text", "")))
                elif kind == "at":
                    parts.append("@QQ " + str(detail.get("qq", "")))
                else:
                    has_media = True
                    parts.append("[非文字内容，未读取]")
            text = "".join(parts)
        else:
            raise ValueError("Unsupported quote")
        return {"作者QQ": str(sender.get("user_id", "")),
                "作者群名片或昵称": sender.get("card") or sender.get("nickname") or "",
                "含文字": has_text, "含非文字": has_media, "文字": text[:4000], "已截短": len(text) > 4000}
    except (httpx.HTTPError, ValueError, TypeError, AttributeError, RuntimeError) as exc:
        logger.warning("引用消息查询失败：%s", type(exc).__name__)
        return {"查询状态": "引用内容暂时无法读取，不要猜测内容"}
