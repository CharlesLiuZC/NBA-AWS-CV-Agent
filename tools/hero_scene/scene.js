import * as THREE from 'three';

// Local presentation coordinates: X = baseline width, Y = height, Z = length.
// Canonical court metres: [x,y,z] -> [x-7.62, z, y-14.3256].
export const FT = 0.3048;
export const COURT = {width:50*FT,length:94*FT,rimHeight:10*FT,rimInset:5.25*FT};
const color = {ink:0x466363,line:0x9db1a9,blue:0x3074da,red:0xcf5a56};
const UP = new THREE.Vector3(0,1,0);
const mat = (c,extra={}) => new THREE.MeshStandardMaterial({color:c,roughness:0.8,...extra});
const v = p => new THREE.Vector3(...p);

function mesh(g,m,parent,name,pos=[0,0,0]) {
 const o=new THREE.Mesh(g,m);o.name=name;o.position.set(...pos);o.castShadow=true;o.receiveShadow=true;parent.add(o);return o;
}
function rod(parent,name,a,b,r,m) {
 const d=v(b).sub(v(a));
 const o=mesh(new THREE.CylinderGeometry(r,r,d.length(),10),m,parent,name);
 o.position.copy(v(a).add(v(b)).multiplyScalar(0.5));o.quaternion.setFromUnitVectors(UP,d.normalize());return o;
}
function stroke(parent,name,points,c=color.line,width=0.015) {
 const curve=new THREE.CatmullRomCurve3(points.map(v),false,'centripetal');
 return mesh(new THREE.TubeGeometry(curve,Math.max(points.length,24),width,6,false),mat(c),parent,name);
}
function flatLine(parent,name,pts,c=color.line,w=0.014) {
 const m=mat(c);
 const g=new THREE.Group();g.name=name;parent.add(g);
 for(let i=1;i<pts.length;i++)rod(g,name+'-'+i,[pts[i-1][0],0.013,pts[i-1][1]],[pts[i][0],0.013,pts[i][1]],w,m);
 return g;
}
function arc2(cx,cz,r,a,b,n=70){return Array.from({length:n+1},(_,i)=>[cx+r*Math.cos(a+(b-a)*i/n),cz+r*Math.sin(a+(b-a)*i/n)]);}

export function buildCourt(){
 const g=new THREE.Group();g.name='NBA_standard_court_original';
 g.userData={evidence_kind:'illustrative',dimensions_source:'NBA Rule No.1',venue:'generic',units:'m'};
 const w=COURT.width/2,l=COURT.length/2;
 mesh(new THREE.BoxGeometry(COURT.width+1.7,0.26,COURT.length+1.7),mat(0xe1e8de),g,'platform',[0,-0.16,0]);
 const floor=mesh(new THREE.BoxGeometry(COURT.width,0.07,COURT.length),mat(0xfffefa),g,'floor',[0,-0.035,0]);
 floor.castShadow=false;
 flatLine(g,'bounds',[[-w,-l],[w,-l],[w,l],[-w,l],[-w,-l]],0x708b80,0.023);
 flatLine(g,'midcourt',[[-w,0],[w,0]]);
 flatLine(g,'center-circle',arc2(0,0,6*FT,0,Math.PI*2));
 for(const side of [-1,1]){
  const baseline=side*l, rimZ=side*(l-COURT.rimInset), ftZ=side*(l-19*FT);
  const paint=mesh(new THREE.PlaneGeometry(16*FT,19*FT),mat(0xe9f0e8),g,'paint-'+side,[0,0.006,side*(l-9.5*FT)]);paint.rotation.x=-Math.PI/2;paint.castShadow=false;
  flatLine(g,'key-'+side,[[-8*FT,baseline],[-8*FT,ftZ],[8*FT,ftZ],[8*FT,baseline]]);
  flatLine(g,'free-throw-circle-'+side,arc2(0,ftZ,6*FT,0,Math.PI*2));
  const radius=23.75*FT,dx=22*FT,dy=Math.sqrt(radius*radius-dx*dx);
  const joinZ=rimZ-side*dy;
  flatLine(g,'corner-left-'+side,[[-22*FT,baseline],[-22*FT,joinZ]]);
  flatLine(g,'corner-right-'+side,[[22*FT,baseline],[22*FT,joinZ]]);
  const a=Math.acos(dx/radius);
  const pts=Array.from({length:81},(_,i)=>{const t=a+(Math.PI-2*a)*i/80;return [radius*Math.cos(t),rimZ-side*radius*Math.sin(t)];});
  flatLine(g,'three-arc-'+side,pts,0x7e9c8e,0.019);
  const restricted=Array.from({length:41},(_,i)=>{const t=Math.PI*i/40;return [4*FT*Math.cos(t),rimZ-side*4*FT*Math.sin(t)];});
  flatLine(g,'restricted-'+side,restricted);
  const boardZ=side*(l-4*FT),supportZ=side*(l+0.5);
  mesh(new THREE.BoxGeometry(6*FT,3.5*FT,0.065),mat(0xf3f8f8,{transparent:true,opacity:0.5,depthWrite:false}),g,'backboard-'+side,[0,3.6576,boardZ]);
  rod(g,'post-'+side,[0,0,supportZ],[0,3.7,supportZ],0.085,mat(0x839992));
  rod(g,'arm-'+side,[0,3.7,supportZ],[0,3.7,boardZ],0.07,mat(0x839992));
  const rim=mesh(new THREE.TorusGeometry(0.2286,0.013,8,40),mat(0xc6773c),g,'rim-'+side,[0,COURT.rimHeight,rimZ]);rim.rotation.x=Math.PI/2;
  // Mesh net, geometric only. It does not implement collision/cloth physics.
  for(let k=0;k<12;k++){const a=k*Math.PI/6,b=a+0.19;rod(g,'net-'+side+'-'+k,[Math.cos(a)*0.222,COURT.rimHeight,rimZ+Math.sin(a)*0.222],[Math.cos(b)*0.13,COURT.rimHeight-0.43,rimZ+Math.sin(b)*0.13],0.0035,mat(0xc5d0c8));}
 }
 return g;
}

// Original joint proxies: not photorealistic athletes, not estimated match poses.
const SEGMENTS=[['pelvis','chest',0.16],['chest','neck',0.12],['neck','head',0.075],['chest','ls',0.08],['chest','rs',0.08],['ls','le',0.075],['le','lw',0.055],['rs','re',0.075],['re','rw',0.055],['pelvis','lh',0.10],['pelvis','rh',0.10],['lh','lk',0.095],['lk','la',0.066],['rh','rk',0.095],['rk','ra',0.066]];
export function pose(mode='idle',phase=0){
 const p={pelvis:[0,0.98,0],chest:[0,1.48,0],neck:[0,1.66,0],head:[0,1.83,0],ls:[-0.25,1.51,0],rs:[0.25,1.51,0],le:[-0.38,1.2,-0.06],re:[0.38,1.2,-0.06],lw:[-0.37,0.98,-0.12],rw:[0.37,0.98,-0.12],lh:[-0.14,0.97,0],rh:[0.14,0.97,0],lk:[-0.17,0.52,-0.03],rk:[0.17,0.52,-0.03],la:[-0.19,0.08,0],ra:[0.19,0.08,0]};
 if(mode==='shoot'){
  p.le=[-0.30,1.83,-0.06];p.re=[0.18,1.90,-0.08];p.lw=[-0.17,2.23,-0.18];p.rw=[0.13,2.25,-0.24];
  const jump=0.26*Math.max(0,1-phase/0.7);for(const k in p)p[k][1]+=jump;
 }else if(mode==='contest'){
  p.le=[-0.36,1.9,-0.05];p.re=[0.38,1.83,-0.04];p.lw=[-0.41,2.30,-0.15];p.rw=[0.46,2.24,-0.15];p.lk[0]-=0.1;p.rk[0]+=0.1;
 }else if(mode==='screen'){
  p.le=[-0.39,1.22,-0.10];p.re=[0.39,1.22,-0.10];p.lw=[-0.19,1.14,-0.24];p.rw=[0.19,1.14,-0.24];p.la[0]=-0.33;p.ra[0]=0.33;
 }else if(mode==='run'){
  const a=Math.sin(phase*6)*0.24;p.lk[2]=a;p.rk[2]=-a;p.la[2]=a*1.7;p.ra[2]=-a*1.7;p.le[2]=-a;p.re[2]=a;p.lw[2]=-a*1.5;p.rw[2]=a*1.5;
 }
 return p;
}
export function createAthlete(id,side,number){
 const g=new THREE.Group();g.name=id;g.userData={entity_ref:id,representation:'joint_proxy',evidence_kind:'illustrative',skeleton_schema:'hero_proxy_v1'};
 const m=mat(side==='offense'?color.blue:color.red),skin=mat(0xe5d4c0),dark=mat(0x385056);
 const segments=SEGMENTS.map(([a,b,r])=>({a,b,mesh:mesh(new THREE.CylinderGeometry(r,r,1,10),a==='neck'||['le','re'].includes(a)?skin:m,g,a+'__'+b)}));
 const joints={};for(const key of ['head','lw','rw','la','ra'])joints[key]=mesh(new THREE.SphereGeometry(key==='head'?0.14:0.065,12,10),key.includes('a')?dark:skin,g,key);
 // Jersey number on a transparent plane, facing with the player.
 const c=document.createElement('canvas');c.width=128;c.height=128;const cx=c.getContext('2d');cx.fillStyle='white';cx.font='bold 88px sans-serif';cx.textAlign='center';cx.fillText(number,64,96);
 const tex=new THREE.CanvasTexture(c);tex.colorSpace=THREE.SRGBColorSpace;
 const numberMesh=mesh(new THREE.PlaneGeometry(0.25,0.25),new THREE.MeshBasicMaterial({map:tex,transparent:true,side:THREE.DoubleSide}),g,'jersey-number',[0,1.39,-0.168]);numberMesh.castShadow=false;
 const footprint=mesh(new THREE.RingGeometry(0.36,0.39,40),new THREE.MeshBasicMaterial({color:side==='offense'?color.blue:color.red,transparent:true,opacity:0.38,side:THREE.DoubleSide}),g,'footprint',[0,0.026,0]);footprint.rotation.x=-Math.PI/2;
 return {group:g,applyPose(p){for(const s of segments){const a=v(p[s.a]),b=v(p[s.b]),d=b.clone().sub(a);s.mesh.position.copy(a.add(b).multiplyScalar(0.5));s.mesh.scale.y=d.length();s.mesh.quaternion.setFromUnitVectors(UP,d.normalize());}for(const [key,o]of Object.entries(joints))o.position.set(...p[key]);numberMesh.position.y=p.chest[1]-0.08;}};
}
export function buildDemo(){
 const g=new THREE.Group();g.name='synthetic_hero_scene';g.userData={fixture:true,source:'original_synthetic_example',official_xfg:null,official_gravity:null};g.add(buildCourt());
 const setup=[['O1','offense','1',-1.7,5.8,'shoot',0],['O2','offense','2',-5.5,10.8,'idle',-0.6],['O3','offense','3',5.5,10.3,'idle',0.6],['O4','offense','4',2.8,4.5,'run',0.2],['O5','offense','5',-0.1,7.0,'screen',-0.8],['D1','defense','1',-1.3,6.85,'contest',Math.PI],['D2','defense','2',-4.5,9.6,'idle',2.5],['D3','defense','3',4.6,9.1,'idle',3.9],['D4','defense','4',2.3,5.7,'run',3.2],['D5','defense','5',0.35,8.25,'contest',2.2]];
 const athletes=setup.map(([id,side,n,x,z,mode,yaw])=>{const a=createAthlete(id,side,n);a.group.position.set(x,0,z);a.group.rotation.y=yaw;a.applyPose(pose(mode));g.add(a.group);return {...a,base:[x,z],mode};});
 const ball=mesh(new THREE.SphereGeometry(0.12,24,16),mat(0xcf7b3d),g,'ball');
 const fields=new THREE.Group();fields.name='illustrative_spacing';g.add(fields);
 const zones=[[-4.7,9.0,2.7,2.0,0x4689e0],[2.0,8.8,3.0,2.4,0x6e7e7e]];
 for(const [x,z,rx,rz,c]of zones){const f=mesh(new THREE.CircleGeometry(1,60),new THREE.MeshBasicMaterial({color:c,transparent:true,opacity:0.10,depthWrite:false,side:THREE.DoubleSide}),fields,'space-kernel',[x,0.037,z]);f.rotation.x=-Math.PI/2;f.scale.set(rx,rz,1);f.castShadow=false;}
 const [release,aim]=[[-1.7,2.55,6.02],[0,COURT.rimHeight,COURT.length/2-COURT.rimInset]];
 const heading=Math.atan2(aim[2]-release[2],aim[0]-release[0]);
 const position=(t,angle=52,speed=8.5)=>{const a=angle*Math.PI/180;return [release[0]+speed*Math.cos(a)*Math.cos(heading)*t,release[1]+speed*Math.sin(a)*t-0.5*9.80665*t*t,release[2]+speed*Math.cos(a)*Math.sin(heading)*t];};
 const trajectories=new THREE.Group();trajectories.name='physical_scenario_branches';trajectories.userData={meaning:'sensitivity_scenarios_not_probability',as_of:'synthetic_release'};g.add(trajectories);
 for(const angle of [46,52,58])for(const speed of [7.8,8.5,9.2]){
  const pts=[];for(let t=0;t<2.6;t+=0.035){const p=position(t,angle,speed);if(p[1]<0)break;pts.push(p);}
  const main=angle===52&&speed===8.5;
  const line=stroke(trajectories,'branch-'+angle+'-'+speed,pts,main?0xd59043:0xd9c8ab,main?0.024:0.010);
  line.userData={evidence_kind:'illustrative',release_height_m:2.55,angle_deg:angle,speed_mps:speed};line.castShadow=false;
 }
 const main=trajectories.children.find(o=>o.name==='branch-52-8.5');
 function update(t){for(const a of athletes){a.applyPose(pose(a.mode,t));a.group.position.set(a.base[0],0,a.base[1]);if(a.mode==='run'){a.group.position.z-=Math.min(t,1.4)*0.7;}}
  const p=position(t);ball.visible=p[1]>=0;ball.position.set(...p);
 }
 update(0);
 return {group:g,athletes,fields,trajectories,main,ball,update};
}
