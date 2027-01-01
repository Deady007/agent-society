import * as THREE from "three";
import { OrbitControls } from "./vendor/OrbitControls.js";

const STICKY_PALETTE = {
  yellow: { bg: "#fef08a", accent: "#ca8a04", tagBg: "rgba(202, 138, 4, 0.16)", ink: "#1c1917", sub: "#3f3a34" },
  orange: { bg: "#fed7aa", accent: "#ea580c", tagBg: "rgba(234, 88, 12, 0.15)", ink: "#1c1917", sub: "#431407" },
  red: { bg: "#fecdd3", accent: "#dc2626", tagBg: "rgba(220, 38, 38, 0.14)", ink: "#1c1917", sub: "#4c0519" },
  blue: { bg: "#dbeafe", accent: "#2563eb", tagBg: "rgba(37, 99, 235, 0.14)", ink: "#1c1917", sub: "#172554" },
  green: { bg: "#dcfce7", accent: "#16a34a", tagBg: "rgba(22, 163, 74, 0.14)", ink: "#1c1917", sub: "#14532d" },
  purple: { bg: "#ede9fe", accent: "#7c3aed", tagBg: "rgba(124, 58, 237, 0.14)", ink: "#1c1917", sub: "#3b0764" },
};

const ROOM_THEMES = {
  white: {
    sky: 0xeae8e2,
    wall: 0xf7f5f0,
    floor: 0xece9e1,
    ceiling: 0xfaf9f5,
    board: 0xffffff,
    boardRim: 0xd6d2c9,
    trim: 0xdedad0,
    hemiSky: 0xffffff,
    hemiGround: 0xd8d3c8,
    beamColor: 0xfff5d6,
    labelInk: "#292524",
    labelSub: "#78716c",
  },
  dark: {
    sky: 0x090b10,
    wall: 0x161922,
    floor: 0x0f1218,
    ceiling: 0x12151d,
    board: 0x1c202b,
    boardRim: 0x31384a,
    trim: 0x252b38,
    hemiSky: 0xcbd5e1,
    hemiGround: 0x0f172a,
    beamColor: 0xbae6fd,
    labelInk: "#f1f5f9",
    labelSub: "#94a3b8",
  },
};

const ROOM_W = 15.6;
const ROOM_H = 8.0;
const ROOM_D = 12.6;
const BACK_WALL_Z = -ROOM_D / 2;

const PANEL_W = 5.45;
const PANEL_H = 4.95;
const PANEL_DEPTH = 0.045;
const PANEL_CY = 0.16;
const BOARD_Z_FRONT = BACK_WALL_Z + PANEL_DEPTH + 0.01;

const WALL_BOUNDS = { xMin: -5.35, xMax: 5.35, yMin: -2.1, yMax: 2.15 };
const OVERVIEW_POS = new THREE.Vector3(0, 0.16, 5.35);
const OVERVIEW_TARGET = new THREE.Vector3(0, 0.16, BACK_WALL_Z + 0.5);

function createPlasterTexture(baseHex, grainAlpha = 0.03) {
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 256;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = baseHex;
  ctx.fillRect(0, 0, 256, 256);

  for (let i = 0; i < 1800; i++) {
    const x = Math.random() * 256;
    const y = Math.random() * 256;
    const v = Math.random() > 0.5 ? 255 : 0;
    ctx.fillStyle = `rgba(${v},${v},${v},${grainAlpha})`;
    ctx.fillRect(x, y, 2, 2);
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(4, 3);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function wrapText(ctx, text, maxWidth) {
  const words = text.split(/\s+/).filter(Boolean);
  const lines = [];
  let current = "";
  for (const word of words) {
    const candidate = current ? `${current} ${word}` : word;
    if (ctx.measureText(candidate).width <= maxWidth) {
      current = candidate;
    } else {
      if (current) lines.push(current);
      current = word;
    }
  }
  if (current) lines.push(current);
  return lines;
}

/**
 * Render a sharp sticky note texture onto a 768x768 canvas (scales crisply to 50-100+ notes).
 */
function paintStickyCanvas(note, maxAniso) {
  const pal = STICKY_PALETTE[note.color] || STICKY_PALETTE.yellow;
  const size = 768;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");

  ctx.fillStyle = pal.bg;
  ctx.fillRect(0, 0, size, size);

  const tapeGrad = ctx.createLinearGradient(0, 0, 0, 90);
  tapeGrad.addColorStop(0, "rgba(255,255,255,0.45)");
  tapeGrad.addColorStop(1, "rgba(255,255,255,0)");
  ctx.fillStyle = tapeGrad;
  ctx.fillRect(0, 0, size, 90);

  ctx.fillStyle = pal.accent;
  ctx.fillRect(0, 0, size, 18);

  for (let i = 0; i < 420; i++) {
    ctx.fillStyle = i % 2 === 0 ? "rgba(0,0,0,0.018)" : "rgba(255,255,255,0.035)";
    ctx.fillRect(Math.random() * size, Math.random() * size, 2, 2);
  }

  const padX = 52;
  const maxW = size - padX * 2;
  let y = 58;

  ctx.font = '700 23px ui-monospace, "JetBrains Mono", monospace';
  const tagText = (note.tag || "Keynote").toUpperCase();
  const pillW = ctx.measureText(tagText).width + 32;
  const pillH = 38;

  ctx.fillStyle = pal.tagBg;
  ctx.beginPath();
  ctx.roundRect(padX, y, pillW, pillH, 19);
  ctx.fill();
  ctx.strokeStyle = pal.accent;
  ctx.lineWidth = 2;
  ctx.stroke();

  ctx.fillStyle = pal.ink;
  ctx.textBaseline = "middle";
  ctx.fillText(tagText, padX + 16, y + pillH / 2 + 1);

  if (note.pinned) {
    ctx.font = '700 22px ui-sans-serif, system-ui, sans-serif';
    const pinLabel = "PIN";
    const pw = ctx.measureText(pinLabel).width + 28;
    ctx.fillStyle = pal.accent;
    ctx.beginPath();
    ctx.roundRect(size - padX - pw, y, pw, 36, 18);
    ctx.fill();
    ctx.fillStyle = "#ffffff";
    ctx.fillText(pinLabel, size - padX - pw + 14, y + 19);
  }

  y += 74;

  ctx.fillStyle = pal.ink;
  ctx.font = '800 38px ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif';
  ctx.textBaseline = "top";
  const titleLines = wrapText(ctx, note.title || "Untitled", maxW).slice(0, 2);
  for (const line of titleLines) {
    ctx.fillText(line, padX, y);
    y += 47;
  }

  y += 8;
  ctx.strokeStyle = pal.accent;
  ctx.lineWidth = 4;
  ctx.beginPath();
  ctx.moveTo(padX, y);
  ctx.lineTo(size - padX, y);
  ctx.stroke();
  y += 28;

  ctx.fillStyle = pal.sub;
  ctx.font = '500 26px ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif';
  const lineH = 35;
  const maxContentY = size - 42;

  for (const rawBullet of note.bullets || []) {
    if (y + lineH > maxContentY) break;
    const wrapped = wrapText(ctx, rawBullet, maxW - 32);
    wrapped.forEach((bLine, idx) => {
      if (y + lineH > maxContentY) return;
      if (idx === 0) {
        ctx.fillStyle = pal.accent;
        ctx.beginPath();
        ctx.arc(padX + 9, y + 14, 6, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.fillStyle = pal.sub;
      ctx.fillText(bLine, padX + 30, y);
      y += lineH;
    });
    y += 10;
  }

  const fold = 42;
  ctx.fillStyle = "rgba(0,0,0,0.08)";
  ctx.beginPath();
  ctx.moveTo(size - fold, size);
  ctx.lineTo(size, size - fold);
  ctx.lineTo(size - fold, size - fold);
  ctx.closePath();
  ctx.fill();

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = Math.min(8, maxAniso || 4);
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.magFilter = THREE.LinearFilter;
  return tex;
}

function paintBoardHeaderCanvas(panelMeta, themeMode) {
  const pal = ROOM_THEMES[themeMode] || ROOM_THEMES.white;
  const canvas = document.createElement("canvas");
  canvas.width = 1024;
  canvas.height = 140;
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, 1024, 140);

  ctx.fillStyle = pal.labelInk;
  ctx.font = '800 44px ui-sans-serif, system-ui, sans-serif';
  ctx.textBaseline = "top";
  ctx.fillText(panelMeta.title || "", 20, 16);

  ctx.fillStyle = pal.labelSub;
  ctx.font = '500 25px ui-sans-serif, system-ui, sans-serif';
  ctx.fillText(panelMeta.subtitle || "", 20, 76);

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

export class NoticeBoardRoom {
  constructor(canvasEl, callbacks = {}) {
    this.canvasEl = canvasEl;
    this.callbacks = callbacks;
    this.reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    this.effects = {
      wind: this.reducedMotion ? 0 : 42,
      roomLight: 82,
      warmLamp: 75,
      focusLight: false,
      dustMotes: !this.reducedMotion,
      roomFinish: "white",
    };

    this.moveMode = false;
    this.board = null;
    this.noteMeshes = [];
    this.panelHeaders = [];
    this.focusedId = null;
    this.hoveredId = null;
    this.dragging = null;
    this.wallPlane = new THREE.Plane(new THREE.Vector3(0, 0, 1), -(BOARD_Z_FRONT + 0.05));
    this.dragHit = new THREE.Vector3();
    this.cursorHit = new THREE.Vector3();
    this.cursorTarget = new THREE.Vector3(0, 0.2, BACK_WALL_Z + 0.1);
    this.hasCursorTarget = false;

    this.raycaster = new THREE.Raycaster();
    this.pointerNDC = new THREE.Vector2(999, 999);
    this.camAnim = null;
    this.disposed = false;
    this.clock = new THREE.Clock();

    this._initScene();
    this._bindEvents();
    this._animate();
  }

  _initScene() {
    this.renderer = new THREE.WebGLRenderer({
      canvas: this.canvasEl,
      antialias: true,
      powerPreference: "high-performance",
    });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.setSize(window.innerWidth, window.innerHeight, false);
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.05;

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(ROOM_THEMES.white.sky);

    this.camera = new THREE.PerspectiveCamera(48, window.innerWidth / window.innerHeight, 0.1, 45);
    this.camera.position.copy(OVERVIEW_POS);

    this.controls = new OrbitControls(this.camera, this.canvasEl);
    this.controls.target.copy(OVERVIEW_TARGET);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.08;
    this.controls.minDistance = 0.55;
    this.controls.maxDistance = 10.6;
    this.controls.minPolarAngle = Math.PI * 0.24;
    this.controls.maxPolarAngle = Math.PI * 0.68;
    this.controls.minAzimuthAngle = -Math.PI * 0.42;
    this.controls.maxAzimuthAngle = Math.PI * 0.42;
    this.controls.update();

    this._buildLights();
    this._buildEmptyRoom();
    this._buildDustMotes();
    this._applyEffectsState();
  }

  _buildLights() {
    this.hemiLight = new THREE.HemisphereLight(0xffffff, 0xd8d3c8, 1.35);
    this.scene.add(this.hemiLight);

    this.roomLamp = new THREE.PointLight(0xfffdf8, 24, 26, 1.4);
    this.roomLamp.position.set(0, ROOM_H / 2 - 0.35, -1.2);
    this.scene.add(this.roomLamp);

    this.warmDirLight = new THREE.DirectionalLight(0xfff3dc, 1.55);
    this.warmDirLight.position.set(-4.5, 3.8, 3.0);
    this.warmDirLight.target.position.set(0, 0.1, BACK_WALL_Z);
    this.warmDirLight.castShadow = true;
    this.warmDirLight.shadow.mapSize.set(2048, 2048);
    this.warmDirLight.shadow.camera.near = 1;
    this.warmDirLight.shadow.camera.far = 19;
    this.warmDirLight.shadow.camera.left = -6.8;
    this.warmDirLight.shadow.camera.right = 6.8;
    this.warmDirLight.shadow.camera.top = 4.6;
    this.warmDirLight.shadow.camera.bottom = -4.6;
    this.warmDirLight.shadow.bias = -0.0004;
    this.scene.add(this.warmDirLight, this.warmDirLight.target);

    this.spotLight = new THREE.SpotLight(0xfff6dc, 0, 18, Math.PI / 11, 0.55, 1.2);
    this.spotLight.position.set(0, 3.1, -1.0);
    this.spotTarget = new THREE.Object3D();
    this.spotTarget.position.set(0, 0.2, BACK_WALL_Z + 0.1);
    this.spotLight.target = this.spotTarget;
    this.spotLight.castShadow = true;
    this.spotLight.shadow.mapSize.set(1024, 1024);
    this.spotLight.shadow.bias = -0.0003;
    this.scene.add(this.spotLight, this.spotTarget);

    const coneGeom = new THREE.ConeGeometry(1.0, 5.4, 32, 1, true);
    coneGeom.translate(0, -2.7, 0);
    coneGeom.rotateX(-Math.PI / 2);
    this.beamMat = new THREE.MeshBasicMaterial({
      color: 0xfff5d6,
      transparent: true,
      opacity: 0,
      side: THREE.DoubleSide,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    this.beamMesh = new THREE.Mesh(coneGeom, this.beamMat);
    this.beamMesh.position.copy(this.spotLight.position);
    this.scene.add(this.beamMesh);
  }

  _buildEmptyRoom() {
    this.roomGroup = new THREE.Group();
    const plaster = createPlasterTexture("#f7f5f0", 0.025);

    this.roomMaterials = {
      wall: new THREE.MeshStandardMaterial({ color: ROOM_THEMES.white.wall, map: plaster, roughness: 0.92 }),
      floor: new THREE.MeshStandardMaterial({ color: ROOM_THEMES.white.floor, map: plaster, roughness: 0.88 }),
      ceiling: new THREE.MeshStandardMaterial({ color: ROOM_THEMES.white.ceiling, roughness: 0.95 }),
      trim: new THREE.MeshStandardMaterial({ color: ROOM_THEMES.white.trim, roughness: 0.75 }),
      board: new THREE.MeshStandardMaterial({ color: ROOM_THEMES.white.board, roughness: 0.82 }),
      boardRim: new THREE.MeshStandardMaterial({ color: ROOM_THEMES.white.boardRim, roughness: 0.5 }),
      rivet: new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.35, metalness: 0.65 }),
      lampPanel: new THREE.MeshBasicMaterial({ color: 0xffffff }),
    };

    const addBoxWall = (w, h, d, x, y, z, mat, receiveShadow = true) => {
      const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat);
      m.position.set(x, y, z);
      m.receiveShadow = receiveShadow;
      this.roomGroup.add(m);
      return m;
    };

    addBoxWall(ROOM_W, ROOM_H, 0.2, 0, 0, BACK_WALL_Z - 0.1, this.roomMaterials.wall);
    addBoxWall(0.2, ROOM_H, ROOM_D, -ROOM_W / 2 - 0.1, 0, 0, this.roomMaterials.wall);
    addBoxWall(0.2, ROOM_H, ROOM_D, ROOM_W / 2 + 0.1, 0, 0, this.roomMaterials.wall);
    addBoxWall(ROOM_W, 0.2, ROOM_D, 0, -ROOM_H / 2 - 0.1, 0, this.roomMaterials.floor);
    addBoxWall(ROOM_W, 0.2, ROOM_D, 0, ROOM_H / 2 + 0.1, 0, this.roomMaterials.ceiling, false);

    this.cornerLineMat = new THREE.LineBasicMaterial({ color: ROOM_THEMES.white.trim, transparent: true, opacity: 0.7 });
    const cornerPts = [
      new THREE.Vector3(-ROOM_W / 2, -ROOM_H / 2, BACK_WALL_Z),
      new THREE.Vector3(-ROOM_W / 2, ROOM_H / 2, BACK_WALL_Z),
      new THREE.Vector3(ROOM_W / 2, -ROOM_H / 2, BACK_WALL_Z),
      new THREE.Vector3(ROOM_W / 2, ROOM_H / 2, BACK_WALL_Z),
      new THREE.Vector3(-ROOM_W / 2, ROOM_H / 2, BACK_WALL_Z),
      new THREE.Vector3(ROOM_W / 2, ROOM_H / 2, BACK_WALL_Z),
      new THREE.Vector3(-ROOM_W / 2, ROOM_H / 2, BACK_WALL_Z),
      new THREE.Vector3(-ROOM_W / 2, ROOM_H / 2, ROOM_D / 2),
      new THREE.Vector3(ROOM_W / 2, ROOM_H / 2, BACK_WALL_Z),
      new THREE.Vector3(ROOM_W / 2, ROOM_H / 2, ROOM_D / 2),
      new THREE.Vector3(-ROOM_W / 2, -ROOM_H / 2, BACK_WALL_Z),
      new THREE.Vector3(-ROOM_W / 2, -ROOM_H / 2, ROOM_D / 2),
      new THREE.Vector3(ROOM_W / 2, -ROOM_H / 2, BACK_WALL_Z),
      new THREE.Vector3(ROOM_W / 2, -ROOM_H / 2, ROOM_D / 2),
    ];
    this.roomGroup.add(new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(cornerPts), this.cornerLineMat));

    addBoxWall(ROOM_W, 0.16, 0.04, 0, -ROOM_H / 2 + 0.08, BACK_WALL_Z + 0.02, this.roomMaterials.trim);
    addBoxWall(0.04, 0.16, ROOM_D, -ROOM_W / 2 + 0.02, -ROOM_H / 2 + 0.08, 0, this.roomMaterials.trim);
    addBoxWall(0.04, 0.16, ROOM_D, ROOM_W / 2 - 0.02, -ROOM_H / 2 + 0.08, 0, this.roomMaterials.trim);

    const fixture = new THREE.Mesh(new THREE.BoxGeometry(3.6, 0.05, 1.2), this.roomMaterials.lampPanel);
    fixture.position.set(0, ROOM_H / 2 - 0.025, -1.2);
    this.roomGroup.add(fixture);

    const panelPositions = { left: -2.90, right: 2.90 };
    for (const [key, cx] of Object.entries(panelPositions)) {
      const bz = BACK_WALL_Z + PANEL_DEPTH / 2 + 0.01;
      const panelMesh = new THREE.Mesh(
        new THREE.BoxGeometry(PANEL_W, PANEL_H, PANEL_DEPTH),
        this.roomMaterials.board
      );
      panelMesh.position.set(cx, PANEL_CY, bz);
      panelMesh.castShadow = true;
      panelMesh.receiveShadow = true;
      this.roomGroup.add(panelMesh);

      const frameEdges = new THREE.LineSegments(
        new THREE.EdgesGeometry(new THREE.BoxGeometry(PANEL_W + 0.01, PANEL_H + 0.01, PANEL_DEPTH + 0.004)),
        new THREE.LineBasicMaterial({ color: ROOM_THEMES.white.boardRim })
      );
      frameEdges.position.copy(panelMesh.position);
      this.roomGroup.add(frameEdges);

      const pinOffsets = [
        [-PANEL_W / 2 + 0.12, PANEL_H / 2 - 0.12],
        [PANEL_W / 2 - 0.12, PANEL_H / 2 - 0.12],
        [-PANEL_W / 2 + 0.12, -PANEL_H / 2 + 0.12],
        [PANEL_W / 2 - 0.12, -PANEL_H / 2 + 0.12],
      ];
      for (const [ox, oy] of pinOffsets) {
        const pin = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.025, 0.03, 12), this.roomMaterials.rivet);
        pin.rotation.x = Math.PI / 2;
        pin.position.set(cx + ox, PANEL_CY + oy, BOARD_Z_FRONT + 0.008);
        this.roomGroup.add(pin);
      }

      const headerMat = new THREE.MeshBasicMaterial({ transparent: true, opacity: 0.95 });
      const headerMesh = new THREE.Mesh(new THREE.PlaneGeometry(PANEL_W - 0.5, 0.52), headerMat);
      headerMesh.position.set(cx, PANEL_CY + PANEL_H / 2 - 0.34, BOARD_Z_FRONT + 0.004);
      this.roomGroup.add(headerMesh);
      this.panelHeaders.push({ key, mesh: headerMesh, mat: headerMat });
    }

    this.scene.add(this.roomGroup);
  }

  _buildDustMotes() {
    const count = 90;
    const positions = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      positions[i * 3] = (Math.random() - 0.5) * 10.5;
      positions[i * 3 + 1] = (Math.random() - 0.5) * 5.6;
      positions[i * 3 + 2] = BACK_WALL_Z + 0.6 + Math.random() * 5.8;
    }
    const geom = new THREE.BufferGeometry();
    geom.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    this.dustMat = new THREE.PointsMaterial({
      color: 0xfff8dc,
      size: 0.03,
      transparent: true,
      opacity: 0.35,
      depthWrite: false,
    });
    this.dustPoints = new THREE.Points(geom, this.dustMat);
    this.scene.add(this.dustPoints);
  }

  setMoveMode(enabled) {
    this.moveMode = Boolean(enabled);
    this.canvasEl.style.cursor = this.moveMode ? "move" : "grab";
  }

  setEffects(partial) {
    Object.assign(this.effects, partial);
    this._applyEffectsState();
  }

  _applyEffectsState() {
    const theme = ROOM_THEMES[this.effects.roomFinish] || ROOM_THEMES.white;
    this.scene.background.setHex(theme.sky);
    this.roomMaterials.wall.color.setHex(theme.wall);
    this.roomMaterials.floor.color.setHex(theme.floor);
    this.roomMaterials.ceiling.color.setHex(theme.ceiling);
    this.roomMaterials.board.color.setHex(theme.board);
    this.roomMaterials.boardRim.color.setHex(theme.boardRim);
    this.roomMaterials.trim.color.setHex(theme.trim);
    if (this.cornerLineMat) this.cornerLineMat.color.setHex(theme.trim);
    this.hemiLight.color.setHex(theme.hemiSky);
    this.hemiLight.groundColor.setHex(theme.hemiGround);
    this.beamMat.color.setHex(theme.beamColor);

    const roomPct = this.effects.roomLight / 100;
    const warmPct = this.effects.warmLamp / 100;
    const focusDim = this.effects.focusLight ? 0.28 : 1.0;

    this.hemiLight.intensity = (0.35 + roomPct * 1.15) * focusDim;
    this.roomLamp.intensity = roomPct * 28 * focusDim;
    this.warmDirLight.intensity = warmPct * 1.75 * (this.effects.focusLight ? 0.35 : 1.0);
    this.roomMaterials.lampPanel.color.setScalar(0.35 + roomPct * 0.65 * focusDim);

    this.spotLight.intensity = this.effects.focusLight ? 24 : 0;
    this.beamMat.opacity = this.effects.focusLight ? 0.085 : 0;

    this.dustPoints.visible = Boolean(this.effects.dustMotes);
    this.dustMat.opacity = this.effects.focusLight ? 0.55 : (this.effects.roomFinish === "dark" ? 0.32 : 0.16);
    this.dustMat.color.setHex(this.effects.roomFinish === "dark" ? 0xfff5d0 : 0xd6d3c9);

    if (this.board) {
      for (const h of this.panelHeaders) {
        const old = h.mat.map;
        h.mat.map = paintBoardHeaderCanvas(this.board.panels[h.key], this.effects.roomFinish);
        h.mat.needsUpdate = true;
        if (old) old.dispose();
      }
    }
  }

  /**
   * Render sticky notes freely at their own (x, y, zOrder, rot) coordinates — zero forced grids.
   */
  setBoard(board) {
    this.board = board;

    for (const h of this.panelHeaders) {
      const old = h.mat.map;
      h.mat.map = paintBoardHeaderCanvas(board.panels[h.key], this.effects.roomFinish);
      h.mat.needsUpdate = true;
      if (old) old.dispose();
    }

    for (const entry of this.noteMeshes) {
      this.scene.remove(entry.mesh);
      entry.mesh.geometry.dispose();
      if (entry.mesh.material.map) entry.mesh.material.map.dispose();
      entry.mesh.material.dispose();
    }
    this.noteMeshes = [];

    const maxAniso = this.renderer.capabilities.getMaxAnisotropy();
    const noteW = 0.66;
    const noteH = 0.62;

    const sortedNotes = [...board.notes].sort((a, b) => (a.zOrder ?? 0) - (b.zOrder ?? 0));
    sortedNotes.forEach((note, layerIdx) => {
      const x = typeof note.x === "number" ? note.x : 0;
      const y = typeof note.y === "number" ? note.y : 0;
      const zLayer = note.zOrder ?? layerIdx;
      // Distinct Z plane offset per layer avoids WebGL Z-fighting when sticky notes overlap
      const z = BOARD_Z_FRONT + 0.014 + zLayer * 0.008;

      const geom = new THREE.PlaneGeometry(noteW, noteH, 8, 12);
      const basePos = Float32Array.from(geom.attributes.position.array);
      const tex = paintStickyCanvas(note, maxAniso);

      const mat = new THREE.MeshStandardMaterial({
        map: tex,
        roughness: 0.76,
        metalness: 0.01,
        side: THREE.DoubleSide,
      });

      const mesh = new THREE.Mesh(geom, mat);
      mesh.position.set(x, y, z);
      mesh.rotation.z = typeof note.rot === "number" ? note.rot : 0;
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      mesh.renderOrder = zLayer;
      mesh.userData.noteId = note.id;

      this.scene.add(mesh);
      this.noteMeshes.push({
        id: note.id,
        note,
        mesh,
        basePos,
        baseZ: z,
        width: noteW,
        height: noteH,
        phase: layerIdx * 1.13,
      });
    });

    if (this.focusedId && !this.noteMeshes.some((n) => n.id === this.focusedId)) {
      this.zoomOut();
    }
  }

  zoomToNote(noteId) {
    const item = this.noteMeshes.find((n) => n.id === noteId);
    if (!item) return;
    this.focusedId = noteId;
    const w = this.canvasEl.clientWidth || window.innerWidth;
    const h = this.canvasEl.clientHeight || window.innerHeight;
    if (w > 0 && h > 0) {
      this.camera.aspect = w / h;
      this.camera.updateProjectionMatrix();
      this.renderer.setSize(w, h, false);
    }
    const p = item.mesh.position;
    const vFov = THREE.MathUtils.degToRad(this.camera.fov);
    const fitH = (item.height / 2) / Math.tan(vFov / 2) * 1.48;
    const fitW = (item.width / 2) / (Math.tan(vFov / 2) * Math.max(0.4, this.camera.aspect)) * 1.28;
    const dist = Math.max(0.95, fitH, fitW);
    const targetCamPos = new THREE.Vector3(p.x, p.y - 0.025, p.z + dist);
    const targetLook = new THREE.Vector3(p.x, p.y - 0.015, p.z);
    this._startCameraGlide(targetCamPos, targetLook);
    this.callbacks.onFocusChange?.(item.note);
  }

  zoomOut() {
    this.focusedId = null;
    this._startCameraGlide(OVERVIEW_POS.clone(), OVERVIEW_TARGET.clone());
    this.callbacks.onFocusChange?.(null);
  }

  _startCameraGlide(endPos, endTarget) {
    if (this.reducedMotion) {
      this.camera.position.copy(endPos);
      this.controls.target.copy(endTarget);
      this.controls.update();
      this.camAnim = null;
      return;
    }
    this.controls.enabled = false;
    this.camAnim = {
      startPos: this.camera.position.clone(),
      startTarget: this.controls.target.clone(),
      endPos,
      endTarget,
      progress: 0,
      duration: 0.55,
    };
  }

  _updateNDC(ev) {
    const rect = this.canvasEl.getBoundingClientRect();
    this.pointerNDC.x = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
    this.pointerNDC.y = -((ev.clientY - rect.top) / rect.height) * 2 + 1;
  }

  _bindEvents() {
    let downX = 0;
    let downY = 0;
    let pointerMoved = false;

    this._onPointerDown = (ev) => {
      downX = ev.clientX;
      downY = ev.clientY;
      pointerMoved = false;
      this.camAnim = null;

      this._updateNDC(ev);
      this.raycaster.setFromCamera(this.pointerNDC, this.camera);
      const hits = this.raycaster.intersectObjects(this.noteMeshes.map((n) => n.mesh), false);

      // Move note freely on the 3D wall when Move Mode is active or Shift is held
      if (hits.length > 0 && ev.button === 0 && (this.moveMode || ev.shiftKey)) {
        const hitMesh = hits[0].object;
        const entry = this.noteMeshes.find((n) => n.mesh === hitMesh);
        if (entry && this.raycaster.ray.intersectPlane(this.wallPlane, this.dragHit)) {
          this.controls.enabled = false;
          const topZ = Math.max(...this.noteMeshes.map((n) => n.baseZ), BOARD_Z_FRONT) + 0.015;
          entry.mesh.position.z = topZ;
          entry.mesh.renderOrder = 9999;
          this.dragging = {
            entry,
            offsetX: entry.mesh.position.x - this.dragHit.x,
            offsetY: entry.mesh.position.y - this.dragHit.y,
            moved: false,
          };
          this.canvasEl.setPointerCapture?.(ev.pointerId);
          this.canvasEl.style.cursor = "grabbing";
          return;
        }
      }

      this.controls.enabled = true;
    };

    this._updateCursorSpotTarget = (hitPoint = null) => {
      if (hitPoint) {
        this.cursorTarget.copy(hitPoint);
        this.hasCursorTarget = true;
        return;
      }
      if (this.raycaster.ray.intersectPlane(this.wallPlane, this.cursorHit)) {
        this.cursorTarget.set(
          THREE.MathUtils.clamp(this.cursorHit.x, -ROOM_W / 2 + 0.25, ROOM_W / 2 - 0.25),
          THREE.MathUtils.clamp(this.cursorHit.y, -ROOM_H / 2 + 0.25, ROOM_H / 2 - 0.25),
          BOARD_Z_FRONT + 0.02
        );
        this.hasCursorTarget = true;
      }
    };

    this._onPointerMove = (ev) => {
      this._updateNDC(ev);
      if (Math.hypot(ev.clientX - downX, ev.clientY - downY) > 6) pointerMoved = true;
      this.raycaster.setFromCamera(this.pointerNDC, this.camera);

      if (this.dragging) {
        if (this.raycaster.ray.intersectPlane(this.wallPlane, this.dragHit)) {
          const nx = THREE.MathUtils.clamp(
            this.dragHit.x + this.dragging.offsetX,
            WALL_BOUNDS.xMin,
            WALL_BOUNDS.xMax
          );
          const ny = THREE.MathUtils.clamp(
            this.dragHit.y + this.dragging.offsetY,
            WALL_BOUNDS.yMin,
            WALL_BOUNDS.yMax
          );
          this.dragging.entry.mesh.position.x = nx;
          this.dragging.entry.mesh.position.y = ny;
          this.dragging.moved = true;
          this._updateCursorSpotTarget(this.dragging.entry.mesh.position);
        }
        return;
      }

      if (ev.target !== this.canvasEl) {
        this.hoveredId = null;
        this._updateCursorSpotTarget();
        return;
      }

      const hits = this.raycaster.intersectObjects(this.noteMeshes.map((n) => n.mesh), false);
      const hitId = hits[0]?.object?.userData?.noteId || null;
      this.hoveredId = hitId;
      this._updateCursorSpotTarget(hits[0]?.point || null);
      if (hitId) {
        this.canvasEl.style.cursor = this.moveMode || ev.shiftKey ? "move" : "pointer";
      } else {
        this.canvasEl.style.cursor = this.moveMode ? "move" : "grab";
      }
    };

    this._onPointerLeave = () => {
      this.hoveredId = null;
      this.hasCursorTarget = false;
    };

    this._onPointerUp = (ev) => {
      if (this.dragging) {
        const drag = this.dragging;
        this.dragging = null;
        this.controls.enabled = true;
        this.canvasEl.releasePointerCapture?.(ev.pointerId);
        this.canvasEl.style.cursor = this.moveMode ? "move" : "grab";
        if (drag.moved) {
          const fx = Number(drag.entry.mesh.position.x.toFixed(3));
          const fy = Number(drag.entry.mesh.position.y.toFixed(3));
          this.callbacks.onNoteMoved?.(drag.entry.note, fx, fy);
          return;
        }
      }

      if (pointerMoved || ev.button !== 0) return;
      this._updateNDC(ev);
      this.raycaster.setFromCamera(this.pointerNDC, this.camera);
      const hits = this.raycaster.intersectObjects(this.noteMeshes.map((n) => n.mesh), false);
      if (hits.length > 0) {
        const hitId = hits[0].object.userData.noteId;
        if (this.focusedId === hitId) {
          const item = this.noteMeshes.find((n) => n.id === hitId);
          if (item) this.callbacks.onEditRequest?.(item.note);
        } else {
          this.zoomToNote(hitId);
        }
      } else if (this.focusedId) {
        this.zoomOut();
      }
    };

    this._onResize = () => {
      this.camera.aspect = window.innerWidth / window.innerHeight;
      this.camera.updateProjectionMatrix();
      this.renderer.setSize(window.innerWidth, window.innerHeight, false);
    };

    this.canvasEl.addEventListener("pointerdown", this._onPointerDown);
    window.addEventListener("pointermove", this._onPointerMove);
    this.canvasEl.addEventListener("pointerup", this._onPointerUp);
    document.documentElement.addEventListener("mouseleave", this._onPointerLeave);
    window.addEventListener("resize", this._onResize);
  }

  _updateWindAndFocus(elapsed) {
    const windPower = this.effects.wind / 100;

    for (const entry of this.noteMeshes) {
      const posAttr = entry.mesh.geometry.attributes.position;
      const arr = posAttr.array;
      const base = entry.basePos;
      const halfH = entry.height / 2;
      const isActive = entry.id === this.focusedId || entry.id === this.hoveredId;

      for (let i = 0; i < posAttr.count; i++) {
        const bx = base[i * 3];
        const by = base[i * 3 + 1];
        const drop = Math.max(0, (halfH - by) / entry.height);
        const baseCurl = Math.pow(drop, 2.0) * 0.065;
        const gust =
          windPower > 0.01
            ? Math.pow(drop, 1.7) *
              windPower *
              (0.055 * Math.sin(elapsed * 2.1 + entry.phase + bx * 1.6) +
                0.025 * Math.cos(elapsed * 4.3 + entry.phase * 1.9 + by * 2.2))
            : 0;

        arr[i * 3] = bx;
        arr[i * 3 + 1] = by;
        arr[i * 3 + 2] = Math.max(0, baseCurl + gust + (isActive ? drop * 0.016 : 0));
      }
      posAttr.needsUpdate = true;
      entry.mesh.geometry.computeVertexNormals();
    }

    const spotEntry = this.focusedId ? this.noteMeshes.find((n) => n.id === this.focusedId) : null;
    const goal = spotEntry
      ? spotEntry.mesh.position
      : this.hasCursorTarget
        ? this.cursorTarget
        : new THREE.Vector3(0, 0.2, BACK_WALL_Z + 0.1);
    this.spotTarget.position.lerp(goal, 0.22);
    this.beamMesh.lookAt(this.spotTarget.position);

    if (this.dustPoints.visible && windPower > 0) {
      const pAttr = this.dustPoints.geometry.attributes.position;
      const pArr = pAttr.array;
      for (let i = 0; i < pAttr.count; i++) {
        pArr[i * 3] += Math.sin(elapsed * 0.5 + i) * 0.0018 * (0.4 + windPower);
        pArr[i * 3 + 1] += Math.cos(elapsed * 0.4 + i * 0.7) * 0.001;
        if (pArr[i * 3] > 5.5) pArr[i * 3] = -5.5;
        if (pArr[i * 3] < -5.5) pArr[i * 3] = 5.5;
      }
      pAttr.needsUpdate = true;
    }
  }

  _animate() {
    if (this.disposed) return;
    requestAnimationFrame(() => this._animate());

    const dt = Math.min(0.15, this.clock.getDelta());
    const elapsed = this.clock.elapsedTime;

    if (this.camAnim) {
      this.camAnim.progress = Math.min(1, this.camAnim.progress + dt / this.camAnim.duration);
      const t = 1 - Math.pow(1 - this.camAnim.progress, 3);
      this.camera.position.lerpVectors(this.camAnim.startPos, this.camAnim.endPos, t);
      this.controls.target.lerpVectors(this.camAnim.startTarget, this.camAnim.endTarget, t);
      if (this.camAnim.progress >= 1) {
        this.camAnim = null;
        this.controls.enabled = true;
      }
    }

    if (this.controls.enabled) this.controls.update();
    this.camera.position.x = THREE.MathUtils.clamp(this.camera.position.x, -ROOM_W / 2 + 0.7, ROOM_W / 2 - 0.7);
    this.camera.position.y = THREE.MathUtils.clamp(this.camera.position.y, -ROOM_H / 2 + 0.7, ROOM_H / 2 - 0.7);
    this.camera.position.z = THREE.MathUtils.clamp(this.camera.position.z, BACK_WALL_Z + 0.6, ROOM_D / 2 - 0.7);

    this._updateWindAndFocus(elapsed);
    this.renderer.render(this.scene, this.camera);
  }

  dispose() {
    this.disposed = true;
    this.canvasEl.removeEventListener("pointerdown", this._onPointerDown);
    window.removeEventListener("pointermove", this._onPointerMove);
    this.canvasEl.removeEventListener("pointerup", this._onPointerUp);
    document.documentElement.removeEventListener("mouseleave", this._onPointerLeave);
    window.removeEventListener("resize", this._onResize);
    this.controls.dispose();
    this.renderer.dispose();
  }
}
