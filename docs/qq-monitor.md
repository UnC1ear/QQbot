# QQ 退出监控

宿主机 systemd 服务 `qq-monitor`，程序位于 `/opt/qq-monitor/qq_monitor.py`。
使用标准库，不重启 QQ、不登录、不发送消息。服务自身异常退出时由 systemd 恢复，开机自动启动。

- 持续订阅 NapCat Docker 的 die/start/kill/oom 等事件，仅记录允许的诊断字段。
- 每30秒检查容器和 OneBot 在线状态；状态变化立即记到该次采样，稳定时每5分钟记录心跳。
- 增量收集 QQ 退出诊断日志中的退出码、调用栈和进程资源数据；单次最多读取 64KiB。
- 记录为北京时间，按天追加到 `/opt/qq-monitor/records/YYYY-MM-DD.jsonl`。
- 最新采样为同目录 `status.json`。记录不自动删除；不记录登录令牌、二维码或聊天正文。

检查：`systemctl status qq-monitor`，或读取 `status.json`。
停止：`sudo systemctl stop qq-monitor`；不影响 QQ 和猪猪服务。
诊断日志默认读取 `/opt/napcat/config/exit-diagnostics.jsonl`，可通过环境变量 `QQ_DIAGNOSTICS_PATH` 自定义（记录目录、OneBot 配置路径和状态接口也可分别通过 `QQ_MONITOR_DIR`、`QQ_ONEBOT_CONFIG`、`QQ_ONEBOT_STATUS_URL` 覆盖）。
监控重启时可能重读最近诊断，Docker 重连也可能重放一分钟事件，按原始时间区分重复。
宿主机或 Docker 不可用期间无法保证捕获每个瞬时事件；启动快照和重启计数用于补充判断。
