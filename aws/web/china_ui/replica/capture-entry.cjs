const assert=require('node:assert/strict');
const {openPage}=require('../qa/browser-client.cjs');
(async()=>{
  const p=await openPage();
  try{
    await p.viewport(1672,941);
    await p.command('Page.navigate',{url:'http://127.0.0.1:4176/'});
    await p.waitFor('Boolean(window.courtsideStage)');
    await p.waitFor('Array.from(document.images).every(i=>i.complete && i.naturalWidth>0)');
    await p.waitFor('Boolean(window.courtsideStage.models)');
    const ports=await p.evaluate(`(async()=>{
      const api=courtsideStage.models;
      const packet=await (await fetch('./contracts/tactical_board.example.json')).json();
      let courtPacket,assets,camera,disposed=false;
      const detach2D=api.mount2D({mount(host){host.textContent='2D';},update(p){courtPacket=p;}});
      api.set2DState(packet);
      const detach3D=api.mount3D({mount(host){host.textContent='3D';},setAssets(value){assets=value;},setCamera(name){camera=name;},dispose(){disposed=true;}});
      api.set3DAssets({assetManifest:{clips:[]},assetBaseUrl:'/models/',timeline:{schema_version:'durant_timeline.v1'}});
      courtsideStage.setHeroCamera('top');
      const result={court:JSON.stringify(courtPacket)===JSON.stringify(packet),hero:assets.assetBaseUrl==='/models/'&&camera==='top',hosts:document.querySelectorAll('.model-mount').length};
      detach2D();detach3D();courtsideStage.setHeroCamera('broadcast');
      return {...result,disposed,remaining:document.querySelectorAll('.model-mount').length,webgl:!!document.querySelector('canvas')};
    })()`);
    assert.deepEqual(ports,{court:true,hero:true,hosts:2,disposed:true,remaining:0,webgl:false});
    const allPorts=await p.evaluate(`(()=>{
      const api=courtsideStage.modules;
      const names=['video','court','hero','probability','comparison','intent','decision','stats','shots'];
      return names.map(name=>{
        let received,status,disposed=false;
        const detach=api.mount(name,{mount(host){host.textContent=name;},update(packet){received=packet;},setStatus(value){status=value.status;},dispose(){disposed=true;}});
        const original={run_id:'check-run',revision:'r1',timestamp:2,source:'verification',value:7};
        api.update(name,original);original.value=99;api.setStatus(name,'ready');
        const correct=received.value===7&&api.getState(name).value===7&&status==='ready';
        detach();return {name,correct,disposed};
      });
    })()`);
    assert.equal(allPorts.length,9);assert.ok(allPorts.every(result=>result.correct&&result.disposed),JSON.stringify(allPorts));
    const poster=await p.evaluate(`new Promise(resolve=>{const i=new Image();i.onload=()=>resolve(i.naturalWidth);i.onerror=()=>resolve(0);i.src=document.getElementById('matchVideo').poster;})`);
    assert.ok(poster>0);
    await p.screenshot('replica/artifacts/desktop-1672.png');
    assert.deepEqual(p.exceptions,[]);
    console.log('All nine module ports: mount, update, source metadata, cached snapshot, status and dispose verified.');
  }finally{await p.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
