# viz_pack — 可视化包构建器

真实比赛产物 → **可交付可视化包**:视频叠加器图层序列 + 前端数据包/查看器 + 双出口字幕 + 全量溯源清单。

定位:T5 遗留收口("Renderer 不重算事实")的第一刀——渲染执行器只消费
**WorldState**(唯一 writer 产物)或 **VisualSpec**(`renderer_contract.sole_input`),
零原始观测直读(不碰 no_bypass 红线)。

## 用法(仓库根)

```bash
# ① 事实包:run 目录 → 可视化包(整窗)
python -m viz_pack facts --run-dir artifacts/runs/<id>

# ② Hero 包:visual_spec.json → 23s 呈现包(V8 门禁 fail-close)
python -m viz_pack hero --visual-spec artifacts/gold/.../visual_spec.json [--final]

# ③ 自检预览:图层合成回真实帧(cv2,无声;正式合成用包内 ffmpeg 配方)
python -m viz_pack compose --pack artifacts/vizpacks/<id> --video <源视频.mp4>

# ④ 校验(全量 sha256 重算)
python -m viz_pack validate --pack artifacts/vizpacks/<id>
```

## 端到端自检(无需 GPU/权重)

```bash
# 真实转播视频 + 人工小金标夹具(ADR-0002 模式,REHEARSAL 如实登记)
python tools/make_vizpack_e2e_fixture.py --video <真实比赛.mp4> [--t0 637.0 --t1 639.0]
python -m viz_pack facts  --run-dir artifacts/vizpacks_e2e/run_ft_fixture
python -m viz_pack compose --pack artifacts/vizpacks/run_ft_fixture \
  --video <真实比赛.mp4>
```

## 包结构

```
artifacts/vizpacks/<run_id>/
├── manifest.json          # 输入/输出 sha256 + 门禁状态 + 契约不变量自检(确定性字节)
├── overlay/               # 交给视频叠加器
│   ├── f%05d.png          #   逐状态 RGBA 透明图层(脚点标记/尾迹/事件环/走廊/时间带/字幕/尾卡)
│   ├── playlist.ffconcat  #   ffconcat 播放表(源时间驻留)
│   ├── index.csv          #   seq, state_id, source_t_s, duration_s, file
│   └── filter_graph.txt   #   ffmpeg 合成配方(OBS/Resolve 亦可直接载入)
├── web/                   # 交给前端
│   ├── index.html         #   零依赖查看器(真实帧底图+图层渲染+时间轴,数据内嵌,file:// 可开)
│   ├── data.json          #   结构化数据包(同 schema,程序消费)
│   └── kf/*.jpg           #   真实比赛帧关键帧(展示底图)
└── captions/              # narration_guarded 存在时:SRT + WebVTT 双出口
```

## 纪律映射(契约不变量,tests/test_vizpack.py 逐条锁定)

| 不变量 | 实现 |
|---|---|
| I-1 球英尺坐标禁映射像素 | 事实模式图层无球几何;前端球点仅迷你球场(同单位英尺) |
| I-2 null 不猜 | 球权高亮仅 `possession_state="controlled"`(v1 布尔/球员级退化链);unknown/loose/not_visible 一律不画 |
| I-3 stale 不展示 | 行 stale 真值整行丢弃;单状态驻留 >2s 截断(manifest 计数) |
| I-4 段隔离 | 尾迹按 `state_ref.seg_id`(v1 跳变检测)分段,不跨段连线 |
| I-5 徽标不可混淆 | O/D/S/F 形状+颜色双编码;REHEARSAL 常驻横幅烧入每张图层与 viewer |
| V8 门控 | 字幕 ≤2 行、同屏类别 ≤4、无概率数字;hero 模式 v8≠PASS → manifest overall=FAIL → viewer fail-close |
| 撤回/隐藏 | claims 图在场时,非 active 或 display_policy=hide 的 claim 图层整层剔除并计数 |
| 确定性 | manifest/plan 输出逐字节确定(无墙钟时间戳),tests 锁定 |

## 已验证(2026-10-09,本机)

- 单测 20/20 全绿(`pytest tests/test_vizpack.py -q`);no-bypass 守卫 PASS(新包零原始产物直读)。
- 真实帧 E2E:CCTV 火箭vs勇士(2026-04-06)637–639s 罚球场景,人工小金标 9 人 →
  唯一 writer 产 worldstate → viz_pack facts → compose 合成回真实帧(位置逐人核对)+ 浏览器 viewer 截图核验。
- Hero E2E:最小 spec(走廊/时间带/双行字幕/尾卡)→ V8 PASS → validate PASS。
