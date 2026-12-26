/**
 * 3D 实验室物理引擎。
 *
 * 对完整的非线性微分方程用四阶龙格-库塔法定步长积分，动画只读取积分得到的状态，不含任何预设轨迹。
 * 方程与 backend/app/core/lab.py 完全一致，engine.test.ts 用 SciPy DOP853 高精度解逐点校验。
 */
import type { LabCtrl, LabKind } from '../lib/types'

export type P = Record<string, number>
export interface ParamDef {
  k: string
  name: string
  tex: string
  unit: string
  min: number
  max: number
  def: number
}
interface Meta {
  title: string
  states: { name: string; unit: string; show?: number }[]
  params: ParamDef[]
  /** 执行器 */
  u: { name: string; unit: string; min: number; max: number }
  ref: { name: string; unit: string; min: number; max: number; def: number }
  init: { i: number; name: string; unit: string; min: number; max: number; def: number; show?: number }[]
  kicks: { id: string; t: string }[]
  /** 曲线：状态序号 */
  plots: { i: number; label: string; ref?: boolean }[]
}
const DEG = 180 / Math.PI
const par = (k: string, name: string, tex: string, unit: string, min: number, max: number, def: number): ParamDef => ({ k, name, tex, unit, min, max, def })

export const RAIL = 2.4 // 倒立摆导轨半长 m
export const BEAM = 0.5 // 球杆半长 m
export const TANK_H = 2 // 水箱高度 m
export const MSD_LIM = 1.2 // 质量块最大行程 m

export const LAB: Record<LabKind, Meta> = {
  pendulum: {
    title: '一级倒立摆',
    states: [{ name: '小车位置 x', unit: 'm' }, { name: '小车速度', unit: 'm/s' }, { name: '摆角 θ', unit: '°', show: DEG }, { name: '摆角速度', unit: '°/s', show: DEG }],
    params: [par('M', '小车质量', 'M', 'kg', 0.3, 5, 1), par('m', '摆杆质量', 'm', 'kg', 0.05, 1, 0.2), par('l', '半杆长', 'l', 'm', 0.2, 1, 0.5), par('b', '小车摩擦系数', 'b', 'N·s/m', 0, 2, 0.1), par('g', '重力加速度', 'g', 'm/s²', 1.6, 20, 9.81)],
    u: { name: '控制力 F', unit: 'N', min: -40, max: 40 },
    ref: { name: '小车目标位置', unit: 'm', min: -1.5, max: 1.5, def: 0 },
    init: [{ i: 2, name: '初始摆角', unit: '°', min: -180, max: 180, def: 10, show: DEG }, { i: 0, name: '初始位置', unit: 'm', min: -2, max: 2, def: 0 }],
    kicks: [{ id: 'pole+', t: '向右推摆杆' }, { id: 'pole-', t: '向左推摆杆' }, { id: 'cart+', t: '向右推小车' }, { id: 'cart-', t: '向左推小车' }],
    plots: [{ i: 0, label: '位置 x (m)', ref: true }, { i: 2, label: '摆角 θ (°)' }],
  },
  motor: {
    title: '直流电机',
    states: [{ name: '电枢电流 i', unit: 'A' }, { name: '转速 ω', unit: 'rad/s' }],
    params: [par('R', '电枢电阻', 'R', 'Ω', 0.2, 5, 1), par('L', '电枢电感', 'L', 'H', 0.002, 0.1, 0.01), par('Kt', '转矩系数', 'K_t', 'N·m/A', 0.01, 0.2, 0.05), par('Ke', '反电势系数', 'K_e', 'V·s/rad', 0.01, 0.2, 0.05), par('J', '转动惯量', 'J', 'kg·m²', 0.0001, 0.005, 0.0005), par('b', '粘性摩擦', 'b', 'N·m·s/rad', 0, 0.002, 0.0001)],
    u: { name: '电枢电压', unit: 'V', min: -24, max: 24 },
    ref: { name: '目标转速', unit: 'rad/s', min: -200, max: 200, def: 60 },
    init: [{ i: 1, name: '初始转速', unit: 'rad/s', min: -200, max: 200, def: 0 }],
    kicks: [{ id: 'load', t: '突加/卸除负载' }, { id: 'hit', t: '瞬时制动冲击' }],
    plots: [{ i: 1, label: '转速 ω (rad/s)', ref: true }, { i: 0, label: '电流 i (A)' }],
  },
  msd: {
    title: '弹簧-质量-阻尼',
    states: [{ name: '位移 x', unit: 'm' }, { name: '速度 v', unit: 'm/s' }],
    params: [par('m', '质量', 'm', 'kg', 0.2, 5, 1), par('c', '阻尼系数', 'c', 'N·s/m', 0, 20, 0.8), par('k', '弹簧刚度', 'k', 'N/m', 2, 100, 20)],
    u: { name: '外力 F', unit: 'N', min: -100, max: 100 },
    ref: { name: '目标位移', unit: 'm', min: -0.8, max: 0.8, def: 0.4 },
    init: [{ i: 0, name: '初始位移', unit: 'm', min: -1, max: 1, def: 0.5 }, { i: 1, name: '初始速度', unit: 'm/s', min: -4, max: 4, def: 0 }],
    kicks: [{ id: 'hit+', t: '向右敲击' }, { id: 'hit-', t: '向左敲击' }],
    plots: [{ i: 0, label: '位移 x (m)', ref: true }, { i: 1, label: '速度 v (m/s)' }],
  },
  tank: {
    title: '水箱液位',
    states: [{ name: '液位 h', unit: 'm' }],
    params: [par('A', '水箱截面积', 'A', 'm²', 0.1, 1, 0.5), par('a', '出水口面积', 'a', 'm²', 0.0005, 0.01, 0.004), par('g', '重力加速度', 'g', 'm/s²', 1.6, 20, 9.81), par('Kq', '水泵流量系数', 'K_q', 'm³/(s·V)', 0.0005, 0.005, 0.002), par('h0', '线性化工作点', 'h_0', 'm', 0.2, 1.8, 1)],
    u: { name: '水泵电压', unit: 'V', min: 0, max: 24 },
    ref: { name: '目标液位', unit: 'm', min: 0.1, max: 1.8, def: 1 },
    init: [{ i: 0, name: '初始液位', unit: 'm', min: 0, max: 2, def: 0.4 }],
    kicks: [{ id: 'valve', t: '打开/关闭旁路阀' }, { id: 'pour', t: '倒入一桶水' }],
    plots: [{ i: 0, label: '液位 h (m)', ref: true }],
  },
  ballbeam: {
    title: '球杆系统',
    states: [{ name: '小球位置 r', unit: 'm' }, { name: '小球速度', unit: 'm/s' }, { name: '梁角 φ', unit: '°', show: DEG }, { name: '梁角速度', unit: '°/s', show: DEG }],
    params: [par('m', '小球质量', 'm', 'kg', 0.01, 0.5, 0.05), par('Rb', '小球半径', 'R_b', 'm', 0.01, 0.04, 0.02), par('g', '重力加速度', 'g', 'm/s²', 1.6, 20, 9.81), par('ws', '舵机自然频率', '\\omega_s', 'rad/s', 4, 40, 12), par('zs', '舵机阻尼比', '\\zeta_s', '', 0.3, 1.5, 0.8)],
    u: { name: '梁角指令', unit: 'rad', min: -0.5, max: 0.5 },
    ref: { name: '小球目标位置', unit: 'm', min: -0.4, max: 0.4, def: 0 },
    init: [{ i: 0, name: '初始位置', unit: 'm', min: -0.45, max: 0.45, def: 0.25 }],
    kicks: [{ id: 'ball+', t: '向右拨动小球' }, { id: 'ball-', t: '向左拨动小球' }],
    plots: [{ i: 0, label: '位置 r (m)', ref: true }, { i: 2, label: '梁角 φ (°)' }],
  },
}
export const defaults = (k: LabKind): P => Object.fromEntries(LAB[k].params.map((q) => [q.k, q.def]))

/** 扰动量：f 为作用力/负载转矩/旁路开度，f2 为作用在摆杆端部的水平力 */
export interface Dist {
  f: number
  f2: number
}

export function deriv(kind: LabKind, x: number[], u: number, p: P, d: Dist): number[] {
  switch (kind) {
    case 'pendulum': {
      const { M, m, l, b, g } = p
      const [, v, th, w] = x
      const s = Math.sin(th)
      const c = Math.cos(th)
      const a11 = M + m
      const a12 = m * l * c
      const a22 = (m * l * l) / 3 + m * l * l
      const r1 = u + d.f + d.f2 - b * v + m * l * w * w * s
      const r2 = m * g * l * s + d.f2 * 2 * l * c
      const det = a11 * a22 - a12 * a12
      return [v, (a22 * r1 - a12 * r2) / det, w, (a11 * r2 - a12 * r1) / det]
    }
    case 'motor':
      return [(u - p.R * x[0] - p.Ke * x[1]) / p.L, (p.Kt * x[0] - p.b * x[1] - d.f) / p.J]
    case 'msd':
      return [x[1], (u + d.f - p.c * x[1] - p.k * x[0]) / p.m]
    case 'tank':
      return [(p.Kq * u - (p.a + d.f) * Math.sqrt(2 * p.g * Math.max(x[0], 0))) / p.A]
    case 'ballbeam': {
      const [r, v, ph, w] = x
      return [v, (p.m * r * w * w - p.m * p.g * Math.sin(ph) + d.f) / (p.m + 0.4 * p.m), w, p.ws * p.ws * (u - ph) - 2 * p.zs * p.ws * w]
    }
  }
}

export function rk4(f: (x: number[]) => number[], x: number[], h: number): number[] {
  const ax = (a: number[], k: number[], s: number) => a.map((v, i) => v + s * k[i])
  const k1 = f(x)
  const k2 = f(ax(x, k1, h / 2))
  const k3 = f(ax(x, k2, h / 2))
  const k4 = f(ax(x, k3, h))
  return x.map((v, i) => v + (h / 6) * (k1[i] + 2 * k2[i] + 2 * k3[i] + k4[i]))
}

/** 积分步长：0.5 ms，控制器按同一周期采样 */
export const DT = 0.0005
const REC = 20 // 每 20 步记录一次（10 ms）
export const MAXREC = 12000 // 最多保留 120 s

export interface Hist {
  t: number[]
  x: number[][]
  u: number[]
  r: number[]
}

export class Sim {
  t = 0
  n = 0
  x: number[]
  u = 0
  /** 电机转角、小球滚动等由速度积分得到的显示量 */
  angle = 0
  I = 0
  df = 0
  prev = NaN
  d: Dist = { f: 0, f2: 0 }
  pulses: { until: number; f: number; f2: number }[] = []
  hold = 0
  tripped = false
  event = ''
  hist: Hist = { t: [], x: [], u: [], r: [] }

  constructor(
    public kind: LabKind,
    public p: P,
    public c: LabCtrl,
    public ref: P,
    public x0: number[],
  ) {
    this.x = [...x0]
    this.record()
  }

  target(): number {
    return this.ref[this.kind] ?? LAB[this.kind].ref.def
  }

  /** 控制律 */
  control(): number {
    const { kind, c, x } = this
    const r = this.target()
    const lim = LAB[kind].u
    const sat = (v: number) => Math.min(lim.max, Math.max(lim.min, v))
    if (c.mode === 'off') return sat(this.ref[kind + '_u'] ?? 0)
    if (kind === 'msd' && c.mode === 'force') {
      const F = this.ref.msd_F ?? 0
      const w = this.ref.msd_w ?? 0
      return sat(w > 0 ? F * Math.sin(w * this.t) : F)
    }
    if (kind === 'pendulum' || kind === 'ballbeam') {
      const K = c.K ?? [0, 0, 0, 0]
      if (kind === 'pendulum') {
        // 摆杆越过 60° 后线性控制律不再成立，切除输出；回到 ±20° 内自动投入
        const th = Math.atan2(Math.sin(x[2]), Math.cos(x[2]))
        if (Math.abs(th) > Math.PI / 3) this.tripped = true
        else if (Math.abs(th) < Math.PI / 9) this.tripped = false
        if (this.tripped) return 0
        return sat(-(K[0] * (x[0] - r) + K[1] * x[1] + K[2] * th + K[3] * x[3]))
      }
      return sat(-(K[0] * (x[0] - r) + K[1] * x[1] + K[2] * x[2] + K[3] * x[3]))
    }
    const { kp = 0, ki = 0, kd = 0 } = c
    const y = kind === 'motor' ? x[1] : x[0]
    const e = r - y
    // 微分作用在测量值上；位移实验直接取速度，其余用一阶滤波求导
    let dy = 0
    if (kind === 'msd') dy = x[1]
    else {
      const Tf = kind === 'motor' ? 0.005 : 0.2
      if (Number.isNaN(this.prev)) this.prev = y
      this.df += (DT / Tf) * ((y - this.prev) / DT - this.df)
      this.prev = y
      dy = this.df
    }
    const v = kp * e + this.I - kd * dy
    const u = sat(v)
    if (v === u || (v - u) * e * ki < 0) this.I += ki * e * DT // 条件积分抗饱和
    return u
  }

  step() {
    const { kind, p } = this
    this.d = { f: this.hold, f2: 0 }
    this.pulses = this.pulses.filter((q) => q.until > this.t)
    for (const q of this.pulses) {
      this.d.f += q.f
      this.d.f2 += q.f2
    }
    this.u = this.control()
    let x = rk4((z) => deriv(kind, z, this.u, p, this.d), this.x, DT)
    x = this.limits(x)
    if (kind === 'motor') this.angle += ((this.x[1] + x[1]) / 2) * DT
    if (kind === 'ballbeam') this.angle -= (x[0] - this.x[0]) / p.Rb
    this.x = x
    if (this.n === 0) this.hist.u[0] = this.u
    this.n++
    this.t = this.n * DT
    if (this.n % REC === 0) this.record()
  }

  /** 机械限位：端部碰撞按非弹性处理 */
  limits(x: number[]): number[] {
    const stop = (i: number, L: number, e: number) => {
      if (Math.abs(x[i]) > L) {
        x[i] = Math.sign(x[i]) * L
        if (x[i] * x[i + 1] > 0) x[i + 1] *= -e
        this.event = '到达机械限位'
      }
    }
    if (this.kind === 'pendulum') stop(0, RAIL - 0.2, 0.2)
    if (this.kind === 'ballbeam') stop(0, BEAM - this.p.Rb, 0.3)
    if (this.kind === 'msd') stop(0, MSD_LIM, 0.3)
    if (this.kind === 'tank') {
      if (x[0] < 0) x[0] = 0
      if (x[0] > TANK_H) {
        x[0] = TANK_H
        this.event = '水箱已满，正在溢流'
      }
    }
    return x
  }

  kick(id: string) {
    const T = 0.1
    const add = (f: number, f2 = 0, dt = T) => this.pulses.push({ until: this.t + dt, f, f2 })
    const { kind, p } = this
    if (id === 'cart+') add(10)
    if (id === 'cart-') add(-10)
    if (id === 'pole+') add(0, 4 * p.m)
    if (id === 'pole-') add(0, -4 * p.m)
    if (id === 'hit+') add(20 * p.m)
    if (id === 'hit-') add(-20 * p.m)
    if (id === 'ball+') add(3 * p.m)
    if (id === 'ball-') add(-3 * p.m)
    if (id === 'load') this.hold = this.hold ? 0 : (this.ref.motor_TL ?? 0.2)
    if (id === 'hit') add(Math.sign(this.x[1] || 1) * 1.5, 0, 0.02)
    if (id === 'valve') this.hold = this.hold ? 0 : p.a * 0.5
    if (id === 'pour') this.x[0] = Math.min(TANK_H, this.x[0] + 0.1 / p.A)
    this.event = kind && ''
  }

  advance(dt: number) {
    const n = Math.round(dt / DT)
    for (let i = 0; i < n; i++) this.step()
  }

  record() {
    const h = this.hist
    h.t.push(this.t)
    h.x.push([...this.x])
    h.u.push(this.u)
    h.r.push(this.target())
    if (h.t.length > MAXREC + 500) for (const k of ['t', 'x', 'u', 'r'] as const) (h[k] as unknown[]).splice(0, 500)
  }
}
