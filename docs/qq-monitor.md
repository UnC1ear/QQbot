# QQ 退出监控

> **协议端适配说明**：默认监控 `napcat` 容器并从 NapCat 的 `onebot11.json` 读取 Token；若使用 **LuckyLilliaBot（LLBot）**，可通过环境变量设置 `QQ_CONTAINER_NAME=llbot` 与 `QQ_BOT_TOKEN=<token>` 适配。

宿主机 systemd 服务 `qq-monitor`，程序位于 `/opt/qq-monitor/qq_monitor.py`。
仅使用 Python 标准库，不重启 QQ、不登录、不发送消息。服务自身异常退出时由 systemd 恢复，开机自动启动。

## 监控行为

- 持续订阅 `napcat` Docker 容器的 `die` / `start` / `kill` / `oom` 等事件，仅记录白名单诊断字段。
- 每 30 秒检查容器状态和 OneBot 在线状态；状态变化立即记录，稳定时每 5 分钟记录一次心跳。
- 增量收集 QQ 退出诊断日志中的退出码、调用栈和进程资源数据；单次最多读取 64 KiB。
- 记录时间戳为北京时间，按天追加至 `/opt/qq-monitor/records/YYYY-MM-DD.jsonl`。
- 最新采样写入同目录 `status.json`。**不记录登录令牌、二维码或聊天正文**。

## 环境变量

| 变量名 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `QQ_CONTAINER_NAME` | `napcat` | 要监控的 Docker 容器名（LLBot 设为 `llbot`） |
| `QQ_BOT_TOKEN` | `""` | 直接指定 OneBot Bearer Token（配置后不再读取 `QQ_ONEBOT_CONFIG`） |
| `QQ_MONITOR_DIR` | `/opt/qq-monitor/records` | 监控记录与 `status.json` 输出目录 |
| `QQ_ONEBOT_CONFIG` | `/opt/napcat/config/onebot11.json` | NapCat OneBot 配置文件路径（用于读取 Bearer Token） |
| `QQ_ONEBOT_STATUS_URL` | `http://127.0.0.1:3000/get_status` | OneBot 状态检查接口 |
| `QQ_DIAGNOSTICS_PATH` | `/opt/napcat/config/exit-diagnostics.jsonl` | QQ 退出诊断日志路径 |

## 安装与运维

```bash
# 1. 创建运行用户并加入 docker 组（用于只读查询容器与事件）
sudo useradd --system --no-create-home --shell /usr/sbin/nologin qqbot
sudo usermod -aG docker qqbot

# 2. 部署脚本与记录目录
sudo mkdir -p /opt/qq-monitor/records
sudo cp deploy/pighub/qq_monitor.py /opt/qq-monitor/qq_monitor.py
sudo chown -R qqbot:qqbot /opt/qq-monitor
sudo chmod 700 /opt/qq-monitor/records

# 3. 安装并启动 systemd 服务
sudo cp deploy/pighub/qq-monitor.service /etc/systemd/system/qq-monitor.service
sudo systemctl daemon-reload
sudo systemctl enable --now qq-monitor
```

常用操作：

- 检查状态：`systemctl status qq-monitor`，或查看 `/opt/qq-monitor/records/status.json`。
- 停止监控：`sudo systemctl stop qq-monitor`（不影响 QQ 协议端和猪猪服务）。
- 日志清理：`.jsonl` 按天追加且**不会自动删除**，建议配置 `logrotate` 或定期 cron 清理超过 30 天的历史文件。

## 注意事项与安全提示

- **Docker Socket 权限**：将 `qqbot` 加入 `docker` 组在宿主机上等同于具备较高的容器控制面权限，生产环境建议为 `qq-monitor.service` 补充 systemd 沙箱指令（`NoNewPrivileges=true`、`ProtectSystem=strict`、`ProtectHome=true`、`PrivateTmp=true`），或改用只读 Docker Socket Proxy。
- 监控重启时可能重读最近诊断，Docker 重连也可能重放最近一分钟事件，排查时请按原始时间戳去重。
- 宿主机或 Docker 不可用期间无法保证捕获每个瞬时事件；启动快照和重启计数用于补充判断。
