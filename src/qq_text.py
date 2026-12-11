"""Format generated answers for QQ's plain-text message segments."""
import re


def plain_text(text: str) -> str:
    # Preserve code content while removing Markdown fencing and inline delimiters.
    text = re.sub(r"^\s*```[^\n]*\n?", "", text, flags=re.MULTILINE)
    text = re.sub(r"\\([\\`*_{}\[\]()#+\-.!>:~])", r"\1", text)
    text = re.sub(r"\\(?=\r?\n|$)", "", text)
    text = re.sub(r"!?\[([^\]\n]+)\]\((https?://[^\s)]+)\)", r"\1：\2", text)
    text = re.sub(r"^\s{0,3}#{1,6}\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s{0,3}>\s?", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*[-*+]\s+", "• ", text, flags=re.MULTILINE)
    text = re.sub(r"\*\*(.+?)\*\*|__(.+?)__|~~(.+?)~~", lambda m: next(g for g in m.groups() if g is not None), text)
    text = re.sub(r"`([^`\n]+)`", r"\1", text)
    return text.strip()
