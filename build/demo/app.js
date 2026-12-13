/* =====================================================================
   Linux-Based Intelligent Waste Sorting Robot — 3D demo
   Pure Three.js (UMD build bundled inline). No external requests.
   ===================================================================== */
(function () {
  'use strict';

  // ------------------------------------------------------------ palette
  const C = {
    bg:        0x061320,
    floor:     0x0a1826,
    grid:      0x14293d,
    beltDark:  0x11181f,
    steel:     0xc9d4e0,
    steelDark: 0x33475c,
    white:     0xf2f5f9,
    blue:      0x146bd6,
    blueDeep:  0x0e4fa0,
    green:     0x10a36f,
    joint:     0x1b2a3a,
    paper:     0x2f6fd0,
    plastic:   0x10a36f,
    metal:     0x7b8794,
    glass:     0x1fa89b
  };

  const CLASSES = {
    plastic: { label: 'PLASTIC', color: '#4fc3f7', bin: 1 },
    paper:   { label: 'PAPER',   color: '#f0b46a', bin: 0 },
    metal:   { label: 'METAL',   color: '#c3cfdc', bin: 2 },
    glass:   { label: 'GLASS',   color: '#3ddcc8', bin: 3 }
  };

  const BELT = { y: 0.92, x0: -5.4, x1: 2.9, halfW: 0.52, speed: 0.95 };
  const DETECT_X = -2.15;
  const PICK_X = 0.05;
  const SKIP_X = 1.45;
  const ROBOT = { x: 0.0, z: -1.28, sh: 1.16, L1: 1.05, L2: 0.95, tool: 0.34 };
  const BINS = [
    { x: -0.80, z: 1.34, color: C.paper,   name: 'PAPER' },
    { x: -0.27, z: 1.34, color: C.plastic, name: 'PLASTIC' },
    { x:  0.27, z: 1.34, color: C.metal,   name: 'METAL' },
    { x:  0.80, z: 1.34, color: C.glass,   name: 'GLASS' }
  ];
  const BIN_W = 0.46, BIN_D = 0.52, BIN_H = 0.60;

  // ------------------------------------------------------------ renderer
  const canvasEl = document.getElementById('scene');
  const renderer = new THREE.WebGLRenderer({ canvas: canvasEl, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.06;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(C.bg);
  scene.fog = new THREE.Fog(C.bg, 12, 26);

  const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 100);

  // ------------------------------------------------------------ lights
  scene.add(new THREE.HemisphereLight(0xbcd6ff, 0x08131e, 0.85));

  const key = new THREE.DirectionalLight(0xffffff, 2.5);
  key.position.set(4.6, 8.4, 4.2);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  key.shadow.camera.near = 1;
  key.shadow.camera.far = 26;
  const d = 7.5;
  key.shadow.camera.left = -d; key.shadow.camera.right = d;
  key.shadow.camera.top = d; key.shadow.camera.bottom = -d;
  key.shadow.bias = -0.0006;
  key.shadow.normalBias = 0.02;
  scene.add(key);

  const rimBlue = new THREE.DirectionalLight(0x2f7bff, 1.5);
  rimBlue.position.set(-6, 4.2, -5);
  scene.add(rimBlue);

  const rimGreen = new THREE.DirectionalLight(0x1fd39a, 0.85);
  rimGreen.position.set(3, 2.2, 6.5);
  scene.add(rimGreen);

  // ------------------------------------------------------------ helpers
  const M = (opts) => new THREE.MeshStandardMaterial(opts);

  function box(w, h, d, mat, x, y, z, parent) {
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat);
    m.position.set(x || 0, y || 0, z || 0);
    m.castShadow = true; m.receiveShadow = true;
    (parent || scene).add(m);
    return m;
  }
  function cyl(rt, rb, h, mat, x, y, z, parent, seg) {
    const m = new THREE.Mesh(new THREE.CylinderGeometry(rt, rb, h, seg || 24), mat);
    m.position.set(x || 0, y || 0, z || 0);
    m.castShadow = true; m.receiveShadow = true;
    (parent || scene).add(m);
    return m;
  }
  function rr(x, y, w, h, r) {
    const p = new THREE.Shape();
    p.moveTo(x + r, y);
    p.lineTo(x + w - r, y); p.quadraticCurveTo(x + w, y, x + w, y + r);
    p.lineTo(x + w, y + h - r); p.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
    p.lineTo(x + r, y + h); p.quadraticCurveTo(x, y + h, x, y + h - r);
    p.lineTo(x, y + r); p.quadraticCurveTo(x, y, x + r, y);
    return p;
  }
  const lerp = (a, b, t) => a + (b - a) * t;
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const easeInOut = (t) => t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;

  // ------------------------------------------------------------ floor
  const floorMat = M({ color: C.floor, roughness: 0.92, metalness: 0.05 });
  const floor = new THREE.Mesh(new THREE.CircleGeometry(17, 64), floorMat);
  floor.rotation.x = -Math.PI / 2;
  floor.position.y = -0.001;
  floor.receiveShadow = true;
  scene.add(floor);

  const grid = new THREE.GridHelper(30, 60, C.grid, C.grid);
  grid.material.transparent = true;
  grid.material.opacity = 0.55;
  grid.position.y = 0.002;
  scene.add(grid);

  // soft glow pad under the cell
  const pad = new THREE.Mesh(
    new THREE.CircleGeometry(4.4, 64),
    new THREE.MeshBasicMaterial({ color: 0x0f2e4d, transparent: true, opacity: 0.55 })
  );
  pad.rotation.x = -Math.PI / 2;
  pad.position.set(-0.4, 0.004, 0.2);
  scene.add(pad);

  // ------------------------------------------------------------ conveyor
  const conveyor = new THREE.Group();
  scene.add(conveyor);

  const steelMat = M({ color: C.steel, roughness: 0.38, metalness: 0.72 });
  const darkMat = M({ color: C.steelDark, roughness: 0.55, metalness: 0.55 });

  // belt texture (scrolling)
  function beltTexture() {
    const cv = document.createElement('canvas');
    cv.width = 512; cv.height = 128;
    const g = cv.getContext('2d');
    g.fillStyle = '#11181f';
    g.fillRect(0, 0, 512, 128);
    g.strokeStyle = '#1d2833';
    g.lineWidth = 6;
    for (let x = -128; x < 640; x += 32) {
      g.beginPath(); g.moveTo(x, 0); g.lineTo(x + 60, 128); g.stroke();
    }
    g.strokeStyle = '#0b1116'; g.lineWidth = 2;
    for (let x = -128; x < 640; x += 32) {
      g.beginPath(); g.moveTo(x + 3, 0); g.lineTo(x + 63, 128); g.stroke();
    }
    const t = new THREE.CanvasTexture(cv);
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.repeat.set(4, 1);
    t.anisotropy = 4;
    t.colorSpace = THREE.SRGBColorSpace;
    return t;
  }
  const beltTex = beltTexture();
  const beltMat = new THREE.MeshStandardMaterial({
    map: beltTex, color: 0xffffff, roughness: 0.78, metalness: 0.18
  });

  const beltLen = BELT.x1 - BELT.x0;
  const beltGeo = new THREE.BoxGeometry(beltLen, 0.09, BELT.halfW * 2);
  const belt = new THREE.Mesh(beltGeo, beltMat);
  belt.position.set((BELT.x0 + BELT.x1) / 2, BELT.y - 0.045, 0);
  belt.castShadow = true; belt.receiveShadow = true;
  conveyor.add(belt);

  // side rails
  [-1, 1].forEach(s => {
    box(beltLen + 0.3, 0.10, 0.07, steelMat, (BELT.x0 + BELT.x1) / 2,
        BELT.y + 0.005, s * (BELT.halfW + 0.035), conveyor);
    box(beltLen + 0.30, 0.13, 0.13, darkMat, (BELT.x0 + BELT.x1) / 2,
        BELT.y - 0.14, s * (BELT.halfW + 0.02), conveyor);
  });
  // legs
  for (let x = BELT.x0 + 0.5; x <= BELT.x1 - 0.4; x += 1.55) {
    [-1, 1].forEach(s => {
      box(0.09, BELT.y - 0.2, 0.09, darkMat, x, (BELT.y - 0.2) / 2, s * (BELT.halfW - 0.06), conveyor);
    });
    box(0.07, 0.07, BELT.halfW * 2 - 0.1, darkMat, x, 0.30, 0, conveyor);
  }
  // end drums
  [-1, 1].forEach(s => {
    const drum = cyl(0.13, 0.13, BELT.halfW * 2 + 0.08, steelMat,
      s < 0 ? BELT.x0 : BELT.x1, BELT.y - 0.045, 0, conveyor, 28);
    drum.rotation.x = Math.PI / 2;
  });

  // end chute (residual) at the far end
  const chute = new THREE.Group();
  chute.position.set(BELT.x1 + 0.34, 0, 0.42);
  scene.add(chute);
  box(0.55, 0.30, 0.62, M({ color: 0x24334a, roughness: 0.7 }), 0, 0.55, 0, chute);
  box(0.42, 0.42, 0.5, M({ color: 0x1a2738, roughness: 0.8 }), 0, 0.21, 0, chute);

  // ------------------------------------------------------------ control cabinet (Linux box)
  const cabinet = new THREE.Group();
  cabinet.position.set(-0.10, 0, -2.30);
  scene.add(cabinet);
  const cabMat = M({ color: 0x1d2b3c, roughness: 0.55, metalness: 0.35 });
  box(0.9, 0.98, 0.52, cabMat, 0, 0.49, 0, cabinet);
  box(0.82, 0.06, 0.46, M({ color: C.blue, roughness: 0.4, metalness: 0.3, emissive: 0x0a2f6b, emissiveIntensity: 0.6 }), 0, 1.00, 0, cabinet);
  box(0.52, 0.30, 0.02, M({ color: 0x061019, emissive: 0x0c3d5c, emissiveIntensity: 0.9, roughness: 0.3 }), 0, 0.66, -0.27, cabinet);
  // status LEDs
  const ledMat = M({ color: 0x0b7c55, emissive: C.green, emissiveIntensity: 2.4, roughness: 0.4 });
  for (let i = 0; i < 3; i++) {
    cyl(0.022, 0.022, 0.02, ledMat, -0.16 + i * 0.11, 0.42, -0.27, cabinet, 12).rotation.x = Math.PI / 2;
  }

  // ------------------------------------------------------------ gantry + camera
  const gantry = new THREE.Group();
  gantry.position.set(DETECT_X, 0, 0);
  scene.add(gantry);
  [-1, 1].forEach(s => box(0.08, 1.55, 0.08, steelMat, 0, 0.78, s * 0.86, gantry));
  box(0.09, 0.09, 1.80, steelMat, 0, 1.55, 0, gantry);
  box(0.26, 0.20, 0.26, M({ color: 0x121c26, roughness: 0.45, metalness: 0.5 }), 0, 1.68, 0, gantry);
  cyl(0.075, 0.09, 0.13, darkMat, 0, 1.55, 0, gantry, 20);
  const lensMat = M({ color: 0x04121c, emissive: 0x1e7fd4, emissiveIntensity: 2.0, roughness: 0.15, metalness: 0.4 });
  cyl(0.062, 0.062, 0.03, lensMat, 0, 1.475, 0, gantry, 20);

  // vision cone
  const coneMat = new THREE.MeshBasicMaterial({
    color: 0x3fa9ff, transparent: true, opacity: 0.10,
    side: THREE.DoubleSide, depthWrite: false
  });
  const cone = new THREE.Mesh(new THREE.ConeGeometry(0.44, 0.66, 26, 1, true), coneMat);
  cone.position.set(0, 1.47 - 0.33, 0);
  gantry.add(cone);

  // scan flash plane
  const scanMat = new THREE.MeshBasicMaterial({
    color: 0x6fe3c4, transparent: true, opacity: 0,
    side: THREE.DoubleSide, depthWrite: false
  });
  const scanPlane = new THREE.Mesh(new THREE.PlaneGeometry(1.15, 1.0), scanMat);
  scanPlane.rotation.x = -Math.PI / 2;
  scanPlane.position.set(DETECT_X, BELT.y + 0.02, 0);
  scene.add(scanPlane);

  // camera object used for the vision feed
  const camFeed = new THREE.PerspectiveCamera(52, 4 / 3, 0.05, 20);
  camFeed.position.set(DETECT_X, 1.46, 0);
  camFeed.lookAt(DETECT_X + 0.62, BELT.y, 0);

  // ------------------------------------------------------------ bins
  const binMeshes = [];
  const binPile = [];
  BINS.forEach((b, i) => {
    const g = new THREE.Group();
    g.position.set(b.x, 0, b.z);
    scene.add(g);
    const mat = M({ color: b.color, roughness: 0.55, metalness: 0.15 });
    const thin = M({ color: b.color, roughness: 0.6, metalness: 0.1 });
    box(BIN_W, 0.03, BIN_D, thin, 0, 0.015, 0, g);                       // base
    box(0.03, BIN_H, BIN_D, mat, -BIN_W / 2, BIN_H / 2, 0, g);
    box(0.03, BIN_H, BIN_D, mat, BIN_W / 2, BIN_H / 2, 0, g);
    box(BIN_W, BIN_H, 0.03, mat, 0, BIN_H / 2, -BIN_D / 2, g);
    box(BIN_W, BIN_H, 0.03, mat, 0, BIN_H / 2, BIN_D / 2, g);
    // rim
    const rim = M({ color: 0xffffff, roughness: 0.5, metalness: 0.2 });
    box(BIN_W + 0.03, 0.024, 0.03, rim, 0, BIN_H, -BIN_D / 2, g);
    box(BIN_W + 0.03, 0.024, 0.03, rim, 0, BIN_H, BIN_D / 2, g);
    // label plate
    box(BIN_W * 0.72, 0.075, 0.012,
      M({ color: 0xf4f8ff, roughness: 0.8, emissive: 0x223344, emissiveIntensity: 0.25 }),
      0, BIN_H * 0.62, BIN_D / 2 + 0.008, g);
    binMeshes.push(g);
  });

  // ------------------------------------------------------------ robot arm
  const robot = new THREE.Group();
  robot.position.set(ROBOT.x, 0, ROBOT.z);
  scene.add(robot);

  const whiteMat = M({ color: C.white, roughness: 0.32, metalness: 0.18 });
  const blueMat = M({ color: C.blue, roughness: 0.35, metalness: 0.35 });
  const jointMat = M({ color: C.joint, roughness: 0.42, metalness: 0.6 });

  // base
  cyl(0.46, 0.50, 0.06, jointMat, 0, 0.03, 0, robot, 40);
  cyl(0.30, 0.36, 0.20, whiteMat, 0, 0.16, 0, robot, 32);
  box(0.10, 0.10, 0.30, blueMat, 0, 0.16, -0.34, robot);

  const yawGroup = new THREE.Group();
  yawGroup.position.y = 0.30;
  robot.add(yawGroup);

  cyl(0.28, 0.30, 0.30, whiteMat, 0, 0.15, 0, yawGroup, 32);
  cyl(0.30, 0.30, 0.035, blueMat, 0, 0.31, 0, yawGroup, 32);

  const shoulder = new THREE.Group();
  shoulder.position.set(0, ROBOT.sh - 0.30, 0);   // local to yawGroup
  yawGroup.add(shoulder);

  // shoulder joint housing
  cyl(0.20, 0.20, 0.36, jointMat, 0, 0, 0, shoulder, 28).rotation.z = Math.PI / 2;
  cyl(0.145, 0.145, 0.40, blueMat, 0, 0, 0, shoulder, 28).rotation.z = Math.PI / 2;

  // upper arm: extends along +Z
  const upper = new THREE.Group();
  shoulder.add(upper);
  box(0.19, 0.20, ROBOT.L1, whiteMat, 0, 0, ROBOT.L1 / 2, upper);
  box(0.21, 0.055, ROBOT.L1 * 0.72, blueMat, 0, 0.105, ROBOT.L1 / 2, upper);
  cyl(0.16, 0.16, 0.24, jointMat, 0, 0, 0, upper, 24).rotation.z = Math.PI / 2;

  const elbow = new THREE.Group();
  elbow.position.set(0, 0, ROBOT.L1);
  upper.add(elbow);
  cyl(0.145, 0.145, 0.30, jointMat, 0, 0, 0, elbow, 24).rotation.z = Math.PI / 2;
  cyl(0.105, 0.105, 0.33, blueMat, 0, 0, 0, elbow, 24).rotation.z = Math.PI / 2;

  const fore = new THREE.Group();
  elbow.add(fore);
  box(0.155, 0.165, ROBOT.L2, whiteMat, 0, 0, ROBOT.L2 / 2, fore);
  box(0.10, 0.05, ROBOT.L2 * 0.6, blueMat, 0, 0.10, ROBOT.L2 / 2, fore);

  const wrist = new THREE.Group();
  wrist.position.set(0, 0, ROBOT.L2);
  fore.add(wrist);
  cyl(0.10, 0.10, 0.24, jointMat, 0, 0, 0, wrist, 22).rotation.z = Math.PI / 2;

  // tool: extends along +Z (points down in the world at grip time)
  const tool = new THREE.Group();
  wrist.add(tool);
  cyl(0.075, 0.075, 0.10, whiteMat, 0, 0, 0.05, tool, 20).rotation.x = Math.PI / 2;
  box(0.20, 0.075, 0.10, blueMat, 0, 0, 0.13, tool);
  // fingers slide along local X
  const fingerL = box(0.035, 0.115, 0.20, jointMat, -0.075, 0, 0.255, tool);
  const fingerR = box(0.035, 0.115, 0.20, jointMat, 0.075, 0, 0.255, tool);
  box(0.055, 0.05, 0.03, M({ color: 0x0d1720, emissive: 0x2a6cc4, emissiveIntensity: 0.6 }), 0, 0.05, 0.15, tool);

  // smoothed joint angles
  const J = { yaw: 0, sh: -0.35, el: 0.6, wr: 0, fing: 0.075 };
  const T = { yaw: 0, sh: -0.35, el: 0.6, wr: 0, fing: 0.075 };

  function solveIK(target) {
    const dx = target.x - ROBOT.x;
    const dz = target.z - ROBOT.z;
    const r = Math.hypot(dx, dz);
    const wy = target.y + ROBOT.tool;                 // wrist centre
    const dy = wy - (ROBOT.sh + 0.0);
    let dist = Math.hypot(r, dy);
    dist = clamp(dist, 0.55, ROBOT.L1 + ROBOT.L2 - 0.02);
    const alpha = Math.atan2(dy, r);
    const cosB = clamp((dist * dist + ROBOT.L1 * ROBOT.L1 - ROBOT.L2 * ROBOT.L2) / (2 * dist * ROBOT.L1), -1, 1);
    const beta = Math.acos(cosB);
    const shElev = alpha + beta;
    const cosE = clamp((ROBOT.L1 * ROBOT.L1 + ROBOT.L2 * ROBOT.L2 - dist * dist) / (2 * ROBOT.L1 * ROBOT.L2), -1, 1);
    const elbowRel = Math.PI - Math.acos(cosE);
    T.yaw = Math.atan2(dx, dz);
    T.sh = -shElev;
    T.el = elbowRel;
    T.wr = Math.PI / 2 - (T.sh + T.el);
  }

  function applyJoints() {
    // shortest-path yaw
    let dy = ((T.yaw - J.yaw + Math.PI) % (Math.PI * 2) + Math.PI * 2) % (Math.PI * 2) - Math.PI;
    J.yaw += dy * 0.16;
    J.sh += (T.sh - J.sh) * 0.16;
    J.el += (T.el - J.el) * 0.16;
    J.wr += (T.wr - J.wr) * 0.16;
    J.fing += (T.fing - J.fing) * 0.22;

    yawGroup.rotation.y = J.yaw;
    shoulder.rotation.x = J.sh;
    elbow.rotation.x = J.el;
    wrist.rotation.x = J.wr;
    fingerL.position.x = -J.fing;
    fingerR.position.x = J.fing;
  }

  // ------------------------------------------------------------ waste items
  const ITEM_GROUP = new THREE.Group();
  scene.add(ITEM_GROUP);

  function makeBottle() {
    const g = new THREE.Group();
    const mat = M({
      color: 0x9fe3ff, roughness: 0.12, metalness: 0.0,
      transparent: true, opacity: 0.82
    });
    const body = new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.075, 0.24, 20), mat);
    body.position.y = 0.12; g.add(body);
    const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.032, 0.07, 0.06, 18), mat);
    neck.position.y = 0.27; g.add(neck);
    const cap = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.035, 0.035, 16),
      M({ color: 0x2f80c9, roughness: 0.5 }));
    cap.position.y = 0.315; g.add(cap);
    const label = new THREE.Mesh(new THREE.CylinderGeometry(0.077, 0.077, 0.10, 20),
      M({ color: 0xf2f6fa, roughness: 0.7 }));
    label.position.y = 0.12; g.add(label);
    g.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
    g.userData.pickY = 0.24;
    return g;
  }

  function makeCan() {
    const g = new THREE.Group();
    const mat = M({ color: 0xdfe7ef, roughness: 0.22, metalness: 0.95 });
    const body = new THREE.Mesh(new THREE.CylinderGeometry(0.062, 0.062, 0.19, 22), mat);
    body.position.y = 0.095; g.add(body);
    const top = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.062, 0.018, 22),
      M({ color: 0xb9c4d1, roughness: 0.3, metalness: 0.9 }));
    top.position.y = 0.198; g.add(top);
    const band = new THREE.Mesh(new THREE.CylinderGeometry(0.0635, 0.0635, 0.10, 22),
      M({ color: 0xd8483f, roughness: 0.45, metalness: 0.2 }));
    band.position.y = 0.09; g.add(band);
    g.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
    g.userData.pickY = 0.20;
    return g;
  }

  function makeBoxItem() {
    const g = new THREE.Group();
    const mat = M({ color: 0xc79a63, roughness: 0.85 });
    const b = new THREE.Mesh(new THREE.BoxGeometry(0.26, 0.16, 0.20), mat);
    b.position.y = 0.08; g.add(b);
    const tape = new THREE.Mesh(new THREE.BoxGeometry(0.055, 0.161, 0.201),
      M({ color: 0xe8d8b8, roughness: 0.8 }));
    tape.position.y = 0.08; g.add(tape);
    g.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
    g.userData.pickY = 0.17;
    return g;
  }

  function makeJar() {
    const g = new THREE.Group();
    const mat = M({
      color: 0x2fbfae, roughness: 0.1, metalness: 0.0,
      transparent: true, opacity: 0.68
    });
    const body = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.08, 0.16, 20), mat);
    body.position.y = 0.08; g.add(body);
    const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.052, 0.078, 0.045, 20), mat);
    neck.position.y = 0.18; g.add(neck);
    const lid = new THREE.Mesh(new THREE.CylinderGeometry(0.056, 0.056, 0.03, 18),
      M({ color: 0xcfd8e2, roughness: 0.3, metalness: 0.8 }));
    lid.position.y = 0.215; g.add(lid);
    g.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
    g.userData.pickY = 0.18;
    return g;
  }

  const MAKERS = { plastic: makeBottle, metal: makeCan, paper: makeBoxItem, glass: makeJar };
  const ORDER = ['plastic', 'paper', 'metal', 'glass'];

  // spinning "low poly" marker ring used when an item is detected
  function makeRing(color) {
    const r = new THREE.Mesh(
      new THREE.RingGeometry(0.20, 0.235, 40),
      new THREE.MeshBasicMaterial({ color: color, transparent: true, opacity: 0, side: THREE.DoubleSide, depthWrite: false })
    );
    r.rotation.x = -Math.PI / 2;
    return r;
  }

  // ------------------------------------------------------------ simulation state
  const SIM = {
    items: [],
    queueType: 0,
    spawnT: 2.2,
    spawnEvery: 6.4,
    held: null,
    phase: 'idle',
    pt: 0,
    phaseDur: 0,
    target: new THREE.Vector3(0, 1.55, -0.55),
    counts: { paper: 0, plastic: 0, metal: 0, glass: 0 },
    processed: 0,
    paused: false,
    scanT: 0,
    step: 0,
    lastClass: null,
    conf: 0
  };

  function spawnItem() {
    const type = ORDER[SIM.queueType++ % ORDER.length];
    const proto = MAKERS[type]();
    const item = {
      type: type,
      obj: proto,
      x: BELT.x0 + 0.35,
      from: null,
      z: (Math.random() - 0.5) * 0.14,
      rot: (Math.random() - 0.5) * 0.5,
      labeled: false,
      scanT: 0,
      ring: null,
      dropped: false,
      dropT: 0,
      dropY: 0,
      dead: false
    };
    proto.position.set(item.x, BELT.y, item.z);
    proto.rotation.y = item.rot;
    ITEM_GROUP.add(proto);
    SIM.items.push(item);
  }

  function itemTop(it) {
    return new THREE.Vector3(it.obj.position.x, it.obj.position.y + it.obj.userData.pickY, it.obj.position.z);
  }

  // ------------------------------------------------------------ UI refs
  const ui = {
    steps: Array.from(document.querySelectorAll('#steps li')),
    counters: {},
    status: document.getElementById('chipStatus'),
    feedClass: document.getElementById('feedClass'),
    feedConf: document.getElementById('feedConf'),
    bbox: document.getElementById('bbox'),
    bboxLabel: document.getElementById('bboxLabel'),
    phaseTxt: document.getElementById('phaseTxt'),
    feedCanvas: document.getElementById('feed'),
    cycle: document.getElementById('cycleCount'),
    statLine: document.getElementById('statLine')
  };
  ['paper', 'plastic', 'metal', 'glass'].forEach(k => {
    ui.counters[k] = document.getElementById('cnt-' + k);
  });

  function setStep(n) {
    if (SIM.step === n) return;
    SIM.step = n;
    ui.steps.forEach((li, i) => li.classList.toggle('on', i < n));
  }

  const FEED_LABELS = { idle: 'SEARCHING', approach: 'TARGET LOCKED', grip: 'GRASPING', lift: 'LIFTING', carry: 'CARRYING', release: 'RELEASING', home: 'RETURNING' };
  function setPhase(name) {
    SIM.phase = name;
    ui.phaseTxt.textContent = FEED_LABELS[name] || 'SEARCHING';
  }

  // ------------------------------------------------------------ vision feed renderer
  const feedRenderer = new THREE.WebGLRenderer({ canvas: ui.feedCanvas, antialias: true, alpha: false });
  feedRenderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  feedRenderer.outputColorSpace = THREE.SRGBColorSpace;
  feedRenderer.toneMapping = THREE.ACESFilmicToneMapping;
  feedRenderer.toneMappingExposure = 1.25;
  feedRenderer.setClearColor(0x07141f, 1);

  const projV = new THREE.Vector3();

  // ------------------------------------------------------------ camera orbit
  const orbit = {
    target: new THREE.Vector3(-0.55, 1.15, 0.1),
    theta: 0.62, phi: 1.12, radius: 9.4,
    dragging: false, lastX: 0, lastY: 0,
    tour: false, tourT: 0, baseTarget: new THREE.Vector3(-0.55, 1.15, 0.1)
  };

  function applyOrbit() {
    orbit.phi = clamp(orbit.phi, 0.35, 1.46);
    orbit.radius = clamp(orbit.radius, 4.2, 16);
    const sp = Math.sin(orbit.phi);
    camera.position.set(
      orbit.target.x + orbit.radius * sp * Math.sin(orbit.theta),
      orbit.target.y + orbit.radius * Math.cos(orbit.phi),
      orbit.target.z + orbit.radius * sp * Math.cos(orbit.theta)
    );
    camera.lookAt(orbit.target);
  }

  canvasEl.addEventListener('pointerdown', e => {
    orbit.dragging = true; orbit.lastX = e.clientX; orbit.lastY = e.clientY;
    orbit.tour = false; document.getElementById('btnTour').classList.remove('active');
    canvasEl.setPointerCapture(e.pointerId);
  });
  canvasEl.addEventListener('pointermove', e => {
    if (!orbit.dragging) return;
    orbit.theta -= (e.clientX - orbit.lastX) * 0.006;
    orbit.phi -= (e.clientY - orbit.lastY) * 0.005;
    orbit.lastX = e.clientX; orbit.lastY = e.clientY;
  });
  canvasEl.addEventListener('pointerup', () => { orbit.dragging = false; });
  canvasEl.addEventListener('pointercancel', () => { orbit.dragging = false; });
  canvasEl.addEventListener('wheel', e => {
    e.preventDefault();
    orbit.radius *= 1 + Math.sign(e.deltaY) * 0.08;
  }, { passive: false });

  const TOUR = [
    { t: 0.0, th: 0.62, ph: 1.10, r: 9.4, tx: -0.55, ty: 1.15, tz: 0.10 },
    { t: 0.25, th: -0.35, ph: 1.02, r: 6.6, tx: -1.55, ty: 1.20, tz: 0.0 },
    { t: 0.52, th: 1.28, ph: 1.18, r: 5.9, tx: -0.10, ty: 1.35, tz: 0.15 },
    { t: 0.78, th: 2.05, ph: 1.28, r: 6.4, tx: 0.30, ty: 1.05, tz: 0.80 },
    { t: 1.0, th: 0.62, ph: 1.10, r: 9.4, tx: -0.55, ty: 1.15, tz: 0.10 }
  ];

  function tourUpdate(dt) {
    if (!orbit.tour) return;
    orbit.tourT = (orbit.tourT + dt * 0.055) % 1;
    const u = orbit.tourT;
    let i = 0;
    while (i < TOUR.length - 2 && u > TOUR[i + 1].t) i++;
    const a = TOUR[i], b = TOUR[i + 1];
    const k = easeInOut(clamp((u - a.t) / (b.t - a.t), 0, 1));
    orbit.theta = lerp(a.th, b.th, k);
    orbit.phi = lerp(a.ph, b.ph, k);
    orbit.radius = lerp(a.r, b.r, k);
    orbit.target.set(lerp(a.tx, b.tx, k), lerp(a.ty, b.ty, k), lerp(a.tz, b.tz, k));
  }

  // ------------------------------------------------------------ robot behaviour
  const GRIP_OFFSET = new THREE.Vector3();
  const HOME = new THREE.Vector3(0.02, 1.62, -0.62);

  function beginPhase(name, dur) {
    setPhase(name);
    SIM.pt = 0;
    SIM.phaseDur = dur || 0.6;
  }

  function nearestItemForPick() {
    let best = null;
    for (const it of SIM.items) {
      if (it.dead || it.labeled === false || it.dropped || it.from === 'held') continue;
      if (it.obj.position.x > -0.55 && it.obj.position.x < SKIP_X) {
        if (!best || it.obj.position.x > best.obj.position.x) best = it;
      }
    }
    return best;
  }

  function updateRobot(dt) {
    SIM.pt += dt;
    const t = SIM.pt;

    switch (SIM.phase) {
      case 'idle': {
        SIM.target.copy(HOME);
        solveIK(SIM.target);
        T.fing = 0.085;
        const cand = nearestItemForPick();
        if (cand) {
          SIM.held = cand;
          cand.claimed = true;
          setStep(5);
          beginPhase('approach', 0.85);
        } else {
          setStep(1);
        }
        break;
      }
      case 'approach': {
        const it = SIM.held;
        if (!it) { beginPhase('home', 0.4); break; }
        const p = itemTop(it);
        p.y += 0.16;
        p.x += BELT.speed * 0.28;             // lead the moving item
        SIM.target.copy(p);
        solveIK(SIM.target);
        T.fing = 0.10;
        setStep(5);
        if (t > SIM.phaseDur) beginPhase('grip', 0.34);
        break;
      }
      case 'grip': {
        const it = SIM.held;
        if (it) {
          const p = itemTop(it); p.y += 0.10;
          SIM.target.copy(p);
          solveIK(SIM.target);
        }
        T.fing = 0.045;
        setStep(5);
        if (t > SIM.phaseDur) {
          if (it) {
            it.held = true;
            tool.getWorldPosition(GRIP_OFFSET);
            it.gripOffset = it.obj.position.clone().sub(GRIP_OFFSET);
            SIM.items = SIM.items.filter(o => o !== it);
          }
          beginPhase('lift', 0.55);
        }
        break;
      }
      case 'lift': {
        const it = SIM.held;
        if (it) {
          SIM.target.set(it.obj.position.x, 1.92, it.obj.position.z);
          solveIK(SIM.target);
        }
        setStep(6);
        if (t > SIM.phaseDur) {
          const bin = BINS[CLASSES[it.type].bin];
          SIM.binPos = new THREE.Vector3(bin.x, BIN_H + 0.42, bin.z);
          beginPhase('carry', 0.95);
        }
        break;
      }
      case 'carry': {
        if (SIM.binPos) { SIM.target.copy(SIM.binPos); solveIK(SIM.target); }
        if (t > SIM.phaseDur) beginPhase('release', 0.5);
        break;
      }
      case 'release': {
        const it = SIM.held;
        if (it) {
          const bin = BINS[CLASSES[it.type].bin];
          SIM.target.set(bin.x, BIN_H + 0.06, bin.z);
          solveIK(SIM.target);
          T.fing = 0.115;
          if (t > 0.18 && !it.dropping) {
            it.dropping = true;
            it.dropStart = SIM.pt;
            it.dropFrom = it.obj.position.clone();
            it.dropTo = new THREE.Vector3(bin.x, 0.16, bin.z);
            SIM.counts[it.type]++;
            SIM.processed++;
            ui.counters[it.type].textContent = SIM.counts[it.type];
            ui.cycle.textContent = SIM.processed;
          }
        }
        setStep(6);
        if (t > SIM.phaseDur) {
          beginPhase('home', 0.62);
        }
        break;
      }
      case 'home': {
        SIM.target.copy(HOME);
        solveIK(SIM.target);
        T.fing = 0.085;
        setStep(1);
        if (t > SIM.phaseDur) {
          SIM.held = null;
          SIM.binPos = null;
          beginPhase('idle', 0);
        }
        break;
      }
    }
    applyJoints();
  }

  // dropped items fall into the bin and settle
  function updateHeldDrop(dt) {
    const it = SIM.held;
    if (!it || !it.dropping) return;
    const k = clamp((SIM.pt - 0.18) / 0.42, 0, 1);
    it.obj.position.lerpVectors(it.dropFrom, it.dropTo, easeInOut(k));
    it.obj.rotation.x += dt * 2.2;
    if (k >= 1) {
      it.obj.position.y = 0.17;
      it.obj.rotation.set(0, it.rot, 0);
      // stack inside the bin
      const bin = BINS[CLASSES[it.type].bin];
      const n = SIM.counts[it.type];
      it.obj.position.set(bin.x + (Math.random() - 0.5) * 0.12, 0.10 + Math.min(n, 3) * 0.03, bin.z + (Math.random() - 0.5) * 0.10);
      it.parked = true;
      if (it.ring) { scene.remove(it.ring); it.ring = null; }
    }
  }

  // ------------------------------------------------------------ per-frame simulation
  function updateSim(dt) {
    // spawn
    SIM.spawnT -= dt;
    if (SIM.spawnT <= 0) {
      spawnItem();
      SIM.spawnT = SIM.spawnEvery;
    }

    // items on belt
    for (const it of SIM.items) {
      if (it.parked) continue;
      it.obj.position.x += BELT.speed * dt;
      // detection
      if (!it.labeled && it.obj.position.x >= DETECT_X - 0.30) {
        it.scanT += dt;
        SIM.scanT = 1;
        if (it.scanT > 0.32) {
          it.labeled = true;
          const c = CLASSES[it.type];
          SIM.lastClass = it.type;
          SIM.conf = 92 + Math.random() * 6.5;
          ui.feedClass.textContent = c.label;
          ui.feedClass.style.color = c.color;
          ui.feedConf.textContent = SIM.conf.toFixed(1) + '%';
          ui.bboxLabel.textContent = c.label;
          ui.bboxLabel.style.background = c.color;
          if (!it.ring) {
            it.ring = makeRing(new THREE.Color(c.color));
            it.ring.position.set(it.obj.position.x, BELT.y + 0.01, it.obj.position.z);
            scene.add(it.ring);
          }
          setStep(3);
        }
      }
      if (it.ring) {
        it.ring.material.opacity = Math.min(0.85, it.ring.material.opacity + dt * 3);
        it.ring.position.set(it.obj.position.x, BELT.y + 0.01, 0);
        it.ring.scale.setScalar(1 + Math.sin(performance.now() * 0.004) * 0.05);
      }
      // skipped item reaches the end chute
      if (it.obj.position.x > SKIP_X + 0.5 && !it.held) {
        it.obj.position.y = Math.max(0.1, it.obj.position.y - dt * 1.2);
        it.obj.position.z = lerp(it.obj.position.z, 0.42, dt * 1.6);
        if (it.obj.position.x > BELT.x1 + 0.1) {
          it.obj.visible = false;
          it.dead = true;
        }
      }
    }

    // held item follows the gripper
    const it = SIM.held;
    if (it && it.held && !it.dropping) {
      tool.getWorldPosition(GRIP_OFFSET);
      it.obj.position.copy(GRIP_OFFSET).add(it.gripOffset);
      it.obj.position.y = GRIP_OFFSET.y - 0.30;
      it.obj.rotation.y = it.rot - J.yaw;
    }
    updateHeldDrop(dt);

    // scan flash decay
    SIM.scanT = Math.max(0, SIM.scanT - dt * 2.2);
    scanMat.opacity = SIM.scanT * 0.5;
    coneMat.opacity = 0.08 + SIM.scanT * 0.22;

    // belt scroll
    beltTex.offset.x -= BELT.speed * dt * 0.28;
  }

  // ------------------------------------------------------------ vision feed overlay
  function updateFeed() {
    const w = ui.feedCanvas.clientWidth;
    const h = ui.feedCanvas.clientHeight;
    if (!w || !h) return;
    if (ui.feedCanvas.width !== Math.floor(w * feedRenderer.getPixelRatio())) {
      feedRenderer.setSize(w, h, false);
    }
    camFeed.aspect = w / h;
    camFeed.updateProjectionMatrix();
    feedRenderer.render(scene, camFeed);

    // bounding box of the nearest un-picked labelled item
    let target = null;
    for (const it of SIM.items) {
      if (it.parked || it.dead) continue;
      if (it.obj.position.x > DETECT_X - 0.6 && it.obj.position.x < DETECT_X + 0.9) {
        target = it; break;
      }
    }
    if (target) {
      projV.set(target.obj.position.x, BELT.y + target.obj.userData.pickY * 0.5, target.obj.position.z);
      projV.project(camFeed);
      const px = (projV.x * 0.5 + 0.5) * w;
      const py = (-projV.y * 0.5 + 0.5) * h;
      const bw = w * 0.26, bh = h * 0.5;
      ui.bbox.style.opacity = 1;
      ui.bbox.style.left = (px - bw / 2) + 'px';
      ui.bbox.style.top = (py - bh / 2) + 'px';
      ui.bbox.style.width = bw + 'px';
      ui.bbox.style.height = bh + 'px';
      ui.bbox.style.borderColor = CLASSES[target.type].color;
    } else {
      ui.bbox.style.opacity = 0;
      if (SIM.lastClass === null) { ui.feedClass.textContent = '—'; }
    }
  }

  // ------------------------------------------------------------ resize
  function resize() {
    const w = canvasEl.clientWidth, h = canvasEl.clientHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  window.addEventListener('resize', resize);

  // ------------------------------------------------------------ controls
  const btnPlay = document.getElementById('btnPlay');
  const btnTour = document.getElementById('btnTour');
  btnPlay.addEventListener('click', () => {
    SIM.paused = !SIM.paused;
    btnPlay.textContent = SIM.paused ? 'Resume' : 'Pause';
    ui.status.textContent = SIM.paused ? 'BELT PAUSED' : 'BELT RUNNING';
    ui.status.classList.toggle('off', SIM.paused);
  });
  btnTour.addEventListener('click', () => {
    orbit.tour = !orbit.tour;
    btnTour.classList.toggle('active', orbit.tour);
    if (orbit.tour) orbit.tourT = 0;
  });
  document.getElementById('btnReset').addEventListener('click', () => {
    scene.remove(ITEM_GROUP);
    ITEM_GROUP.traverse(o => { if (o.isMesh) { o.geometry.dispose(); } });
    for (const it of SIM.items) if (it.ring) scene.remove(it.ring);
    if (SIM.held && SIM.held.ring) scene.remove(SIM.held.ring);
    SIM.items = [];
    SIM.held = null;
    SIM.binPos = null;
    SIM.counts = { paper: 0, plastic: 0, metal: 0, glass: 0 };
    SIM.processed = 0;
    SIM.queueType = 0;
    SIM.spawnT = 1.2;
    SIM.step = 0;
    ['paper', 'plastic', 'metal', 'glass'].forEach(k => { ui.counters[k].textContent = 0; });
    ui.cycle.textContent = '0';
    ui.feedClass.textContent = '—';
    ui.feedConf.textContent = '—';
    ui.bbox.style.opacity = 0;
    ui.steps.forEach(li => li.classList.remove('on'));
    beginPhase('idle', 0);
  });

  // ------------------------------------------------------------ main loop
  const clock = new THREE.Clock();
  let elapsed = 0;

  function frame() {
    requestAnimationFrame(frame);
    const dt = Math.min(clock.getDelta(), 0.05);
    elapsed += dt;
    if (!SIM.paused) {
      updateSim(dt);
      updateRobot(dt);
    }
    tourUpdate(dt);
    applyOrbit();
    renderer.render(scene, camera);
    updateFeed();
  }

  // ------------------------------------------------------------ boot
  resize();
  applyOrbit();
  beginPhase('idle', 0);
  spawnItem();
  SIM.spawnT = 5.0;
  frame();
})();
