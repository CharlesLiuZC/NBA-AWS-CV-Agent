# -*- coding: utf-8 -*-
"""viz_pack 前端层 — 渲染计划 → web/data.json + 零依赖 viewer(index.html)。

viewer 特性:
  · 真实比赛帧为底(kf/ 关键帧,由 compose/构建阶段自源视频抽取;缺省退化网格底);
  · fail-close:manifest.gates.overall=FAIL → 整页 NOT_AVAILABLE,不渲染任何几何;
  · I-5:REHEARSAL 常驻横幅;O/D/S/F 徽标颜色形状双编码图例;
  · 零外部依赖(无 CDN/无构建),数据内嵌,file:// 直接打开。
"""
from __future__ import annotations

import json
from pathlib import Path

from . import SCHEMA


def build_data(plan: dict, *, mode: str, identity: dict, gates: dict,
               size: list[int] | None, fps: float, keyframes: bool,
               claims_gate: dict, provenance: list[dict]) -> dict:
    frames = []
    for i, st in enumerate(plan["states"]):
        frames.append({
            "i": i,
            "state_id": st["state_id"],
            "t": st.get("source_t"),
            "frame_index": st.get("frame_index"),
            "duration_s": st.get("duration_s"),
            "kf": f"kf/kf_{i:04d}.jpg" if keyframes else None,
            "layers": st["layers"],
        })
    return {
        "schema": SCHEMA,
        "mode": mode,
        "identity": identity,
        "size": size,
        "fps": fps,
        "gates": gates,
        "claims_gate": claims_gate,
        "provenance": provenance,
        "badge_legend": {"O": "观测", "D": "派生", "S": "情景", "F": "官方"},
        "frames": frames,
    }


_HTML = """<!doctype html>
<html lang="zh"><head><meta charset="utf-8">
<title>__TITLE__ · viz_pack viewer</title>
<style>
:root{--bg:#0b0e14;--panel:#121722;--line:#232b3d;--fg:#e8ecf4;--sub:#8b96ab;
--o:#2ecc71;--d:#3498db;--s:#e67e22;--f:#9b59b6;--gold:#ffd54a;--red:#f87171}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
font:14px/1.5 "Microsoft YaHei",system-ui,sans-serif}
header{padding:10px 16px;border-bottom:1px solid var(--line);display:flex;gap:14px;align-items:center}
header h1{font-size:15px;margin:0;color:var(--sub);font-weight:600}
.badge{font-size:11px;padding:2px 8px;border-radius:10px;border:1px solid var(--line)}
.rehearsal{background:#f0be14;color:#282000;font-weight:700}
.final{background:#1d4d2b;color:#b6f0c5}
.na{color:var(--red);font-weight:700}
main{display:grid;grid-template-columns:1fr 320px;height:calc(100vh - 46px)}
#stage{position:relative;background:#000;display:flex;align-items:center;justify-content:center}
canvas{max-width:100%;max-height:100%}
#rail{border-left:1px solid var(--line);overflow-y:auto;padding:12px}
section{margin-bottom:16px}h2{font-size:12px;color:var(--sub);margin:0 0 6px}
.ev{border-left:3px solid var(--gold);padding:4px 8px;margin:4px 0;background:var(--panel);
border-radius:4px;font-size:12.5px}
.meta{font-size:11.5px;color:var(--sub);word-break:break-all}
.mono{font-family:Consolas,monospace}
#bar{position:absolute;left:0;right:0;bottom:0;background:rgba(10,12,18,.92);
padding:8px 14px;display:flex;gap:10px;align-items:center}
button{background:var(--panel);color:var(--fg);border:1px solid var(--line);
border-radius:6px;padding:4px 14px;cursor:pointer}
input[type=range]{flex:1}
#fail{position:absolute;inset:0;display:none;align-items:center;justify-content:center;
flex-direction:column;gap:10px;background:var(--bg);text-align:center;padding:30px}
.lg{display:inline-flex;align-items:center;gap:5px;margin-right:10px;font-size:12px;color:var(--sub)}
.dot{width:10px;height:10px;display:inline-block}
</style></head><body>
<header><h1>__TITLE__</h1><span id="runBadge" class="badge"></span>
<span id="gateBadge" class="badge"></span>
<span class="lg"><i class="dot" style="background:var(--o);border-radius:50%"></i>O 观测</span>
<span class="lg"><i class="dot" style="background:var(--d)"></i>D 派生</span>
<span class="lg"><i class="dot" style="background:var(--s);clip-path:polygon(50% 0,100% 100%,0 100%)"></i>S 情景</span>
<span class="lg"><i class="dot" style="background:var(--f);clip-path:polygon(50% 0,100% 50%,50% 100%,0 50%)"></i>F 官方</span>
</header>
<main><div id="stage"><canvas id="cv" width="__W__" height="__H__"></canvas>
<div id="fail"><div class="na" style="font-size:20px">NOT_AVAILABLE</div>
<div class="meta" id="failMsg"></div>
<div class="meta">按数据纪律 fail-close:门禁未过不渲染任何几何,不回放历史版本。</div></div>
<div id="bar"><button id="play">▶</button><input id="seek" type="range" min="0" value="0" step="1">
<span id="clock" class="mono meta"></span></div></div>
<div id="rail">
<section><h2>运行信息</h2><div class="meta" id="runInfo"></div></section>
<section><h2>门禁与溯源</h2><div class="meta" id="gateInfo"></div></section>
<section><h2>本帧图层</h2><div id="layers" class="meta"></div></section>
<section><h2>图例</h2><div class="meta">金环=持球人(I-2 四态 controlled 才显示)· 金框=事件 ·
金色线=跑位尾迹 · 橙色带=走廊/时间带(情景 S,不画先后结论) · 球点仅在迷你球场(英尺)显示,不做像素映射(I-1)</div></section>
</div></main>
<script id="pack-data" type="application/json">__DATA__</script>
<script>
const D = JSON.parse(document.getElementById('pack-data').textContent);
const $ = id => document.getElementById(id);
const OVERALL = (D.gates && D.gates.overall) || 'UNKNOWN';
const cv = $('cv'), ctx = cv.getContext('2d');
$('runBadge').textContent = (D.identity && D.identity.run_badge) || 'UNKNOWN';
$('runBadge').className = 'badge ' + ((D.identity&&D.identity.run_badge)==='FINAL_ACCEPTANCE'?'final':'rehearsal');
$('gateBadge').textContent = 'gates.overall=' + OVERALL;
$('runInfo').innerHTML = Object.entries(D.identity||{}).map(([k,v])=>k+'=<span class="mono">'+v+'</span>').join('<br>');
$('gateInfo').innerHTML = 'v8='+(D.gates&&D.gates.v8)+'<br>claims=' + JSON.stringify(D.claims_gate||{}) +
 '<br>' + (D.provenance||[]).map(p=>p.name+' <span class="mono">'+String(p.sha256||'').slice(0,12)+'…</span>').join('<br>');
if (OVERALL === 'FAIL') { $('fail').style.display='flex';
  $('failMsg').textContent = 'v8/claims 门禁未通过(' + OVERALL + '),按契约不变量 I-3/I-5 不展示。'; }
const TEAMC = {HOU:'#ce1141', DAL:'#00538c', REF:'#5a5a5a', unknown:'#c8c8c8'};
const PAL = ['#ce1141','#00538c','#3caafa','#fac83c','#9678f0','#78dc78','#c878c8','#1ec8b4'];
const BTC = {O:'var(--o)',D:'var(--d)',S:'var(--s)',F:'var(--f)'};
function teamColor(t,pid){ if(t&&TEAMC[t]&&t!=='unknown')return TEAMC[t];
  const n=parseInt(String(pid).split('_').pop())||0;return PAL[n%PAL.length]; }
const imgs = {};
function keyframe(i,cb){ const f=D.frames[i]; if(!f||!f.kf)return cb(null);
  if(imgs[f.kf]!==undefined)return cb(imgs[f.kf]);
  const im=new Image(); im.onload=()=>{imgs[f.kf]=im;cb(im);};
  im.onerror=()=>{imgs[f.kf]=null;cb(null);}; im.src=f.kf; }
function draw(i){ const f=D.frames[i];
  ctx.fillStyle='#000';ctx.fillRect(0,0,cv.width,cv.height);
  keyframe(i,im=>{ if(im)ctx.drawImage(im,0,0,cv.width,cv.height);
    for(const l of (f.layers||[])){
      if(l.kind==='tail'){ const pts=l.points_px||[]; if(pts.length<2)continue;
        ctx.strokeStyle='rgba(30,215,255,.9)';ctx.lineWidth=3;ctx.beginPath();
        pts.forEach((p,k)=>k?ctx.lineTo(p[0],p[1]):ctx.moveTo(p[0],p[1]));ctx.stroke(); }
      else if(l.kind==='corridor'){ const pts=l.points_px||[]; if(pts.length<2)continue;
        ctx.strokeStyle='rgba(230,126,34,.85)';ctx.lineWidth=4;ctx.beginPath();
        pts.forEach((p,k)=>k?ctx.lineTo(p[0],p[1]):ctx.moveTo(p[0],p[1]));ctx.stroke();
        ctx.fillStyle='rgba(230,126,34,1)';
        pts.forEach(p=>{ctx.beginPath();ctx.arc(p[0],p[1],4,0,7);ctx.fill();}); }
      else if(l.kind==='marker'){ const [x,y]=l.xy;
        ctx.strokeStyle=teamColor(l.team,l.pid);ctx.lineWidth=4;
        ctx.beginPath();ctx.arc(x,y,8,0,7);ctx.stroke();
        if(l.possessor_ring){ctx.strokeStyle='rgba(255,213,74,1)';ctx.lineWidth=3;
          ctx.beginPath();ctx.arc(x,y,16,0,7);ctx.stroke();}
        ctx.fillStyle='#e8ecf4';ctx.font='12px sans-serif';
        ctx.fillText(l.label||'',x+12,y-12); }
      else if(l.kind==='event'){ const [x,y]=l.xy;
        ctx.strokeStyle='rgba(30,215,255,1)';ctx.lineWidth=4;
        ctx.beginPath();ctx.arc(x,y,12,0,7);ctx.stroke(); }
      else if(l.kind==='time_band'){ const r=l.range_s||[0,0];
        const x0=cv.width*.28,x1=cv.width*.72,y=cv.height-150;
        const tx=v=>x0+(x1-x0)*(v+2)/4;
        ctx.fillStyle='rgba(60,60,60,.8)';ctx.fillRect(x0-2,y-8,x1-x0+4,16);
        const a=tx(r[0]),b=tx(r[1]);ctx.fillStyle='rgba(230,126,34,.9)';
        ctx.fillRect(Math.min(a,b),y-8,Math.abs(b-a),16);
        ctx.strokeStyle='rgba(245,245,245,.9)';ctx.beginPath();
        ctx.moveTo(tx(0),y-16);ctx.lineTo(tx(0),y+16);ctx.stroke(); }
      else if(l.kind==='caption'){ ctx.font='15px "Microsoft YaHei",sans-serif';
        const w=ctx.measureText(l.text).width+20, y=cv.height-100-((l.line||1)-1)*48;
        ctx.fillStyle='rgba(10,10,10,.85)';ctx.fillRect(24,y-6,w,38);
        ctx.fillStyle=l.tone==='gold'?'#ffd54a':'#f5f5f5';ctx.fillText(l.text,34,y+18); }
      else if(l.kind==='end_card'){ ctx.fillStyle='rgba(8,10,18,.95)';
        ctx.fillRect(0,0,cv.width,cv.height);
        ctx.fillStyle='#e8ecf4';ctx.font='bold 30px "Microsoft YaHei",sans-serif';
        ctx.textAlign='center';ctx.fillText(l.product_line||'',cv.width/2,cv.height*.4);
        ctx.textAlign='left'; } }
    $('clock').textContent = 't='+(f.t??'—')+'s  frame='+(f.frame_index??'—')
      +'  '+(f.state_id||'');
    $('layers').innerHTML = ((f.layers||[]).length? f.layers.map(l=>
      '<div class="ev"><span class="dot" style="background:'+(BTC[l.badge]||'#888')+
      ';margin-right:6px"></span><span class="mono">'+l.kind+'</span> '+
      (l.text||l.label||l.band_kind||l.pid||'')+(l.claim_id?' <span class="mono">('+l.claim_id+')</span>':'')+
      '</div>').join('') : '本帧无图层'); });
}
const seek=$('seek'); seek.max=D.frames.length-1; let cur=0, timer=null;
function show(i){ cur=Math.max(0,Math.min(i,D.frames.length-1)); seek.value=cur; draw(cur); }
seek.oninput=()=>{stop();show(+seek.value);};
function play(){ if(timer)return; $('play').textContent='⏸';
  timer=setInterval(()=>{ if(cur>=D.frames.length-1){stop();return;} show(cur+1); },400); }
function stop(){ if(timer){clearInterval(timer);timer=null;$('play').textContent='▶';} }
$('play').onclick=()=>timer?stop():play();
window.__pack=D; window.__show=show; show(0);
</script></body></html>"""


def write_frontend(data: dict, pack_dir: Path, title: str) -> Path:
    web = Path(pack_dir) / "web"
    web.mkdir(parents=True, exist_ok=True)
    (web / "data.json").write_bytes(
        (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    w = (data.get("size") or [1280, 720])[0]
    h = (data.get("size") or [1280, 720])[1]
    html = (_HTML.replace("__TITLE__", title)
            .replace("__DATA__", json.dumps(data, ensure_ascii=False, sort_keys=True))
            .replace("__W__", str(w)).replace("__H__", str(h)))
    out = web / "index.html"
    out.write_text(html, encoding="utf-8")
    return out
