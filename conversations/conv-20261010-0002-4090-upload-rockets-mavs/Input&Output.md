# conv-20261010-0002-4090-upload-rockets-mavs

## 第六轮（13:0x-18:0x 用户令：缺什么推什么→跨会话同步→四实例并行上AWS）
- **跨会话同步（用户中途令）**：REPORT_BOARD发现conv-1006已打通BasketJEV→S3→SageMaker线（basketjev/+perception/前缀+评测job全绿），其aws sync正推189G数据集——不重复推。
- **推送器**（s3_push_remote.py：head-skip幂等+multipart+凭证文件过期自愈wait_fresh_creds）；四实例并行：4090(模型+数据集+媒体)/42877(JevOmni+迁移件)/35048(court王朝+sportcenter/web/b2 tar)/24485(比赛素材+wx素材)+本地(referee_clean)。
- **落地核验**（逐对象head ContentLength）：Qwen基座5分片20.8G✅/LoRA七代✅/court12件✅/CV权重✅/数据集39G含帧库24.7G✅/媒体11G✅；索引v2（含镜像实况）上云+回环sha256✅。
- **在途**：JevOmni 23.9G（凭证窗口第三次重传中，机制自愈）+65件尾单（r1i 2.55G/pose_subcoco n-s/laya/v9_asr/reports）。
- **未推清单**（如实）：BasketJEV datasets剩余~140G（conv-1006线在推）/4090旧桶恢复镜像nba_aws 60G（media 39G唯一副本=下批候选）/venv×3 25G可再生/35048 nba仓库克隆（GitHub为源）/24485活跃工作区。
- **四坑入档**：①pkill自杀第6变体（同命令行含真实文件名，括号只保模式串）②pgrep无-f只匹配进程名——下午"推送器静默死亡"悬案真凶=假阴性+我误杀复活制造竞态 ③S3UploadFailedError非ClientError，凭证过期须泛化捕获'Expir'走wait_fresh_creds ④multipart无断点续传，凭证过期=整件重传（24G级单文件>45min TTL窗口时需多次重传）。
- 凭证节奏：aws configure export-credentials --profile nba（默认format即可，--format json无效）≈45-60min TTL，周期刷+远端文件变更探测续命。

## 第五轮（10:5x-13:0x 用户令：三实例盘点→数据/权重索引→推AWS）
输入：三实例凭据（4090无卡 westc:33115 / H800无卡 westb:42877 / H800有卡 westb:35048，密码本轮口头给，已脱敏）+ 附件 D:\下载\AWS服务详情.zip（47份主办方CloudFront服务参考文档）。
- **扫描**：三台部署只读扫描器（TOPDIRS/WEIGHTS+逐文件SHA256/DATADIRS画像，nohup自持）；4090=174G(nba_aws 60G+runs 30G+帧库25G+Qwen基座22G)、42877=259G(datasets 189G+JevOmni 23.92G+v9 31G+微调链36runs)、35048=37G(court_v2王朝runs+SportCenter 7.1G+Qwen基座在途4/5分片)。
- **GLM-5.3-flash 派遣**（用户点名）：47份服务文档→服务目录 47/47 全成；4090资产判读27条全成；两台H800富化撞网络抖动窗口（DNS/连接失败连击）→止损改本会话确定性判定（战役记录血缘，semantic_source如实分标）。
- **两勘误**：①35048存续court_v2全王朝runs（旧记忆"丢失"仅指已释放实例）；②旧S3桶766815611718-team41已下线（NoSuchBucket实测）——AutoDL三台=唯一实体副本。
- **索引上AWS**：s3://nba-hackathon-489230204058-team41/awsbatch/asset_index/20261010-1300/（autodl_asset_index.json 48资产+README.md）+ awsbatch/asset_index/current.json 指针；**回环下载SHA256=7b5407be…e9b4 match=True**；含调用地图（需求→AWS服务）与溯源方法（机读=扫描实测/语义=flash或档案分标）。本地存档 artifacts/aws_asset_index/20261010/；REPORT_BOARD 已登记。
- 坑：S3 list-objects-v2 带 --max-items 改变分页信封（NextToken≠NextContinuationToken）→原生 --continuation-token 才对；附件服务文档是主办方教学材料（非本项目部署清单）。

## 第四轮（03:4x 回放_04 补传收官——全集齐）
- 复查发现回放_04 在本地 00:43 已下载完成（4,800,264,834B，8864s=2h28m 全场，H.264 1920x1080，头/真尾段解码零错误，
  md5=0e788009a876f78e2d88aa79a59b4fce）——补齐说明里"57%仍在跑"已过时。
- 16 路×80 片并行上传：首轮 77/80 片后网关抖动杀 worker，**脚本缺"组装前全片齐全"守卫**，带缺片组装出 4,644,863,669B 的坏文件（VERIFY_FAIL）。
  补守卫（逐片 stat 校验齐全才 cat）后重跑：跳过 77 完整片、只补 p0011/0012/0015 三片 1.5 分钟，组装 4,800,264,834B，**MD5 match=True**，FINAL:SUCCESS。
- 教训沉淀：并行分片上传器组装前必须断言"每片 stat 大小精确匹配"，队列有剩余/worker 早退绝不能进组装；cat 缺片文件=静默错序垃圾。
- **终局盘点**：`/root/autodl-tmp/match_videos_20261009/videos_2026-10-09_火箭vs独行侠/`（权威，管线读这里）
  = 9 回放（8 节 + 英文全场）+ 33 集锦 + 4 元数据，46 项 8.2G，全部文件级 MD5/CRC 验证；上级另存 zip + 6 支散文件；
  数据盘余 80G；训练区 nba/ 全程未动。未传：集锦16/17/18（另一会话活跃工作目录）。

## 第三轮（02:4x 用户报："传输的视频存在问题"——根因确诊并修复）
诊断链（本地 ffmpeg 8.1.1 全量扫描 + 4090 cv2 实测 + zip 标志位检查）：
1. **文件本身健康**：8 支回放 ffprobe 时长与下载器声明逐一吻合（1679.3/1554.3/1736.0/1971.0/1549.0/2188.0s），
   ffmpeg 全量解码零错误（仅 3 条无害 DTS 复用警告），全部 1920x1080/25fps/HEVC+AAC；7/8 为 **Main 10 (10-bit)**。
2. **传输无损**：MD5 逐字节一致（早已验证）。
3. **4090 可读**：yolo env cv2 5.0.0 (FFMPEG backend) 对 5 支散文件+解压件 opened/head30/midframe 全过——10-bit HEVC 解码无碍。
4. **真凶：zip 文件名编码缺陷**——打包时中文名按 GBK 写入且 flag_bits=0x0（无 UTF-8 标志位）。
   Linux/Python zipfile 解码按 cp437 → 解压出 `╗╪╖┼_01_NBA╓╨...` 乱码名，`回放_*` 匹配全失败。
   （02:5x 我曾判"乱码只是 SSH 显示问题"——误判，实为字节级编码缺陷，本轮推翻。）
5. 次要事实：4090 全机无 ffmpeg（find/conda envs/imageio_ffmpeg 均无）；浏览器/JupyterLab 预览放不了 HEVC Main10（若用户在网页里点开就是黑屏）。

**修复**：4090 上以 cp437→GBK 纠偏解码解压全部 39 条目 + 并入 5 支新回放与最新元数据，
产出唯一权威目录 **`/root/autodl-tmp/match_videos_20261009/videos_2026-10-09_火箭vs独行侠/`**
（41 mp4 + 4 meta，文件名全中文正确，cv2 抽检 4/4 绿）。原 zip 与散文件保留未动（删除禁令）；
本轮自产 helper 脚本与空 .zipcheck 已清理（管线例外，报备）。
后续建议：管线一律读解压目录勿再解 zip；如需浏览器可播预览/H.264 副本再喊（远端无 ffmpeg 需先装静态版）。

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
