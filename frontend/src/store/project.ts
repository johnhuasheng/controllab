import { create } from 'zustand'
import type { Project } from '../lib/types'

export const DEFAULT: Project = {
  system: { mode: 'expr', expr: 'K/[s(s+30)]', num: 'K', den: '1, 30, 0', zeros: '', poles: '0, -30', gain: 'K', h: '1', params: { K: 400 } },
  ranges: { K: { min: 0, max: 2000 }, 'routh:K': { min: -10, max: 100 } },
  time: { source: 'system', std: { zeta: 0.5, wn: 5, k: 1 }, input: 'step', amplitude: 1, omega: 1, expr: 'u(t)-u(t-2)', band: 0.02, duration: 0, loop: 'closed', compare: [] },
  rlocus: { param: null, kstar: 1, zeta: null },
  bode: { target: 'open', pm: null },
  routh: { text: 's^3+6s^2+11s+6+K', params: { K: 10 }, free: null },
  pid: {
    type: 'PI',
    tune: '',
    c: { kp: 1, ki: 2, kd: 0, n: 100 },
    opt: {
      setpoint: 1, reference: 'step', period: 4, band: 0.02, duration: 0, disturbance_on: false, disturbance: 0.2, disturbance_time: 2, disturbance_at: 'input',
      noise_on: false, noise: 0.01, seed: 1, saturation_on: false, umax: 1, umin: -1, antiwindup: 'none', tt: 0, d_on_measurement: false,
    },
    schemes: [],
  },
  comp: { method: 'lead', pm: 45, wc: null, gm_db: null, error_kind: 'none', error_value: null, gc: '(0.4s+1)/(0.1s+1)' },
  ss: { A: '0, 1; -2, -3', B: '0; 1', C: '1, 0', D: '0', x0: '0.5, 0', feedback: true, poles: '-4±4j', observer: false, opoles: '-15, -15', input: 'step', r: 1, duration: 0 },
  dz: { source: 'plant', hold: 'zoh', T: 0.1, gz: 'K(z+0.7)/((z-1)(z-0.4))', params: { K: 0.4 }, input: 'step', amplitude: 1, N: 0, compare: true },
  sfg: {
    edges: [
      { a: 'R', b: 'E', g: '1' }, { a: 'E', b: 'x1', g: 'G1' }, { a: 'x1', b: 'x2', g: 'G2' }, { a: 'x2', b: 'C', g: 'G3' },
      { a: 'x2', b: 'E', g: '-H1' }, { a: 'C', b: 'x1', g: '-H2' }, { a: 'C', b: 'E', g: '-1' },
    ],
    src: 'R', dst: 'C', defs: 'G1 = K; G2 = 1/(s+1); G3 = 1/s; H1 = 0.5; H2 = 0.2', params: { K: 4 },
  },
  nl: { kind: 'relay_hys', M: 1, h: 0.2, k: 1, r: 1, y0: 0, duration: 0, starts: [], view: 'df' },
  lab: {
    kind: 'pendulum',
    params: {},
    ctrl: {
      pendulum: { mode: 'lqr', K: [-10, -12.29, -79.77, -18.94], q: [10, 1, 100, 1], r: 0.1 },
      motor: { mode: 'pid', kp: 0.2, ki: 1.5, kd: 0 },
      msd: { mode: 'force', kp: 60, ki: 60, kd: 10 },
      tank: { mode: 'pid', kp: 20, ki: 0.6, kd: 0 },
      ballbeam: { mode: 'lqr', K: [-10, -3.844, 3.827, 0.2801], q: [100, 1, 1, 0.1], r: 1 },
    },
    ref: {},
  },
}

const REPLACE = new Set(['params', 'ranges'])
const isObj = (x: unknown): x is Record<string, any> => !!x && typeof x === 'object' && !Array.isArray(x)

/** 深合并；数组与 params 整体替换 */
export function merge<T>(a: T, b: any): T {
  if (!isObj(a) || !isObj(b)) return (b === undefined ? a : structuredClone(b)) as T
  const out: any = { ...a }
  for (const k of Object.keys(b)) {
    if (k === '__proto__' || b[k] === undefined) continue
    out[k] = REPLACE.has(k) || !isObj((a as any)[k]) ? structuredClone(b[k]) : merge((a as any)[k], b[k])
  }
  return out
}

const ENUM: Record<string, readonly unknown[]> = {
  'system.mode': ['expr', 'coeff', 'zpk'],
  'time.source': ['system', 'std2'], 'time.input': ['step', 'impulse', 'ramp', 'parabola', 'sine', 'custom'], 'time.loop': ['closed', 'open'], 'time.compare[].loop': ['closed', 'open'], 'time.compare[].system.mode': ['expr', 'coeff', 'zpk'],
  'bode.target': ['open', 'closed'],
  'pid.type': ['P', 'PI', 'PD', 'PID'], 'pid.tune': ['', 'zn', 'rc', 'cc', 'itae'], 'pid.opt.reference': ['step', 'square', 'sine', 'ramp'], 'pid.opt.disturbance_at': ['input', 'output'], 'pid.opt.antiwindup': ['none', 'back', 'clamp'],
  'comp.method': ['auto', 'lead', 'lag', 'laglead', 'manual'], 'comp.error_kind': ['none', 'ess_step', 'ess_ramp', 'Kp', 'Kv', 'Ka'],
  'ss.input': ['step', 'zero'],
  'dz.source': ['plant', 'gz'], 'dz.hold': ['zoh', 'none'], 'dz.input': ['step', 'ramp', 'parabola'],
  'nl.kind': ['relay', 'relay_dz', 'relay_hys', 'sat', 'dead', 'backlash'], 'nl.view': ['df', 'phase'],
  'lab.kind': ['pendulum', 'motor', 'msd', 'tank', 'ballbeam'],
}
/** 数组元素的样板。元素残缺时用样板补齐，类型不符时丢弃 */
const ITEM: Record<string, unknown> = {
  'time.compare': { name: '系统', visible: true, loop: 'closed', system: DEFAULT.system },
  'pid.schemes': { name: '方案', visible: true, c: DEFAULT.pid.c },
  'sfg.edges': { a: '', b: '', g: '1' },
}
const isNum = (x: unknown): x is number => typeof x === 'number' && Number.isFinite(x)
const pick = (x: any, ok: (v: any) => boolean) => (isObj(x) ? Object.fromEntries(Object.entries(x).filter(([k, v]) => k !== '__proto__' && ok(v))) : undefined)

/** 校验外部数据（导入文件、自动保存、历史版本）：与默认项目的类型或可选值不符的字段一律丢弃 */
export function sanitize(def: any, x: any, path = ''): any {
  if (path === 'ranges') return pick(x, (v) => isObj(v) && isNum(v.min) && isNum(v.max))
  if (path === 'lab.params') return pick(x, isObj) && Object.fromEntries(Object.entries(pick(x, isObj)!).map(([k, v]) => [k, pick(v, isNum)]))
  if (path === 'lab.ref') return pick(x, (v) => isNum(v) || typeof v === 'boolean')
  if (/(^|\.)params$/.test(path)) return pick(x, isNum)
  if (path === 'routh.free') return x === null || (Array.isArray(x) && x.every((v) => typeof v === 'string')) ? x : undefined
  if (path === 'nl.starts') return Array.isArray(x) ? x.filter((v) => Array.isArray(v) && v.length === 2 && v.every(isNum)) : undefined
  if (path in ITEM) return Array.isArray(x) ? x.filter(isObj).map((v) => merge(ITEM[path], sanitize(ITEM[path], v, path + '[]'))) : undefined
  if (path in ENUM) return ENUM[path].includes(x) ? x : undefined
  if (Array.isArray(def)) return Array.isArray(x) && x.length === def.length && x.every(isNum) ? x : undefined
  if (isObj(def)) {
    if (!isObj(x)) return undefined
    const o: any = {}
    for (const k of Object.keys(def)) if (k in x) o[k] = sanitize(def[k], x[k], path ? `${path}.${k}` : k)
    return o
  }
  if (def === null) return x === null || typeof x === 'string' || isNum(x) ? x : undefined
  if (typeof def === 'number') return isNum(x) ? x : undefined
  return typeof x === typeof def ? x : undefined
}

interface St {
  p: Project
  name: string
  id: number | null
  dirty: boolean
  exampleId: number | null
  exampleKey: string
  past: Project[]
  future: Project[]
  lastKey: string
  lastAt: number
  /** 修改项目。key 相同且间隔很短的连续修改（如拖动滑块）合并为一次撤销 */
  up: (patch: any, key?: string) => void
  undo: () => void
  redo: () => void
  load: (data: any, meta?: { name?: string; id?: number | null; exampleId?: number | null }) => void
  mark: (m: Partial<Pick<St, 'name' | 'id' | 'dirty' | 'exampleId'>>) => void
}

export const useProject = create<St>((set, get) => ({
  p: DEFAULT,
  name: '未命名项目',
  id: null,
  dirty: false,
  exampleId: null,
  exampleKey: '',
  past: [],
  future: [],
  lastKey: '',
  lastAt: 0,
  up: (patch, key = '') => {
    const s = get()
    const now = Date.now()
    const same = key !== '' && key === s.lastKey && now - s.lastAt < 900
    set({
      p: merge(s.p, patch),
      past: same ? s.past : [...s.past.slice(-99), s.p],
      future: [],
      lastKey: key,
      lastAt: now,
      dirty: true,
    })
  },
  undo: () => {
    const s = get()
    const q = s.past.at(-1)
    if (q) set({ p: q, past: s.past.slice(0, -1), future: [s.p, ...s.future], lastKey: '', dirty: true })
  },
  redo: () => {
    const s = get()
    const q = s.future[0]
    if (q) set({ p: q, future: s.future.slice(1), past: [...s.past, s.p], lastKey: '', dirty: true })
  },
  load: (data, meta = {}) => {
    const s = get()
    const p = merge(DEFAULT, data)
    set({
      p, past: [...s.past.slice(-99), s.p], future: [], lastKey: '', dirty: false,
      name: meta.name ?? '未命名项目', id: meta.id ?? null, exampleId: meta.exampleId ?? null, exampleKey: JSON.stringify(p),
    })
  },
  mark: (m) => set(m),
}))

/** 时域模块选择“典型二阶系统”时，用 ζ、ωn、K 构造等效系统 */
export function effective(p: Project, module: string): Project {
  if (module !== 'time' || p.time.source !== 'std2') return p
  const { zeta, wn, k } = p.time.std
  return {
    ...p,
    system: { ...p.system, mode: 'expr', expr: 'K*wn^2/(s^2+2*zeta*wn*s+wn^2)', h: '1', params: { K: k, wn, zeta } },
    time: { ...p.time, loop: 'open' },
  }
}
