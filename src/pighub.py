from __future__ import annotations

import os
import posixpath
import random
import time
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import httpx

BASE_URL = os.getenv("PIGHUB_BASE_URL", "https://pighub.top").strip().rstrip("/") or "https://pighub.top"


def _base_url() -> str:
    return os.getenv("PIGHUB_BASE_URL", BASE_URL).strip().rstrip("/") or "https://pighub.top"


def _is_safe_image_path(image_url: str) -> bool:
    parts = urlsplit(image_url)
    if parts.scheme or parts.netloc:
        return False
    normalized = posixpath.normpath(parts.path)
    return normalized.startswith("/images/") and normalized != "/images/"


@dataclass(frozen=True)
class PigImage:
    title: str
    url: str
    content: bytes
    mime: str


class PigHub:
    def __init__(self, client: httpx.Client):
        self.client = client
        self.catalog: list[dict] = []
        self.expires = 0.0

    def random_image(self) -> PigImage:
        base_url = _base_url()
        if not self.catalog or time.monotonic() >= self.expires:
            response = self.client.get(f"{base_url}/api/images", params={"sort": 2}, follow_redirects=False)
            response.raise_for_status()
            if len(response.content) > 5 * 1024 * 1024:
                raise ValueError("PigHub 图片目录响应过大")
            result = response.json()
            if result.get("code") != 0 or not isinstance(result.get("data"), list):
                raise ValueError("PigHub 图片目录返回异常")
            catalog = [item for item in result["data"] if isinstance(item, dict)
                       and isinstance(item.get("image_url"), str)
                       and _is_safe_image_path(item["image_url"])]
            if not catalog:
                raise ValueError("PigHub 图片目录为空")
            self.catalog = catalog
            self.expires = time.monotonic() + 3600
        item = random.choice(self.catalog)
        url = str(httpx.URL(urljoin(base_url, item["image_url"])))
        with self.client.stream("GET", url, follow_redirects=False) as response:
            response.raise_for_status()
            mime = response.headers.get("content-type", "").split(";")[0].strip().lower()
            if mime not in {"image/jpeg", "image/png", "image/gif", "image/webp"}:
                raise ValueError("PigHub 未返回支持的图片")
            content = bytearray()
            for chunk in response.iter_bytes():
                content.extend(chunk)
                if len(content) > 8 * 1024 * 1024:
                    raise ValueError("PigHub 图片超过 8 MiB")
        if not content:
            raise ValueError("PigHub 图片为空")
        return PigImage(str(item.get("title") or "随机猪猪"), url, bytes(content), mime)
