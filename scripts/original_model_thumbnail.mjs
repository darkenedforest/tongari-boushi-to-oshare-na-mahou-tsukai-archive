import * as T from 'three';
import { GLTFLoader } from '/three/examples/jsm/loaders/GLTFLoader.js';

const renderer = new T.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1);
renderer.setClearColor(0, 0);
renderer.setSize(192, 192, false);
const loader = new GLTFLoader();

window.renderOriginal = async (url, pose) => {
  const gltf = await loader.loadAsync(url);
  const scene = new T.Scene();
  const root = gltf.scene;
  scene.add(root);
  const key = new T.DirectionalLight(0xffffff, 2);
  key.position.set(2, 3, 4);
  const rim = new T.DirectionalLight(0xffd6e7, .8);
  rim.position.set(-3, 2, -2);
  scene.add(new T.HemisphereLight(0xffffff, 0xd9c7ff, 1.6), key, rim);
  const meshes = [], materials = new Set(), textures = new Set(), geometries = new Set();
  root.traverse(object => {
    if (!object.isMesh) return;
    object.frustumCulled = false;
    meshes.push(object);
    geometries.add(object.geometry);
    for (const material of Array.isArray(object.material) ? object.material : [object.material]) {
      materials.add(material);
      if (material.map) {
        textures.add(material.map);
        material.map.magFilter = T.NearestFilter;
        material.map.minFilter = T.NearestFilter;
        material.map.needsUpdate = true;
      }
    }
  });
  let subject = root;
  if (pose.status === 'native_motion') {
    const clip = gltf.animations.find(c => c.name === pose.clip);
    if (!clip) throw Error('Missing source animation '+pose.clip);
    const mixer = new T.AnimationMixer(root);
    const action = mixer.clipAction(clip).reset().setLoop(T.LoopOnce, 1);
    action.clampWhenFinished = true;
    action.play();
    mixer.setTime(pose.time);
  } else if (pose.status === 'native_shape') {
    const source = meshes.find((m,i) => (gltf.parser.associations.get(m)?.primitives ?? i) === pose.shape);
    if (!source) throw Error('Missing source shape '+pose.shape);
    root.visible = false;
    subject = new T.Mesh(source.geometry,source.material);
    scene.add(subject);
  } else {
    throw Error('Unknown preview pose');
  }
  subject.updateMatrixWorld(true);
  for (const mesh of meshes) if (mesh.isSkinnedMesh) { mesh.skeleton.update(); mesh.computeBoundingBox(); }
  const bounds = new T.Box3().setFromObject(subject,true);
  const size = Math.max(bounds.getSize(new T.Vector3()).length(), 1e-5);
  const target = bounds.getCenter(new T.Vector3());
  const camera = new T.PerspectiveCamera(35,1,size/200,size*10);
  camera.position.copy(target).addScaledVector(new T.Vector3(...pose.direction).normalize(),size*1.6);
  camera.lookAt(target);
  const [x,y,extent] = pose.crop;
  camera.setViewOffset(192,192,x,y,extent,extent);
  renderer.render(scene,camera);
  const png = renderer.domElement.toDataURL('image/png').split(',')[1];
  geometries.forEach(g => g.dispose());
  materials.forEach(m => m.dispose());
  textures.forEach(t => { t.dispose(); t.source.data?.close?.(); });
  return png;
};
