import * as THREE from 'three';
import {OrbitControls} from './vendor/OrbitControls.js';
import {GLTFExporter} from './vendor/GLTFExporter.js';
import {buildDemo} from './scene.js';

const el=document.getElementById('viewport');
try {
 const scene=new THREE.Scene();scene.background=new THREE.Color(0xf7f9f5);
 const camera=new THREE.PerspectiveCamera(39,1,0.1,180);camera.position.set(23,25,35);
 const renderer=new THREE.WebGLRenderer({antialias:true,alpha:false,preserveDrawingBuffer:true});renderer.setPixelRatio(Math.min(devicePixelRatio,2));renderer.shadowMap.enabled=true;renderer.shadowMap.type=THREE.PCFSoftShadowMap;renderer.outputColorSpace=THREE.SRGBColorSpace;renderer.toneMapping=THREE.ACESFilmicToneMapping;renderer.toneMappingExposure=1.25;el.prepend(renderer.domElement);
 scene.add(new THREE.HemisphereLight(0xffffff,0xc5cebd,3));
 const key=new THREE.DirectionalLight(0xfff9ee,3.2);key.position.set(8,24,8);key.castShadow=true;key.shadow.mapSize.set(2048,2048);Object.assign(key.shadow.camera,{left:-20,right:20,top:20,bottom:-20,near:0.5,far:70});key.shadow.normalBias=0.035;key.shadow.bias=-0.00015;scene.add(key);
 const ground=new THREE.Mesh(new THREE.PlaneGeometry(250,250),new THREE.ShadowMaterial({color:0x455446,opacity:0.13}));ground.rotation.x=-Math.PI/2;ground.position.y=-0.3;ground.receiveShadow=true;scene.add(ground);
 const demo=buildDemo();scene.add(demo.group);
 const controls=new OrbitControls(camera,renderer.domElement);controls.target.set(0,0,2);controls.enableDamping=true;controls.dampingFactor=0.08;controls.minDistance=5;controls.maxDistance=65;controls.maxPolarAngle=Math.PI/2-0.035;controls.autoRotateSpeed=0.65;
 const time=document.getElementById('time'),play=document.getElementById('play'),status=document.getElementById('mode');let playing=false,t=0,last=performance.now();
 function setTime(value){t=Number(value);time.value=t;document.getElementById('timevalue').textContent='+'+t.toFixed(2)+' s';demo.update(t);}
 function stop(){playing=false;play.textContent='播放示意';status.textContent=t===0?'出手定格':'示意暂停';}
 play.onclick=()=>{playing=!playing;if(t>=2.4)setTime(0);play.textContent=playing?'暂停示意':'播放示意';status.textContent=playing?'合成动作播放':'示意暂停';};
 document.getElementById('freeze').onclick=()=>{stop();setTime(0);status.textContent='出手定格';};time.oninput=()=>{stop();setTime(time.value);};
 document.querySelectorAll('[data-camera]').forEach(b=>b.onclick=()=>{const mode=b.dataset.camera;const c={orbit:[[23,25,35],[0,0,2]],rim:[[1.2,6.5,18],[0,1.5,7]],top:[[0,36,5],[0,0,5]]}[mode];camera.position.set(...c[0]);controls.target.set(...c[1]);controls.update();});
 function toggle(id,fn){const b=document.getElementById(id);b.onclick=()=>{const enabled=b.getAttribute('aria-pressed')!=='true';b.setAttribute('aria-pressed',String(enabled));fn(enabled);};}
 toggle('orbit',x=>controls.autoRotate=x);toggle('fields',x=>demo.fields.visible=x);toggle('bundle',x=>demo.trajectories.children.forEach(p=>p.visible=x||p===demo.main));
 document.getElementById('export').onclick=async()=>{
  const b=document.getElementById('export');b.disabled=true;b.textContent='正在导出…';
  try{demo.group.updateMatrixWorld(true);const glb=await new GLTFExporter().parseAsync(demo.group,{binary:true});const u=URL.createObjectURL(new Blob([glb],{type:'model/gltf-binary'}));const a=document.createElement('a');a.href=u;a.download='courtside-synthetic-scene.glb';a.click();setTimeout(()=>URL.revokeObjectURL(u),2000);b.textContent='再次导出 .glb';}
  catch(e){b.textContent='导出失败';console.error(e);}finally{b.disabled=false;}
 };
 new ResizeObserver(()=>{const w=el.clientWidth,h=el.clientHeight;renderer.setSize(w,h);camera.aspect=w/h;camera.updateProjectionMatrix();}).observe(el);
 function frame(now){const dt=Math.min(0.04,(now-last)/1000);last=now;if(playing){setTime(Math.min(2.4,t+dt));if(t>=2.4)stop();}controls.update();renderer.render(scene,camera);requestAnimationFrame(frame);}requestAnimationFrame(frame);
 window.heroDemo={fixture:true,renderer,scene,demo,camera,controls,setTime};
} catch(e){const msg=document.createElement('div');msg.className='error';msg.textContent='3D 预览未能启动：'+e.message+'。请检查浏览器 WebGL 支持和本地 vendor 文件。';el.append(msg);console.error(e);}
