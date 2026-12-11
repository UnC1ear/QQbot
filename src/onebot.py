"""Lightweight OneBot HTTP client helper (no pydantic dependency)."""
from __future__ import annotations

from typing import Any

import httpx


def post_onebot(
    client: httpx.Client,
    base_url: str,
    token: str,
    endpoint: str,
    payload: dict[str, Any],
    timeout: float | None = None,
) -> dict[str, Any]:
    """POST to an OneBot v11 HTTP endpoint and validate retcode/status."""
    url = f"{base_url.rstrip('/')}/{endpoint.lstrip('/')}"
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    kwargs: dict[str, Any] = {"json": payload, "headers": headers}
    if timeout is not None:
        kwargs["timeout"] = timeout
    resp = client.post(url, **kwargs)
    resp.raise_for_status()
    data = resp.json()
    retcode = data.get("retcode", 0)
    status = data.get("status", "ok")
    if retcode != 0 or status == "failed":
        raise RuntimeError(f"OneBot API {endpoint} 返回失败: {data}")
    return data
