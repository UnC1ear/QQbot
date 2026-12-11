# 猪猪功能

群内发送完整指令 `随机猪猪`，机器人回复一张来自 PigHub 的图片。仅响应
`PIG_GROUP_IDS` 或 `config.yaml` 中 `pighub.group_ids` 指定的白名单群。
`随机猪猪 N` 可指定 1–20 张；1 张直接发送，多张通过一条合并转发发送，每个节点一张图片。
该指令仅按随机目录取图，不调用大模型。

## 部署

部署服务前，复制本目录 `.env.example` 为 `.env`，配置以下环境变量：

- `QQ_BOT_TOKEN`：OneBot HTTP 服务的认证 token。
- `PIGHUB_WEBHOOK_SECRET`：自行生成的随机事件签名密钥。
- `PIG_GROUP_IDS` / `PIG_MEMORY_OWNER`（可选）：白名单群号与记忆管理员 QQ 号，也可在根目录 `config.yaml` 中配置。

从本目录运行 `docker compose up -d --build`。服务默认加入 `napcat_default` 网络并连接 `http://napcat:3000`，不映射宿主机端口；如需对接 LuckyLilliaBot，请参考 [deploy/llbot/README.md](../llbot/README.md) 使用 `pighub.llbot.override.yml`（LLBot 通过 `ONEBOT_HTTP_POST_URL` 与 `ONEBOT_HTTP_POST_TOKEN` 环境变量配置事件上报，无需下方 NapCat JSON）。

若使用 **NapCat** 作为协议端，在其 OneBot `network.httpClients` 中添加以下配置：

```json
{
  "name": "pighub-bot",
  "enable": true,
  "url": "http://pighub-bot:8088/events",
  "messagePostFormat": "array",
  "reportSelfMessage": false,
  "token": "与 PIGHUB_WEBHOOK_SECRET 相同",
  "debug": false
}
```

接收端验证协议端上报事件的 HMAC-SHA1 签名，忽略普通聊天、自发消息及白名单外的群。
事件按类型进入两个独立有界队列（`pig` 取图队列与 `chat` AI 对话队列，各 32 槽位），分别由独立工作线程消费，互不阻塞；进程内对最近 2048 个消息 ID 去重。
队列和去重记录不跨重启保存。图库目录缓存一小时，每次随机选择后下载图片并通过
OneBot 图片段发送。取图失败会回复“猪猪图库暂时访问不了，请稍后再试”。

`GET /health` 为容器健康检查。查看日志：`docker compose logs --tail=50 pighub-bot`。
停用时关闭上述 HTTP client 并运行 `docker compose stop pighub-bot`。

## @机器人 AI 回复

功能群内 `@机器人 问题` 会调用 DeepSeek 并 @提问者回复。每次回复前查询当前群成员，将 QQ 号、昵称、群名片和角色及本条问题发给 DeepSeek，
不读取普通群聊、保存本群最近 40 轮与猪猪的对话，不按时间自动重置；目前仅处理文字。
在部署目录 `.env` 配置 `DEEPSEEK_API_KEY`，可用 `DEEPSEEK_MODEL` 指定模型
（默认 `deepseek-flash`），然后重新创建服务使环境变量生效。
密钥不提交到仓库。请求失败会给出重试提示，未配置密钥时会说明尚未配置。
接口参考：https://api-docs.deepseek.com/

支持 QQ 原生 @，也支持消息开头手打或粘贴 `@猪猪 问题`（名字后加空格或冒号）。

## 分群记忆

只有配置指定的记忆管理员（`PIG_MEMORY_OWNER` / `pighub.memory_owner`）可以用 `@猪猪 记住：内容`（也支持记一下、记下来）保存长期记忆。
长期记忆按群隔离，每群最多 100 条、每条最多 2000 字，不因短期上下文过期而消失。
本群所有人与猪猪的最近 40 轮成功对话共享上下文，普通群聊不收录；不按时间自动重置；只有配置指定的记忆管理员（`PIG_MEMORY_OWNER` / `pighub.memory_owner`）发送 `@猪猪 重置` 或 `@猪猪 重置上下文` 才清空当前群上下文，长期记忆保留。
资料存入 Docker `pig-memory` 卷中的 SQLite，服务重建后保留。历史和本群记忆会随提问发送给 DeepSeek。

长期记忆管理（仅配置指定的记忆管理员）：`@猪猪 查看记忆` 列出本群编号及内容预览，每页5条；
`@猪猪 查看记忆 2` 翻页；`@猪猪 删除记忆 3` 精确删除本群编号3的单条记忆。
删除长期记忆不清除聊天上下文，需要时另发 `@猪猪 重置`。

AI 使用乐子猪人设：呆萌反差、轻度反串，日常1–3句，认真问题按需展开。引用消息并 @猪猪 时，
会查询同群被引用消息的文字及作者；不读取图片内容，查询失败会告知模型。
引用文字随该轮对话进入40轮上下文，普通群聊仍不主动收录。

## 按需联网与帮助

`@猪猪 功能`（或帮助）显示指令表；`@猪猪 我是谁` / `我叫什么` / `我的群名片是什么` 直接返回实时群名片信息，不调用大模型。查一下、搜索、最新资讯、天气等关键词启用
DeepSeek 内置搜索；包含网址时启用网页读取；在提问中加入 `不联网` / `不要联网` / `别联网` / `不搜索` 可强制关闭联网。保持关闭深度思考，普通闲聊不联网。
联网请求只发送本条问题，不附群成员表、长期记忆或对话历史；群身份类搜索不启用。
联网答案附最多3个来源链接，无法获得可核实来源时提示失败，不以模型猜测替代搜索结果。
追问只保留回答文字和链接，不保留网页全文；要重新读网页请带上链接。
AI 与猪图使用独立队列，联网不会阻塞猪图；AI对话仍按顺序处理。

仅引用文字消息并 @猪猪、没有额外输入时，默认回应引用内容。引用讨论保留原文和作者，
不自动送入只处理本条公开问题的联网通道；需要联网时另发完整公开问题或网页链接。

回复以纯文本输出，动作描写使用中文括号。联网仅在开头/结尾轻度玩梗，不改动事实和来源；
翻旧账需匹配实际上下文及QQ，不猜成员活跃度。记忆管理权限由程序校验，不随人设改变。

## 常见故障排查与备份

- **协议端推送返回 HTTP 403**：`PIGHUB_WEBHOOK_SECRET` 与协议端配置的上报密钥不一致，请核对两处 `.env` 或 NapCat `httpClients[].token` 后重建容器。
- **协议端推送返回 HTTP 503**：对应队列（`pig` 或 `chat`）32 槽位已满，查看 `docker compose logs --tail=100 pighub-bot` 确认是否存在 PigHub/DeepSeek 超时阻塞。
- **DeepSeek 响应超时或报错**：检查 `DEEPSEEK_API_KEY`、`DEEPSEEK_MODEL` 及网络连通性，可按需调整 `DEEPSEEK_TIMEOUT`（默认 90 秒）。
- **备份与恢复 SQLite 记忆卷（`pig-memory`）**：
  ```bash
  # 备份
  docker run --rm -v pighub_pig-memory:/data -v "$PWD":/backup alpine \
    tar czf /backup/pig-memory-$(date +%F).tar.gz -C /data .
  # 恢复前先停止 pighub-bot，再解压回卷
  ```
