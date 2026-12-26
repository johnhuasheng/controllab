import { Pencil, Star } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { api, useCompute } from '../lib/api'
import { fmt, fmtC, paramTex, paramText, type Root } from '../lib/fmt'
import type { SystemSpec } from '../lib/types'
import { useProject } from '../store/project'
import { toast, useUi } from '../store/ui'
import { Tex } from '../components/Tex'
import { Badge, IconBtn, Metric, Notice, Section, Slider, cx, stText, stTone } from '../components/ui'

export interface TfInfo {
  names: string[]
  latex: string
  latexH: string
  expanded: string
  numeric?: string
  zpk?: string
  bode?: string
  loop?: string
  closed?: string
  closedZpk?: string
  errorTf?: string
  charPoly?: string
  hint: string | null
  error: string | null
  unity?: boolean
  proper?: boolean
  openZeros?: Root[]
  openPoles?: Root[]
  closedZeros?: Root[]
  closedPoles?: Root[]
  constants?: { type: number; K: any; Kp: any; Kv: any; Ka: any }
  rootGain?: number
  stability?: { state: string; text: string; rhp: number }
  openStability?: { state: string; text: string }
  cancel?: string | null
  rlocusParams?: string[]
}
export const useTf = (system: SystemSpec) => useCompute<TfInfo>('/tf/analyze', { system })

export const defaultRange = (n: string, v: number) => (['zeta', 'xi'].includes(n) ? { min: 0, max: 2 } : { min: 0, max: Math.max(1, Number((Math.abs(v) * 4 || 10).toPrecision(1))) })

/** 自动为表达式中的参数生成滑块 */
export function ParamSliders({ names, exclude = [] }: { names: string[]; exclude?: string[] }) {
  const { params } = useProject((s) => s.p.system)
  const ranges = useProject((s) => s.p.ranges)
  const up = useProject((s) => s.up)
  const list = names.filter((n) => !exclude.includes(n))
  if (!list.length) return null
  return (
    <>
      {list.map((n) => {
        const v = params[n] ?? 1
        const r = ranges[n] ?? defaultRange(n, v)
        return (
          <Slider key={n} auto={!ranges[n]} label={paramText(n)} tex={paramTex(n)} value={v} min={r.min} max={r.max} onChange={(x) => up({ system: { params: { ...params, [n]: x } } }, 'param-' + n)} onRange={(min, max) => up({ ranges: { ...ranges, [n]: { min, max } } })} />
        )
      })}
    </>
  )
}

/** 表达式输入框：本地草稿 + 防抖校验，只有合法表达式才写入项目 */
export function ExprInput({ value, field, onCommit, label, placeholder, big }: { value: string; field?: 'expr' | 'h'; onCommit: (v: string) => void; label: string; placeholder?: string; big?: boolean }) {
  const [txt, setTxt] = useState(value)
  const [err, setErr] = useState<{ m: string; pos?: number | null } | null>(null)
  const system = useProject((s) => s.p.system)
  const last = useRef(value)
  useEffect(() => {
    if (value !== last.current) {
      last.current = value
      setTxt(value)
      setErr(null)
    }
  }, [value])
  useEffect(() => {
    if (txt === last.current) return
    const t = setTimeout(() => {
      const spec = field ? { ...system, mode: field === 'expr' ? 'expr' : system.mode, [field]: txt || (field === 'h' ? '1' : '') } : { mode: 'expr', expr: txt, h: '1', params: {} }
      api('/tf/analyze', { system: spec }).then(
        () => {
          last.current = txt
          setErr(null)
          onCommit(txt)
        },
        (e) => setErr({ m: e.message, pos: e.position }),
      )
    }, 350)
    return () => clearTimeout(t)
    // eslint-disable-next-line
  }, [txt])
  return (
    <div>
      <input
        aria-label={label}
        aria-invalid={!!err}
        spellCheck={false}
        autoComplete="off"
        placeholder={placeholder}
        value={txt}
        onChange={(e) => {
          setTxt(e.target.value)
          if (e.target.value === last.current) setErr(null)
        }}
        className={cx('w-full rounded-md border bg-panel px-2.5 font-[Consolas,Menlo,monospace] outline-none focus:border-accent', big ? 'h-10 text-lg' : 'h-8 text-base', err ? 'border-bad' : 'border-line2')}
      />
      {err && (
        <p className="mt-1 text-xs text-bad">
          {err.m}
          {err.pos != null && err.pos < txt.length && <>（第 {err.pos + 1} 个字符 “{txt[err.pos]}” 附近）</>}
        </p>
      )}
    </div>
  )
}

export async function addFavorite(system: SystemSpec) {
  try {
    await api('/systems/favorite', { system })
    toast('ok', '已收藏当前系统')
  } catch (e) {
    toast('error', (e as Error).message)
  }
}

/** 右侧面板顶部的系统卡片：显示 G(s)、H(s)，可就地修改，并列出参数滑块 */
export function SystemCard({ exclude = [], plant }: { exclude?: string[]; plant?: boolean }) {
  const system = useProject((s) => s.p.system)
  const up = useProject((s) => s.up)
  const go = useUi((s) => s.go)
  const { data, error } = useTf(system)
  const [edit, setEdit] = useState(false)
  return (
    <Section
      title={plant ? '被控对象' : '系统'}
      right={
        <>
          <IconBtn label="收藏当前系统" onClick={() => void addFavorite(system)}>
            <Star size={14} />
          </IconBtn>
          <IconBtn label="修改传递函数" active={edit} onClick={() => (system.mode === 'expr' ? setEdit(!edit) : go('tf'))}>
            <Pencil size={14} />
          </IconBtn>
        </>
      }
    >
      {error ? <Notice tone="bad">{error.message}</Notice> : data && <Tex block tex={`G(s)=${data.latex}` + (data.unity === false && !plant ? `,\\quad H(s)=${data.latexH}` : '')} />}
      {edit && system.mode === 'expr' && (
        <div className="space-y-1.5">
          <ExprInput label="开环传递函数 G(s)" field="expr" value={system.expr} onCommit={(expr) => up({ system: { mode: 'expr', expr }, ranges: {} })} />
          {!plant && <ExprInput label="反馈传递函数 H(s)" field="h" placeholder="H(s)，默认 1" value={system.h} onCommit={(h) => up({ system: { h: h || '1' } })} />}
        </div>
      )}
      {data?.error && <Notice tone="warn">{data.error}</Notice>}
      {data?.hint && <Notice tone="warn">{data.hint}</Notice>}
      <ParamSliders names={data?.names ?? []} exclude={exclude} />
    </Section>
  )
}

export function RootList({ roots, empty = '无' }: { roots?: Root[]; empty?: string }) {
  if (!roots?.length) return <span className="text-ink3">{empty}</span>
  const seen = new Set<number>()
  const out: string[] = []
  roots.forEach((r, i) => {
    if (seen.has(i)) return
    const m = r.mult > 1 ? `（${r.mult} 重）` : ''
    if (r.im !== 0) {
      const j = roots.findIndex((q, k) => k > i && !seen.has(k) && Math.abs(q.re - r.re) < 1e-9 * Math.hypot(r.re, r.im) && Math.abs(q.im + r.im) < 1e-9 * Math.abs(r.im))
      if (j >= 0) {
        seen.add(j)
        const re = Math.abs(r.re) < 1e-9 * Math.abs(r.im) ? '' : fmt(r.re)
        out.push(`${re}±j${fmt(Math.abs(r.im))}${m}`)
        return
      }
    }
    out.push(fmtC(r) + m)
  })
  return <span className="num">{out.join('，')}</span>
}

export function StabilityRow({ s }: { s?: { state: string; text: string } }) {
  return (
    <div className="flex items-center justify-between py-1">
      <span className="text-sm text-ink2">闭环稳定性</span>
      <span title={s?.text}>
        <Badge tone={stTone(s?.state)}>{stText(s?.state)}</Badge>
      </span>
    </div>
  )
}

export interface TMetrics {
  steady: any
  peak: any
  peak_time: any
  overshoot: any
  rise_time: any
  rise_def: string | null
  rise_10_90: any
  settling: any
  undershoot: any
  delay: any
}
export interface Theory {
  kind: string
  zeta: number
  wn: number
  wd: any
  overshoot: any
  peak_time: any
  rise_time: any
  settling: any
  settling_note: string | null
}

/** 指标：理论公式值与数值仿真值分列；公式不适用时显示“不适用” */
export function MetricsTable({ m, t, band }: { m: TMetrics | null; t: Theory | null; band: number }) {
  const na = '不适用'
  const under = t?.kind === 'under'
  const th = (k: 'overshoot' | 'peak_time' | 'rise_time' | 'settling') => {
    const v = t?.[k]
    if (v == null) return na
    if (k === 'peak_time' && !under) return na
    return fmt(v)
  }
  const rows: [string, string, string, string][] = [
    ['超调量 σ%', th('overshoot'), fmt(m?.overshoot), '%'],
    ['峰值时间 tp', th('peak_time'), m?.peak_time == null ? '无峰值' : fmt(m.peak_time), 's'],
    [`上升时间 tr${m?.rise_def ? `（${m.rise_def}）` : ''}`, th('rise_time'), fmt(m?.rise_time), 's'],
    [`调节时间 ts（±${band * 100}%）`, th('settling'), fmt(m?.settling), 's'],
  ]
  return (
    <table className="w-full text-sm">
      <thead>
        <tr className="text-left text-xs text-ink3">
          <th className="pb-1 font-normal">指标</th>
          <th className="pb-1 text-right font-normal" title="由典型二阶系统公式计算，仅在公式适用时给出">
            理论公式
          </th>
          <th className="pb-1 text-right font-normal" title="由精确响应曲线求得">
            数值仿真
          </th>
        </tr>
      </thead>
      <tbody>
        {rows.map(([a, b, c, u]) => (
          <tr key={a} className="border-t border-line/60">
            <td className="py-1 pr-1 text-ink2">{a}</td>
            <td className={cx('num py-1 pr-2 text-right whitespace-nowrap', b === na ? 'text-xs text-ink3' : 'text-ink')}>
              {b === na ? b : `${b} ${u}`}
            </td>
            <td className="num py-1 text-right font-medium whitespace-nowrap">{/^[—无]/.test(c) ? c : `${c} ${u}`}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export function KindBadge({ t }: { t: Theory | null }) {
  if (!t) return null
  const m: Record<string, string> = { under: '欠阻尼', critical: '临界阻尼', over: '过阻尼', undamped: '无阻尼', negative: '负阻尼' }
  return <Badge tone={t.kind === 'negative' || t.kind === 'undamped' ? 'warn' : 'none'}>{m[t.kind]}</Badge>
}

export const useStable = <T,>(f: () => T, deps: unknown[]) => useMemo(f, deps) // eslint-disable-line
export { Metric }
