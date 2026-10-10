# BC12 数据总线 · 前端接入指南

> 操作台（`aws/web/app.html`）六个模块的全部数据入口。**灌数据即生效，不改任何渲染代码。**
> 维护：TEAM 41 · 段闪烁（前端）/ 全队（数据上游）

## 0. 30 秒上手

打开操作台 → 浏览器控制台（F12）：

```js
BC12.help()          // 列出全部接口
BC12.state           // 查看总线当前状态（哪个模块还是 null=演示数据）
BC12.setTracks([{team:'hou',x:.5,y:.6,number:11}])   // 例：换掉 2D 板演示跑位
```

数据落地位（构建/部署时把产物放到这里，页面启动自动加载）：

| 文件 | 加载方式 | 上游产物 |
|---|---|---|
| `aws/web/data/vizpack.json` | 启动自动 `BC12.loadVizpack()` | `python -m viz_pack facts/hero` → `web/data.json` 原样改名 |
| `aws/web/data/hero_manifest.json` | 启动自动 fetch | blender `asset_manifest.v2`（已入库 ✓） |
| `aws/web/data/durant_timeline.json` | 启动自动 fetch | durant 播放器 `timeline.template.json`（已入库 ✓） |
| `published/current.json` | 启动自动读 RunBundle 指针 | `publish/pointer.py` 发布链（云端） |

---

## 1. 赛事视频主视觉

无需接口：默认循环播放 `assets/demo_dense_labels.mp4`（官方成片，muted autoplay+loop）。
替换成片：改 `<source id="vsrc">`，或运行时：

```js
document.getElementById('vsrc').src = '新成片.mp4';
document.getElementById('player').load();
```

## 2. 2D 球员跑位图 — `BC12.setTracks(players)`

```js
BC12.setTracks([
  {team:'hou', x:.50, y:.62, number:'13', label:'Sengun'},
  {team:'dal', x:.60, y:.50, number:'21'},
  // ... x∈0..1 左→右，y∈0..1 近端→篮筐（半场归一化，tactical_board 同源坐标）
]);
```

- 每帧调用即实时跑位（配合 rAF/定时器灌入时序数据）
- ⚠️ 纪律 I-1：**视频像素坐标禁止直接映射本板**——像素空间请走 `ingestVizpack`（仅图层对比）或先转球场归一化坐标

## 3. 3D 英雄时刻 — `BC12.setHero3d({poster, manifest, glb, timeline})`

```js
BC12.setHero3d({
  poster: 'media/hero3d_poster.jpg',
  manifest: { asset_id:'courtside_foundation_v2', revision:'v2',
              frame:'gltf_y_up', court:'15.24m × 28.65m' },   // asset_manifest.v2 关键字段
  glb: 'assets/courtside_foundation.glb',                     // 可选：接入 Three.js 播放器
  timeline: { /* durant_timeline.v1 整包（schema 见 data/durant_timeline.json） */ },
});
```

真实资产位：`data/hero_manifest.json`（已入库，启动自动加载显示真实元数据）；
15 段动作 clip 与场馆 GLB 在 `NBA-WebGL-Complete` 交付包，Three.js 播放器代码在 `tools/hero_scene/`。

## 4. 胜率心电图 — `BC12.setWinProb(curve)`

```js
BC12.setWinProb([[0,.50],[.08,.54],[.16,.45], /* [t(0..1), v(0..1)] */ [1,.62]]);
```

- 播放头自动与主视频 `currentTime/duration` 同步；实时百分比大数字自动更新
- 上游：RunBundle `window_race.json`（T3 包络，发布后自动转时间轴）或胜率推演服务

## 5. 意图箭头（三层） — `BC12.setIntent({fact, intent, react})`

```js
BC12.setIntent({
  fact:   [[.42,.62,.50,.55]],        // 事实层：实际路线（白实线）
  intent: [[.42,.60,.24,.32]],        // 意图层：计划路线（橙虚线，流动动画）
  react:  [[.60,.50,.47,.56]],        // 防守层：应变反应（红实线）
});
```

坐标为半场归一化 `[x0,y0,x1,y1]`。上游：`world_model/space_control` + BasketJEV 决策前缀。

## 6. 图层对比 — `BC12.setCmpLabels(labels)` / `BC12.ingestVizpack(data)`

```js
// 手动：与源视频同空间的归一化标注（拉杆右移浮现）
BC12.setCmpLabels([{label:'Sengun', x:.42, y:.60, color:'#ff6b1a'}, /*...*/]);

// 推荐：viz_pack 产物直通（自动 fail-close + 时间轴 + 标注）
BC12.loadVizpack('data/vizpack.json');       // 或任意 URL
BC12.ingestVizpack(dataJson);                // 已持有的 data.json 对象
```

`ingestVizpack` 行为（对齐 `viz_pack/frontend.py build_data` schema）：
- `gates.overall==='FAIL'` → **fail-close**：整包拒绝，不挑着渲染（纪律红线）
- `marker` 层 → 图层对比标注（源视频像素坐标 ÷ `size`，同空间合法）
- `caption` 层 → 事件时间轴条目
- `tail`/`event` 层保留在 `state.vizpack`，后续按需扩展

## 7. 事件时间轴 / 解说弹幕 / 档案层

```js
BC12.setTimeline([{t:6.2, ic:'●', label:'HOU 7号 三分命中', k:'3PT'}]);
BC12.setCommentary(heroDemoOutputJson);   // commentator/hero 输出直通：
// stages[].lines[{t,text,discourse:'O'|'D'|'S'|'F',claim_ref}] → 弹幕自动带话语来源标签
BC12.setOfficial(digest);                 // official_digest(name) 返回直通（O 层赛季口径）
```

---

## 纪律（全部由总线强制或如实标注）

1. **fail-close**：vizpack `gates FAIL` → 整包拒绝渲染
2. **I-1**：视频像素坐标不进 2D 板（只允许进同空间的图层对比）
3. **O/D/S/F**：解说线的话语来源标签直通展示，不混淆档案层与实测层
4. **演示数据如实标注**：所有内置演示在页头有「本地演示」徽章；真实数据灌入后自动覆盖

## 验证清单

- [ ] 控制台无红错（`window.__errs` 为空）
- [ ] `BC12.state` 中目标模块显示 `SET`
- [ ] 数据刷新后对应瓦片肉眼可见变化
