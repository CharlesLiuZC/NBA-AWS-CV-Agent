# AutoDL 训练督导 Agent（supervisor）

跑在 **Hermes**（2C2G 常驻够用），stdlib-only 零依赖，通过 `ssh autodl`（Hermes ~/.ssh/config 别名）巡检 AutoDL 实例，微信走 Hermes 网关推送。

## 闭环设计

```
每10min巡检(单次SSH快照) → 状态机(IDLE/RUNNING/DONE/CRASHED/STALE)
  ├─ 采集线(bili)会话丢失 → 自动重启(每日上限3次,微信通报)
  ├─ oneshot 完成(asr/para) → 一次性微信通报
  ├─ 训练线(omni/yolo)崩溃 → 只诊断+生成提案,等人工批准(故障手册4类:PEFT层名/OOM/pip回滚/磁盘)
  ├─ 成本守门: 开机时长×单价 估算超预算 → 告警
  └─ 空转守门: 连续2轮 GPU 0%+无任务 → 提案关机,批准后执行
```

**缰绳**：训练类修复绝不自动执行；重启有日上限；所有重大动作走 pending 提案（2小时过期）；
通知按键去重（默认30分钟）；脚本永远 exit 0。

## 部署（源头在本仓库 agent/supervisor/，改完推 Hermes）

```bash
bash deploy.sh        # tar 推送到 hermes:~/nba-agent/supervisor + 远端 selftest
```

## Cron 注册（Hermes 上）

```bash
~/.hermes/hermes-agent/venv/bin/hermes cron create \
  --name autodl-supervisor --script supervisor_patrol.sh \
  --interval-minutes 10 --no-agent --deliver local
```

`supervisor_patrol.sh`（部署时生成）：`cd ~/nba-agent/supervisor && python3 supervisor.py patrol >> supervisor.log 2>&1; exit 0`

## 日常操作（Hermes 上）

```bash
cd ~/nba-agent/supervisor
python3 supervisor.py status            # 上次巡检状态
python3 supervisor.py pending           # 待批提案
python3 supervisor.py approve <id>      # 批准→SSH 到 AutoDL 执行→微信回报
python3 supervisor.py reject <id>       # 拒绝
python3 supervisor.py selftest          # 离线自测（无SSH无发送）
```

## 与旧看门狗的关系

`autodl-train-monitor`(30min, 只通报不动手, 且 failure_streak=3 半失效) → 督导上线验证后 **pause** 它，功能全覆盖。

## 已知边界（v1）

- 训练线"自动重跑"未开放（会话间并行开发脚本，贸然重跑会互相踩）——先诊断提案
- 预算按开机时长×单价估算（config: rate_yuan_hour），非 AutoDL 官方账单
- 关机依赖实例内有 shutdown 命令（快照会探测，无则提示去控制台）
