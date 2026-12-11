# LuckyLilliaBot (LLBot v9.0.13) 部署模板

本目录提供单容器无头模式（`NTQQ_MODE=direct`）的 OneBot 11 协议端部署配置，不依赖 Linux Electron 客户端，且无需特权容器权限。

## 1. 准备镜像

从上游 Release 下载 `LuckyLillia.zip`（`v9.0.13`）到本目录并核对校验和后构建本地镜像：

```bash
curl -fL -o LuckyLillia.zip \
  https://github.com/LuckyLilliaDev/LuckyLilliaBot/releases/download/v9.0.13/LuckyLillia.zip
echo "c14452288b0bd8b4ab6a887f103a7c17401bf0619945eead0ec71493fc6365b4  LuckyLillia.zip" | sha256sum -c -
docker build -t llbot-local:v9.0.13 .
```

## 2. 配置密钥与授权

1. 复制 `.env.example` 为 `.env`（`chmod 600`），填写与 `pighub-bot` 一致的 `QQ_BOT_TOKEN` 和 `PIGHUB_WEBHOOK_SECRET`（可选填写 `NTQQ_ACCOUNT`）。
2. 在 `llbot_config/` 下准备以下两个文件（`chmod 600`）：
   - `llbot_config/auth_token.txt`：从 `https://auth.luckylillia.com` 获取的授权 Token；
   - `llbot_config/webui_token.txt`：24 位纯英文/数字 WebUI 登录密码。

## 3. 启动与登录

仅绑定宿主机回环端口，不暴露公网端口：
- `127.0.0.1:3000`：OneBot 11 HTTP API
- `127.0.0.1:3080`：LLBot WebUI（通过 `ssh -L 3080:127.0.0.1:3080 <your-server>` 本地访问扫码登录）

```bash
docker compose up -d
```

## 4. 对接 pighub-bot

确认 `llbot` 登录就绪后，用覆盖配置将 `pighub-bot` 连接到 `llbot_default` 网络和 `http://llbot:3000`：

```bash
docker compose \
  -f /path/to/qq-bot/deploy/pighub/docker-compose.yml \
  -f /path/to/llbot/pighub.llbot.override.yml \
  up -d --no-deps --force-recreate pighub-bot
```

## 5. 可选启动参数与故障排查

`startup.sh` 支持以下可选环境变量（通常保持默认即可，见 `.env.example`）：

| 变量名 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `LLBOT_WEBUI_HOST` | `0.0.0.0` | 容器内 WebUI 监听地址 |
| `LLBOT_WEBUI_PORT` | `3080` | 容器内 WebUI 端口 |
| `PROTOCOL_MODE` | `direct` | 协议运行模式 |
| `AUTO_LOGIN_QQ` | 继承 `NTQQ_ACCOUNT` | 自动登录 QQ 号 |
| `PROTOCOL` / `CDN` / `NATIVEQQ_CONFIG` | 留空 | 上游高级协议与镜像参数 |

**会话掉线 / 重新扫码登录**：
1. 查看容器日志确认状态：`docker compose logs --tail=80 llbot`。
2. 通过 SSH 端口转发打开本地 WebUI：`ssh -L 3080:127.0.0.1:3080 <your-server>`，访问 `http://127.0.0.1:3080` 使用 `llbot_config/webui_token.txt` 密码登录并重新扫码。
3. 验证 OneBot 接口在线：
   ```bash
   curl -H "Authorization: Bearer <QQ_BOT_TOKEN>" http://127.0.0.1:3000/get_status
   ```
