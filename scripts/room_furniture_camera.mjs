import * as T from 'three';
import { GLTFLoader } from '/three/examples/jsm/loaders/GLTFLoader.js';

const EDGE = 160;
const renderer = new T.WebGLRenderer({alpha: true, antialias: true, preserveDrawingBuffer: true});
renderer.setPixelRatio(1);
renderer.setClearColor(0,0);
renderer.setSize(EDGE,EDGE,false);
const loader = new GLTFLoader();
const sheet = document.createElement('canvas');
sheet.width = EDGE * 4;
sheet.height = EDGE;
const ctx = sheet.getContext('2d');
const tilt = 18 * Math.PI / 180;
const cameraAxis = new T.Vector3(0,Math.cos(tilt),Math.sin(tilt));

window.drawFurniture = async (url, baseQuarter) => {
  const {scene: object} = await loader.loadAsync(url);
  const world = new T.Scene();
  const pivot = new T.Group();
  pivot.add(object);
  world.add(pivot,new T.HemisphereLight(0xffffff,0xc9c2cc,1.9));
  const key = new T.DirectionalLight(0xffffff,1.8);
  key.position.set(-2,5,2);
  world.add(key);
  const materials = new Set(), textures = new Set(), geometries = new Set();
  object.traverse(node => {
    if (!node.isMesh) return;
    node.frustumCulled = false;
    geometries.add(node.geometry);
    for (const material of Array.isArray(node.material) ? node.material : [node.material]) {
      materials.add(material);
      for (const v of Object.values(material)) if (v?.isTexture) textures.add(v);
      if (material.map) {
        material.map.magFilter = T.NearestFilter;
        material.map.minFilter = T.NearestFilter;
        material.map.needsUpdate = true;
      }
    }
  });

  ctx.clearRect(0,0,sheet.width,sheet.height);
  try {
    for (let dir=0; dir<4; dir++) {
      // Grid X grows to the right and Z to the bottom of the plan. The native
      // placement rotation uses a quarter-turn about positive world Y.
      pivot.rotation.y=(baseQuarter+dir)*Math.PI/2;
      world.updateMatrixWorld(true);
      object.traverse(m=>{if(m.isSkinnedMesh){m.skeleton.update();m.computeBoundingBox();}});
      const box = new T.Box3().setFromObject(pivot,true);
      if (box.isEmpty()) throw Error('Furniture mesh is empty');
      const center=box.getCenter(new T.Vector3());
      const extent=box.getSize(new T.Vector3());
      const span=Math.max(extent.x, extent.z*Math.cos(tilt)+extent.y*Math.sin(tilt),0.001)*1.024;
      const dist=extent.length()*2+1;
      const cam=new T.OrthographicCamera(-span/2,span/2,span/2,-span/2,dist/1000,dist*4);
      cam.position.copy(center).addScaledVector(cameraAxis,dist);
      cam.lookAt(center);
      renderer.render(world,cam);
      ctx.drawImage(renderer.domElement,dir*EDGE,0);
    }
    return sheet.toDataURL('image/png').split(',')[1];
  } finally {
    geometries.forEach(x=>x.dispose());
    materials.forEach(x=>x.dispose());
    textures.forEach(x=>{x.dispose();x.source.data?.close?.();});
  }
};
