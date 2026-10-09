# conv-20261010-0002-4090-upload-rockets-mavs

## 第二轮（01:05-01:23 用户令：补传缺失的分节解说）
用户：同目录出了新的视频（打 zip 后补齐的），把缺的中文/英文分节解说推到 4090 同一位置。
- 读 `_本轮补齐说明.md` 确认：真缺口=5 支分节回放（05 第3节英文 / 06 第2节中文 / 07 第4节英文 / 08 第3节中文 / 09 第1节英文），共 1825MB，全部 1080P HEVC 抽帧 OK；
  `回放_04 英文全场`(4.8GB) 本地仍在下载(57%)非本轮点名不传；`集锦16/17/18/` 为另一会话活跃工作目录不传。
- 复用并行分片方案（16 worker × 32MB × 跨文件全局队列 + 逐文件 cat 组装 + md5 校验 + 分片清理），另直传 3 个小元数据（manifest.json/集锦清单.md/_本轮补齐说明.md）。
- 01:09-01:23 共 14 分钟完成（聚合 ~1.8MB/s，线路比昨晚明显好转），5 文件 MD5 全部 match=True，FINAL:SUCCESS。
- 最终远端布局：`/root/autodl-tmp/match_videos_20261009/` = zip(2.07G) + 5 支分节 mp4(1.83G) + 3 元数据小文件；数据盘剩 113G。
- 至此 8 节全配齐（4 中文+4 英文，01-03 在 zip 内，05-09 为散文件）。待办：回放_04 英文全场本地下载完成后如需可再推。


## 任务
把本地 `D:\Desktop\NBA AWS\videos_2026-10-09_火箭vs独行侠.zip`（2,073,207,619 字节 ≈1.93GiB，md5=194ab7882b1cab68bb5e9e4f1041cdb9）
上传到 AutoDL 4090 实例（ssh -p 24485 root@connect.westb.seetacloud.com，密码用户口头发来，已脱敏为 RS5+***），
不污染训练数据，单独目录放置，输出路径。

## 关键动作与发现（时间线）
1. 勘察：实例 = autodl-container-b41946aba7，RTX 4090 24G 空闲；/root/autodl-tmp 150G 盘 130G 可用；
   **训练/监督进程全部挂在 /root/autodl-tmp/nba/**（phase2_runner/phase3_runner/viz_daemon/codex_supervise/kd_queue 在跑）。
2. 建独立目录 `/root/autodl-tmp/match_videos_20261009/`（nba/ 同级隔离，不碰训练树）。
3. 尝试装公钥走原生 scp：authorized_keys 已写入、sshd 配置正常（pubkeyauthentication yes），
   但 OpenSSH 客户端 hostbound 签名(publickey-hostbound-v00)阶段被拒 → 放弃密钥路线，全程 paramiko 密码认证。
4. 首次 SFTP 单流上传只有 ~44KB/s → 排查：
   - ssh -v 显示连接的是 **198.18.0.116 = Clash fake-IP**，Mihomo TUN 0.0.0.0/0 metric 0 劫持全部流量（记忆坑重现）；
   - DoH 解析真实 IP = 116.172.66.188（CN）；
   - 管道化 set_pipelined 也只有 <200KB/s，上/下行都慢；
5. **用户中途发话："我已关闭clash"** → TUN 路由消失、DNS 恢复真实 IP，但速度依旧 ~200KB/s。
6. 终局诊断：ping 116.172.66.188 平均 197ms、抖动 46-294ms（tracert: 家宽→Meraki 网关 192.168.24.1→广东电信→…→网关），
   **到该网关线路本身高抖动/丢包，单条 TCP 被压垮——与代理无关**。
7. 方案：**10 路并行分段上传**（40 分片×~49.4MB，每 worker 独立 SSH 连接，断点续传幂等，全部完成后远端 cat 组装+md5 校验+清理中转分片）。
   聚合速度 ≈1.05MB/s（单流 5 倍），预计 ~30 分钟。

## 结果（00:52 收官，全程含排障约 70 分钟，纯传输 34 分钟）
- **最终路径：`/root/autodl-tmp/match_videos_20261009/videos_2026-10-09_火箭vs独行侠.zip`**
- 三重验证全过：大小 2,073,207,619 字节一致；MD5 `194ab7882b1cab68bb5e9e4f1041cdb9` 与本地一致；
  远端 zipfile.testzip() 全 39 条目 CRC 全过（内含 manifest.json/_INDEX.md + 37 个 mp4 回放/集锦）。
- 训练树 `/root/autodl-tmp/nba/` 全程未触碰（nba/ 同级独立目录隔离）。
- 传输自产中转分片 .ppart0*(40个) 与测速残留 .dltest/.speedtest 已清理（组装 MD5 验证后删，管线例外条款）。
- 过程坑2：组装命令 `seq -w 0 39` 生成两位编号 vs 分片四位编号 .ppart0000 不匹配 → cat 出空文件；
  用 `.ppart0*` 通配符重组后 MD5 即匹配。

## 坑沉淀（跨会话有效）
- AutoDL westb 网关(116.172.66.188)从本机家宽走线路质量差（高RTT高抖动），单流 SFTP/scp 仅 ~200KB/s；
  大文件上传用 paramiko 多连接并行分片 + 远端 cat 组装 + md5 验证，吞吐≈线性叠加。
- Clash TUN 开着时 ssh/scp/paramiko 全部被劫持（fake-IP 198.18.x），诊断先看 `route print` 有无 198.18.0.0/30 接口路由与 metric 0 的 0.0.0.0/0。
- 本机 OpenSSH 客户端对 AutoDL sshd 的 publickey-hostbound-v00 签名被拒（Server accepts key 之后仍 denied），密码认证正常——AutoDL 网关或 sshd 8.9 对 hostbound 扩展兼容性问题，别浪费时间修密钥。
