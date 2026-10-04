# -*- coding: utf-8 -*-
"""快速骨骼标注器 v2：CVAT 同构架构（轨迹/插值式操作 + 服务端推理）。

http://localhost:8127/?batch=b1
v2 变更（用户裁定）：
  · 边界逐帧算（镜头移动适配，pose 数据自带 boundary_src 标注来源）
  · ByteTrack 轨迹 ID：删一个误标 = 删整条轨迹（默认），或仅本帧（勾选切换）
  · X 补人 = 服务端 FTv3 对裁剪区即时推理（同 v1）

云化（X-AnyLabeling-Server 模式，2026-10-03）：
  · 环境变量 ANNOT_AUTH_TOKEN 设置后启用 Bearer 鉴权（公网必须开）
  · 环境变量 OSS_BASE 设置后 /img/ 302 到 OSS 直链（图片流量不过服务器）
  · 部署见 docs/CLOUD_DEPLOY_PLAN.md
"""
import base64
import gzip
import hashlib
import hmac
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse, parse_qs, quote

import cv2
import numpy as np

ROOT = Path(r"D:\Desktop\NBA AWS")
FAST = ROOT / "tools" / "fast_data"
FTV3 = ROOT / "_annot" / "runs" / "pose_finetune" / "weights" / "best.pt"
PORT = 8127
AUTH_TOKEN = os.environ.get("ANNOT_AUTH_TOKEN", "")
FAST = Path(os.environ.get("FAST_DATA", str(FAST)))
FTV3 = Path(os.environ.get("FTV3_WEIGHTS", str(FTV3)))
BASE_PATH = os.environ.get("BASE_PATH", "").rstrip("/")  # 空=本地免鉴权
OSS_BASE = os.environ.get("OSS_BASE", "").rstrip("/")  # 桶域名根，如 https://nba-aws.oss-cn-beijing.aliyuncs.com（不带路径前缀）
OSS_AK = os.environ.get("OSS_AK", "")
OSS_SK = os.environ.get("OSS_SK", "")


def oss_url(key: str, ttl: int = 3600) -> str:
    """私有桶 GET 预签名 URL（OSS V1 签名，纯标准库）。桶名取 OSS_BASE 域名首段。"""
    if not (OSS_BASE and OSS_AK and OSS_SK):
        return f"{OSS_BASE}/{key}"
    exp = int(time.time()) + ttl
    bucket = OSS_BASE.split("//", 1)[1].split(".", 1)[0]
    canonical = f"/{bucket}/{key}"
    sig = base64.b64encode(hmac.new(
        OSS_SK.encode("utf-8"),
        f"GET\n\n\n{exp}\n{canonical}".encode("utf-8"),
        hashlib.sha1).digest()).decode()
    return (f"{OSS_BASE}/{key}?OSSAccessKeyId={quote(OSS_AK, safe='')}"
            f"&Expires={exp}&Signature={quote(sig, safe='')}")

_lock = threading.Lock()
_model = None
_labels_io_lock = threading.Lock()  # labels.json 读写锁（并发保存=读改写竞争，实测两段 JSON 拼接毁损）


def get_model():
    global _model
    if _model is None:
        from ultralytics import YOLO
        _model = YOLO(str(FTV3))
    return _model


def batches():
    return sorted([p.name for p in FAST.iterdir()
                   if p.is_dir() and (p / "manifest.json").exists()])


_pose_cache = {}


def load_pose(batch):
    if batch in _pose_cache:
        return _pose_cache[batch]
    merged = {}
    posedir = FAST / batch / "pose"
    if posedir.exists():
        for p in sorted(posedir.glob("chunk_*.json")):
            merged.update(json.loads(p.read_text(encoding="utf-8")))
    _pose_cache[batch] = merged
    return merged


def load_manifest(batch):
    m = json.loads((FAST / batch / "manifest.json").read_text(encoding="utf-8"))
    qp = FAST / batch / "queue.json"
    if qp.exists():  # 黄金链路置信度队列：低置信/漏检帧优先审（golden_queue.py 生成）
        try:
            order = set(json.loads(qp.read_text(encoding="utf-8"))["frames"])
            m["frames"] = ([f for f in m["frames"] if f["file"] in order]
                           + [f for f in m["frames"] if f["file"] not in order])
            m["queue"] = len(order)
        except Exception:
            pass
    return m


def load_labels(batch):
    f = FAST / batch / "labels.json"
    with _labels_io_lock:
        if not f.exists():
            return {"track_ops": {}, "frames": {}, "anchors": {}}
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            # 并发写半态自愈：取第一段有效 JSON，坏档留证（2026-10-04 实测两段拼接案例）
            try:
                d, _ = json.JSONDecoder().raw_decode(f.read_text(encoding="utf-8"))
                bak = f.with_suffix(".json.bad")
                os.replace(f, bak)
                print(f"[labels] 自愈：毁损档已备份 {bak.name}，取第一段({len(d.get('frames', {}))} 帧)")
            except Exception:
                return {"track_ops": {}, "frames": {}, "anchors": {}}
        if "frames" not in d:  # v1 格式迁移
            d = {"track_ops": {}, "frames": d}
        d.setdefault("anchors", {})
        return d


def save_labels(batch, d):
    with _labels_io_lock:
        f = FAST / batch / "labels.json"
        tmp = f.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, f)  # 原子替换：读方要么旧档要么新档，永不半写
    _pose_cache.pop(batch, None)


def effective_kept(batch, frame):
    """prep kept − 轨迹删除 + 手工补人（+该帧显式覆写）。"""
    labels = load_labels(batch)
    pose = load_pose(batch).get(frame) or {}
    saved = labels["frames"].get(frame)
    if saved and saved.get("kept") is not None:
        return saved["kept"]
    delops = labels["track_ops"]
    kept = [p for p in (pose.get("kept") or []) if delops.get(str(p.get("tid"))) != "del"]
    return kept + (saved.get("added") or [] if saved else [])


def pose_on_crop(batch, frame, box):
    img = cv2.imread(str(FAST / batch / "img" / frame))
    if img is None:
        return None
    H, W = img.shape[:2]
    x1, y1, x2, y2 = box
    pad_w, pad_h = int((x2 - x1) * 0.18), int((y2 - y1) * 0.18)
    ax1, ay1 = max(0, x1 - pad_w), max(0, y1 - pad_h)
    ax2, ay2 = min(W, x2 + pad_w), min(H, y2 + pad_h)
    crop = img[ay1:ay2, ax1:ax2]
    r = get_model()(crop, conf=0.3, imgsz=640, device="cpu", verbose=False)[0]
    if r.keypoints is None or len(r.keypoints) == 0:
        return None
    kp = r.keypoints.data.cpu().numpy()
    best = max(kp, key=lambda k: k[:, 2].sum())
    return {"kpts": [[float(x + ax1), float(y + ay1)] for x, y in best[:, :2]],
            "scores": [float(s) for s in best[:, 2]], "tid": None}


PAGE = """<!doctype html><html><head><meta charset="utf-8">
<title>快速骨骼标注 v2</title><style>
body{margin:0;background:#111;color:#eee;font-family:system-ui}
#top{padding:8px 12px;background:#1b1b1b;border-bottom:1px solid #333;position:sticky;top:0;z-index:5}
#prog{font-size:15px;color:#8f8}
#hint{font-size:14px;color:#f6c945;margin-top:3px}
button{margin:5px 5px 0 0;padding:7px 14px;border:0;border-radius:6px;font-size:14px;cursor:pointer}
#del{background:#c62828;color:#fff} #add{background:#2e7d32;color:#fff}
#next{background:#1565c0;color:#fff} #prev,#reset,#bad{background:#444;color:#fff}
label{font-size:13px;color:#bbb;margin-left:6px}
#wrap{position:relative;display:inline-block;margin:8px}
canvas{display:block;cursor:crosshair}
.sel{position:absolute;border:1px dashed #00e5ff;pointer-events:none;display:none}
#onboard{position:fixed;inset:0;background:rgba(10,14,22,.88);z-index:99;display:flex;align-items:center;justify-content:center}
#onboard .card{background:#15202e;color:#e8eef7;border:1px solid #2e4057;border-radius:12px;max-width:640px;padding:26px 30px;line-height:1.9;font-size:14px}
#onboard h2{margin:0 0 8px;font-size:19px;color:#8ecae6}
#onboard kbd{background:#0d47a1;color:#fff;border-radius:4px;padding:1px 8px;font-size:13px}
#onboard .btns{margin-top:16px;display:flex;gap:12px}
#onboard button{padding:8px 18px;border-radius:6px;border:none;font-size:14px;cursor:pointer}
#onboard .go{background:#2e7d32;color:#fff;font-weight:bold}
#onboard .man{background:#37474f;color:#fff}
#onboard .proto{background:#1b2f1f;border-left:3px solid #66bb6a;padding:6px 10px;border-radius:4px;font-family:Consolas,monospace;font-size:13px;margin:6px 0}
#onboard .bd{border-top:1px dashed #37474f;margin-top:10px;padding-top:8px;font-size:13px;color:#9fb3c8}
</style></head><body>
<div id="onboard"><div class="card">
  <h2>🏀 欢迎使用快速骨骼标注器 — 30 秒上手</h2>
  ① <b>看</b>：状态栏显示帧号/骨骼数/边界。骨骼数 &gt;10 → 大概率混了观众，删掉即可<br>
  ② <b>删</b>：单击骨骼（变红+轨迹号）→ <kbd>D</kbd> 整条轨迹消失（观众/裁判一次清干净）<br>
  ③ <b>补</b>：<kbd>X</kbd> 补人模式 → 框住漏检球员 → AI 自动出骨骼<br>
  ④ <b>备注</b>：看到"引力时刻"（某人没拿球却改变了防守）→ 顶栏输入框写一句，<kbd>回车</kbd> 保存<br>
  <div class="proto">【引力】申京(15) 低位吸3人收缩 → 右底角格林(4) 空位三分 → 命中</div>
  ⑤ <b>翻帧</b>：<kbd>Space</kbd> 下一帧（自动保存）；回放/特写按 <kbd>J</kbd> 跳过
  <div class="bd">边界三态：逐帧单应=可信 ｜ 借位边界=留意远端 ｜ 无边界=按 J 跳过。标注员不画边界。</div>
  <div class="btns">
    <button class="man" onclick="window.open((document.body.dataset.base||'')+'/guide','_blank')">📖 完整图文手册</button>
    <button class="go" onclick="localStorage.setItem('seen_guide','1');document.getElementById('onboard').style.display='none'">✅ 开始标注</button>
  </div>
</div></div>
<div id="top">
  <div id="prog"></div><div id="hint"></div>
  批次 <select id="batch"></select>
  <button id="del">删除所选 (D)</button>
  <button id="add">补人模式 (X)</button>
  <button id="anchor">⚓锚点 (A)</button>
  <button id="reset">恢复自动 (U)</button>
  <button id="bad">非比赛帧 (J)</button>
  <button id="prev">上一帧 (B)</button>
  <button id="next">下一帧 (Space)</button>
  <label><input type="checkbox" id="trackDel" checked> 删除作用于整条轨迹</label>
  <input id="note" placeholder="💬 解说备注(回车存)：如 申京低位吸3人包夹→右底角格林空位三分" style="flex:1;min-width:320px;padding:4px 8px;border:1px solid #90a4ae;border-radius:4px;font-size:13px">
  <button id="helpb" title="教学指引">❓指引</button>
</div>
<div id="wrap"><canvas id="cv"></canvas><div id="selbox" class="sel"></div><img id="refimg" src="" style="position:absolute;top:8px;right:8px;width:300px;border:2px solid #ffce00;border-radius:6px;display:none;z-index:9" title="48点锚点参考图"></div>
<div style="padding:6px 12px;font-size:13px;color:#aaa">
骨骼旁数字=轨迹号（ByteTrack）。整条轨迹删除：该误标者在前后所有帧一并消失（CVAT 插值同构）；勾掉复选框则只删本帧。漏检球员 X 框选即补。
</div>
<script>
const EDGES=[[15,13],[13,11],[16,14],[14,12],[11,12],[5,11],[6,12],[5,6],[5,7],[6,8],[7,9],[8,10],[1,2],[0,1],[0,2],[1,3],[2,4],[3,5],[4,6]];
const BASE=document.body.dataset.base||'';
const TOKEN=new URLSearchParams(location.search).get('token')||'';
function api(u){u=BASE+u;return u+(u.includes('?')?'&':'?')+(TOKEN?'token='+encodeURIComponent(TOKEN):'');}
let batch='',frames=[],pose={},labels={},idx=0,kept=[],sel=new Set(),addMode=false,queueN=0,anchorMode=false,anchorNext=0,curInfo={};
let img=new Image(),scale=1,drag=null;
async function boot(){
  const q=new URLSearchParams(location.search);
  const bs=await (await fetch(api('/api/batches'))).json();
  const selB=document.getElementById('batch');
  selB.innerHTML=bs.map(b=>`<option>${b}</option>`).join('');
  batch=q.get('batch')||bs[0]||''; selB.value=batch;
  selB.onchange=()=>location.href=api('/?batch='+selB.value);
  const m=await (await fetch(api('/api/manifest?batch='+batch))).json();
  frames=m.frames; queueN=m.queue||0;  // pose 不再全量拉取(31MB JSON 首载~20s)——render 每帧的 /api/frame 已带本帧 boundary
  labels=await (await fetch(api('/api/labels?batch='+batch))).json();
  let first=frames.findIndex(f=>!(f.file in labels.frames));
  idx=first<0?0:first;
  render();
}
function cur(){return frames[idx];}
async function render(){
  const f=cur();
  const st=await (await fetch(api(`/api/frame?batch=${batch}&frame=${f.file}`))).json();
  kept=JSON.parse(JSON.stringify(st.kept));
  sel=new Set();
  const rev=Object.values(labels.frames).filter(v=>v.status==='reviewed').length;
  const binfo=st.info||{}; curInfo=binfo;
  const bsrc={frame:'逐帧单应',borrowed:'借位边界',none:'无边界'}[binfo.boundary_src||'none'];
  document.getElementById('prog').textContent=
    `帧 ${idx+1}/${frames.length}${queueN?' ｜ ⚡队列'+queueN:''} ｜ t=${f.t}s ｜ 骨骼 ${kept.length} ｜ 边界:${bsrc} ｜ 已审 ${rev}/${frames.length}`;
  document.getElementById('hint').textContent=anchorMode?'【⚓锚点】对照右上参考图, 左键放点 右键跳过':(addMode?'【补人模式】框住漏检的球员':'拖拽=框选  单击=选中  D删除  X补人  A锚点  Space下一帧');
  document.getElementById('note').value=(labels.frames[f.file]||{}).note||'';
  document.getElementById('add').style.outline=addMode?'2px solid #fff':'none';
  img.onload=()=>{
    const cv=document.getElementById('cv');
    const maxW=Math.min(window.innerWidth-20,1600);
    scale=Math.min(maxW/img.width,(window.innerHeight-160)/img.height);
    cv.width=img.width*scale;cv.height=img.height*scale;
    cv.style.backgroundImage=`url(${img.src})`;cv.style.backgroundSize='100% 100%';
    draw();
  };
  img.src=api(`/img/${batch}/${f.file}`);
}
function draw(){
  const cv=document.getElementById('cv'),ctx=cv.getContext('2d');
  ctx.clearRect(0,0,cv.width,cv.height);
  const binfo=curInfo;
  if(binfo&&binfo.boundary){
    ctx.strokeStyle=binfo.boundary_src==='frame'?'#00ff88':'#7f7';
    ctx.setLineDash(binfo.boundary_src==='frame'?[]:[8,5]);
    ctx.lineWidth=2;ctx.beginPath();
    binfo.boundary.forEach((pt,i)=>i?ctx.lineTo(pt[0]*scale,pt[1]*scale):ctx.moveTo(pt[0]*scale,pt[1]*scale));
    ctx.closePath();ctx.stroke();ctx.setLineDash([]);
  }
  kept.forEach((per,i)=>{
    const on=sel.has(i);
    ctx.strokeStyle=on?'#ff1744':'#4dd0e1';ctx.lineWidth=on?4:2;
    EDGES.forEach(([a,b])=>{
      if(per.scores[a]>0.2&&per.scores[b]>0.2){
        ctx.beginPath();
        ctx.moveTo(per.kpts[a][0]*scale,per.kpts[a][1]*scale);
        ctx.lineTo(per.kpts[b][0]*scale,per.kpts[b][1]*scale);
        ctx.stroke();
      }});
    per.kpts.forEach(k=>{ctx.fillStyle=on?'#ff1744':'#e1f5fe';
      ctx.fillRect(k[0]*scale-2,k[1]*scale-2,4,4);});
    if(per.tid!=null){
      ctx.fillStyle='#ff0';ctx.font='bold 12px monospace';
      ctx.fillText('#'+per.tid,per.kpts[0][0]*scale+5,per.kpts[0][1]*scale-5);
    }
  });
  // ⚓锚点层：本帧已放锚点画黄十字+序号；锚点模式下提示下一个待放点
  const anc=((labels.anchors||{})[cur().file]||{}).pts||{};
  ctx.font='bold 13px monospace';
  for(const [idx,[ax,ay]] of Object.entries(anc)){
    const X=ax*scale,Y=ay*scale;
    ctx.strokeStyle='#ffce00';ctx.lineWidth=2;
    ctx.beginPath();ctx.moveTo(X-8,Y);ctx.lineTo(X+8,Y);ctx.moveTo(X,Y-8);ctx.lineTo(X,Y+8);ctx.stroke();
    ctx.fillStyle='#ffce00';ctx.fillText('P'+idx,X+9,Y-7);
  }
  if(anchorMode){
    ctx.fillStyle='#ffce00';ctx.font='bold 16px monospace';
    ctx.fillText('⚓ 放置 P'+anchorNext+'（左键放 右键跳过 Esc 退出）',14,26);
  }
}
function hit(x,y){
  for(let i=kept.length-1;i>=0;i--)
    for(const k of kept[i].kpts)
      if(Math.hypot(k[0]*scale-x,k[1]*scale-y)<14)return i;
  return -1;
}
function boxHit(x1,y1,x2,y2){
  const out=new Set();
  kept.forEach((per,i)=>{
    const xs=per.kpts.map(k=>k[0]*scale),ys=per.kpts.map(k=>k[1]*scale);
    if(Math.max(...xs)>x1&&Math.min(...xs)<x2&&Math.max(...ys)>y1&&Math.min(...ys)<y2)out.add(i);
  });
  return out;
}
const cv=document.getElementById('cv');
function pos(e){const r=cv.getBoundingClientRect();return [e.clientX-r.left,e.clientY-r.top];}
cv.addEventListener('mousedown',e=>{drag=pos(e);});
cv.addEventListener('mousemove',e=>{
  if(!drag)return;
  const [x,y]=pos(e);
  const sb=document.getElementById('selbox');
  sb.style.display='block';
  sb.style.left=Math.min(drag[0],x)+'px';sb.style.top=Math.min(drag[1],y)+'px';
  sb.style.width=Math.abs(x-drag[0])+'px';sb.style.height=Math.abs(y-drag[1])+'px';
});
cv.addEventListener('mouseup',async e=>{
  const sb=document.getElementById('selbox');sb.style.display='none';
  if(!drag)return;
  const [x,y]=pos(e);
  const x1=Math.min(drag[0],x),y1=Math.min(drag[1],y),x2=Math.max(drag[0],x),y2=Math.max(drag[1],y);
  drag=null;
  if(anchorMode&&x2-x1<8&&y2-y1<8){  // ⚓单击放锚点（原始像素坐标=点击/scale）
    const f=cur().file;
    fetch(api('/api/save_anchor'),{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({batch,frame:f,idx:anchorNext,xy:[x/scale,y/scale]})});
    (labels.anchors=labels.anchors||{})[f]=(labels.anchors[f]||{pts:{}});
    labels.anchors[f].pts[String(anchorNext)]=[x/scale,y/scale];
    anchorNext++;draw();return;
  }
  if(x2-x1<8&&y2-y1<8){const h=hit(x,y);if(h>=0){sel=new Set([h]);draw();}return;}
  if(addMode){
    const r=await fetch(api('/api/add_pose'),{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({batch,frame:cur().file,box:[x1/scale,y1/scale,x2/scale,y2/scale]})});
    const j=await r.json();
    if(j.person){kept.push(j.person);sel=new Set([kept.length-1]);draw();saveFrame();}
    else alert('该区域未识别到人，试着框大一点');
    return;
  }
  const hits=boxHit(x1,y1,x2,y2);
  if(e.shiftKey)hits.forEach(i=>sel.add(i));else sel=new Set(hits);
  draw();
});
function saveFrame(status){
  const f=cur();
  const note=document.getElementById('note').value.trim();
  fetch(api('/api/save_frame'),{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({batch,frame:f.file,data:{status:status||'reviewed',kept,note}})});
  labels.frames[f.file]={status:status||'reviewed',kept,note};
}
async function delSel(){
  if(!sel.size)return;
  const trackDel=document.getElementById('trackDel').checked;
  const tids=[...sel].map(i=>kept[i].tid).filter(t=>t!=null);
  kept=kept.filter((_,i)=>!sel.has(i));sel=new Set();draw();
  if(trackDel&&tids.length){
    await fetch(api('/api/track_op'),{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({batch,tids,op:'del'})});
    labels.track_ops=labels.track_ops||{};
    tids.forEach(t=>labels.track_ops[t]='del');
  } else saveFrame();
}
async function nav(d){
  saveFrame();
  let n=idx+d;
  if(n>=frames.length){document.getElementById('prog').textContent='本批次完成！';return;}
  idx=Math.max(0,n);render();
}
document.getElementById('next').onclick=()=>nav(1);
document.getElementById('prev').onclick=()=>nav(-1);
document.getElementById('del').onclick=delSel;
document.getElementById('add').onclick=()=>{addMode=!addMode;
  document.getElementById('hint').textContent=addMode?'【补人模式】框住漏检的球员':'拖拽=框选  单击=选中  D删除  X补人  Space下一帧';
  document.getElementById('add').style.outline=addMode?'2px solid #fff':'none';};
document.getElementById('reset').onclick=()=>{render();};
document.getElementById('bad').onclick=()=>{saveFrame('bad');nav(0);};
document.getElementById('note').addEventListener('keydown',e=>{if(e.key==='Enter'){saveFrame();e.target.blur();}});
cv.addEventListener('contextmenu',e=>{if(anchorMode){e.preventDefault();anchorNext++;draw();}});
function toggleAnchor(){
  anchorMode=!anchorMode;
  if(anchorMode){
    addMode=false;document.getElementById('add').style.outline='none';
    const f=cur().file;
    const pts=Object.keys(((labels.anchors||{})[f]||{}).pts||{});
    anchorNext=pts.length?Math.max(...pts.map(Number))+1:0;   // 断点续放：接本帧最大序号+1
    const ri=document.getElementById('refimg');
    ri.src=(document.body.dataset.base||'')+'/ref/kpts.jpg';ri.style.display='block';
  }else document.getElementById('refimg').style.display='none';
  document.getElementById('anchor').style.outline=anchorMode?'2px solid #ffce00':'none';
  document.getElementById('hint').textContent=anchorMode?'【⚓锚点】对照右上参考图, 左键放点 右键跳过':'拖拽=框选  单击=选中  D删除  X补人  A锚点  Space下一帧';
  draw();
}
document.getElementById('anchor').onclick=toggleAnchor;
if(localStorage.getItem('seen_guide'))document.getElementById('onboard').style.display='none';
document.getElementById('helpb').onclick=()=>{document.getElementById('onboard').style.display='flex';};
document.addEventListener('keydown',e=>{
  if(e.target.tagName==='SELECT'||e.target.tagName==='INPUT')return;
  const k=e.key.toLowerCase();
  if(k===' '){e.preventDefault();nav(1);}
  if(k==='b')nav(-1);
  if(k==='d')delSel();
  if(k==='x')document.getElementById('add').click();
  if(k==='a')document.getElementById('anchor').click();
  if(k==='u')document.getElementById('reset').click();
  if(k==='j')document.getElementById('bad').click();
});
boot();
</script></body></html>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _authed(self):
        if not AUTH_TOKEN:
            return True
        h = self.headers.get("Authorization", "")
        tok = h[7:] if h.startswith("Bearer ") else \
            parse_qs(urlparse(self.path).query).get("token", [""])[0]
        return tok == AUTH_TOKEN

    def _send(self, code, body, ctype="application/json", headers=None):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        enc = (self.headers.get("Accept-Encoding") or "")
        if "gzip" in enc and len(data) > 4096:  # pose 全量 JSON 10.8MB→~1.5MB，首载 20s→~3s
            data = gzip.compress(data, 6)
            headers = dict(headers or {})
            headers["Content-Encoding"] = "gzip"
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u0 = urlparse(self.path)
        if BASE_PATH and u0.path.startswith(BASE_PATH + "/"):
            u0 = urlparse(u0.path[len(BASE_PATH):] + ("?" + u0.query if u0.query else ""))
        if u0.path == "/ref/kpts.jpg":  # 48 点锚点参考图公开（无敏感数据）
            rp = Path(__file__).parent / "kpts_indexed.jpg"
            if rp.exists():
                self._send(200, rp.read_bytes(), "image/jpeg")
            else:
                self._send(404, "{}")
            return
        if u0.path == "/guide":  # 教学手册公开（无敏感数据）
            gp = Path(__file__).parent / "guide.html"
            if gp.exists():
                self._send(200, gp.read_bytes(), "text/html; charset=utf-8")
            else:
                self._send(404, "{}")
            return
        if not self._authed():
            self._send(401, '{"error":"unauthorized"}')
            return
        u = urlparse(self.path)
        if BASE_PATH and u.path.startswith(BASE_PATH + "/"):
            u = urlparse(u.path[len(BASE_PATH):] + ("?" + u.query if u.query else ""))
        q = parse_qs(u.query)
        if u.path == "/":
            page = PAGE.replace("<body>", '<body data-base="' + BASE_PATH + '">')
            self._send(200, page, "text/html")
        elif u.path == "/api/batches":
            self._send(200, json.dumps(batches()))
        elif u.path == "/api/manifest":
            self._send(200, json.dumps(load_manifest(q["batch"][0])))
        elif u.path == "/api/pose":
            self._send(200, json.dumps(load_pose(q["batch"][0])))
        elif u.path == "/api/labels":
            self._send(200, json.dumps(load_labels(q["batch"][0])))
        elif u.path == "/api/frame":
            b, f = q["batch"][0], q["frame"][0]
            self._send(200, json.dumps(
                {"kept": effective_kept(b, f),
                 "info": load_pose(b).get(f) or {}}))
        elif u.path.startswith("/img/"):
            parts = unquote(u.path[5:]).split("/")
            if OSS_BASE:  # OSS 直连：302 到预签名 URL（图片带宽不过本服务器）
                self._send(302, "", headers={
                    "Location": oss_url(f"{parts[0]}/img/{parts[1]}")})
                return
            p = FAST / parts[0] / "img" / parts[1]
            if p.exists():
                self._send(200, p.read_bytes(), "image/jpeg")
            else:
                self._send(404, "{}")
        else:
            self._send(404, "{}")

    def do_POST(self):
        u = urlparse(self.path)
        if BASE_PATH and u.path.startswith(BASE_PATH + "/"):
            u = urlparse(u.path[len(BASE_PATH):] + ("?" + u.query if u.query else ""))
        n = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(n))
        batch = payload["batch"]
        if u.path == "/api/save_frame":
            labels = load_labels(batch)
            labels["frames"][payload["frame"]] = payload["data"]
            save_labels(batch, labels)
            self._send(200, '{"ok":true}')
        elif u.path == "/api/save_anchor":
            # 锚点模块：{batch, frame, idx, xy:[x,y]} / xy=null=清除该点
            labels = load_labels(batch)
            fr = labels["anchors"].setdefault(payload["frame"], {"pts": {}})
            if payload.get("xy") is None:
                fr["pts"].pop(str(payload["idx"]), None)
            else:
                fr["pts"][str(payload["idx"])] = [round(float(v), 1) for v in payload["xy"]]
            save_labels(batch, labels)
            self._send(200, '{"ok":true}')
        elif u.path == "/api/track_op":
            labels = load_labels(batch)
            for t in payload["tids"]:
                labels["track_ops"][str(t)] = payload["op"]
                # 同步清理已存帧中的该轨迹（保持一致）
                if payload["op"] == "del":
                    for fr, d in labels["frames"].items():
                        if isinstance(d.get("kept"), list):
                            d["kept"] = [p for p in d["kept"]
                                         if str(p.get("tid")) != str(t)]
            save_labels(batch, labels)
            self._send(200, '{"ok":true}')
        elif u.path == "/api/add_pose":
            person = pose_on_crop(batch, payload["frame"], payload["box"])
            self._send(200, json.dumps({"person": person}))
        else:
            self._send(404, "{}")


if __name__ == "__main__":
    print(f"fast annotator v2 -> http://localhost:{PORT}/?batch=b1")
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
