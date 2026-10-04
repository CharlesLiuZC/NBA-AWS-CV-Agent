# OSS 数据映射与 AutoDL 拉取指南 (生成于 2026-10-04 07:21)

## 1. 多模态对齐模型(图片/音频/文本)

每个视频一个 OSS 目录, 五件套同轴于 **0 基媒体秒时间轴**:

```
oss://nba-aws/kb/bili_tactics/<bvid>/
├── bili_<bvid>_<q>p.mp4      图像源视频(1080P/最高可用画质)
├── audio16k.wav               音频(16k 单声道, 与视频同轴)
├── frames.zip                 图片帧包 u_XXXXX.jpg(均匀)/s_XXXXX.jpg(场景切换)
├── frames_index.json          图↔时间: {uniform:[[文件,pts],...], scene:[[文件,pts],...]}
└── transcript.jsonl           文↔时间: 每行 {start,end,text}(秒)
```

**对齐方式**: 任意时刻 t 的三模态样本 = (最近帧 frames_index.uniform/scene, audio[t0:t1], transcript 中 start≤t<end 的句)。
训练样本构造示例(Omni/多模态): 解码 frames.zip → 按 index 取帧 + wav 切片 + jsonl 文本, 三者键都是秒。

## 2. 当前 OSS 实际清单(实拉, 非推断)

- `kb/bili_tactics/` 共 **21 个视频目录 / 2416 MB**(流水线持续增量中, 重跑本脚本或服务器 --list 刷新)
- 其他 kb/ 内容见第 5 节

| bvid | UP | 标题 | 段数 | 时长 | 体积 | 完整度 |
|---|---|---|---|---|---|---|
| BV15DQyBmEUC | 安徒生织梦 | 本期学习底线传球 | 15 | 138.3s | 48MB | 五件套✓ |
| BV16MBaBDEgr | 安徒生织梦 | 【录像分析】球商测试，读懂团队防守 | 169 | 632.7s | 136MB | 五件套✓ |
| BV179wZzJEiy | 安徒生织梦 | 【录像分析】球场IQ测试，快速做决策 | 10 | 384.6s | 115MB | 五件套✓ |
| BV1CQ6zBHEZb | 安徒生织梦 | 【录像分析】提高球商，成为传球大师 | 188 | 454.3s | 157MB | 五件套✓ |
| BV1Cif2BnEYs | 安徒生织梦 | 【录像分析】优秀射手的共同点 | 262 | 666.1s | 231MB | 五件套✓ |
| BV1HLbK6tEcj | Art职业篮球 | 实战中连运球都别做了，如果你完成不了这些练习 | 1 | 78.3s | 8MB | 五件套✓ |
| BV1Jz5t6nECC | 安徒生织梦 | 左右比赛的关键一投 | 96 | 748.4s | 242MB | 五件套✓ |
| BV1N9ZTBkErL | 安徒生织梦 | 【录像分析】成为挡拆传球大师 | 35 | 267.7s | 80MB | 五件套✓ |
| BV1Q5hJ6pES7 | Art职业篮球 | 网上不会教这个，因为它不够花哨 但没有它，你的每个动作都会变 | 664 | 1276.8s | 227MB | 五件套✓ |
| BV1V9zeBQEyg | 安徒生织梦 | 【录像分析】4 分钟读懂间隙理论 | 236 | 542.2s | 152MB | 五件套✓ |
| BV1XwYx6kEM7 | Art职业篮球 | 当我看到有人上空篮的时候，我的眼睛在🩸 | 8 | 92.2s | 9MB | 五件套✓ |
| BV1Y58w6iEcG | Art职业篮球 | 新手或者基本功的控球比较差，那这个3分钟的控球训练非常合适你 | 9 | 212.3s | 18MB | 五件套✓ |
| BV1abqtBoEtR | 安徒生织梦 | 【录像分析】成为无球跑位得分大师 | 239 | 597.5s | 186MB | 五件套✓ |
| BV1e7A8zPEkh | 安徒生织梦 | 【录像分析】拆解欧洲篮球挡拆技术细节 | 37 | 327.9s | 106MB | 五件套✓ |
| BV1fvcuzVEp5 | 安徒生织梦 | 【录像分析】45° 切位战术，如何重构你的进攻体系 | 41 | 412.4s | 113MB | 五件套✓ |
| BV1hSiXB4EB7 | 安徒生织梦 | 【录像分析】如何不跑战术破二三联防 | 15 | 196.5s | 59MB | 五件套✓ |
| BV1jN386rE41 | Art职业篮球 | 为什么在欧洲有这么多射手? | 91 | 192.2s | 23MB | 五件套✓ |
| BV1m7w4zkE3M | 安徒生织梦 | 看完这个，你的快攻效率直接翻倍 | 77 | 379.1s | 143MB | 五件套✓ |
| BV1n7gp6xEMV | Art职业篮球 | 不知道从哪里开始练控球？这里分享一个【9分钟基础控球训练】不 | 82 | 576.3s | 108MB | 五件套✓ |
| BV1nEkMBhEsc | 安徒生织梦 | 【录像分析】你看篮球的方式，真的对吗？ | 96 | 741.5s | 82MB | 五件套✓ |
| BV1wcEm6XEoC | 安徒生织梦 | 针对 1-3-1 区域联防的得分战术与打法 | 94 | 541.2s | 172MB | 五件套✓ |

## 3. AutoDL 拉取方式(脚本已部署服务器)

```bash
# 凭据已在服务器 /root/autodl-tmp/nba_dl/oss_env.local (桶 nba-aws@北京)
PY=/root/autodl-tmp/nba_dl/venv/bin/python
$PY /root/autodl-tmp/nba_dl/pull_bili_oss.py --list                 # 列已有视频
$PY /root/autodl-tmp/nba_dl/pull_bili_oss.py --pull <bvid>          # 拉单视频五件套
$PY /root/autodl-tmp/nba_dl/pull_bili_oss.py --pull-audio <bvid>    # 只拉 音频+文本+帧索引(轻量对齐)
$PY /root/autodl-tmp/nba_dl/pull_bili_oss.py --pull-all --audio-only --limit 20
$PY /root/autodl-tmp/nba_dl/pull_bili_oss.py --sync-docs            # 拉全部逐字稿+索引(不拉大件)
```
落盘位置: `/root/autodl-tmp/nba_dl/bili_up/oss/<bvid>/`(隔离区, 不碰 venv_omni/训练)。
脚本支持重复执行(已存在且同体积跳过), 流水线增量后重跑即补差量。

## 4. 原生 oss2 等价写法(供自定义)

```python
import oss2, json
env = dict(l.split('=',1) for l in open('/root/autodl-tmp/nba_dl/oss_env.local') if '=' in l)
b = oss2.Bucket(oss2.Auth(env['OSS_AK'].strip(), env['OSS_SK'].strip()),
                env['OSS_ENDPOINT'].strip(), env['OSS_BUCKET'].strip())
for o in oss2.ObjectIterator(b, prefix='kb/bili_tactics/'):
    print(o.key, o.size)  # 或 b.get_object_to_file(o.key, local)
```

## 5. kb/ 下其他相关视频内容
- `kb/gameday_1010/` 3 个对象 / 3514 MB  例: `kb/gameday_1010/houdal_20260104_cctv_full_1080p.mp4`
- `kb/tactics_yt/` 5 个对象 / 260 MB  例: `kb/tactics_yt/LrkwtRoZccg/audio16k.wav`

## 6. 台账与断点

- 本地/仓库: `processed/bili_tactics/bili_manifest.jsonl`(一行一视频, align_status=pass 才算三验过)
- 语义抽查: `processed/bili_catalog/spotcheck_up_<mid>.md`(人工核对帧↔逐字稿)
- 全量 100 视频清单: `processed/bili_catalog/up_<mid>.json` + `UP_HARVEST_CATALOG.md`