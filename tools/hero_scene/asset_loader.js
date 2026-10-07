import * as THREE from 'three';
import {GLTFLoader} from './vendor/loaders/GLTFLoader.js';

// Optional HQ path. The existing viewer deliberately remains independent of it;
// production pages call this only after manifest/hash/license checks succeed.
export async function loadSceneAsset(url, {onProgress} = {}) {
  const loader = new GLTFLoader();
  const gltf = await loader.loadAsync(url, onProgress);
  gltf.scene.traverse((node) => {
    if (node.isMesh) {
      node.castShadow = true;
      node.receiveShadow = true;
    }
  });
  return {
    scene: gltf.scene,
    animations: gltf.animations,
    mixers: gltf.animations.length ? [new THREE.AnimationMixer(gltf.scene)] : [],
    userData: {source: 'versioned_manifest_asset', url}
  };
}
