"""Explicit, owner-controlled memories scoped to a QQ group."""
from __future__ import annotations

import os
import time
from contextlib import closing
import re
import sqlite3
from pathlib import Path

MEMORY_OWNER = os.getenv("PIG_MEMORY_OWNER", "").strip()
DEFAULT_MEMORY_PATH = Path(__file__).resolve().parent.parent / "state" / "pig_memory.sqlite3"


class GroupMemory:
    def __init__(self, path: str | None = None, owner: str | None = None):
        env_path = os.getenv("PIG_MEMORY_PATH", "").strip()
        self.path = Path(path or env_path or DEFAULT_MEMORY_PATH)
        self.owner = str(owner if owner is not None else MEMORY_OWNER).strip()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE IF NOT EXISTS memories ("
                       "id INTEGER PRIMARY KEY, group_id TEXT NOT NULL, content TEXT NOT NULL)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_memories_group ON memories (group_id)")

            db.execute("CREATE TABLE IF NOT EXISTS turns (id INTEGER PRIMARY KEY, "
                       "group_id TEXT NOT NULL, sender TEXT NOT NULL, prompt TEXT NOT NULL, "
                       "answer TEXT NOT NULL, created REAL NOT NULL)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_turns_group ON turns (group_id)")

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=10.0)

    def history(self, group: int) -> list[dict]:
        with closing(self._connect()) as db, db:
            rows = db.execute("SELECT sender, prompt, answer, created FROM turns WHERE group_id = ? "
                              "ORDER BY id DESC LIMIT 40", (str(group),)).fetchall()
        messages = []
        for sender, prompt, answer, _ in reversed(rows):
            messages.extend([{"role": "user", "content": f"提问者QQ：{sender}\n{prompt}"},
                             {"role": "assistant", "content": answer}])
        return messages

    def add_turn(self, group: int, sender: str, prompt: str, answer: str) -> None:
        bounded_prompt = prompt[:6000]
        bounded_answer = answer[:3500]
        with closing(self._connect()) as db, db:
            db.execute("INSERT INTO turns (group_id, sender, prompt, answer, created) VALUES (?, ?, ?, ?, ?)",
                       (str(group), sender, bounded_prompt, bounded_answer, time.time()))
            db.execute("DELETE FROM turns WHERE group_id = ? AND id NOT IN "
                       "(SELECT id FROM turns WHERE group_id = ? ORDER BY id DESC LIMIT 40)",
                       (str(group), str(group)))

    def reset_context(self, group: int, sender: str, prompt: str) -> str | None:
        if prompt.strip() not in {"重置", "重置上下文"}:
            return None
        if not self.owner or str(sender) != self.owner:
            return "哼唧，只有饲养员能重置本猪的脑子，拿萝卜贿赂也不行（><）。"
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM turns WHERE group_id = ?", (str(group),))
        return "（原地打滚三圈）本群上下文已重置！长期记忆还在小本本里，本猪没动。"

    def read(self, group: int) -> list[str]:
        with closing(self._connect()) as db, db:
            return [row[0] for row in db.execute(
                "SELECT content FROM memories WHERE group_id = ? ORDER BY id", (str(group),))]

    def manage(self, group: int, sender: str, prompt: str) -> str | None:
        prompt = prompt.strip()
        if not (prompt.startswith("查看记忆") or prompt.startswith("删除记忆")):
            return None
        if not self.owner or str(sender) != self.owner:
            return "哼唧，只有饲养员能查看或删除小本本，萝卜也换不了权限（><）。"
        view = re.fullmatch(r"查看记忆(?:\s+([0-9]{1,4}))?", prompt)
        delete = re.fullmatch(r"删除记忆\s+([0-9]{1,18})", prompt)
        if view:
            page = int(view.group(1) or "1")
            with closing(self._connect()) as db:
                rows = db.execute("SELECT id, content FROM memories WHERE group_id = ? ORDER BY id",
                                  (str(group),)).fetchall()
            if not rows:
                return "本群还没有长期记忆。"
            pages = (len(rows) + 4) // 5
            if not 1 <= page <= pages:
                return f"页码请输入 1–{pages}，例如：@猪猪 查看记忆 1"
            lines = [f"哼唧，饲养员的小本本（第 {page}/{pages} 页，共 {len(rows)} 条）："]
            for ident, content in rows[(page - 1) * 5:page * 5]:
                preview = content[:300] + ("…（内容已截短）" if len(content) > 300 else "")
                lines.append(f"编号 {ident}：{preview}")
            lines.append("删除单条：@猪猪 删除记忆 编号；翻页：@猪猪 查看记忆 页码")
            return "\n".join(lines)
        if delete:
            ident = int(delete.group(1))
            with closing(self._connect()) as db, db:
                removed = db.execute("DELETE FROM memories WHERE group_id = ? AND id = ?",
                                     (str(group), ident)).rowcount
            if not removed:
                return f"本群没有编号 {ident} 的长期记忆，未删除任何内容。"
            return (f"咻——已删除本群编号 {ident} 的长期记忆，踢出猪圈啦。\n"
                    "最近对话中仍可能提到它；如需清除上下文，请发送：@猪猪 重置")
        return "用法：@猪猪 查看记忆 [页码]，或 @猪猪 删除记忆 编号（每次一条）。"

    def remember(self, group: int, sender: str, prompt: str) -> str | None:
        match = re.fullmatch(
            r"(?:请)?(?:帮我)?(?:(?:记住|记一下|记下来)\s*[：:]?\s*|记忆(?:\s*[：:]\s*|\s+))(.*)",
            prompt.strip(),
            re.DOTALL,
        )
        if not match:
            return None
        if not self.owner or str(sender) != self.owner:
            return "哼唧，只有饲养员能往本猪的小本本里写字，装熟也没用（><）。"
        content = match.group(1).strip()
        if not content:
            return "要记住什么？请发送：@猪猪 记住：内容"
        if len(content) > 2000:
            return "这条记忆太长啦，请缩短到 2000 字以内。"
        with closing(self._connect()) as db, db:
            existing = db.execute("SELECT content FROM memories WHERE group_id = ?", (str(group),)).fetchall()
            if (content,) in existing:
                return "这条已经记住啦，只在本群使用。"
            if len(existing) >= 100:
                return "本群已保存 100 条记忆，暂时无法继续添加。"
            db.execute("INSERT INTO memories (group_id, content) VALUES (?, ?)", (str(group), content))
        return "记住啦！已经用猪蹄子刻进本群的小本本，打呼噜也不会丢（><）。"
