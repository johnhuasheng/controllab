/** 五个实验的三维场景。所有位置、角度都由物理引擎的状态直接换算，场景本身不含任何动画曲线。 */
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'
import type { LabKind } from '../lib/types'
import { BEAM, RAIL, TANK_H, type P, type Sim } from './engine'

type V3 = [number, number, number]
type Updater = (s: Sim, p: P, ref: number) => void
const mat = (color: number, metalness = 0.1, roughness = 0.5, extra: object = {}) => new THREE.MeshStandardMaterial({ color, metalness, roughness, ...extra })
const M = {
  steel: () => mat(0xb9bec6, 0.9, 0.28),
  dark: () => mat(0x3a4048, 0.6, 0.45),
  base: () => mat(0x59626e, 0.35, 0.55),
  blue: () => mat(0x2563a8, 0.25, 0.4),
  orange: () => mat(0xd9731a, 0.15, 0.45),
  brass: () => mat(0xc49a45, 0.9, 0.3),
  rubber: () => mat(0x22262b, 0, 0.85),
  white: () => mat(0xe9ecef, 0.05, 0.5),
  green: () => mat(0x1b8a5a, 0.1, 0.5),
  red: () => mat(0xc0392b, 0.15, 0.45),
  water: () => new THREE.MeshPhysicalMaterial({ color: 0x3f8fc9, roughness: 0.08, transparent: true, opacity: 0.72, depthWrite: false }),
  glass: () => new THREE.MeshPhysicalMaterial({ color: 0xdfeaf2, roughness: 0.04, transparent: true, opacity: 0.2, side: THREE.DoubleSide, depthWrite: false }),
}

function mesh(g: THREE.BufferGeometry, m: THREE.Material, pos: V3 = [0, 0, 0], rot: V3 = [0, 0, 0], shadow = true) {
  const o = new THREE.Mesh(g, m)
  o.position.set(...pos)
  o.rotation.set(...rot)
  o.castShadow = shadow
  o.receiveShadow = shadow
  return o
}
const box = (w: number, h: number, d: number, m: THREE.Material, pos?: V3, r = 0.01) => mesh(new RoundedBoxGeometry(w, h, d, 3, Math.min(r, w / 3, h / 3, d / 3)), m, pos)
const cyl = (r: number, h: number, m: THREE.Material, pos?: V3, rot?: V3, r2 = r) => mesh(new THREE.CylinderGeometry(r2, r, h, 48), m, pos, rot)
const Z: V3 = [Math.PI / 2, 0, 0]
const X: V3 = [0, 0, Math.PI / 2]

/** 文字标牌（画布纹理，字体取系统中文字体） */
function label(text: string, h = 0.09, color = '#3c4650') {
  const c = document.createElement('canvas')
  const g = c.getContext('2d')!
  const font = "500 48px 'Microsoft YaHei','PingFang SC','WenQuanYi Zen Hei',sans-serif"
  g.font = font
  c.width = Math.ceil(g.measureText(text).width) + 16
  c.height = 64
  g.font = font
  g.fillStyle = color
  g.textBaseline = 'middle'
  g.fillText(text, 8, 34)
  const t = new THREE.CanvasTexture(c)
  t.colorSpace = THREE.SRGBColorSpace
  t.anisotropy = 4
  const o = new THREE.Mesh(new THREE.PlaneGeometry((h * c.width) / c.height, h), new THREE.MeshBasicMaterial({ map: t, transparent: true, depthWrite: false }))
  return o
}

/** 沿 x 方向的刻度尺 */
function ruler(from: number, to: number, major: number, minor: number, unit: string, size = 0.05) {
  const g = new THREE.Group()
  const m = M.dark()
  g.add(box(to - from + 0.04, 0.012, size * 4.6, M.white(), [(from + to) / 2, 0, size * 1.35], 0.003))
  const n = Math.round((to - from) / minor)
  const k = Math.round(major / minor)
  for (let i = 0; i <= n; i++) {
    const x = from + i * minor
    const big = i % k === 0
    g.add(mesh(new THREE.BoxGeometry(big ? 0.006 : 0.003, 0.002, size * (big ? 0.8 : 0.45)), m, [x, 0.0075, -size * 0.35 + (big ? 0 : -size * 0.15)], [0, 0, 0], false))
    if (big) {
      const t = label(`${Number(x.toFixed(2))}${i === n ? ' ' + unit : ''}`.replace('-', '−'), size * 2.3)
      t.position.set(x, 0.009, size * 2)
      t.rotation.x = -Math.PI / 2
      g.add(t)
    }
  }
  return g
}

/** 沿曲线生成的管，逐帧更新顶点 */
class Tube {
  mesh: THREE.Mesh
  private pos: THREE.BufferAttribute
  constructor(
    private n: number,
    private k: number,
    m: THREE.Material,
  ) {
    const g = new THREE.BufferGeometry()
    this.pos = new THREE.BufferAttribute(new Float32Array((n + 1) * (k + 1) * 3), 3)
    g.setAttribute('position', this.pos)
    const idx: number[] = []
    for (let i = 0; i < n; i++)
      for (let j = 0; j < k; j++) {
        const a = i * (k + 1) + j
        idx.push(a, a + k + 1, a + 1, a + 1, a + k + 1, a + k + 2)
      }
    g.setIndex(idx)
    this.mesh = new THREE.Mesh(g, m)
    this.mesh.castShadow = true
    this.mesh.frustumCulled = false
  }
  set(f: (s: number) => V3, r: (s: number) => number) {
    const a = new THREE.Vector3()
    const b = new THREE.Vector3()
    const t = new THREE.Vector3()
    const u = new THREE.Vector3()
    const v = new THREE.Vector3()
    const up = new THREE.Vector3(0, 0, 1)
    for (let i = 0; i <= this.n; i++) {
      const s = i / this.n
      a.set(...f(Math.max(0, s - 1e-3)))
      b.set(...f(Math.min(1, s + 1e-3)))
      t.subVectors(b, a).normalize()
      u.crossVectors(up, t)
      if (u.lengthSq() < 1e-6) u.set(1, 0, 0)
      u.normalize()
      v.crossVectors(t, u)
      const c = f(s)
      const R = r(s)
      for (let j = 0; j <= this.k; j++) {
        const q = (j / this.k) * 2 * Math.PI
        const cs = Math.cos(q) * R
        const sn = Math.sin(q) * R
        this.pos.setXYZ(i * (this.k + 1) + j, c[0] + u.x * cs + v.x * sn, c[1] + u.y * cs + v.y * sn, c[2] + u.z * cs + v.z * sn)
      }
    }
    this.pos.needsUpdate = true
    this.mesh.geometry.computeVertexNormals()
  }
}

/** 力的箭头，长度与大小成正比 */
class Arrow {
  g = new THREE.Group()
  private shaft: THREE.Mesh
  private head: THREE.Mesh
  constructor(m: THREE.Material, r = 0.012) {
    this.shaft = cyl(r, 1, m, [0.5, 0, 0], X)
    this.head = mesh(new THREE.ConeGeometry(r * 2.6, r * 7, 24), m, [1, 0, 0], [0, 0, -Math.PI / 2])
    this.shaft.castShadow = this.head.castShadow = false
    this.g.add(this.shaft, this.head)
    this.r = r
  }
  private r: number
  set(len: number) {
    const L = Math.abs(len)
    this.g.visible = L > 0.01
    this.g.rotation.y = len < 0 ? Math.PI : 0
    this.shaft.scale.y = L
    this.shaft.position.x = L / 2
    this.head.position.x = L + this.r * 3
  }
}

const marker = (h = 0.1) => mesh(new THREE.ConeGeometry(h * 0.4, h, 4), M.red(), [0, 0, 0], [0, Math.PI / 4, 0])

/** cam 只给出视线方向；距离由 w、h（需要完整看到的宽与高，米）和画面比例算出 */
type Built = { cam: V3; look: V3; w: number; h: number; update: Updater }
type Builder = (g: THREE.Group, p: P) => Built

const pendulum: Builder = (g, p) => {
  const Y = 0.55
  for (const x of [-RAIL - 0.05, RAIL + 0.05]) {
    g.add(box(0.1, Y + 0.08, 0.34, M.base(), [x, (Y + 0.08) / 2, 0], 0.015), box(0.34, 0.04, 0.5, M.dark(), [x, 0.02, 0], 0.01))
    g.add(cyl(0.03, 0.05, M.rubber(), [x - Math.sign(x) * 0.075, Y, 0], X))
  }
  for (const z of [-0.1, 0.1]) g.add(cyl(0.016, 2 * RAIL + 0.1, M.steel(), [0, Y, z], X))
  const ru = ruler(-2, 2, 0.5, 0.1, 'm', 0.06)
  ru.position.set(0, 0.012, 0.42)
  g.add(ru)
  const cart = new THREE.Group()
  const s = Math.cbrt(p.M)
  const cw = 0.34
  const ch = 0.1 * Math.min(1.7, Math.max(0.8, s))
  cart.add(box(cw, ch, 0.28, M.blue(), [0, 0.035 + ch / 2, 0], 0.02))
  for (const x of [-0.11, 0.11]) for (const z of [-0.1, 0.1]) cart.add(box(0.07, 0.05, 0.05, M.dark(), [x, 0.012, z], 0.008))
  const py = 0.035 + ch + 0.03
  cart.add(box(0.07, 0.07, 0.05, M.dark(), [0, py, 0.075], 0.008))
  cart.add(cyl(0.018, 0.2, M.steel(), [0, py, 0.12], Z))
  cart.position.y = Y
  const pole = new THREE.Group()
  const r = Math.min(0.03, 0.013 * Math.cbrt(p.m / 0.2) + 0.004)
  const L = 2 * p.l
  pole.add(cyl(r, L, M.orange(), [0, L / 2, 0]), cyl(0.034, 0.045, M.steel(), [0, 0, 0], Z), mesh(new THREE.SphereGeometry(r * 1.25, 24, 16), M.brass(), [0, L, 0]))
  pole.position.set(0, py, 0.19)
  cart.add(pole)
  const F = new Arrow(M.green())
  F.g.position.set(0, 0.035 + ch / 2, -0.2)
  cart.add(F.g)
  g.add(cart)
  const mk = marker()
  mk.rotation.x = Math.PI
  mk.position.set(0, 0.14, 0.42)
  g.add(mk)
  return {
    cam: [0.55, 2.0, 4.3], look: [0, 0.8, 0], w: 5.2, h: 2.1,
    update: (S, _p, ref) => {
      cart.position.x = S.x[0]
      pole.rotation.z = -S.x[2]
      F.set(S.u * 0.05)
      mk.position.x = ref
    },
  }
}

const motor: Builder = (g, p) => {
  const Y = 0.42
  g.add(box(2.1, 0.05, 0.8, M.base(), [0.1, 0.025, 0], 0.015))
  g.add(cyl(0.26, 0.72, M.blue(), [-0.5, Y, 0], X))
  for (let i = 0; i < 24; i++) {
    const a = (i / 24) * 2 * Math.PI
    if (Math.sin(a) < -0.75) continue
    const f = box(0.6, 0.03, 0.014, M.blue(), [-0.5, Y + Math.sin(a) * 0.27, Math.cos(a) * 0.27], 0.004)
    f.rotation.x = -a + Math.PI / 2 + Math.PI / 2
    g.add(f)
  }
  for (const x of [-0.88, -0.12]) g.add(cyl(0.275, 0.05, M.dark(), [x, Y, 0], X))
  g.add(box(0.5, 0.12, 0.44, M.dark(), [-0.5, 0.11, 0]), box(0.2, 0.1, 0.16, M.dark(), [-0.5, Y + 0.3, 0]))
  g.add(cyl(0.012, 0.05, M.red(), [-0.55, Y + 0.37, 0]), cyl(0.012, 0.05, M.rubber(), [-0.45, Y + 0.37, 0]))
  const rot = new THREE.Group()
  rot.position.y = Y
  rot.add(cyl(0.03, 1.25, M.steel(), [0.45, 0, 0], X))
  const R = 0.25 * Math.min(1.35, Math.max(0.7, (p.J / 0.0005) ** 0.2))
  // 转动惯量盘：开孔与标记使转角清晰可见
  const sh = new THREE.Shape().absarc(0, 0, R, 0, 2 * Math.PI, false)
  for (let i = 0; i < 5; i++) {
    const a = (i / 5) * 2 * Math.PI
    sh.holes.push(new THREE.Path().absarc(Math.cos(a) * R * 0.6, Math.sin(a) * R * 0.6, R * 0.17, 0, 2 * Math.PI, true))
  }
  const disc = mesh(new THREE.ExtrudeGeometry(sh, { depth: 0.07, bevelSize: 0.006, bevelThickness: 0.006, bevelSegments: 2, curveSegments: 64 }), M.steel(), [0.42, 0, 0], [0, Math.PI / 2, 0])
  rot.add(disc, cyl(0.06, 0.13, M.dark(), [0.455, 0, 0], X), box(0.004, R * 0.3, 0.035, M.red(), [0.502, R * 0.84, 0], 0.001))
  rot.add(cyl(0.09, 0.06, M.brass(), [0.86, 0, 0], X))
  g.add(rot)
  g.add(box(0.09, Y + 0.06, 0.2, M.base(), [1.0, (Y + 0.06) / 2, 0]), cyl(0.07, 0.11, M.dark(), [1.0, Y, 0], X))
  // 制动块：加负载时压在制动盘上
  const brake = box(0.07, 0.07, 0.09, M.red(), [0.86, Y + 0.17, 0])
  g.add(brake, cyl(0.012, 0.3, M.steel(), [0.86, Y + 0.32, 0]), box(0.2, 0.05, 0.12, M.dark(), [0.94, Y + 0.47, 0]), box(0.05, 0.42, 0.08, M.dark(), [1.03, Y + 0.25, 0]))
  // 转速表
  const dial = new THREE.Group()
  dial.position.set(-0.45, 1.18, -0.25)
  dial.add(cyl(0.3, 0.05, M.dark(), [0, 0, -0.03], Z), cyl(0.275, 0.01, M.white(), [0, 0, 0], Z), cyl(0.02, 0.5, M.dark(), [0, -0.5, -0.05]))
  const ang = (w: number) => Math.PI / 2 - (w / 300) * (Math.PI * 0.72)
  for (let w = -300; w <= 300; w += 50) {
    const a = ang(w)
    const big = w % 100 === 0
    const t = mesh(new THREE.BoxGeometry(big ? 0.035 : 0.02, 0.005, 0.002), M.dark(), [Math.cos(a) * 0.245, Math.sin(a) * 0.245, 0.007], [0, 0, a], false)
    dial.add(t)
    if (big) {
      const l = label(String(w).replace('-', '−'), 0.045)
      l.position.set(Math.cos(a) * 0.19, Math.sin(a) * 0.19, 0.008)
      dial.add(l)
    }
  }
  const un = label('转速 rad/s', 0.042)
  un.position.set(0, -0.13, 0.008)
  dial.add(un)
  const needle = (m: THREE.Material, L: number, z: number) => {
    const n = new THREE.Group()
    n.add(mesh(new THREE.BoxGeometry(L, 0.009, 0.004), m, [L / 2 - 0.03, 0, 0], [0, 0, 0], false))
    n.position.z = z
    dial.add(n)
    return n
  }
  const nr = needle(M.green(), 0.2, 0.011)
  const nw = needle(M.red(), 0.24, 0.016)
  dial.add(cyl(0.018, 0.02, M.dark(), [0, 0, 0.015], Z))
  g.add(dial)
  const clampA = (w: number) => ang(Math.max(-320, Math.min(320, w)))
  return {
    cam: [1.1, 0.9, 2.3], look: [0.05, 0.68, 0], w: 2.3, h: 1.6,
    update: (S, _p, ref) => {
      rot.rotation.x = S.angle % (2 * Math.PI)
      nw.rotation.z = clampA(S.x[1])
      nr.rotation.z = clampA(ref)
      brake.position.y = Y + (S.d.f !== 0 ? 0.125 : 0.165)
    },
  }
}

const msd: Builder = (g, p) => {
  const WALL = -1.75
  const s = 0.34 * Math.min(1.6, Math.max(0.65, Math.cbrt(p.m)))
  g.add(box(0.12, 0.8, 0.8, M.base(), [WALL - 0.06, 0.4, 0], 0.015), box(3.6, 0.06, 0.7, M.white(), [0.05, 0.03, 0], 0.012))
  for (const z of [-0.12, 0.12]) g.add(cyl(0.014, 3.4, M.steel(), [0, 0.085, z], X))
  const ru = ruler(-1.2, 1.2, 0.4, 0.1, 'm', 0.05)
  ru.position.set(0, 0.066, 0.27)
  g.add(ru)
  const block = new THREE.Group()
  const by = 0.125
  block.add(box(s, s, s, M.orange(), [0, by + s / 2, 0], 0.02))
  for (const x of [-s * 0.3, s * 0.3]) for (const z of [-0.12, 0.12]) block.add(cyl(0.03, 0.03, M.dark(), [x, 0.115, z], Z))
  const ptr = mesh(new THREE.BoxGeometry(0.008, 0.05, 0.24), M.red(), [0, 0.1, 0.16 + 0.02])
  block.add(ptr)
  g.add(block)
  const ys = by + s * 0.72
  const yd = by + s * 0.28
  const spring = new Tube(420, 8, M.steel())
  g.add(spring.mesh)
  const turns = 11
  const wire = 0.007 + 0.006 * Math.min(1.5, Math.sqrt(p.k / 20))
  const set = (len: number) =>
    spring.set(
      (q) => {
        const e = 0.05
        const v = Math.min(1, Math.max(0, (q - e) / (1 - 2 * e)))
        const r = 0.075 * Math.min(1, q / e, (1 - q) / e)
        const a = v * turns * 2 * Math.PI
        return [WALL + q * len, ys + Math.sin(a) * r, Math.cos(a) * r]
      },
      () => wire,
    )
  const B0 = 0.75
  g.add(cyl(0.05, B0, M.dark(), [WALL + 0.06 + B0 / 2, yd, 0], X), cyl(0.018, 0.08, M.steel(), [WALL + 0.03, yd, 0], X))
  g.add(cyl(0.054, 0.03, M.brass(), [WALL + 0.06 + B0, yd, 0], X))
  const rod = cyl(0.016, 1, M.steel(), [0, yd, 0], X)
  g.add(rod)
  const F = new Arrow(M.green())
  F.g.position.set(0, by + s / 2, 0)
  block.add(F.g)
  const mk = marker(0.08)
  mk.rotation.x = Math.PI
  mk.position.set(0, 0.16, 0.36)
  g.add(mk)
  return {
    cam: [0.75, 1.1, 2.9], look: [-0.1, 0.3, 0], w: 3.9, h: 1.3,
    update: (S, _p, ref) => {
      const x = S.x[0]
      block.position.x = x
      const left = x - s / 2
      set(left - WALL)
      // 活塞杆：右端固定在质量块上，左端在缸筒内滑动
      const L = 1.5
      const from = Math.max(WALL + 0.12, left - L)
      rod.scale.y = left - from
      rod.position.x = (left + from) / 2
      const f = S.u + S.d.f
      F.set(f * 0.035)
      F.g.position.x = f >= 0 ? s / 2 : -s / 2
      mk.visible = S.c.mode === 'pid'
      mk.position.x = ref
    },
  }
}

const tank: Builder = (g, p) => {
  const R = Math.sqrt(p.A / Math.PI) * 1.05
  const B = 0.55
  g.add(cyl(R + 0.08, 0.05, M.base(), [0, B - 0.025, 0]))
  for (let i = 0; i < 4; i++) {
    const a = (i / 4) * 2 * Math.PI + Math.PI / 4
    g.add(cyl(0.025, B - 0.05, M.dark(), [Math.cos(a) * R * 0.9, (B - 0.05) / 2, Math.sin(a) * R * 0.9]))
  }
  const water = cyl(R * 0.985, 1, M.water(), [0, B + 0.5, 0])
  water.castShadow = false
  const glass = mesh(new THREE.CylinderGeometry(R, R, TANK_H, 64, 1, true), M.glass(), [0, B + TANK_H / 2, 0], [0, 0, 0], false)
  glass.renderOrder = 2
  const ring = (y: number, m: THREE.Material, r = 0.012) => mesh(new THREE.TorusGeometry(R + 0.006, r, 12, 96), m, [0, y, 0], Z)
  g.add(water, glass, ring(B + TANK_H, M.steel()), ring(B, M.steel(), 0.018))
  // 液位标尺
  const st = new THREE.Group()
  st.add(box(0.34, TANK_H + 0.12, 0.012, M.white(), [0.12, TANK_H / 2, 0], 0.003))
  for (let i = 0; i <= 20; i++) {
    const big = i % 5 === 0
    st.add(mesh(new THREE.BoxGeometry(big ? 0.045 : 0.025, 0.005, 0.002), M.dark(), [-0.012, i / 10, 0.0075], [0, 0, 0], false))
    if (big) {
      const l = label(i / 10 + ' m', 0.075)
      l.position.set(0.15, i / 10, 0.01)
      st.add(l)
    }
  }
  st.position.set(R + 0.1, B, -0.12)
  g.add(st)
  const target = ring(B + 1, M.red(), 0.008)
  g.add(target)
  // 储水槽、水泵与进水管
  const px = -R - 0.55
  g.add(box(2 * R + 2.1, 0.03, 1.1, M.dark(), [0.1, 0.015, 0], 0.01))
  g.add(cyl(0.12, 0.26, M.blue(), [px, 0.2, 0]), cyl(0.14, 0.04, M.dark(), [px, 0.05, 0]), cyl(0.05, 0.1, M.dark(), [px, 0.38, 0]))
  const top = B + TANK_H + 0.28
  const pipe = new THREE.CatmullRomCurve3([[px, 0.4, 0], [px, 1, 0], [px, top - 0.15, 0], [px + 0.13, top, 0], [-0.3, top, 0], [-0.13, top - 0.04, 0], [-0.1, top - 0.16, 0]].map((v) => new THREE.Vector3(...(v as V3))), false, 'catmullrom', 0.1)
  g.add(mesh(new THREE.TubeGeometry(pipe, 90, 0.035, 20), M.steel()))
  const stream = cyl(1, 1, M.water(), [-0.1, 0, 0])
  stream.castShadow = false
  g.add(stream)
  // 出水口与旁路阀
  const ox = R
  g.add(cyl(0.05, 0.16, M.steel(), [ox + 0.06, B + 0.08, 0], X), cyl(0.05, 0.16, M.steel(), [ox * 0.72 + 0.05, B + 0.08, ox * 0.72 + 0.05], [Math.PI / 2, 0, -Math.PI / 4]))
  const wheel = mesh(new THREE.TorusGeometry(0.055, 0.012, 10, 32), M.red(), [ox * 0.75 + 0.05, B + 0.2, ox * 0.75 + 0.05], Z)
  g.add(wheel, cyl(0.01, 0.1, M.steel(), [ox * 0.75 + 0.05, B + 0.15, ox * 0.75 + 0.05]))
  const wm = M.water()
  const jets = [new Tube(28, 12, wm), new Tube(28, 12, wm)]
  jets.forEach((j) => {
    j.mesh.castShadow = false
    g.add(j.mesh)
  })
  const tray = mesh(new THREE.CylinderGeometry(0.42, 0.42, 0.1, 48, 1, true), M.steel(), [ox + 0.6, 0.08, 0.15])
  ;(tray.material as THREE.MeshStandardMaterial).side = THREE.DoubleSide
  g.add(tray)
  const jet = (j: Tube, x0: number, z0: number, dir: number, v: number, area: number, grav: number) => {
    j.mesh.visible = v > 0.05 && area > 0
    if (!j.mesh.visible) return
    const H = B + 0.03
    // 按抛体运动计算射流轨迹；初速取托里拆利流速，沿水平方向只取一部分（弯头损失）
    const vx = v * 0.35
    const T = Math.sqrt((2 * H) / grav)
    const r = Math.min(0.045, Math.sqrt(area / Math.PI) * 1.1)
    j.set(
      (s) => {
        const t = s * T
        return [x0 + Math.cos(dir) * vx * t, B + 0.08 - 0.5 * grav * t * t, z0 + Math.sin(dir) * vx * t]
      },
      (s) => r * (1 - 0.3 * s),
    )
  }
  return {
    cam: [1.6, 1.0, 4.3], look: [0, 1.35, 0], w: 2.9, h: 3.2,
    update: (S, q, ref) => {
      const h = Math.max(0.002, S.x[0])
      water.scale.y = h
      water.position.y = B + h / 2
      target.position.y = B + ref
      const qi = q.Kq * S.u
      stream.visible = qi > 1e-5
      const y1 = top - 0.16
      const y0 = B + h
      stream.scale.set(Math.min(0.033, 0.16 * Math.sqrt(qi)), y1 - y0, Math.min(0.033, 0.16 * Math.sqrt(qi)))
      stream.position.y = (y1 + y0) / 2
      const v = Math.sqrt(2 * q.g * S.x[0])
      jet(jets[0], ox + 0.14, 0, 0, v, q.a, q.g)
      jet(jets[1], ox * 0.72 + 0.1, ox * 0.72 + 0.1, Math.PI / 4, v, S.hold, q.g)
      wheel.rotation.z = S.hold ? Math.PI / 2 : 0
    },
  }
}

const ballbeam: Builder = (g, p) => {
  const Y = 0.36
  g.add(box(1.25, 0.03, 0.34, M.base(), [0, 0.015, 0], 0.01))
  for (const z of [-0.055, 0.055]) g.add(box(0.07, Y, 0.016, M.dark(), [0, Y / 2, z], 0.006))
  g.add(cyl(0.012, 0.15, M.steel(), [0, Y - 0.02, 0], Z))
  const beam = new THREE.Group()
  beam.position.y = Y - 0.02
  const top = 0.012
  for (const z of [-0.013, 0.013]) beam.add(cyl(0.005, 2 * BEAM + 0.04, M.steel(), [0, top, z], X))
  beam.add(box(2 * BEAM + 0.04, 0.014, 0.034, M.blue(), [0, -0.002, 0], 0.004))
  for (const x of [-BEAM - 0.012, BEAM + 0.012]) beam.add(box(0.016, 0.06, 0.044, M.dark(), [x, 0.022, 0], 0.004))
  for (let i = -5; i <= 5; i++) {
    beam.add(mesh(new THREE.BoxGeometry(0.002, i % 5 ? 0.006 : 0.01, 0.001), M.white(), [i / 10, -0.002, 0.0176], [0, 0, 0], false))
  }
  const mk = marker(0.03)
  beam.add(mk)
  // 球在两根导轨上滚动时的球心高度
  const cy = top + Math.sqrt(Math.max(1e-6, (p.Rb + 0.005) ** 2 - 0.013 ** 2))
  const ball = new THREE.Group()
  const sph = mesh(new THREE.SphereGeometry(p.Rb, 48, 32), mat(0xd9731a, 0.3, 0.25))
  ball.add(sph, mesh(new THREE.TorusGeometry(p.Rb * 1.002, p.Rb * 0.05, 8, 48), M.white(), [0, 0, 0], [0, Math.PI / 2, 0]))
  beam.add(ball)
  g.add(beam)
  // 舵机、摇臂与连杆
  const sx = 0.36
  const sy = 0.1
  g.add(box(0.12, 0.1, 0.06, M.dark(), [sx, 0.08, 0.06], 0.008), cyl(0.02, 0.03, M.brass(), [sx, sy, 0.1], Z))
  const arm = new THREE.Group()
  arm.position.set(sx, sy, 0.115)
  arm.add(box(0.1, 0.018, 0.008, M.white(), [0.04, 0, 0], 0.004))
  const link = cyl(0.004, 1, M.steel())
  g.add(arm, link)
  beam.add(cyl(0.004, 0.12, M.steel(), [sx + 0.08, 0, 0.05], Z))
  const la = 0.08
  const bx = sx + la
  return {
    cam: [0.3, 0.55, 1.25], look: [0, 0.24, 0], w: 1.35, h: 0.65,
    update: (S, _q, ref) => {
      const ph = S.x[2]
      beam.rotation.z = ph
      ball.position.set(S.x[0], cy, 0)
      ball.rotation.z = S.angle
      mk.position.set(ref, -0.03, 0.02)
      // 连杆上端随梁运动，摇臂转角由几何关系求出
      const ty = Y - 0.02 + bx * Math.sin(ph)
      const tx = bx * Math.cos(ph)
      const a = Math.asin(Math.max(-0.98, Math.min(0.98, (bx * Math.sin(ph)) / la / 2.6)))
      arm.rotation.z = a
      const ax = sx + la * Math.cos(a)
      const ay = sy + la * Math.sin(a)
      const len = Math.hypot(tx - ax, ty - ay)
      link.scale.y = len
      link.position.set((tx + ax) / 2, (ty + ay) / 2, 0.104)
      link.rotation.z = -Math.atan2(tx - ax, ty - ay)
      arm.position.z = link.position.z
    },
  }
}

const BUILD: Record<LabKind, Builder> = { pendulum, motor, msd, tank, ballbeam }

export class Stage {
  renderer: THREE.WebGLRenderer
  scene = new THREE.Scene()
  camera = new THREE.PerspectiveCamera(38, 1, 0.05, 60)
  controls: OrbitControls
  /** 用户调整过视角后，窗口大小与主题变化不再重置视角 */
  touched = false
  private group = new THREE.Group()
  private up: Updater = () => {}
  private floor: THREE.Mesh
  private grid: THREE.GridHelper | null = null
  private sun: THREE.DirectionalLight
  private env: THREE.Texture
  private home: Built | null = null
  private kind: LabKind | null = null

  constructor(private canvas: HTMLCanvasElement) {
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' })
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
    this.renderer.shadowMap.enabled = true
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping
    const pm = new THREE.PMREMGenerator(this.renderer)
    this.env = pm.fromScene(new RoomEnvironment(), 0.04).texture
    pm.dispose()
    this.scene.environment = this.env
    this.sun = new THREE.DirectionalLight(0xffffff, 2.2)
    this.sun.position.set(2.5, 5, 3)
    this.sun.castShadow = true
    this.sun.shadow.mapSize.set(2048, 2048)
    this.sun.shadow.bias = -0.0004
    this.sun.shadow.normalBias = 0.01
    this.scene.add(this.sun, this.sun.target)
    this.floor = new THREE.Mesh(new THREE.CircleGeometry(30, 64), new THREE.MeshStandardMaterial({ roughness: 0.95 }))
    this.floor.rotation.x = -Math.PI / 2
    this.floor.receiveShadow = true
    this.scene.add(this.floor, this.group)
    this.controls = new OrbitControls(this.camera, canvas)
    this.controls.enableDamping = true
    this.controls.maxPolarAngle = Math.PI / 2 - 0.02
    this.controls.addEventListener('start', () => (this.touched = true))
  }

  theme(dark: boolean) {
    const bg = dark ? 0x1b2026 : 0xe8ecf0
    this.scene.background = new THREE.Color(bg)
    const old = this.scene.fog as THREE.Fog | null
    this.scene.fog = new THREE.Fog(bg, old?.near ?? 9, old?.far ?? 22)
    ;(this.floor.material as THREE.MeshStandardMaterial).color.set(dark ? 0x2a3037 : 0xd9dee3)
    this.scene.environmentIntensity = dark ? 0.4 : 0.55
    this.sun.intensity = dark ? 1.9 : 2.6
    this.renderer.toneMappingExposure = dark ? 0.95 : 1
    if (this.home && !this.touched) this.view()
    if (this.grid) {
      this.scene.remove(this.grid)
      this.grid.dispose()
    }
    this.grid = new THREE.GridHelper(20, 40, dark ? 0x49525c : 0xb4bcc5, dark ? 0x363d45 : 0xc8ced5)
    this.grid.position.y = 0.001
    this.scene.add(this.grid)
  }

  build(kind: LabKind, p: P) {
    this.clear()
    const b = BUILD[kind](this.group, p)
    this.up = b.update
    this.home = b
    const s = kind === 'ballbeam' ? 0.9 : kind === 'tank' ? 2.8 : 2.9
    const c = this.sun.shadow.camera
    c.left = c.bottom = -s
    c.right = c.top = s
    c.near = 0.5
    c.far = 14
    c.updateProjectionMatrix()
    if (kind !== this.kind) this.view()
    this.kind = kind
  }

  /** 恢复默认视角；画面较窄时自动拉远 */
  view() {
    if (!this.home) return
    this.touched = false
    const look = new THREE.Vector3(...this.home.look)
    const t = Math.tan((this.camera.fov * Math.PI) / 360)
    const d = Math.max(this.home.h / 2 / t, this.home.w / 2 / t / this.camera.aspect) * 1.12
    this.camera.position.set(...this.home.cam).sub(look).setLength(d).add(look)
    this.controls.target.copy(look)
    const fog = this.scene.fog as THREE.Fog | null
    if (fog) {
      fog.near = d * 1.6
      fog.far = d * 1.6 + 14
    }
    this.controls.minDistance = d * 0.25
    this.controls.maxDistance = Math.max(9, d * 1.5)
    this.controls.update()
  }

  resize(w: number, h: number) {
    if (w < 2 || h < 2) return
    this.renderer.setSize(w, h, false)
    this.camera.aspect = w / h
    this.camera.updateProjectionMatrix()
    if (!this.touched) this.view()
  }

  render(s: Sim, p: P, ref: number) {
    this.up(s, p, ref)
    this.controls.update()
    this.renderer.render(this.scene, this.camera)
  }

  shot(): string {
    this.renderer.render(this.scene, this.camera)
    return this.canvas.toDataURL('image/png')
  }

  private clear() {
    this.group.traverse((o) => {
      const m = o as THREE.Mesh
      if (!m.isMesh) return
      m.geometry.dispose()
      const q = m.material as THREE.MeshBasicMaterial
      q.map?.dispose()
      q.dispose()
    })
    this.group.clear()
  }

  dispose() {
    this.clear()
    this.controls.dispose()
    this.env.dispose()
    this.renderer.dispose()
  }
}
