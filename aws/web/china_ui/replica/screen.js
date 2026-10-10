import { createModelPorts } from './model-ports.js';
const $ = id => document.getElementById(id);
const moduleSlots=Object.fromEntries([...document.querySelectorAll('[data-slot]')].map(el=>[el.dataset.slot,el]));
const modelPorts=createModelPorts({slots:moduleSlots,video:$('matchVideo')});
const NS = 'http://www.w3.org/2000/svg';
const svg = (tag, attrs = {}, content) => {
  const node = document.createElementNS(NS, tag);
  Object.entries(attrs).forEach(([key, value]) => node.setAttribute(key, String(value)));
  if (content != null) node.textContent = content;
  return node;
};
const append = (parent, tag, attrs, content) => { const node = svg(tag, attrs, content); parent.append(node); return node; };
const state = { layers: { routes: true, intent: true, decision: true }, focus: 'video', camera: 'broadcast' };
// The reference is a 1672 × 941 photographic stage. Homographies preserve each
// original screen's four corners while its contents remain ordinary DOM / SVG.
const surfaces = {
  court: { size: [380, 254], corners: [[53,177],[435,229],[435,449],[53,427]] },
  probability: { size: [380,244], corners: [[52,479],[434,496],[434,718],[52,742]] },
  hero: { size: [380,254], corners: [[1235,227],[1619,175],[1619,428],[1235,449]] },
  comparison: { size: [380,244], corners: [[1238,497],[1619,479],[1619,739],[1238,714]] },
  video: { size: [686,338], corners: [[494,348],[1180,348],[1180,686],[494,686]] },
};
function projectScreen(element, { size: [w,h], corners: [p0,p1,p2,p3] }) {
  const dx1=p1[0]-p2[0],dx2=p3[0]-p2[0],dx3=p0[0]-p1[0]+p2[0]-p3[0];
  const dy1=p1[1]-p2[1],dy2=p3[1]-p2[1],dy3=p0[1]-p1[1]+p2[1]-p3[1];
  const divisor=dx1*dy2-dx2*dy1;
  const g=(dx3*dy2-dx2*dy3)/divisor, k=(dx1*dy3-dx3*dy1)/divisor;
  const a=p1[0]-p0[0]+g*p1[0],b=p3[0]-p0[0]+k*p3[0];
  const d=p1[1]-p0[1]+g*p1[1],e=p3[1]-p0[1]+k*p3[1];
  element.style.transform=`matrix3d(${a/w},${d/w},0,${g/w},${b/h},${e/h},0,${k/h},0,0,1,0,${p0[0]},${p0[1]},0,1)`;
}
function fit() { document.documentElement.style.setProperty('--scale', Math.min(innerWidth/1672,innerHeight/941)); }
document.querySelectorAll('[data-surface]').forEach(el=>projectScreen(el,surfaces[el.dataset.surface]));
addEventListener('resize',fit); fit();

const defaultPlayers = [
  {id:'gsw-30',label:'30',team:'home',x:.49,y:.58},{id:'gsw-23',label:'23',team:'home',x:.68,y:.43},
  {id:'gsw-11',label:'11',team:'home',x:.79,y:.15},{id:'gsw-22',label:'22',team:'home',x:.85,y:.80},
  {id:'gsw-5',label:'5',team:'home',x:.24,y:.23},{id:'lal-23',label:'23',team:'away',x:.57,y:.55},
  {id:'lal-3',label:'3',team:'away',x:.74,y:.47},{id:'lal-1',label:'1',team:'away',x:.81,y:.26},
  {id:'lal-15',label:'15',team:'away',x:.82,y:.72},{id:'lal-28',label:'28',team:'away',x:.34,y:.29},
];
let courtPlayers=defaultPlayers;
let probabilitySamples=[50,51,48,53,46,43,55,61,53,58,47,43,52,55,45,59,57,48,60,64,51,48,62,72,63,68,57,63,54,64,59,65,55,71,64,67,56,60,73,65,69,61,79,69,75,68.4];
function marker(parent,id,color) {
  const defs=append(parent,'defs'); const m=append(defs,'marker',{id,viewBox:'0 0 8 8',refX:7,refY:4,markerWidth:4,markerHeight:4,orient:'auto'});
  append(m,'path',{d:'M0 0 8 4 0 8Z',fill:color});
}
function drawCourt() {
  const s=$('courtDiagram');s.replaceChildren();marker(s,'courtArrow','#39baff');
  append(s,'rect',{x:5,y:4,width:350,height:154,rx:3,class:'court-floor'});
  append(s,'path',{d:'M180 4V158M5 50H58V112H5M355 50H302V112H355',class:'court-line'});
  append(s,'circle',{cx:180,cy:81,r:24,class:'court-line'});
  append(s,'path',{d:'M5 13H30A71 71 0 0 1 30 149H5 M355 13H330A71 71 0 0 0 330 149H355',class:'court-line'});
  append(s,'path',{d:'M58 58A24 24 0 0 1 58 104M302 58A24 24 0 0 0 302 104M13 70v22M347 70v22',class:'court-line'});
  append(s,'rect',{x:302,y:51,width:52,height:60,fill:'#17396166'});
  append(s,'circle',{cx:20,cy:81,r:5,fill:'none',stroke:'#e39e5c','stroke-width':1});
  append(s,'circle',{cx:340,cy:81,r:5,fill:'none',stroke:'#e39e5c','stroke-width':1});
  if(state.layers.routes){
    append(s,'path',{d:'M177 94Q201 61 246 66M302 127Q288 98 319 80M277 26Q234 13 217 42',class:'court-route','marker-end':'url(#courtArrow)'});
    append(s,'path',{d:'M185 88Q221 119 299 123',fill:'none',stroke:'#ffc658','stroke-width':1,'stroke-dasharray':'3 4'});
  }
  for(const p of courtPlayers){
    const x=5+p.x*350,y=4+p.y*154,c=p.team==='home'?'#1a9de8':'#d83f59';
    const g=append(s,'g',{class:'player'});
    if(p.id==='gsw-30')append(g,'circle',{cx:x,cy:y,r:13,fill:'#30b6ff0d',stroke:'#48bcff','stroke-width':1,opacity:.5});
    append(g,'circle',{cx:x,cy:y,r:8,fill:c,stroke:p.team==='home'?'#a6ddff':'#ff9caa','stroke-width':.7});
    append(g,'text',{x,y:y+.1},p.label);
  }
  append(s,'circle',{cx:188,cy:99,r:3.3,fill:'#ffc968',stroke:'#543916','stroke-width':.8});
}
function drawProbability() {
  const s=$('probabilityChart');s.replaceChildren();
  const defs=append(s,'defs');const fill=append(defs,'linearGradient',{id:'probabilityFill',x1:0,y1:0,x2:0,y2:1});
  append(fill,'stop',{offset:0,'stop-color':'#1da3ff','stop-opacity':.28});append(fill,'stop',{offset:1,'stop-color':'#1da3ff','stop-opacity':0});
  for(const y of [17,53,89]){append(s,'path',{d:`M22 ${y}H351`,fill:'none',stroke:'#2c4269','stroke-width':.6,'stroke-dasharray':'2 4'});append(s,'text',{x:2,y:y+2,fill:'#60779c','font-size':6,'font-family':'Arial'},String(Math.round(100-(y-4)/.94))+'%');}
  for(const x of [22,104,186,268,351])append(s,'path',{d:`M${x} 5V102`,stroke:'#253759','stroke-width':.6,fill:'none'});
  const points=probabilitySamples.map((v,i)=>[22+i/(probabilitySamples.length-1)*329,100-v*.94]);
  const path=points.map((p,i)=>(i?'L':'M')+p.join(' ')).join(' ');
  append(s,'path',{d:path+'L351 103H22Z',fill:'url(#probabilityFill)'});
  append(s,'path',{d:probabilitySamples.map((v,i)=>(i?'L':'M')+(22+i/(probabilitySamples.length-1)*329)+' '+(100-(100-v)*.94)).join(' '),fill:'none',stroke:'#ce3656','stroke-width':1.3,opacity:.76});
  append(s,'path',{d:path,fill:'none',stroke:'#27aaff','stroke-width':5,opacity:.1,'stroke-linejoin':'round'});
  append(s,'path',{d:path,fill:'none',stroke:'#38b4ff','stroke-width':1.9,'stroke-linejoin':'round'});
  const last=points.at(-1);append(s,'path',{d:'M351 6V103',fill:'none',stroke:'#b8cff484','stroke-width':.65,'stroke-dasharray':'2 3'});
  append(s,'circle',{cx:last[0],cy:last[1],r:5,fill:'#49b9ff',opacity:.17});append(s,'circle',{cx:last[0],cy:last[1],r:2.4,fill:'#b2e9ff'});
  $('homeProbability').replaceChildren(document.createTextNode(probabilitySamples.at(-1).toFixed(1)),Object.assign(document.createElement('small'),{textContent:'%'}));
  $('awayProbability').replaceChildren(document.createTextNode((100-probabilitySamples.at(-1)).toFixed(1)),Object.assign(document.createElement('small'),{textContent:'%'}));
  s.setAttribute('aria-label',`比赛胜率变化曲线，当前勇士 ${probabilitySamples.at(-1).toFixed(1)}%`);
}
function drawIntent(){
  const s=$('intentDiagram');s.replaceChildren();marker(s,'intentArrow','#49baff');marker(s,'passArrow','#ffc66f');
  append(s,'path',{d:'M14 8H156V119H14Z M14 28H30A55 55 0 0 1 30 99H14 M14 43H52V87H14 M52 47A21 21 0 0 1 52 83 M21 57V74',fill:'none',stroke:'#587aa1','stroke-width':.7});
  append(s,'circle',{cx:28,cy:65,r:4,fill:'none',stroke:'#deb46d','stroke-width':.8});
  if(state.layers.intent){
    append(s,'path',{d:'M108 91Q79 75 61 57',fill:'none',stroke:'#49baff','stroke-width':2,'marker-end':'url(#intentArrow)'});
    append(s,'path',{d:'M108 91Q137 71 130 36',fill:'none',stroke:'#ffc66f','stroke-width':1.7,'stroke-dasharray':'3 3','marker-end':'url(#passArrow)'});
    append(s,'text',{x:73,y:63,fill:'#9edaff','font-size':7},'突破');append(s,'text',{x:137,y:68,fill:'#edbf79','font-size':7},'传球');
  }
  [[108,91,'30','#159ae8'],[124,29,'11','#159ae8'],[78,45,'23','#d54863'],[52,83,'3','#d54863'],[130,104,'22','#159ae8']].forEach(([x,y,n,c])=>{append(s,'circle',{cx:x,cy:y,r:7,fill:c,stroke:'#b5d4ed','stroke-width':.5});append(s,'text',{x,y:y+2,'text-anchor':'middle',fill:'#fff','font-size':6,'font-family':'Arial'},n);});
}
function drawDecision(){
  const s=$('decisionDiagram');s.replaceChildren();
  const node=(x,y,w,label,selected=false)=>{append(s,'rect',{x,y,width:w,height:21,rx:3,fill:selected?'#154e78':'#192941',stroke:selected?'#36aeed':'#496484','stroke-width':.8});append(s,'text',{x:x+w/2,y:y+13.5,'text-anchor':'middle',fill:selected?'#d7f3ff':'#c7d4e9','font-size':7},label);};
  node(53,9,65,'持球判断');
  if(state.layers.decision){
    append(s,'path',{d:'M85 30V44H30V59M85 44V59M85 44H140V59M30 80V97H52M140 80V97H117',stroke:'#6786a4','stroke-width':1,fill:'none'});
    append(s,'path',{d:'M85 30V59M85 80V96',stroke:'#3abaff','stroke-width':1.6,fill:'none'});
    node(8,59,44,'突破');node(63,59,44,'投篮',true);node(118,59,44,'传球');node(52,96,65,'最优选择',true);
    append(s,'text',{x:45,y:52,'text-anchor':'middle',fill:'#728caf','font-size':5.5},'24%');append(s,'text',{x:100,y:52,'text-anchor':'middle',fill:'#51c6ff','font-size':5.5},'58%');append(s,'text',{x:146,y:52,'text-anchor':'middle',fill:'#728caf','font-size':5.5},'18%');
  }
}
function drawShots(){
  const s=$('shotChart');
  append(s,'path',{d:'M8 6H176V76H8Z M25 6V20A67 55 0 0 0 159 20V6 M77 6V36H107V6 M77 36A15 15 0 0 0 107 36 M86 15H98 M85 20A7 7 0 0 0 99 20',stroke:'#d8d7d7','stroke-width':.7,fill:'none'});
  append(s,'rect',{x:88,y:9,width:8,height:8,fill:'#d83c47',rx:1});
  [[38,31],[48,28],[54,23],[41,42],[50,47],[35,53],[66,59],[72,63],[124,25],[135,36],[141,47],[128,42],[131,55],[113,57],[109,64],[54,58],[150,39],[36,61],[149,58]].forEach(([x,y],i)=>append(s,'circle',{cx:x,cy:y,r:2.3,fill:i%4===0?'#e03c51':'#148fe3'}));
}
drawCourt();drawProbability();drawIntent();drawDecision();drawShots();

// Always-visible static fallback also covers browsers without WebGL.
$('heroFallback').innerHTML=`<svg viewBox="0 0 380 174" aria-label="三维半场与出手轨迹示意"><defs><linearGradient id="heroFloor" x2="1" y2="1"><stop stop-color="#417199"/><stop offset="1" stop-color="#172a49"/></linearGradient></defs><path d="M50 124 212 50 342 100 185 174Z" fill="url(#heroFloor)" stroke="#7aa9d1"/><g fill="none" stroke="#a3bed3" stroke-width=".7"><path d="m65 125 147-67 114 43-141 66Z M170 77l120 44M188 71l-57 27 56 22 57-27Z"/><ellipse cx="186" cy="101" rx="28" ry="12"/></g><path d="M275 94V38m-14 0 30-12v22l-30 12Z" fill="#8aacce20" stroke="#a3c9e8"/><ellipse cx="267" cy="57" rx="8" ry="3" fill="none" stroke="#f4ba62"/><g stroke-linecap="round" fill="none"><path d="m198 119-8 18m8-18 11 15m-11-15v-24m0 5-10-15m10 15 9-20" stroke="#32abf4" stroke-width="6"/><path d="m220 112-6 18m6-18 9 16m-9-16-2-23m0 4-10-16m10 16 11-14" stroke="#e95e78" stroke-width="5"/></g><circle cx="198" cy="88" r="5" fill="#edc6a6"/><circle cx="218" cy="83" r="5" fill="#edc6a6"/><path d="M207 72Q239 6 267 55" fill="none" stroke="#ffc879" stroke-width="1.4" stroke-dasharray="3 3"/><circle cx="239" cy="35" r="4" fill="#ffbd60"/></svg>`;
// Static placeholder only; model rendering is mounted explicitly through modelPorts.
document.querySelectorAll('[data-camera]').forEach(button=>button.addEventListener('click',()=>{
  state.camera=button.dataset.camera;modelPorts.setCamera(state.camera);
  document.querySelectorAll('[data-camera]').forEach(b=>b.setAttribute('aria-pressed',String(b===button)));
}));
function setLayers(patch){
  Object.keys(state.layers).forEach(key=>{if(typeof patch[key]==='boolean')state.layers[key]=patch[key];});
  document.querySelectorAll('[data-layer]').forEach(b=>b.setAttribute('aria-pressed',String(state.layers[b.dataset.layer])));
  drawCourt();drawIntent();drawDecision();
  modelPorts.setLayers(state.layers);
  dispatchEvent(new CustomEvent('courtside:layers',{detail:{...state.layers}}));
}
document.querySelectorAll('[data-layer]').forEach(b=>b.addEventListener('click',()=>setLayers({[b.dataset.layer]:!state.layers[b.dataset.layer]})));
let highlightTimer;
document.querySelectorAll('[data-focus]').forEach(button=>button.addEventListener('click',()=>{
  state.focus=button.dataset.focus;clearTimeout(highlightTimer);
  dispatchEvent(new CustomEvent('courtside:focus',{detail:{module:state.focus}}));
  document.querySelectorAll('[data-focus]').forEach(b=>{b.classList.toggle('active',b===button);b.setAttribute('aria-current',String(b===button));});
  document.querySelectorAll('[data-surface]').forEach(s=>s.classList.toggle('is-highlighted',s.dataset.surface===state.focus));
  highlightTimer=setTimeout(()=>document.querySelectorAll('.is-highlighted').forEach(s=>s.classList.remove('is-highlighted')),1800);
}));
const video=$('matchVideo');
const videoStage=video.closest('.match-visual');
const videoDialog=$('videoDialog');
const videoOrigin=document.createComment('video original position');
videoStage.before(videoOrigin);
const expandButton=document.createElement('button');
expandButton.id='expandVideoButton';expandButton.type='button';expandButton.className='expand-watch';
expandButton.textContent='⛶ 放大观看';expandButton.setAttribute('aria-label','放大观看成品展示视频');
expandButton.setAttribute('aria-haspopup','dialog');expandButton.setAttribute('aria-expanded','false');
videoStage.append(expandButton);
let videoOpener=null,videoPlaceholder=null;
function openVideo(opener=document.activeElement){
  if(videoDialog.open)return;
  videoOpener=opener;
  const wasPlaying=!video.paused;
  videoPlaceholder=document.createElement('div');videoPlaceholder.className='match-visual video-placeholder';
  videoPlaceholder.textContent='正在放大观看';videoPlaceholder.setAttribute('aria-hidden','true');
  videoOrigin.after(videoPlaceholder);
  $('largeVideoHost').append(videoStage);videoDialog.showModal();
  expandButton.setAttribute('aria-expanded','true');
  $('closeVideoDialog').focus({preventScroll:true});
  if(wasPlaying)void video.play().catch(()=>{});
  dispatchEvent(new CustomEvent('courtside:video-view',{detail:{expanded:true}}));
}
async function closeVideo(){
  if(document.fullscreenElement===videoStage)await document.exitFullscreen().catch(()=>{});
  if(videoDialog.open)videoDialog.close();
}
expandButton.addEventListener('click',()=>openVideo(expandButton));
$('closeVideoDialog').addEventListener('click',closeVideo);
videoDialog.addEventListener('close',()=>{
  const wasPlaying=!video.paused;
  videoOrigin.after(videoStage);videoPlaceholder?.remove();videoPlaceholder=null;
  expandButton.setAttribute('aria-expanded','false');videoOpener?.focus?.({preventScroll:true});
  if(wasPlaying)void video.play().catch(()=>{});
  dispatchEvent(new CustomEvent('courtside:video-view',{detail:{expanded:false}}));
});
videoDialog.addEventListener('click',event=>{
  if(event.target!==videoDialog)return;
  const box=videoDialog.getBoundingClientRect();
  if(event.clientX<box.left||event.clientX>box.right||event.clientY<box.top||event.clientY>box.bottom)void closeVideo();
});
videoStage.addEventListener('dblclick',event=>{if(!event.target.closest('button,input'))openVideo(expandButton);});
const syncTransport=()=>{
  video.closest('.match-visual').classList.toggle('is-playing',!video.paused);
  $('transportButton').textContent=video.paused?'▶':'Ⅱ';$('transportButton').setAttribute('aria-label',video.paused?'播放赛事视频':'暂停赛事视频');
  $('timeline').value=video.currentTime||0;
  if(Number.isFinite(video.duration))$('timeline').max=video.duration;
  $('timeLabel').textContent=String(Math.floor(video.currentTime/60)).padStart(2,'0')+':'+String(Math.floor(video.currentTime%60)).padStart(2,'0');
};
async function togglePlayback(){
  if(!video.paused){video.pause();return;}
  try{await video.play();video.closest('.match-visual').classList.add('has-played');$('videoMessage').hidden=true;}
  catch{$('videoMessage').hidden=false;$('videoMessage').textContent='视频暂时无法播放，请稍后重试。';}
}
$('playButton').addEventListener('click',togglePlayback);$('transportButton').addEventListener('click',togglePlayback);
['timeupdate','play','pause','ended','loadedmetadata'].forEach(name=>video.addEventListener(name,syncTransport));
$('timeline').addEventListener('input',()=>{if(video.readyState>=1)video.currentTime=Number($('timeline').value);});
$('fullscreenButton').addEventListener('click',async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else await video.closest('.match-visual').requestFullscreen();}catch{$('videoMessage').hidden=false;$('videoMessage').textContent='当前浏览器不支持全屏播放。';}});
// Integration points intentionally do not imply a connected backend. The initial
// court, win probability, shot chart and 3D pose are presentation fixtures.
window.courtsideStage={
  version:'1.3.0',state,surfaces,models:modelPorts,modules:modelPorts,
  slots:Object.fromEntries([...document.querySelectorAll('[data-slot]')].map(el=>[el.dataset.slot,el])),
  setLayers,
  openVideo,closeVideo,
  setVideo({src,poster}){if(typeof src!=='string'||!src)throw new TypeError('Video src is required');modelPorts.stopSync();video.pause();video.src=src;if(poster)video.poster=poster;video.load();video.closest('.match-visual').classList.remove('has-played');modelPorts.update('video',{src,poster});},
  setCourt({players}){if(!Array.isArray(players)||players.some(p=>![p.x,p.y].every(n=>Number.isFinite(n)&&n>=0&&n<=1)))throw new TypeError('Players need normalized x/y coordinates');courtPlayers=players;drawCourt();},
  setProbability({samples,...metadata}){if(!Array.isArray(samples)||samples.length<2||samples.some(n=>!Number.isFinite(n)||n<0||n>100))throw new TypeError('At least two probability samples in [0,100] are required');probabilitySamples=[...samples];drawProbability();modelPorts.update('probability',{samples,...metadata});},
  setComparison(packet){modelPorts.update('comparison',packet);},
  setIntent(packet){modelPorts.update('intent',packet);},
  setDecisionTree(packet){modelPorts.update('decision',packet);},
  setMatchStats(packet){modelPorts.update('stats',packet);},
  setShotChart(packet){modelPorts.update('shots',packet);},
  setHeroCamera(name){if(!['broadcast','rim','top'].includes(name))throw new TypeError('Unknown camera');document.querySelector(`[data-camera="${name}"]`).click();},
  mount(name,adapter){return modelPorts.mount(name,typeof adapter==='function'?{mount:adapter}:adapter);},
  showReference(value=true){$('world').classList.toggle('show-reference',value);document.querySelector('.environment').src=value?'./assets/reference.png':'./assets/stage-background.png';},
};
if(new URLSearchParams(location.search).get('reference')==='1')window.courtsideStage.showReference();
