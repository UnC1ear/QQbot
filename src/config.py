from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _parse_int_list(raw_env: str, fallback: list[Any]) -> list[int]:
    """Parse a comma-separated env var into ints, falling back to config list."""
    if raw_env.strip():
        return [int(part.strip()) for part in raw_env.split(",") if part.strip()]
    return [int(item) for item in fallback if str(item).strip()]


@dataclass
class RuntimeConfig:
    raw: dict[str, Any]
    qq_bot_api_url: str = ""
    qq_bot_token: str = ""
    pig_memory_owner: str = ""
    pig_group_ids: list[int] = field(default_factory=list)


def load_config(config_path: Path | None = None) -> RuntimeConfig:
    """Load config.yaml and environment variables (.env if present)."""
    load_dotenv(PROJECT_ROOT / ".env", override=False)

    path = config_path or (PROJECT_ROOT / "config.yaml")
    with path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    pighub_cfg = raw.get("pighub", {}) or {}
    return RuntimeConfig(
        raw=raw,
        qq_bot_api_url=os.getenv("QQ_BOT_API_URL", "").strip(),
        qq_bot_token=os.getenv("QQ_BOT_TOKEN", "").strip(),
        pig_memory_owner=(
            os.getenv("PIG_MEMORY_OWNER", "").strip()
            or str(pighub_cfg.get("memory_owner") or "").strip()
        ),
        pig_group_ids=_parse_int_list(
            os.getenv("PIG_GROUP_IDS", ""),
            list(pighub_cfg.get("group_ids") or []),
        ),
    )
