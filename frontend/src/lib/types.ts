export interface SystemSpec {
  mode: 'expr' | 'coeff' | 'zpk'
  expr: string
  num: string
  den: string
  zeros: string
  poles: string
  gain: string
  h: string
  params: Record<string, number>
}
export interface CompareItem {
  name: string
  visible: boolean
  loop: 'closed' | 'open'
  system: SystemSpec
}
export type InputKind = 'step' | 'impulse' | 'ramp' | 'parabola' | 'sine' | 'custom'
export interface PidC {
  kp: number
  ki: number
  kd: number
  n: number
}
export interface PidScheme {
  name: string
  visible: boolean
  c: PidC
}
export type LabKind = 'pendulum' | 'motor' | 'msd' | 'tank' | 'ballbeam'
export interface LabCtrl {
  mode: string
  K?: number[]
  q?: number[]
  r?: number
  kp?: number
  ki?: number
  kd?: number
}
export interface SfgEdge {
  a: string
  b: string
  g: string
}
export interface Project {
  system: SystemSpec
  ranges: Record<string, { min: number; max: number }>
  time: {
    source: 'system' | 'std2'
    std: { zeta: number; wn: number; k: number }
    input: InputKind
    amplitude: number
    omega: number
    expr: string
    band: number
    duration: number
    loop: 'closed' | 'open'
    compare: CompareItem[]
  }
  /** zeta：期望阻尼比，null 表示不使用 */
  rlocus: { param: string | null; kstar: number; zeta: number | null }
  /** pm：期望相位裕度（度），null 表示不使用 */
  bode: { target: 'open' | 'closed'; pm: number | null }
  routh: { text: string; params: Record<string, number>; free: string[] | null }
  pid: { type: 'P' | 'PI' | 'PD' | 'PID'; tune: '' | 'zn' | 'rc' | 'cc' | 'itae'; c: PidC; opt: PidOpt; schemes: PidScheme[] }
  comp: { method: string; pm: number; wc: number | null; gm_db: number | null; error_kind: string; error_value: number | null; gc: string }
  ss: { A: string; B: string; C: string; D: string; x0: string; feedback: boolean; poles: string; observer: boolean; opoles: string; input: 'step' | 'zero'; r: number; duration: number }
  dz: { source: 'plant' | 'gz'; hold: 'zoh' | 'none'; T: number; gz: string; params: Record<string, number>; input: 'step' | 'ramp' | 'parabola'; amplitude: number; N: number; compare: boolean }
  sfg: { edges: SfgEdge[]; src: string; dst: string; defs: string; params: Record<string, number> }
  nl: { kind: 'relay' | 'relay_dz' | 'relay_hys' | 'sat' | 'dead' | 'backlash'; M: number; h: number; k: number; r: number; y0: number; duration: number; starts: [number, number][]; view: 'df' | 'phase' }
  lab: { kind: LabKind; params: Record<string, Record<string, number>>; ctrl: Record<string, LabCtrl>; ref: Record<string, number> }
}
export interface PidOpt {
  setpoint: number
  reference: 'step' | 'square' | 'sine' | 'ramp'
  period: number
  band: number
  duration: number
  disturbance_on: boolean
  disturbance: number
  disturbance_time: number
  disturbance_at: 'input' | 'output'
  noise_on: boolean
  noise: number
  seed: number
  saturation_on: boolean
  umax: number
  umin: number
  antiwindup: 'none' | 'back' | 'clamp'
  tt: number
  d_on_measurement: boolean
}
export interface Step {
  text: string
  latex: string | null
  tag: 'derive' | 'subst' | 'calc' | 'result'
  table?: { head: string[]; rows: string[][]; changes?: number[] }
}
export interface Solution {
  title: string
  statement?: string
  given: string[]
  asks: string[]
  formulas: { name: string; latex: string; cond: string }[]
  sections: { title: string; steps: Step[] }[]
  figures: { module: ModuleId; caption: string; patch: any }[]
  answer: string[]
  pitfalls: string[]
}
export type ModuleId = 'tf' | 'time' | 'rlocus' | 'bode' | 'nyquist' | 'routh' | 'pid' | 'comp' | 'ss' | 'dz' | 'sfg' | 'nl' | 'lab' | 'examples' | 'help'
export interface Example {
  id: number
  title: string
  category: string
  level: string
  module: ModuleId
  statement: string
  state: any
  figures: ModuleId[]
}
