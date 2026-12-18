// Jádro prohlížeče ateliéru: scéna, světlo, načtení GLB, vzhledy, stavy a pohyb.
// Používá ho stránka pro Ondřeje i automatické snímky ke kritice (stejné světlo = stejný obraz).
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

export function createViewer(canvas, opt = {}) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: !!opt.shots });
  renderer.setPixelRatio(opt.shots ? 1 : Math.min(2, window.devicePixelRatio || 1));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.AgXToneMapping;
  renderer.toneMappingExposure = 1.15;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(opt.bg ?? 0x1d2126);
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.03).texture;
  scene.environmentIntensity = 0.55;
  const camera = new THREE.PerspectiveCamera(32, 1, 0.02, 200);
  const controls = new OrbitControls(camera, canvas);
  controls.enableDamping = !opt.shots;
  const sun = new THREE.DirectionalLight(0xfff1dc, 2.6);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.bias = -0.0004;
  sun.shadow.normalBias = 0.02;
  scene.add(sun, sun.target);
  const sky = new THREE.HemisphereLight(0xbcd4ff, 0x4a3f33, 0.45);
  scene.add(sky);
  const ground = new THREE.Mesh(new THREE.CircleGeometry(1, 64),
    new THREE.MeshStandardMaterial({ color: 0x55524c, roughness: 0.95 }));
  ground.rotation.x = -Math.PI / 2;
  ground.receiveShadow = true;
  scene.add(ground);
  const loader = new GLTFLoader();
  const clock = new THREE.Clock();
  let model = null, mixer = null, size = 1, center = new THREE.Vector3();
  const behaviors = [];
  const rigs = {};
  let modeClay = false, modeWire = false;
  const clay = new THREE.MeshStandardMaterial({ color: 0xbdb7ad, roughness: 0.8 });
  const wire = new THREE.MeshBasicMaterial({ color: 0x9fd0ff, wireframe: true });

  function placeLights() {
    const r = size * 1.6;
    const az = typeof sunAz === 'number' ? sunAz : 0.6;
    sun.position.set(center.x + r * Math.sin(az) * 0.95, center.y + r * 0.95, center.z + r * Math.cos(az) * 0.95);
    sun.target.position.copy(center);
    const c = sun.shadow.camera;
    c.left = c.bottom = -size * 0.9; c.right = c.top = size * 0.9;
    c.near = 0.1; c.far = r * 4; c.updateProjectionMatrix();
    ground.scale.setScalar(size * 3.5);
  }

  let staging = null;
  function setStaging(spec) {
    if (staging) { scene.remove(staging); staging.traverse((o) => { o.geometry?.dispose(); o.material?.dispose?.(); }); staging = null; }
    if (!spec?.wall) return;
    const w = spec.wall;
    const shape = new THREE.Shape();
    shape.moveTo(-w.width / 2, 0); shape.lineTo(w.width / 2, 0); shape.lineTo(w.width / 2, w.height); shape.lineTo(-w.width / 2, w.height); shape.lineTo(-w.width / 2, 0);
    const hole = new THREE.Path();
    const [ow, oh] = w.opening;
    hole.moveTo(-ow / 2, 0.0001); hole.lineTo(-ow / 2, oh); hole.lineTo(ow / 2, oh); hole.lineTo(ow / 2, 0.0001); hole.lineTo(-ow / 2, 0.0001);
    shape.holes.push(hole);
    const geo = new THREE.ExtrudeGeometry(shape, { depth: w.thickness, bevelEnabled: false });
    geo.translate(0, 0, -w.thickness / 2);
    const mat = new THREE.MeshStandardMaterial({ color: w.color ?? 0xe9e5dd, roughness: 0.92 });
    staging = new THREE.Mesh(geo, mat);
    staging.castShadow = staging.receiveShadow = true;
    scene.add(staging);
  }

  function setVisible(prefixes, vis) {
    model?.traverse((o) => { if (o.isMesh && prefixes.some((p) => o.name.startsWith(p) || o.parent?.name?.startsWith(p))) o.visible = vis; });
  }

  let sunAz = 0.6, autoRot = false;
  function setSun(az) { sunAz = az; placeLights(); }
  function setAutoRotate(v) { autoRot = v; controls.autoRotate = v; controls.autoRotateSpeed = 0.6; }

  async function load(url, meta = {}) {
    const gltf = await loader.loadAsync(url);
    if (model) dispose(model);
    model = gltf.scene;
    model.traverse((o) => {
      if (o.isMesh) {
        o.castShadow = !/^w_/.test(o.name);
        o.receiveShadow = true;
        o.userData.mat = o.material;
        if (o.material && /^water/.test(o.material.name)) {
          o.castShadow = false;
          o.renderOrder = 2;
          o.material.depthWrite = false;
        }
      }
    });
    scene.add(model);
    setStaging(meta.staging);
    const box = new THREE.Box3().setFromObject(model);
    box.getCenter(center);
    size = box.getSize(new THREE.Vector3()).length() / 2;
    ground.position.y = box.min.y - 0.001;
    placeLights();
    mixer = gltf.animations.length ? new THREE.AnimationMixer(model) : null;
    behaviors.length = 0;
    for (const b of meta.behaviors || []) behaviors.push(b);
    for (const k of Object.keys(rigs)) delete rigs[k];
    for (const j of meta.joints || []) {
      const node = model.getObjectByName(j.node);
      if (node) rigs[j.id] = { ...j, node, rest: node.quaternion.clone(), restPos: node.position.clone(), v: 0, x: 0, target: 0 };
    }
    applyModes();
    return { gltf, box };
  }

  function dispose(root) {
    scene.remove(root);
    root.traverse((o) => {
      if (o.geometry) o.geometry.dispose();
      const m = o.userData.mat || o.material;
      for (const mm of Array.isArray(m) ? m : [m]) {
        if (!mm) continue;
        for (const k of ['map', 'normalMap', 'roughnessMap', 'metalnessMap', 'aoMap', 'emissiveMap']) mm[k]?.dispose();
        mm.dispose();
      }
    });
  }

  function applyModes() {
    if (!model) return;
    model.traverse((o) => {
      if (!o.isMesh) return;
      const water = o.userData.mat && /^water/.test(o.userData.mat.name);
      o.material = modeWire ? wire : (modeClay && !water ? clay : o.userData.mat);
      o.visible = !(modeClay && water && opt.hideWaterInClay);
    });
  }

  function setView(yaw, pitch, dist = 2.6, target = null) {
    const t = target ? new THREE.Vector3(...target) : center;
    const d = size * dist;
    camera.position.set(t.x + d * Math.sin(yaw) * Math.cos(pitch), t.y + d * Math.sin(pitch), t.z + d * Math.cos(yaw) * Math.cos(pitch));
    controls.target.copy(t);
    camera.lookAt(t);
    controls.update();
  }

  function resize(w, h) {
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }

  // pohyb: kloub (pant, posuv) s tlumenou pružinou; cíl nastaví stav nebo tlačítko
  function stepRigs(dt) {
    for (const r of Object.values(rigs)) {
      const k = r.k ?? 40, c = r.c ?? 2 * Math.sqrt(k) * (r.zeta ?? 0.55);
      const a = k * (r.target - r.x) - c * r.v;
      r.v += a * dt; r.x += r.v * dt;
      if (r.limits) { if (r.x < r.limits[0]) { r.x = r.limits[0]; r.v *= -(r.bounce ?? 0.3); } if (r.x > r.limits[1]) { r.x = r.limits[1]; r.v *= -(r.bounce ?? 0.3); } }
      const ax = new THREE.Vector3(...r.axis);
      if (r.type === 'hinge') r.node.quaternion.copy(r.rest).multiply(new THREE.Quaternion().setFromAxisAngle(ax, THREE.MathUtils.degToRad(r.x)));
      else r.node.position.copy(r.restPos).addScaledVector(ax, r.x);
    }
  }

  const tmp = { t: 0 };
  function stepBehaviors(dt) {
    tmp.t += dt;
    if (!model) return;
    for (const b of behaviors) {
      if (b.type === 'uvScroll') {
        model.traverse((o) => {
          const m = o.userData.mat;
          if (!o.isMesh || !m || m.name !== b.material) return;
          for (const key of ['map', 'normalMap']) {
            const tx = m[key];
            if (!tx) continue;
            tx.offset.x = (b.speed[0] * tmp.t) % 1;
            tx.offset.y = (b.speed[1] * tmp.t) % 1;
          }
        });
      } else if (b.type === 'flicker') {
        const l = model.getObjectByName(b.node);
        if (l) l.intensity = b.base * (1 + b.amount * (Math.sin(tmp.t * 13.1) * 0.5 + Math.sin(tmp.t * 7.3 + 1) * 0.3 + Math.sin(tmp.t * 23.7) * 0.2));
      }
    }
  }

  function tick(dt = null) {
    const d = dt ?? Math.min(clock.getDelta(), 1 / 20);
    mixer?.update(d);
    const sub = 4;
    for (let i = 0; i < sub; i++) stepRigs(d / sub);
    stepBehaviors(d);
    controls.update();
    renderer.render(scene, camera);
  }

  return {
    THREE, renderer, scene, camera, controls, sun, ground, load, setView, resize, tick, rigs, setVisible, setSun, setAutoRotate,
    get model() { return model; }, get mixer() { return mixer; }, get size() { return size; }, get center() { return center; },
    setClay(v) { modeClay = v; applyModes(); }, setWire(v) { modeWire = v; applyModes(); },
    info() { return renderer.info; },
  };
}
