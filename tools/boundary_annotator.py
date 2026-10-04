# -*- coding: utf-8 -*-
"""球场边界人工点选工具 v2：线段模式（角点出画的标准解法）。

用法: python boundary_annotator.py   →  http://localhost:8124
协议（对齐官方 court registration 的线对应思路）：
  线段模式(推荐)：每条边界白线点 2 点（4 线 × 2 = 8 击），
    角点 = 相邻线求交 —— 角在画面外也能精确还原。
  四角模式：直接点 4 角（画布含 15% 外边距，轻微出画可点）。
  远端线整条不可见：勾选"远线不可见"，上边沿画面边缘封闭。
结果 clicks.json 每条存 {mode, pts, poly}，apply 脚本直接用 poly。
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(r"D:\Desktop\NBA AWS")
AN = ROOT / "tools" / "boundary_annot"
FRAMES = ROOT / "tools" / "boundary_frames"
CLICKS = AN / "clicks.json"
PORT = 8124

_lock = threading.Lock()


def load_reps():
    return json.load(open(AN / "representatives.json", encoding="utf-8"))


def load_clicks():
    if CLICKS.exists():
        return json.load(open(CLICKS, encoding="utf-8"))
    return {}


def save_clicks(d):
    with _lock:
        json.dump(d, open(CLICKS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


PAGE = """<!doctype html><html><head><meta charset="utf-8">
<title>球场边界点选 v2</title><style>
body{font-family:system-ui,sans-serif;margin:0;background:#111;color:#eee}
#top{padding:10px 14px;background:#1b1b1b;border-bottom:1px solid #333;position:sticky;top:0;z-index:5}
#prog{font-size:14px;color:#8f8}
#hint{font-size:14px;color:#f6c945;margin-top:4px;min-height:20px}
#wrap{position:relative;display:inline-block;margin:34px;background:#000;
      outline:1px dashed #444}
#wrap.padded{margin:54px 130px}
canvas{cursor:crosshair;display:block}
button{margin:6px 6px 0 0;padding:8px 16px;border:0;border-radius:6px;font-size:15px;cursor:pointer}
#save{background:#2e7d32;color:#fff} #skip{background:#666;color:#fff}
#auto{background:#7b3fb3;color:#fff} #prev{background:#444;color:#fff}
#undo{background:#444;color:#fff} #modeL{background:#0b6ea2;color:#fff} #modeC{background:#345;color:#fff}
#legend{padding:8px 14px;font-size:13px;color:#aaa;line-height:1.7}
label{color:#bbb}
</style></head><body>
<div id="top">
  <div id="prog"></div>
  <div id="hint"></div>
  <button id="modeL">线段模式(推荐)</button><button id="modeC">四角模式</button>
  <button id="undo">撤销 (Z)</button>
  <button id="prev">上一簇</button>
  <button id="skip">跳过·非比赛 (K)</button>
  <button id="auto">整场不可见·保留自动边界</button>
  <button id="save">✔ 保存并下一簇 (S)</button><br>
  <label><input type="checkbox" id="noFar"> 远端线整条不可见（上边沿画面边缘封闭）</label>
</div>
<div id="wrap"><canvas id="cv"></canvas><div id="layer"></div></div>
<div id="legend">
<b>线段模式</b>：每条白色边界线上点 <b>2 个点</b>（点在线的任意可见段即可，隔开些更准）：<br>
①② 近端底线（画面下方） → ③④ 左边线 → ⑤⑥ 远端线（画面上方的边线/中线） → ⑦⑧ 右边线。<br>
角点自动由相邻线求交生成——<b>角在画面外也能精确还原</b>，这正是官方 court-registration 的线对应做法。<br>
<b>四角模式</b>：直接点 4 个角（画布含外边距，轻微出画也可点在外边距里）。可选 ⑤⑥ 中线两端（战术板用）。<br>
快捷键：Z 撤销 / S 保存下一簇 / K 跳过 / L 切线段模式 / C 切四角模式。
</div>
<script>
const LINES=[["近端底线·点1","#e53935"],["近端底线·点2","#ef6351"],["左边线·点1","#fb8c00"],
["左边线·点2","#ff9d2e"],["远端线·点1","#43a047"],["远端线·点2","#66bb6a"],["右边线·点1","#1e88e5"],["右边线·点2","#5fa8e8"]];
const CORNERS=[["近端左角","#e53935"],["近端右角","#fb8c00"],["远端右角","#43a047"],["远端左角","#1e88e5"],["中线左端(可选)","#8e24aa"],["中线右端(可选)","#d81b60"]];
let reps=[],clicks={},idx=0,cur=[],mode='lines',noFar=false,img=new Image(),scale=1,IX=130,IY=54;
async function boot(){
  reps=await (await fetch('/api/frames')).json();
  clicks=await (await fetch('/api/clicks')).json();
  const first=reps.findIndex(r=>!(r.file in clicks));
  idx=first<0?0:first;
  render();
}
function labels(){return mode==='lines'?LINES:CORNERS;}
function render(){
  const r=reps[idx];const saved=clicks[r.file];
  mode=saved&&saved.mode==='pts'?'corners':'lines';
  noFar=false;document.getElementById('noFar').checked=false;
  cur=saved&&saved.pts?saved.pts.map(p=>p.slice()):[];
  document.getElementById('modeL').style.outline=mode==='lines'?'2px solid #fff':'none';
  document.getElementById('modeC').style.outline=mode==='corners'?'2px solid #fff':'none';
  document.getElementById('prog').textContent=
    `簇 ${idx+1}/${reps.length} ｜ t=${r.t}s ｜ 该机位覆盖 ${r.n_members} 帧 ｜ 已完成 ${Object.keys(clicks).length}/${reps.length}`;
  updateHint();
  img.onload=()=>{
    const cv=document.getElementById('cv'),wrap=document.getElementById('wrap');
    const maxW=Math.min(window.innerWidth-2*IX-24,1920+2*IX);
    scale=Math.min(maxW/(img.width+2*IX),(window.innerHeight-170)/(img.height+2*IY));
    cv.width=(img.width+2*IX)*scale;cv.height=(img.height+2*IY)*scale;
    cv.style.backgroundImage=`url(${img.src})`;
    cv.style.backgroundSize=(img.width*scale)+'px '+(img.height*scale)+'px';
    cv.style.backgroundPosition=(IX*scale)+'px '+(IY*scale)+'px';
    wrap.classList.add('padded');
    draw();
  };
  img.src='/img/'+r.file;
}
function updateHint(){
  const L=labels();
  document.getElementById('hint').textContent=cur.length?
    `[${mode==='lines'?'线段':'四角'}] 已点 ${cur.length}/${L.length}：`+cur.map((p,i)=>L[i][0]).join('、'):
    `[${mode==='lines'?'线段':'四角'}模式] 请点击 ${L[0][0]}`;
}
function toImg(e){
  const rc=document.getElementById('cv').getBoundingClientRect();
  return [Math.round((e.clientX-rc.left)/scale-IX),Math.round((e.clientY-rc.top)/scale-IY)];
}
function isect(p1,p2,p3,p4){
  const d1=[p2[0]-p1[0],p2[1]-p1[1]],d2=[p4[0]-p3[0],p4[1]-p3[1]];
  const det=d1[0]*d2[1]-d1[1]*d2[0];
  if(Math.abs(det)<1e-6)return null;
  const t=((p3[0]-p1[0])*d2[1]-(p3[1]-p1[1])*d2[0])/det;
  return [p1[0]+t*d1[0],p1[1]+t*d1[1]];
}
function polyFrom(){
  if(mode==='corners')return cur.length>=4?cur.slice(0,4):null;
  if(cur.length<8)return null;
  const B=cur.slice(0,2),Ls=cur.slice(2,4),F=cur.slice(4,6),R=cur.slice(6,8);
  let nl=isect(...Ls,...F),nr=isect(...F,...R),sr=isect(...R,...B),sl=isect(...B,...Ls);
  if(noFar||!nl||!nr){
    // 远线不可见：左右边线延伸到画面上缘封闭
    const extTop=(a,b)=>{const t=(0-a[1])/(b[1]-a[1]);return [a[0]+t*(b[0]-a[0]),0];};
    nl=extTop(...Ls);nr=extTop(...R);
    if(!sl)sl=isect(...B,...Ls);if(!sr)sr=isect(...B,...R);
  }
  if(!nl||!nr||!sl||!sr)return null;
  return [sl,sr,nr,nl];
}
function draw(){
  const layer=document.getElementById('layer');layer.innerHTML='';
  const W=(img.width+2*IX)*scale,Hh=(img.height+2*IY)*scale;
  layer.style.width=W+'px';layer.style.height=Hh+'px';
  const L=labels();
  cur.forEach((p,i)=>{
    const d=document.createElement('div');d.textContent=i+1;
    d.style.cssText=`position:absolute;left:${(p[0]+IX)*scale}px;top:${(p[1]+IY)*scale}px;
      width:16px;height:16px;margin:-8px 0 0 -8px;border-radius:50%;border:2px solid #fff;
      display:flex;align-items:center;justify-content:center;font-size:10px;font-weight:700;
      color:#fff;background:${L[i][1]};pointer-events:none;`;
    layer.appendChild(d);
  });
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
  svg.setAttribute('width',W);svg.setAttribute('height',Hh);
  svg.style.cssText='position:absolute;left:0;top:0;pointer-events:none';
  const add=(tag,attrs)=>{const el=document.createElementNS('http://www.w3.org/2000/svg',tag);
    for(const k in attrs)el.setAttribute(k,attrs[k]);svg.appendChild(el);return el;};
  if(mode==='lines'&&cur.length>=2){
    for(let k=0;k+1<Math.min(cur.length,8);k+=2){
      const a=cur[k],b=cur[k+1];
      const ext=(a,b,t)=>[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t];
      add('line',{x1:(ext(a,b,-40)[0]+IX)*scale,y1:(ext(a,b,-40)[1]+IY)*scale,
                  x2:(ext(a,b,40)[0]+IX)*scale,y2:(ext(a,b,40)[1]+IY)*scale,
                  stroke:L[k][1],'stroke-width':2,'stroke-dasharray':'8 5',opacity:.8});
    }
  }
  const poly=polyFrom();
  if(poly){
    add('polygon',{points:poly.map(p=>((p[0]+IX)*scale)+','+((p[1]+IY)*scale)).join(' '),
      fill:'rgba(0,255,136,.08)',stroke:'#00ff88','stroke-width':3});
    poly.forEach((p,i)=>{const d=document.createElement('div');
      d.style.cssText=`position:absolute;left:${(p[0]+IX)*scale}px;top:${(p[1]+IY)*scale}px;
        width:12px;height:12px;margin:-6px 0 0 -6px;border:2px solid #00ff88;background:#003300;
        pointer-events:none;font-size:9px;color:#0f0;display:flex;align-items:center;justify-content:center;`;
      layer.appendChild(d);});
  }
  layer.appendChild(svg);
}
document.getElementById('cv').addEventListener('click',e=>{
  if(cur.length>=labels().length)return;
  cur.push(toImg(e));updateHint();draw();
});
document.getElementById('noFar').onchange=e=>{noFar=e.target.checked;draw();};
function setMode(m){mode=m;cur=[];updateHint();draw();}
document.getElementById('modeL').onclick=()=>setMode('lines');
document.getElementById('modeC').onclick=()=>setMode('corners');
function save(mode2){
  const r=reps[idx];
  if(mode2==='pts'){
    const poly=polyFrom();
    if(!poly){alert(mode==='lines'?'8 个点未点全（远线不可见请勾选上方复选框）':'至少点 4 个角');return;}
    clicks[r.file]={mode:mode==='lines'?'lines':'pts',pts:cur.slice(),
      poly:poly.map(p=>[Math.round(p[0]),Math.round(p[1])])};
  }else clicks[r.file]={mode:mode2};
  fetch('/api/save',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({file:r.file,data:clicks[r.file]})});
  let n=idx+1;while(n<reps.length&&(reps[n].file in clicks))n++;
  if(n>=reps.length){document.getElementById('prog').textContent='全部完成！回到终端让 ZCode 跑传播';return;}
  idx=n;render();
}
document.getElementById('save').onclick=()=>save('pts');
document.getElementById('skip').onclick=()=>save('skip');
document.getElementById('auto').onclick=()=>save('auto');
document.getElementById('prev').onclick=()=>{if(idx>0){idx--;render();}};
document.getElementById('undo').onclick=()=>{cur.pop();updateHint();draw();};
document.addEventListener('keydown',e=>{
  const k=e.key.toLowerCase();
  if(k==='z')document.getElementById('undo').click();
  if(k==='s')document.getElementById('save').click();
  if(k==='k')document.getElementById('skip').click();
  if(k==='l')setMode('lines');
  if(k==='c')setMode('corners');
});
boot();
</script></body></html>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/" or self.path.startswith("/index"):
            self._send(200, PAGE, "text/html")
        elif self.path == "/api/frames":
            self._send(200, json.dumps(load_reps()))
        elif self.path == "/api/clicks":
            self._send(200, json.dumps(load_clicks()))
        elif self.path.startswith("/img/"):
            p = FRAMES / unquote(self.path[5:])
            if p.exists():
                self._send(200, p.read_bytes(), "image/jpeg")
            else:
                self._send(404, "{}")
        else:
            self._send(404, "{}")

    def do_POST(self):
        if self.path == "/api/save":
            n = int(self.headers.get("Content-Length", 0))
            payload = json.loads(self.rfile.read(n))
            clicks = load_clicks()
            clicks[payload["file"]] = payload["data"]
            save_clicks(clicks)
            self._send(200, '{"ok":true}')
        else:
            self._send(404, "{}")


if __name__ == "__main__":
    print(f"boundary annotator v2 -> http://localhost:{PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
