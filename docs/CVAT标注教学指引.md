<!DOCTYPE html>
<!-- v5: 以中文界面 CVAT 为主线的零基础教学版。生成后需注入图片 base64（脚本尾部）。 -->
<html lang="zh">
<head>
<meta charset="UTF-8">
<title>NBA 标注教学手册 v5 · 中文界面版</title>
<style>
  body{font-family:"Microsoft YaHei",system-ui,sans-serif;max-width:980px;margin:0 auto;padding:24px;color:#1a2233;line-height:1.85;background:#f7f8fb}
  h1{background:linear-gradient(90deg,#17408b,#c8102e);-webkit-background-clip:text;background-clip:text;color:transparent;font-size:26px}
  h2{border-left:6px solid #17408b;padding-left:10px;font-size:20px;margin-top:36px}
  h2.fast{border-color:#c8102e} h2.cvat{border-color:#17408b} h2.t3{border-color:#2e7d32}
  h3{font-size:17px;margin-top:24px;color:#17408b;background:#eef1f7;padding:6px 10px;border-radius:6px}
  img{width:100%;border:1px solid #ccd3e0;border-radius:8px;box-shadow:0 2px 8px rgba(20,30,60,.08);margin:6px 0}
  .cap{font-size:13px;color:#5a6478;margin-top:-2px;margin-bottom:14px}
  kbd{background:#22283a;color:#fff;border-radius:4px;padding:1px 7px;font-size:13px;margin:0 2px}
  .step{background:#fff;border:1px solid #e2e6ef;border-radius:10px;padding:14px 18px;margin:12px 0}
  .step b.n{display:inline-block;background:#17408b;color:#fff;border-radius:50%;width:22px;height:22px;text-align:center;line-height:22px;margin-right:8px;font-size:13px}
  .fast .step b.n{background:#c8102e}
  table{border-collapse:collapse;width:100%;background:#fff;font-size:14px}
  th,td{border:1px solid #d8dee9;padding:7px 10px;text-align:left}
  th{background:#eef1f7}
  .tip{background:#fff8e1;border-left:4px solid #f0a020;padding:8px 12px;border-radius:6px;font-size:14px}
  .warn{background:#fde8e8;border-left:4px solid #c8102e;padding:8px 12px;border-radius:6px;font-size:14px}
  .ui{color:#17408b;font-weight:bold;background:#e3e9f5;padding:0 6px;border-radius:4px}
  .tag{display:inline-block;background:#17408b;color:#fff;font-size:12px;border-radius:10px;padding:1px 10px;margin-right:6px}
  .tag.r{background:#c8102e}
</style>
</head>
<body>
<h1>NBA 标注教学手册 v5 · 中文界面版</h1>
<p><span class="tag r">v5</span>CVAT 界面已全中文（保存/菜单/全屏…）、骨骼点全中文（鼻/左眼/左踝…）。本手册按<b>真实界面上的中文按钮</b>一步步教，照着点就能标。零基础先读 §1（5 分钟），再按分工进 §3 或 §4。</p>

<h2>1. 开工前的三件事（所有人）</h2>

<h3>1.1 登录（点链接直接进，免输密码）</h3>
<div class="step"><b class="n">1</b>点你的专属链接（找管理员拿，形如 <b>https://buge.charlesliuzc.cloud/annot/cvlogin?u=annotator01</b>）→ <b>自动登录并直接进入作业列表</b>，全程无需输密码。</div>
<div class="step"><b class="n">2</b>若手动打开 8443 首页出现登录框，回到上面的专属链接点一次即可（会话两周内有效）。</div>
<div class="step"><b class="n">2</b>登录后点顶部 <span class="ui">作业</span>（Jobs）——<b>你的活全在这里</b>；「任务」页看不到东西是正常的（那是管理员视角）。</div>

<h3>1.2 进入作业并等画面出来</h3>
<div class="step"><b class="n">3</b>作业列表里点你的作业编号（如 <b>48</b>）→ 进入标注界面。<b>首次打开等 15~30 秒</b>画面才出现（服务器在准备图片），之后该作业秒开。</div>

<h3>1.3 必会的六个界面元素（对照下图认一遍）</h3>
<img src="__IMG18__">
<div class="cap">▲ 中文标注界面：顶部=保存/撤销/重做/菜单/全屏；左侧=工具栏；中间=画面；右侧=对象列表与外观；底部=帧步进条</div>
<table>
<tr><th>想做什么</th><th>操作</th></tr>
<tr><td>放大画面精确点</td><td><b>按住 <kbd>Ctrl</kbd> + 滚轮</b>（放大缩小），按住右键拖动 = 平移画面</td></tr>
<tr><td>翻页</td><td><kbd>→</kbd> / <kbd>←</kbd>，或底部帧条点击</td></tr>
<tr><td>保存</td><td><kbd>Ctrl</kbd>+<kbd>S</kbd>（每 10 帧一次！）或点 <span class="ui">保存</span></td></tr>
<tr><td>做错了</td><td><kbd>Ctrl</kbd>+<kbd>Z</kbd> 撤销（可连按多步）</td></tr>
<tr><td>点错了模式</td><td><kbd>Esc</kbd> 退出当前模式</td></tr>
<tr><td>全部标完</td><td><span class="ui">菜单</span> → <span class="ui">完成此作业</span>（Finish the job）</td></tr>
</table>

<h2>2. 通用操作细节（放大与骨骼中文名）</h2>
<div class="step"><b class="n">缩放三招</b>① <kbd>Ctrl</kbd>+滚轮 以鼠标为中心放大（最大能看清单个像素）；② 右键拖拽平移；③ 底部帧条上方有「适合画面」按钮一键复位。</div>
<div class="step"><b class="n">骨骼点全中文</b>：鼠标靠近骨骼点，弹出的提示就是中文名（<b>鼻 / 左眼 / 右眼 / 左耳 / 右耳 / 左肩 / 右肩 / 左肘 / 右肘 / 左腕 / 右腕 / 左髋 / 右髋 / 左膝 / 右膝 / 左踝 / 右踝</b>）。检查骨骼时按这个顺序从下往上：<b>踝 → 膝 → 髋 → 腕 → 肘 → 肩 → 眼 → 耳</b>。</div>

<h2>3. 模块 A：球员骨骼标注（CVAT 任务 8，17 点骨架）</h2>
<p>每个球员是一个「骨架」对象：一个父框 + 17 个中文命名的骨骼点。你要做的是<b>检查预标注、拖正歪点、删除观众</b>。</p>

<h3>3.1 怎么拖正一个点（最高频操作）</h3>
<div class="step"><b class="n">1</b>单击画面里的骨架 → 骨骼点全部显示。</div>
<div class="step"><b class="n">2</b><b>按住 <kbd>Ctrl</kbd>+滚轮放大</b>到要修的点附近（比如左踝）。</div>
<div class="step"><b class="n">3</b><b>鼠标点住那个点直接拖</b>到正确位置（点会吸附到人物身上）。弹出的提示显示中文名，确认拖对了没。</div>
<div class="step"><b class="n">4</b>合格标准：点位贴着对应身体部位、<b>偏差不超过一个头宽</b>即可，不抠像素。</div>

<h3>3.2 怎么删观众/裁判</h3>
<div class="step"><b class="n">1</b>单击该骨架的父框（把整个人框起来的那个框）→ 按 <kbd>Delete</kbd>（或右侧对象列表里右键 → 删除）。</div>
<div class="step"><b class="n">2</b>判断标准：<b>站在球场界内打球的是球员要保留；边线外的观众、场内的裁判（灰色衣服）一律删除</b>。</div>

<h3>3.3 新建一个骨架（漏检的球员）</h3>
<div class="step"><b class="n">1</b>左侧工具栏点 <span class="ui">图形</span>（Shapes）→ 展开「骨架」（Skeleton）→ 点 <span class="ui">新建骨架</span>。</div>
<img src="__IMG20__">
<div class="cap">▲ 左侧绘制工具栏：选「骨架」后开始画</div>
<div class="step"><b class="n">2</b>在球员身上<b>按住左键拖一个框</b>（框住全身）→ 松手 → 系统自动生成 17 个中文骨骼点。</div>
<div class="step"><b class="n">3</b>按 3.1 的方法把明显不对的点拖正（通常肩/髋/踝三个点对了，其他点跟着骨架结构就基本正确）。</div>

<h3>3.4 一帧做完后</h3>
<div class="step"><kbd>Ctrl</kbd>+<kbd>S</kbd> → <kbd>→</kbd> 下一帧。每个作业 17-20 帧，做完 <span class="ui">菜单</span> → <span class="ui">完成此作业</span>。</div>
<img src="__IMG04__">
<div class="cap">▲ 快捷键速查面板（F1 随时打开）</div>

<h2>4. ⭐模块 B：球场边界标注（CVAT 任务 9——<b>当前全队唯一 CVAT 任务</b>，绿色四边形）</h2>

<div class="tip">📌 <b>2026-10-04 裁定</b>：CVAT 只做本任务（骨骼/投篮卡/48 点锚点已暂停）。每一帧<b>已预放一个绿色四边形</b>，你只需把它拖到贴住球场边线。边界质量达标 → YOLO 进场识别场内球员。</div>
<p><b>这不是从零画，是拖正预放好的绿框</b>——每帧 10 秒左右的活。</p>
<div class="step"><b class="n">1</b>打开作业 → 每帧画面上都有一个<b>绿色半透明四边形</b>罩着球场，四个角各有一个圆点手柄。</div>
<div class="step"><b class="n">2</b>绿框<b>已经贴合</b>球场边线 → 什么都不用动，直接 <kbd>→</kbd> 下一帧。</div>
<div class="step"><b class="n">3</b>绿框<b>不贴合</b>（预放的框是默认位置或自动算的，常见偏移）→ <b>鼠标拖住四个角的圆点</b>，让四条边分别贴住球场的两条边线和两条底线。<kbd>Ctrl</kbd>+滚轮放大后再拖更准。</div>
<div class="step"><b class="n">4</b>摄像机切换镜头后绿框会明显跑偏——<b>每帧都要看一眼再翻页</b>，别连按 → 糊弄过去。</div>
<div class="step"><b class="n">5</b><kbd>Ctrl</kbd>+<kbd>S</kbd> 保存（每 10 帧一次！）→ <kbd>→</kbd> 下一帧。做完 <span class="ui">菜单</span> → <span class="ui">完成此作业</span>。</div>
<div class="warn">⚠ 特写/回放/暂停画面（整帧看不到球场）→ 绿框保持不动直接过，<b>不要硬拖到人脸上</b>。</div>
<div class="warn">⚠ 判断标准就一条：<b>四条边贴住球场边线</b>（左右两条边线 + 上下两条底线）。贴线优先，面积大小无所谓。</div>
<div class="tip">🟢 <b>绿框角点可能在画面之外</b>（灰色工作区里）——这是正常的！主镜头往往只看到半个球场，远处两个角点按透视计算会落在画面外。<b>调整方法：画面内的角直接拖到白线上；画面外的角要微调时，沿边线方向拖到画面边缘就行</b>（界面会把角点停在画面边缘，只要边与白线方向对齐就算对）。唯一标准：<b>绿框四条边与画面内可见的白线（或其延长线）对齐</b>。</div>
<img src="__IMG07__">
<div class="cap">▲ 球场边界四边形任务：拖绿色四角贴住边线</div>

<h2>5. 模块 C：投篮卡标注（CVAT 任务 3，框+属性）</h2>
<div class="step"><b class="n">1</b>左侧 <span class="ui">图形</span> → 选 <span class="ui">矩形</span> → 按 <kbd>N</kbd> → 在<b>出手球员</b>身上拖一个框。</div>
<div class="step"><b class="n">2</b>右侧属性面板逐项下拉填写：<b>出手方式</b>（跳投/上篮/扣篮/勾手/补篮）、<b>是否命中</b>、<b>防守距离</b>（空位/贴近/封盖）、<b>出手区域</b>（禁区/中距离/三分）。</div>
<div class="warn">⚠ 出手区域看<b>起跳点</b>不是落点：起跳时双脚在三分线外 = 三分。</div>
<img src="__IMG08__">
<div class="cap">▲ 投篮卡任务界面</div>

<h2>6. 快速标注器（另一个平台，同样中文友好）</h2>
<p>量产审阅 7500 帧：https://buge.charlesliuzc.cloud/annot/?batch=b1&amp;token=h_9bQAaXm0k88dOffuzcI6u2px3_q-yx</p>
<table>
<tr><th>模式</th><th>进入</th><th>操作</th></tr>
<tr><td><b>🔍审边界（<b>当前全队唯一优先任务</b>）</b></td><td><kbd>R</kbd></td><td>画面上有一个<b>绿色半透明四边形</b>罩住球场（每一帧都有——没有自动边界的帧会预放一个默认绿框）：<b>拖动绿框四个角的圆点手柄，让四条边贴住球场边线</b>（松手自动保存，边框变青色=已修）。若绿框已贴合无需调整：<kbd>→</kbd>=正确并跳到下一个未审帧 <kbd>F</kbd>=错误；<kbd>[</kbd><kbd>]</kbd>=调步长（默认3≈每秒8帧）。顶部实时显示全局进度（✓/✗/已修）</td></tr>
<tr><td>骨骼修正</td><td>默认</td><td>单击选中 → <kbd>D</kbd> 删整条轨迹（观众）；<kbd>X</kbd> 补人</td></tr>
<tr><td>⚓锚点</td><td><kbd>A</kbd></td><td>对照右上参考图，左键放点、右键跳过</td></tr>
<tr><td>✏战术</td><td><kbd>T</kbd></td><td>拖拽=箭头（传球/跑动/进攻）、Shift+拖拽=色块（阴影/高光）</td></tr>
</table>
<p>通用：<b>滚轮缩放</b> 0.5-8×、<b>Alt+拖拽</b>平移、<kbd>Z</kbd> 复位；<b>悬停骨骼点显示中文名</b>；引力时刻在顶部备注框写一句（模板：【引力】球员(号码) 动作 吸引N人 → 队友获空位 → 结果）。</p>

<h2>7. 常见问题</h2>
<table>
<tr><th>现象</th><th>处理</th></tr>
<tr><td>画面 20 秒还没出来</td><td>首次正常；超 1 分钟 → 刷新重进（已保存内容不丢）</td></tr>
<tr><td>骨骼点弹英文名</td><td>确认在「任务 8（中文元素版）」标注——旧任务已删除</td></tr>
<tr><td>画面太小看不清</td><td>CVAT：<kbd>Ctrl</kbd>+滚轮；快速标注器：直接滚轮</td></tr>
<tr><td>不小心删了骨架</td><td><kbd>Ctrl</kbd>+<kbd>Z</kbd></td></tr>
<tr><td>同一作业两人同时开</td><td>不允许——只做分给自己的作业</td></tr>
</table>
<p style="color:#5a6478;font-size:13px">口诀：<b>作业在「作业」页；Ctrl+滚轮放大；骨骼点全中文；踝膝髋腕肘肩眼耳从下往上查；观众裁判都删掉；每 10 帧 Ctrl+S；做完「菜单→完成此作业」。</b></p>
</body></html>
