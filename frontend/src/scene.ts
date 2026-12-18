import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import type { Result, Sensor } from "./api";
import { dirToThree, toThree, weightColour, type V3 } from "./geometry";

/** 3D view. Everything is drawn from local data only; no remote textures or fonts. */
export class View {
  private renderer: THREE.WebGLRenderer;
  private scene = new THREE.Scene();
  private camera: THREE.PerspectiveCamera;
  private controls: OrbitControls;
  private dynamic = new THREE.Group();

  constructor(private canvas: HTMLCanvasElement) {
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
    this.camera = new THREE.PerspectiveCamera(50, 1, 0.1, 500);
    this.camera.position.set(20, 9, 22);
    this.controls = new OrbitControls(this.camera, canvas);
    this.controls.target.set(0, -4, 0);
    this.scene.background = new THREE.Color(0x0b0e12);
    this.scene.add(new THREE.AmbientLight(0xffffff, 0.9));
    const grid = new THREE.GridHelper(60, 30, 0x3a4658, 0x232c39);
    this.scene.add(grid); // ground surface, z = 0
    const plane = new THREE.Mesh(new THREE.PlaneGeometry(60, 60), new THREE.MeshBasicMaterial({ color: 0x1a222d, transparent: true, opacity: 0.35, side: THREE.DoubleSide }));
    plane.rotation.x = -Math.PI / 2;
    plane.position.y = -0.01;
    this.scene.add(plane);
    this.scene.add(this.dynamic);
    const ro = new ResizeObserver(() => this.resize());
    ro.observe(canvas.parentElement ?? canvas);
    this.resize();
    const loop = () => { this.controls.update(); this.renderer.render(this.scene, this.camera); requestAnimationFrame(loop); };
    loop();
  }

  private resize() {
    const p = this.canvas.parentElement ?? this.canvas;
    const w = Math.max(p.clientWidth, 10), h = Math.max(p.clientHeight, 10);
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
  }

  private marker(p: V3, colour: number, r: number, wire = false): THREE.Mesh {
    const m = new THREE.Mesh(new THREE.SphereGeometry(r, 16, 12), new THREE.MeshBasicMaterial({ color: colour, wireframe: wire }));
    m.position.set(...toThree(p));
    return m;
  }

  clear() {
    this.dynamic.traverse((o) => { const m = o as THREE.Mesh; m.geometry?.dispose?.(); (m.material as THREE.Material | undefined)?.dispose?.(); });
    this.dynamic.clear();
    this.canvas.dataset.estimate = "";
    this.canvas.dataset.truth = "";
    this.canvas.dataset.sensors = "0";
    this.canvas.dataset.cloud = "0";
    this.canvas.dataset.ellipsoid = "0";
  }

  /** Vertical drop line from a point up to the surface: makes depth readable in a 3-D view. */
  private dropLine(p: V3, colour: number) {
    const a = toThree(p), b = toThree([p[0], p[1], 0]);
    const g = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(...a), new THREE.Vector3(...b)]);
    this.dynamic.add(new THREE.Line(g, new THREE.LineBasicMaterial({ color: colour })));
  }

  show(sensors: Sensor[], truth: V3 | null, res: Result | null) {
    this.clear();
    for (const s of sensors) this.dynamic.add(this.marker(s.position_m, 0x58a6ff, 0.35));
    this.canvas.dataset.sensors = String(sensors.length);
    if (truth) { this.dynamic.add(this.marker(truth, 0x3fb950, 0.5, true)); this.dropLine(truth, 0x3fb950); this.canvas.dataset.truth = JSON.stringify(truth); }
    if (res?.cloud) {
      const n = res.cloud.points_m.length;
      this.canvas.dataset.cloud = String(n);
      const pos = new Float32Array(n * 3), col = new Float32Array(n * 3);
      const wmax = Math.max(...res.cloud.weights, 1e-12);
      res.cloud.points_m.forEach((p, i) => {
        pos.set(toThree(p), i * 3);
        col.set(weightColour(res.cloud!.weights[i] / wmax), i * 3);
      });
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
      g.setAttribute("color", new THREE.BufferAttribute(col, 3));
      this.dynamic.add(new THREE.Points(g, new THREE.PointsMaterial({ size: 0.9, vertexColors: true, transparent: true, opacity: 0.85, sizeAttenuation: true })));
    }
    if (res?.estimate_m && res.credible_region) {
      this.dynamic.add(this.marker(res.estimate_m, 0xf85149, 0.45));
      this.dropLine(res.estimate_m, 0xf85149);
      this.canvas.dataset.estimate = JSON.stringify(res.estimate_m);
      const [a, b, c] = res.credible_region.semi_axes_m;
      const dirs = res.credible_region.axes_directions.map((d) => new THREE.Vector3(...dirToThree(d as V3)));
      const ell = new THREE.Mesh(new THREE.SphereGeometry(1, 24, 16), new THREE.MeshBasicMaterial({ color: 0xf85149, wireframe: true, transparent: true, opacity: 0.35 }));
      const basis = new THREE.Matrix4().makeBasis(dirs[0], dirs[1], dirs[2]);
      ell.matrixAutoUpdate = false;
      ell.matrix.copy(new THREE.Matrix4().setPosition(...toThree(res.estimate_m)).multiply(basis).multiply(new THREE.Matrix4().makeScale(Math.max(a, 0.05), Math.max(b, 0.05), Math.max(c, 0.05))));
      this.dynamic.add(ell);
      this.canvas.dataset.ellipsoid = "1";
    }
  }
}
