/** Framework ports only. Renderers and the reviewed video sync bridge are supplied by the model package. */
export function createModelPorts({slots,video,onUpdate=()=>{}}) {
  const mounted = new Map();
  const packets = new Map();
  let currentLayers={},currentCamera='broadcast';
  let tacticalState=null, heroAssets=null, syncBridge=null, generation=0;
  function stopSync(){generation++;syncBridge?.dispose();syncBridge=null;}
  function unmount(name){
    const current=mounted.get(name);if(!current)return;
    if(name==='hero')stopSync();
    try{current.adapter.dispose?.();}finally{current.host.remove();slots[name].classList.remove('has-external-model');mounted.delete(name);}
  }
  function mount(name,adapter){
    if(!slots[name])throw new TypeError('Unknown module: '+name);
    if(typeof adapter?.mount!=='function')throw new TypeError('A synchronous mount(container) callback is required');
    unmount(name);
    const host=document.createElement('div');host.className='model-mount';slots[name].append(host);
    try{adapter.mount(host,{video,name});}catch(error){host.remove();throw error;}
    slots[name].classList.add('has-external-model');mounted.set(name,{adapter,host});
    try{
      if(packets.has(name))adapter.update?.(structuredClone(packets.get(name)));
      adapter.setLayers?.({...currentLayers});
      if(name==='hero')adapter.setCamera?.(currentCamera);
    }catch(error){unmount(name);throw error;}
    return ()=>{if(mounted.get(name)?.host===host)unmount(name);};
  }
  function update(name,packet){
    if(!slots[name])throw new TypeError('Unknown module: '+name);
    const snapshot=structuredClone(packet);packets.set(name,snapshot);
    mounted.get(name)?.adapter.update?.(structuredClone(snapshot));
    onUpdate(name,structuredClone(snapshot));
    dispatchEvent(new CustomEvent('courtside:data',{detail:{module:name,packet:structuredClone(snapshot)}}));
  }
  return {
    names:Object.freeze(Object.keys(slots)),mount,unmount,update,
    getState(name){return packets.has(name)?structuredClone(packets.get(name)):null;},
    on(event,callback){
      if(typeof callback!=='function')throw new TypeError('An event callback is required');
      const handler=e=>callback(e.detail);addEventListener('courtside:'+event,handler);
      return ()=>removeEventListener('courtside:'+event,handler);
    },
    setStatus(name,status,message=''){
      if(!slots[name]||!['idle','loading','ready','empty','error'].includes(status))throw new TypeError('Unknown module or status');
      slots[name].dataset.status=status;mounted.get(name)?.adapter.setStatus?.({status,message});
      dispatchEvent(new CustomEvent('courtside:status',{detail:{module:name,status,message}}));
    },
    contracts:{court:'tactical_board.v1',courtUnits:'feet; x=0..50, y=0..47',hero:'durant_timeline.v1',heroCoordinates:'Y-up metres, forward +Z'},
    mount2D(adapter){const detach=mount('court',adapter);if(tacticalState)adapter.update?.(tacticalState);return detach;},
    set2DState(packet){
      if(packet?.schema_version!=='tactical_board.v1')throw new TypeError('Expected tactical_board.v1');
      // Preserve run/revision, source references, positions, missing data and all layers.
      // Never reinterpret this half-court feet packet as normalized UI coordinates.
      tacticalState=structuredClone(packet);update('court',tacticalState);
    },
    mount3D(adapter){const detach=mount('hero',adapter);if(heroAssets)adapter.setAssets?.(heroAssets);return detach;},
    set3DAssets({assetManifest,assetBaseUrl,timeline=null}){
      if(timeline&&timeline.schema_version!=='durant_timeline.v1')throw new TypeError('Expected durant_timeline.v1');
      stopSync();heroAssets=structuredClone({assetManifest,assetBaseUrl,timeline});mounted.get('hero')?.adapter.setAssets?.(structuredClone(heroAssets));update('hero',heroAssets);
    },
    setCamera(name){currentCamera=name;mounted.get('hero')?.adapter.setCamera?.(name);dispatchEvent(new CustomEvent('courtside:camera',{detail:{camera:name}}));},
    setLayers(layers){currentLayers={...layers};for(const {adapter} of mounted.values())adapter.setLayers?.({...layers});},
    async bindVideoSync({bindVideoSync,...options}){
      if(typeof bindVideoSync!=='function')throw new TypeError('Supply bindVideoSync from the attachment video_sync_bridge.mjs');
      stopSync();const request=generation;
      // The package owns hash/identity/phase validation and rVFC.mediaTime sampling.
      // Callers supply prepareClip, onSample, onClear, onError, loadedVideo and reviewed timeline.
      const bridge=await bindVideoSync({...options,video});
      if(request!==generation){bridge.dispose();throw new Error('Video sync binding was superseded');}
      syncBridge=bridge;return bridge; // Explicit bridge.start() after successful binding.
    },
    stopSync,
    dispose(){stopSync();for(const name of [...mounted.keys()])unmount(name);},
  };
}
