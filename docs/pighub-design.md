# PigHub Bot 功能与架构说明

## 核心功能

- **随机猪猪**：白名单群内发送 `随机猪猪` 或 `随机猪猪 N`（1–20 张），从 `https://pighub.top/api/images?sort=2` 获取图片；1 张直接发图，多张通过一条合并转发发送（每个节点一张图片）。图库不可达时回复“猪猪图库暂时访问不了，请稍后再试”。该指令按随机目录取图，不调用大模型。
- **`@猪猪` AI 对话**：白名单群内通过原生 `@机器人` 或消息开头手打 `@猪猪 问题` 触发 DeepSeek 对话并 `@提问者` 回复。每次请求附带实时群成员信息（QQ 号、昵称、群名片、角色）、引用消息文字及作者（不读取图片内容）、本群最近 40 轮对话历史与本群长期记忆，以纯文本输出。
- **身份快查**：发送 `@猪猪 我是谁` / `我叫什么` / `我的群名片是什么` 时，直接查询实时群成员表回复，不调用大模型。
- **按需联网与网页总结**：提问包含 `查一下`、`搜索`、`最新`、`天气` 等公开信息检索需求或包含网页链接时，按需启用搜索或网页正文读取，并在结果中附最多 3 个来源链接。支持在提问中加入 `不联网` / `不要联网` / `别联网` / `不搜索` / `不要搜索` / `别搜索` 强制关闭联网。联网请求仅发送当前公开问题，不附带群成员表、历史对话与长期记忆。
- **分群长期记忆与帮助**：由 `PIG_MEMORY_OWNER` 或 `config.yaml` 中 `pighub.memory_owner` 指定的管理员可使用 `@猪猪 记住`（支持 `请`/`帮我` 前缀及 `记一下`/`记下来`）、`@猪猪 查看记忆 [页码]`、`@猪猪 删除记忆 编号`、`@猪猪 重置` 管理本群长期记忆与上下文；群成员可发送 `@猪猪 功能` 或 `@猪猪 帮助` 查看指令说明。

## 架构与事件流

```mermaid
flowchart LR
    OB["OneBot 11 协议端\n(LLBot / NapCat)"] -- "POST /events\n(HMAC-SHA1 X-Signature)" --> HTTP["src/pig_bot.py\nThreadingHTTPServer"]
    HTTP -- "消息去重 (2048)\n白名单过滤" --> Router{"指令路由"}
    Router -- "随机猪猪" --> QPig["pig 队列 (maxsize=32)"]
    Router -- "@猪猪 / 记忆 / 帮助" --> QChat["chat 队列 (maxsize=32)"]

    QPig --> WPig["pig 工作线程"] --> PigHub["PigHub API\n(1h 目录缓存)"] --> OB
    QChat --> WChat["chat 工作线程"] --> Mem["SQLite WAL\n(memories + turns)"]
    WChat --> DS["DeepSeek API\n(普通对话 / 按需联网)"]
    WChat --> OB
```

- **协议对接**：基于 OneBot 11 HTTP 协议，通过 Docker 内网对接协议端（LuckyLilliaBot 或 NapCat），服务本身不暴露公网端口。
- **事件接收与鉴权**：`src/pig_bot.py` 提供 `POST /events` 与 `GET /health` 接口，支持 `Content-Length` 与 `Transfer-Encoding: chunked` 请求体，使用 `PIGHUB_WEBHOOK_SECRET` 通过常量时间比对校验 `X-Signature`（HMAC-SHA1），仅处理白名单群消息（忽略普通聊天与机器人自发消息）。
- **队列与去重**：内置 `pig`（取图）与 `chat`（AI 对话）两个独立有界队列（各 `maxsize=32`），分别由独立工作线程消费，联网与对话不阻塞取图；队列满时返回 HTTP 503；进程内对最近 2048 条 `(group_id, message_id)` 进行去重。

## OneBot 11 接口矩阵

| 端点 | 调用位置 | 用途 |
| :--- | :--- | :--- |
| `POST /send_group_msg` | `src/pig_bot.py` | 发送单张猪猪图、AI 文本回复、帮助/记忆管理回复 |
| `POST /send_group_forward_msg` | `src/pig_bot.py` | 发送 2–20 张猪猪图合并转发消息 |
| `POST /get_group_member_list` | `src/deepseek_chat.py` | 获取当前群成员 QQ 号、昵称、群名片与角色 |
| `POST /get_msg` | `src/qq_quote.py` | 根据引用段 ID 获取同群被引用消息的文字与作者 |

## SQLite 持久化表结构

数据库采用 WAL 模式（容器内挂载至 Docker 卷 `pig-memory`，默认路径 `/app/memory/groups.sqlite3`），包含两张按 `group_id` 隔离的表：

- **`memories`（本群长期记忆）**：`id INTEGER PRIMARY KEY AUTOINCREMENT`, `group_id TEXT NOT NULL`, `content TEXT NOT NULL`, `created_at TEXT NOT NULL`。每群最多 100 条，单条上限 2,000 字。
- **`turns`（短期对话上下文）**：`id INTEGER PRIMARY KEY AUTOINCREMENT`, `group_id TEXT NOT NULL`, `user_text TEXT NOT NULL`, `bot_text TEXT NOT NULL`, `created_at TEXT NOT NULL`。每群保留最近 40 轮成功对话（含普通对话与联网问答的最终文本）。

## 长度与容量限制

| 项目 | 限制 | 对应代码 |
| :--- | :--- | :--- |
| 单次 `随机猪猪` 数量 | 1–20 张（单图最大 8 MiB） | `src/pig_bot.py`, `src/pighub.py` |
| 单次 `@猪猪` 提问长度 | 6,000 字（超出拒答） | `src/deepseek_chat.py` |
| 引用消息文字截断 | 4,000 字 | `src/qq_quote.py` |
| 普通 AI 回复截断 | 3,500 字 | `src/deepseek_chat.py` |
| 联网搜索/网页总结截断 | 2,600 字（最多 3 个来源链接） | `src/pig_web.py` |
| 长期记忆容量 | 每群 100 条 × 2,000 字 | `src/pig_memory.py` |
| 短期对话历史 | 每群最近 40 轮 | `src/pig_memory.py` |

## 安全与隐私边界

- **外发数据披露**：普通 `@猪猪` 对话会将本群实时成员表（QQ 号、昵称、群名片、角色）、本群长期记忆、最近 40 轮对话历史与当前提问/引用文字发送至 DeepSeek API；按需联网与网页读取路径仅发送当前公开问题，不附带上述群上下文。
- **长期记忆权限模型**：`记住` / `查看记忆` / `删除记忆` / `重置` 等管理指令由程序校验 `memory_owner`；但长期记忆内容会在任意群成员 `@猪猪` 对话时作为群共享背景注入上下文，因此**请勿在长期记忆中存放密钥、密码或仅限管理员可见的机密信息**。
- **部署安全建议**：协议端与 `pighub-bot` 仅在 Docker 内网通信，不将 `8088` 暴露至公网；使用强随机 `QQ_BOT_TOKEN` 与 `PIGHUB_WEBHOOK_SECRET`；生产环境建议配置容器内存与 PID 上限。
