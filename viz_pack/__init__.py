# -*- coding: utf-8 -*-
"""viz_pack — 可视化包构建器(L8 渲染执行器 + 交付打包,T5 遗留收口)。

定位(冠军方案 §14.1 T5 / no_bypass KNOWN_GAPS 收口方向):
  唯一输入 = WorldState(worldstate.jsonl,唯一 writer 产物)与/或 VisualSpec
  (visual_spec.json,renderer_contract.sole_input)。零原始观测直读——
  渲染不重算事实,只把已收口的事实按帧变成:
    1) overlay/  逐帧 RGBA 图层序列 + ffconcat 播放表 + ffmpeg 合成配方
       (直接交给视频叠加器/OBS/剪辑软件);
    2) web/      前端数据包 data.json + 零依赖 viewer(index.html,真实帧为底);
    3) captions/ SRT + WebVTT 双出口(narration_guarded 存在时);
    4) manifest.json  全量 sha256 溯源 + 门禁状态 + 契约不变量自检(fail-close)。

用法:
  python -m viz_pack facts --run-dir artifacts/runs/<id> [--out artifacts/vizpacks/<id>]
  python -m viz_pack hero  --visual-spec <visual_spec.json> [--out ...]
  python -m viz_pack compose --pack <pack_dir> --video <src.mp4>   # cv2 自检预览(无声)
  python -m viz_pack validate --pack <pack_dir>

纪律映射(方案 §3.1 契约不变量):
  I-1 球: v1 ball.xy 为英尺球场坐标,本包不做任何像素映射 → 图层无球几何;
       前端只在迷你球场(英尺同单位)显示球点。
  I-2 null 不猜: 球权高亮仅 possession_state="controlled"(v1 possession=True 兼容),
       unknown/loose/not_visible/null 一律不高亮;字段缺失=不画。
  I-3 stale: 行含 stale 真值即整行不进包;展示时间=行自身 source_t(不外推)。
  I-4 seg 隔离: 尾迹按 state_ref.seg_id(v1 退化为 seg 字段/跳变检测)分段,不跨段连线。
  I-5 badge 视觉不可混淆: O/D/S/F 徽标形状+颜色双编码;run.badge=REHEARSAL 时
       图层与 viewer 顶部常驻黄色横幅。
"""
__version__ = "0.1.0"

SCHEMA = "vizpack/v1"
