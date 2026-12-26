import { toNum } from './api'

/** 数值显示：有效数字 sig 位，过大过小用科学计数法 */
export function fmt(v: unknown, sig = 4): string {
  const x = toNum(v)
  if (Number.isNaN(x)) return '—'
  if (!Number.isFinite(x)) return x > 0 ? '∞' : '−∞'
  if (Math.abs(x) < 1e-12) return '0'
  const a = Math.abs(x)
  let s: string
  if (a >= 1e6 || a < 1e-3) {
    const [m, e] = x.toExponential(sig - 1).split('e')
    const mm = m.replace(/\.?0+$/, '')
    s = `${mm}×10${sup(Number(e))}`
  } else {
    s = String(Number(x.toPrecision(sig)))
  }
  return s.replace('-', '−')
}

const SUP = '⁰¹²³⁴⁵⁶⁷⁸⁹'
const sup = (n: number) => (n < 0 ? '⁻' : '') + [...String(Math.abs(n))].map((c) => SUP[+c]).join('')

export interface Root {
  re: number
  im: number
  mult: number
  wn?: number
  zeta?: number | null
}

export function fmtC(r: { re: number; im: number }, sig = 4): string {
  if (Math.abs(r.im) < 1e-9 * Math.max(1e-9, Math.hypot(r.re, r.im))) return fmt(r.re, sig)
  const re = Math.abs(r.re) < 1e-9 * Math.hypot(r.re, r.im) ? '' : fmt(r.re, sig)
  return `${re}${r.im < 0 ? '−' : re ? '+' : ''}j${fmt(Math.abs(r.im), sig)}`
}

export const plainNum = (x: number, sig = 5) => String(Number(x.toPrecision(sig)))

/** 滑块取整：给出适合范围的步长 */
export function niceStep(min: number, max: number): number {
  const span = Math.max(max - min, 1e-9)
  return 10 ** Math.floor(Math.log10(span / 200))
}

export const PARAM_TEX: Record<string, string> = { zeta: '\\zeta', xi: '\\xi', wn: '\\omega_n', tau: '\\tau', alpha: '\\alpha', beta: '\\beta', omega: '\\omega', lambda: '\\lambda', mu: '\\mu', 'K*': 'K^*' }
export const paramTex = (n: string) => PARAM_TEX[n] ?? (n.length > 1 ? `${n[0]}_{${n.slice(1).replace(/^_/, '')}}` : n)
const PLAIN: Record<string, string> = { zeta: 'ζ', xi: 'ξ', wn: 'ωn', tau: 'τ', alpha: 'α', beta: 'β', omega: 'ω', lambda: 'λ', mu: 'μ' }
export const paramText = (n: string) => PLAIN[n] ?? n
