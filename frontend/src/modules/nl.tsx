import { Trash2 } from 'lucide-react'
import { useMemo } from 'react'
import { ErrorBox, Frame } from '../components/Frame'
import { Plot, axis } from '../components/Plot'
import { Split } from '../components/Split'
import { Tex } from '../components/Tex'
import { Button, Field, Metric, Notice, Num, Section, Segmented, Select, Slider } from '../components/ui'
import { useCompute } from '../lib/api'
import { fmt } from '../lib/fmt'
import { usePalette } from '../lib/theme'
import type { Project } from '../lib/types'
import { useProject } from '../store/project'
import { toast } from '../store/ui'
import { SystemCard, defaultRange } from './common'

type Nl = Project['nl']
const useNl = (p: Project) => {
  const { view: _v, ...nl } = p.nl
  return useCompute('/nl', { system: p.system, nl })
}
const KINDS: { v: Nl['kind']; t: string }[] = [
  { v: 'relay', t: '理想继电' }, { v: 'relay_dz', t: '死区继电' }, { v: 'relay_hys', t: '滞环继电' }, { v: 'sat', t: '饱和' }, { v: 'dead', t: '死区' }, { v: 'backlash', t: '间隙' },
]
const isRelay = (k: Nl['kind']) => k.startsWith('relay')
const WIDTH: Record<Nl['kind'], [string, string]> = { relay: ['', ''], relay_dz: ['死区宽度 h', 'h'], relay_hys: ['滞环宽度 h', 'h'], sat: ['线性区宽度 a', 'a'], dead: ['死区宽度 Δ', '\\Delta'], backlash: ['间隙半宽 b', 'b'] }

/** 负倒描述函数与线性部分幅相曲线 */
export function DfChart({ p, id }: { p: Project; id: string }) {
  const c = usePalette()
  const { data: d, error } = useNl(p)
  const [tr, lay] = useMemo(() => {
    if (!d) return [[], { xaxis: axis(c, '实部'), yaxis: axis(c, '虚部') }]
    const q = d.curves
    const R = q.R
    const near = (x: number, y: number) => Math.abs(x) < 60 * R && Math.abs(y) < 60 * R
    const cut = (x: number[], y: number[], t: number[]) => {
      const k = x.map((v, i) => near(v, y[i]))
      return { x: x.map((v, i) => (k[i] ? v : null)), y: y.map((v, i) => (k[i] ? v : null)), text: t.map((v) => fmt(v)) }
    }
    const pts = (s: boolean) => d.cycles.filter((v: any) => v.stable === s)
    const mk = (s: boolean) => ({ x: pts(s).map((v: any) => v.re), y: pts(s).map((v: any) => v.im), mode: 'markers', name: s ? '稳定自激振荡' : '不稳定极限环', marker: { size: 12, symbol: s ? 'circle' : 'circle-open', color: s ? c.good : c.bad, line: { width: 2.4, color: s ? c.bg : c.bad } }, text: pts(s).map((v: any) => `A=${fmt(v.A)}<br>ω=${fmt(v.w)} rad/s`), hovertemplate: '%{text}<extra></extra>' })
    // 在 -1/N 曲线的可见部分按弧长取点，画出 A 增大的方向
    const ann: any[] = []
    const seg: { x: number; y: number; dx: number; dy: number; s: number }[] = []
    let len = 0
    for (let k = 1; k < q.ire.length; k++) {
      const [x, y] = [q.ire[k - 1], q.iim[k - 1]]
      const [dx, dy] = [q.ire[k] - x, q.iim[k] - y]
      if (x < -0.95 * R || q.ire[k] < -0.95 * R || Math.abs(y) > 0.7 * R || Math.abs(q.iim[k]) > 0.7 * R) continue
      len += Math.hypot(dx, dy)
      if (dx || dy) seg.push({ x: x + dx, y: y + dy, dx, dy, s: len })
    }
    for (const f of p.nl.kind === 'relay_dz' ? [0.2, 0.75] : [0.72]) {
      const g = seg.find((v) => v.s >= f * len)
      if (!g) continue
      const L = Math.hypot(g.dx, g.dy)
      ann.push({ x: g.x, y: g.y, ax: g.x - (g.dx / L) * R * 0.02, ay: g.y - (g.dy / L) * R * 0.02, xref: 'x', yref: 'y', axref: 'x', ayref: 'y', showarrow: true, arrowhead: 2, arrowsize: 1.4, arrowwidth: 2, arrowcolor: c.s[1], text: '' })
    }
    d.cycles.forEach((v: any, i: number) => ann.push({ x: v.re, y: v.im, ax: 34, ay: d.cycles.length > 1 ? (v.stable ? 46 : -46) : 30, align: 'left', text: `A=${fmt(v.A)}<br>ω=${fmt(v.w)}`, arrowcolor: c.muted, arrowwidth: 1, arrowhead: 0, font: { size: 12, color: v.stable ? c.good : c.bad }, name: String(i) }))
    return [[
      { ...cut(q.re, q.im, q.w), mode: 'lines', name: 'G(jω)', line: { color: c.s[0], width: 2.4 }, hovertemplate: 'ω=%{text} rad/s<br>%{x:.4g}, %{y:.4g}j<extra>G(jω)</extra>' },
      { ...cut(q.ire, q.iim, q.A), mode: 'lines', name: '−1/N(A)，箭头为 A 增大方向', line: { color: c.s[1], width: 2.8 }, hovertemplate: 'A=%{text}<br>%{x:.4g}, %{y:.4g}j<extra>−1/N(A)</extra>' },
      ...(pts(true).length ? [mk(true)] : []), ...(pts(false).length ? [mk(false)] : []),
    ], { showlegend: true, margin: { l: 58, r: 18, t: 40, b: 44 }, xaxis: axis(c, '实部', { range: [-R, 0.35 * R] }), yaxis: axis(c, '虚部', { range: [-0.75 * R, 0.6 * R], scaleanchor: 'x' }), annotations: ann }]
  }, [d, c, p.nl.kind])
  return (
    <div className="relative h-full">
      <ErrorBox error={error} />
      <Plot id={id} title="描述函数法图解" data={tr as any[]} layout={lay} rev={`${p.nl.kind}${d?.cycles.length}`} />
    </div>
  )
}

export function PhaseChart({ p, id, onPoint }: { p: Project; id: string; onPoint?: (x: number, y: number) => void }) {
  const c = usePalette()
  const { data: d, error } = useNl(p)
  const [tr, lay] = useMemo(() => {
    const l: any = { showlegend: true, margin: { l: 58, r: 18, t: 40, b: 44 }, xaxis: axis(c, '误差 e'), yaxis: axis(c, '误差变化率 ė') }
    if (!d) return [[], l]
    const t: any[] = []
    const s = d.sim
    const R = d.R ?? [1.12 * Math.max(...s.e.map(Math.abs)) || 1, 1.12 * Math.max(...s.de.map(Math.abs)) || 1]
    if (d.field) {
      const f = d.field
      const x: (number | null)[] = []
      const y: (number | null)[] = []
      const hx: number[] = []
      const hy: number[] = []
      f.x.forEach((a: number, i: number) => {
        const u = f.u[i] / R[0]
        const v = f.v[i] / R[1]
        const n = Math.hypot(u, v)
        if (n < 1e-9) return
        const x1 = a + (u / n) * 0.045 * R[0]
        const y1 = f.y[i] + (v / n) * 0.062 * R[1]
        x.push(a, x1, null)
        y.push(f.y[i], y1, null)
        hx.push(x1)
        hy.push(y1)
      })
      t.push({ x, y, mode: 'lines', name: '方向场（圆点为前进方向）', legendgroup: 'f', line: { color: c.muted, width: 1 }, opacity: 0.55, hoverinfo: 'skip' }, { x: hx, y: hy, mode: 'markers', legendgroup: 'f', showlegend: false, marker: { size: 3, color: c.muted }, opacity: 0.7, hoverinfo: 'skip' })
    }
    d.phase?.tr.forEach((q: any, i: number) => t.push({ x: q.e, y: q.de, mode: 'lines', name: '附加初始点', legendgroup: 'x', showlegend: i === 0, line: { color: c.s[2], width: 1.8 }, hovertemplate: 'e=%{x:.4g}<br>ė=%{y:.4g}<extra></extra>' }))
    t.push({ x: s.e, y: s.de, mode: 'lines', name: '相轨迹', line: { color: c.s[0], width: 2.4 }, hovertemplate: 'e=%{x:.4g}<br>ė=%{y:.4g}<extra></extra>' })
    const st = [[s.e[0], s.de[0]], ...(d.phase?.starts ?? [])]
    t.push({ x: st.map((v) => v[0]), y: st.map((v) => v[1]), mode: 'markers', name: '初始点', marker: { size: 9, color: c.s[1], line: { width: 1.5, color: c.bg } }, hovertemplate: '起点 e=%{x:.4g}，ė=%{y:.4g}<extra></extra>' })
    const h = p.nl.h
    const sw = (x: number, y0: number, y1: number) => ({ type: 'line', x0: x, x1: x, y0, y1, line: { color: c.s[4], width: 1.6, dash: 'dash' } })
    l.shapes = p.nl.kind === 'relay' ? [sw(0, -9 * R[1], 9 * R[1])] : p.nl.kind === 'relay_hys' ? [sw(h, 0, 9 * R[1]), sw(-h, -9 * R[1], 0)] : p.nl.kind === 'backlash' ? [] : [sw(h, -9 * R[1], 9 * R[1]), sw(-h, -9 * R[1], 9 * R[1])]
    l.xaxis.range = [-R[0], R[0]]
    l.yaxis.range = [-R[1], R[1]]
    return [t, l]
  }, [d, c, p.nl.h, p.nl.kind])
  return (
    <div className="relative h-full">
      <ErrorBox error={error} />
      <Plot id={id} title="相平面图" data={tr} layout={lay} onPoint={onPoint} rev={`${p.nl.kind}${p.nl.r}${p.nl.y0}${d?.phaseOk}`} />
    </div>
  )
}

export function NlTime({ p, id }: { p: Project; id: string }) {
  const c = usePalette()
  const { data: d } = useNl(p)
  const s = d?.sim
  const [tr, lay] = useMemo(() => {
    const l: any = { showlegend: true, hovermode: 'x unified', margin: { l: 58, r: 18, t: 34, b: 44 }, xaxis: axis(c, '时间 t (s)'), yaxis: axis(c, '幅值') }
    if (!s) return [[], l]
    l.xaxis.range = [0, s.T]
    const line = (y: number[], name: string, color: string, width: number, extra: any = {}) => ({ x: s.t, y, mode: 'lines', name, line: { color, width, ...extra }, hovertemplate: '%{y:.4g}' })
    return [[line(s.u, '非线性环节输出 u', c.s[3] ?? c.muted, 1.3, isRelay(p.nl.kind) ? { shape: 'hv' } : {}), line(s.e, '误差 e', c.s[1], 1.8), line(s.y, '输出 y', c.s[0], 2.4)], l]
  }, [s, c, p.nl.kind])
  return <Plot id={id} title="非线性系统时域响应" data={tr} layout={lay} rev={`${s?.T}${p.nl.kind}`} />
}

export const NlFigure = ({ p, id }: { p: Project; id: string }) => <Split dir="y" stack={[280, 190]} init={0.55} a={<DfChart p={p} id={id} />} b={<NlTime p={p} id={id + '-t'} />} />

function Shape({ s }: { s: any }) {
  const c = usePalette()
  const Y = Math.max(...s.lines.flat().map((q: number[]) => Math.abs(q[1]))) * 1.25 || 1
  const at = ([x, y]: number[]) => `${100 + (x / s.L) * 88},${50 - (y / Y) * 46}`
  return (
    <svg viewBox="0 0 200 100" className="h-24 w-full" role="img" aria-label="非线性环节静特性">
      <path d="M4 50H196M100 3V97" stroke={c.zero} strokeWidth="1" />
      <text x="192" y="46" fontSize="9" textAnchor="end" fill={c.ink2}>e</text>
      <text x="105" y="10" fontSize="9" fill={c.ink2}>u</text>
      {s.lines.map((l: number[][], i: number) => <polyline key={i} points={l.map(at).join(' ')} fill="none" stroke={c.s[i]} strokeWidth="2" strokeLinejoin="round" strokeDasharray={i ? '5 3' : undefined} />)}
    </svg>
  )
}

export default function NlModule() {
  const p = useProject((s) => s.p)
  const up = useProject((s) => s.up)
  const { data: d, error } = useNl(p)
  const q = p.nl
  const set = (x: Partial<Nl>, key?: string) => up({ nl: x }, key)
  const ok = d && !error
  const sl = (key: 'M' | 'h' | 'k', label: string, tex: string) => {
    const r = p.ranges['nl:' + key]
    return <Slider key={key} auto={!r} label={label} tex={tex} value={q[key]} {...(r ?? defaultRange(key, q[key]))} onChange={(v) => set({ [key]: Math.max(1e-3, v) }, 'nl-' + key)} onRange={(min, max) => up({ ranges: { ...p.ranges, ['nl:' + key]: { min, max } } })} />
  }
  const add = (x: number, y: number) => {
    if (!d?.phaseOk) return
    if (q.starts.length >= 16) return toast('info', '最多添加 16 个初始点')
    set({ starts: [...q.starts, [Number(x.toPrecision(4)), Number(y.toPrecision(4))]] })
  }
  const m = d?.sim?.measured
  return (
    <Frame
      module="nl"
      title="非线性系统"
      toolbar={
        <>
          <Select label="非线性环节" value={q.kind} onChange={(kind) => set({ kind })} options={KINDS} />
          <Segmented label="分析方法" value={q.view} onChange={(view) => set({ view })} options={[{ v: 'df', t: '描述函数法' }, { v: 'phase', t: '相平面法' }]} />
          {q.view === 'phase' && q.starts.length > 0 && <Button onClick={() => set({ starts: [] })}><Trash2 size={14} />清除附加初始点</Button>}
        </>
      }
      main={
        <div className="flex h-full min-h-0 flex-col">
          {ok && q.view === 'phase' && <p className="shrink-0 border-b border-line px-3 py-1.5 text-xs text-ink3">{d.phaseOk ? '点击图中任意位置可添加初始点，虚线为开关线或分区线。' : '开环传递函数不是无零点的二阶系统，图中是相轨迹在 (e, ė) 平面上的投影，不能任意添加初始点。'}</p>}
          <div className="min-h-0 flex-1">
            <Split dir="y" init={0.6} a={q.view === 'df' ? <DfChart p={p} id="nl" /> : <PhaseChart p={p} id="nl-phase" onPoint={add} />} b={<NlTime p={p} id="nl-time" />} />
          </div>
        </div>
      }
      panel={
        <>
          <Section title="非线性环节">
            {ok && <Shape s={d.shape} />}
            {isRelay(q.kind) ? sl('M', '输出幅值 M', 'M') : sl('k', '斜率 k', 'k')}
            {q.kind !== 'relay' && sl('h', ...WIDTH[q.kind])}
            {ok && <Tex block tex={d.df} />}
          </Section>
          <SystemCard />
          {error && <Notice tone="bad">{error.message}</Notice>}
          <Section title="自激振荡分析">
            {ok && (
              <>
                <Notice tone={d.verdict === 'stable' ? 'good' : d.verdict === 'unstable' ? 'bad' : 'warn'}>{d.text}。</Notice>
                {d.bias && <Notice>{d.bias}。</Notice>}
                {d.cycles.map((c: any, i: number) => (
                  <div key={i} className="border-t border-line/60 pt-1">
                    <div className={`text-xs ${c.stable ? 'text-good' : 'text-bad'}`}>{c.stable ? '稳定的自激振荡' : '不稳定极限环'}（描述函数法）</div>
                    <Metric name="振幅 A" value={fmt(c.A)} />
                    <Metric name="频率 ω" value={fmt(c.w)} unit="rad/s" />
                  </div>
                ))}
                {m && (
                  <div className="border-t border-line/60 pt-1">
                    <div className="text-xs text-ink3">时域仿真实测</div>
                    <Metric name="振幅 A" value={fmt(m.A)} note="误差 e 在仿真后段的振幅" />
                    <Metric name="频率 ω" value={fmt(m.w)} unit="rad/s" />
                  </div>
                )}
                <p className="text-xs text-ink3">A 为非线性环节输入端的振幅。描述函数法只考虑基波，与仿真结果会有差别。</p>
              </>
            )}
          </Section>
          <Section title="仿真设置">
            <Field label="阶跃输入 r"><Num label="阶跃输入" value={q.r} onChange={(r) => r !== null && set({ r })} /></Field>
            <Field label="输出初值 y(0)"><Num label="输出初值" value={q.y0} onChange={(y0) => y0 !== null && set({ y0 })} /></Field>
            <Field label="仿真时长"><Num label="仿真时长" allowEmpty min={0} unit="s" width="6.5rem" placeholder={`自动 ${fmt(d?.sim?.T, 3)}`} value={q.duration || null} onChange={(v) => set({ duration: v ?? 0 })} /></Field>
          </Section>
        </>
      }
    />
  )
}
