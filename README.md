# QQ Bot (`pighub-bot`)

基于 OneBot 11 HTTP 协议的交互式 QQ 群机器人服务。

## 核心功能

- **随机猪猪**：群内发送 `随机猪猪` 或 `随机猪猪 N`（1–20 张），从 PigHub（`https://pighub.top`）获取随机图片；多张通过合并转发发送。
- **@猪猪 AI 对话**：基于 DeepSeek 的群聊对话（`@猪猪 问题` 或手打 `@猪猪`），支持结合实时群成员名片/角色、引用消息上下文（文字）以及每群独立 40 轮对话历史。
- **按需联网与网页总结**：支持 `查一下` / `最新` / `天气` 等公开信息检索及网页链接正文总结（附来源链接，联网路径不附群私密上下文）。
- **分群长期记忆**：由 `config.yaml` 中指定的 `memory_owner` 管理本群长期记忆（`记住` / `查看记忆` / `删除记忆` / `重置`），持久化存储于 SQLite。

## 目录结构

- `src/pig_bot.py`：OneBot 11 HTTP 事件接收服务（校验 `X-Signature` HMAC-SHA1，独立队列处理取图与 AI 对话）。
- `src/deepseek_chat.py` / `src/pig_web.py` / `src/pig_memory.py`：DeepSeek 对话、按需联网与分群 SQLite 记忆。
- `src/pighub.py` / `src/onebot.py` / `src/qq_quote.py` / `src/qq_text.py`：PigHub 取图、OneBot 请求封装、引用消息与纯文本格式化。
- `deploy/pighub/`：机器人生产容器与宿主机只读监控 `qq-monitor`。
- `deploy/llbot/`：LuckyLilliaBot（`v9.0.13` 单容器 `NTQQ_MODE=direct`）协议端部署模板及 `pighub.llbot.override.yml`。
- `docs/`：`pighub-design.md` 与 `qq-monitor.md`。
- `tests/`：单元测试。

## 本地测试

```bash
python -m unittest discover -s tests -v
```

## 许可证

本项目采用 [MIT License](LICENSE) 开源。
