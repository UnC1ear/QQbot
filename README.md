# QQ Bot (`pighub-bot`)

基于 OneBot 11 HTTP 协议的交互式 QQ 群机器人服务，提供随机猪猪图、DeepSeek 群聊对话、按需联网检索/网页总结与分群 SQLite 长期记忆。

## 核心功能与指令

仅响应 `PIG_GROUP_IDS` 或 `config.yaml` 中 `pighub.group_ids` 指定的白名单群：

| 指令 | 权限 | 说明 |
| :--- | :---: | :--- |
| `随机猪猪` / `随机猪猪 N` | 全员 | 从 PigHub（`https://pighub.top`）随机取 1–20 张图；1 张直发，多张合并转发 |
| `@机器人 问题` / `@猪猪 问题` | 全员 | 调用 DeepSeek 回复并 `@提问者`，支持引用消息（仅文字）与 40 轮上下文 |
| `@猪猪 我是谁` / `我叫什么` / `我的群名片是什么` | 全员 | 直接查询实时群成员表回复身份信息（不消耗大模型） |
| `@猪猪 查一下 ...` / 包含 `http(s)://...` | 全员 | 公开信息按需联网检索或网页正文总结（附最多 3 个来源链接；可在问题中加 `不联网` / `不搜索` 强制关闭） |
| `@猪猪 功能` / `@猪猪 帮助` | 全员 | 显示指令帮助 |
| `@猪猪 记住：内容`（支持 `请`/`帮我` 前缀及 `记一下`/`记下来`） | 管理员 | 写入本群长期记忆（SQLite 持久化） |
| `@猪猪 查看记忆 [页码]` | 管理员 | 分页查看本群长期记忆（每页 5 条） |
| `@猪猪 删除记忆 编号` | 管理员 | 精确删除本群指定编号记忆 |
| `@猪猪 重置` / `@猪猪 重置上下文` | 管理员 | 清空本群 40 轮短期对话上下文（保留长期记忆） |

> **长度与容量限制**：单次提问上限 6,000 字；引用消息截取前 4,000 字；普通 AI 回复上限 3,500 字；联网回复上限 2,600 字；每群长期记忆最多 100 条（每条上限 2,000 字）；每群保留最近 40 轮对话上下文。

## 目录结构

```text
qq-bot/
├── config.yaml                  # 白名单群号与记忆管理员默认配置
├── .env.example                 # 本地运行环境变量模板
├── requirements.txt             # Python 依赖
├── src/
│   ├── pig_bot.py               # OneBot 11 HTTP 事件服务（HMAC-SHA1 验签、双队列消费）
│   ├── config.py                # 环境变量与 config.yaml 加载
│   ├── deepseek_chat.py         # DeepSeek 对话、群成员/引用上下文编排
│   ├── pig_web.py               # 按需联网检索与网页正文总结路由
│   ├── pig_memory.py            # 分群 SQLite 长期记忆与 40 轮对话历史
│   ├── pighub.py                # PigHub 图库目录缓存与图片下载
│   ├── onebot.py                # OneBot 11 HTTP API 请求封装
│   ├── qq_quote.py              # 引用消息提取与规范化
│   ├── qq_text.py               # 回复纯文本清理与截断
│   └── utils.py                 # 通用工具
├── deploy/
│   ├── pighub/                  # 机器人生产容器与宿主机只读监控 qq-monitor
│   └── llbot/                   # LuckyLilliaBot（v9.0.13 无头单容器）协议端模板与 override
├── docs/                        # 架构设计（pighub-design.md）与退出监控（qq-monitor.md）
└── tests/                       # 单元测试
```

## 环境变量说明

| 变量名 | 是否必填 | 默认值 | 说明 |
| :--- | :---: | :--- | :--- |
| `QQ_BOT_API_URL` | **必填** | `""` | OneBot 11 HTTP 接口地址（如 `http://llbot:3000` 或 `http://napcat:3000`） |
| `QQ_BOT_TOKEN` | **推荐必填** | `""` | OneBot 11 HTTP 鉴权 Token |
| `PIGHUB_WEBHOOK_SECRET` | **必填** | `""` | OneBot 事件上报 HMAC-SHA1 验签密钥（须与协议端一致） |
| `DEEPSEEK_API_KEY` | 可选 | `""` | DeepSeek API Key；留空时 `@猪猪` 提示未配置，不影响 `随机猪猪` |
| `DEEPSEEK_MODEL` | 可选 | `deepseek-flash` | DeepSeek 模型名 |
| `DEEPSEEK_API_URL` | 可选 | `https://api.deepseek.com/chat/completions` | 覆盖 DeepSeek API 地址 |
| `DEEPSEEK_TIMEOUT` | 可选 | `90` | DeepSeek 请求超时时间（秒） |
| `PIG_GROUP_IDS` | 可选 | `config.yaml` | 白名单群号（英文逗号分隔），覆盖 `config.yaml` |
| `PIG_MEMORY_OWNER` | 可选 | `config.yaml` | 记忆管理员 QQ 号，覆盖 `config.yaml` |
| `PIG_MEMORY_PATH` | 可选 | `state/pig_memory.sqlite3` | SQLite 持久化文件路径（容器内默认 `/app/memory/groups.sqlite3`） |
| `PIGHUB_BASE_URL` | 可选 | `https://pighub.top` | 覆盖 PigHub 图库地址 |
| `PIG_BOT_HOST` | 可选 | `0.0.0.0` | HTTP 监听地址（本地裸机运行建议设为 `127.0.0.1`） |
| `PIG_BOT_PORT` | 可选 | `8088` | HTTP 监听端口 |

## 本地开发与测试

需要 **Python 3.10 及以上**（生产容器使用 Python 3.12）：

```bash
pip install -r requirements.txt
cp .env.example .env
# 编辑 .env 填写 QQ_BOT_API_URL / QQ_BOT_TOKEN / PIGHUB_WEBHOOK_SECRET 等配置
python -m src.pig_bot
```

运行单元测试：

```bash
python -m unittest discover -s tests -v
```

## 延伸文档

- [docs/pighub-design.md](docs/pighub-design.md)：架构设计、OneBot 接口矩阵、SQLite 表结构与安全/隐私说明
- [deploy/pighub/README.md](deploy/pighub/README.md)：`pighub-bot` 容器部署、协议端配置与故障排查
- [deploy/llbot/README.md](deploy/llbot/README.md)：LuckyLilliaBot（LLBot）协议端部署指南
- [docs/qq-monitor.md](docs/qq-monitor.md)：宿主机只读退出监控（NapCat 专用）

## 许可证

本项目采用 [MIT License](LICENSE) 开源。
