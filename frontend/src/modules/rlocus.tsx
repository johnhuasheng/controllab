import { Pause, Play, SkipBack, SkipForward, X } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ErrorBox, Frame } from '../components/Frame'
import { Plot, axis } from '../components/Plot'
import { Split } from '../components/Split'
import { Badge, Button, Check, Field, IconBtn, Metric, Notice, Num, Section, Select, Slider, stText, stTone } from '../components/ui'
import { Tex } from '../components/Tex'
import { api, toNum, useCompute } from '../lib/api'
import { fmt, fmtC, paramTex, paramText } from '../lib/fmt'
import { useMobile, usePalette, type Palette } from '../lib/theme'
import type { Project } from '../lib/types'
import { useProject } from '../store/project'
import { toast } from '../store/ui'
import { MetricsTable, RootList, SystemCard } from './common'
import { stepAnnotations } from './time'

interface Layers {
  grid: boolean
  asym: boolean
  marks: boolean
  arrows: boolean
}
const ALL: Layers = { grid: true, asym: true, marks: true, arrows: true }

/** 根轨迹本身与可变参数当前值无关，请求里去掉该值，拖动 K 时不会重算整条轨迹 */
export function useLocus(p: Project) {
  const [param, setParam] = useState<string | null>(p.rlocus.param)
  const params = { ...p.system.params }
  const key = p.rlocus.param ?? param
  if (key) delete params[key]
  const r = useCompute('/rlocus', { system: { ...p.system, params }, param: p.rlocus.param })
  useEffect(() => {
    if (r.data && r.data.param !== param) setParam(r.data.param === 'K*' ? null : r.data.param)
  }, [r.data, param])
  return r
}
export const kOf = (p: Project, d: any): number => (d?.param === 'K*' ? p.rlocus.kstar : d ? (p.system.params[d.param] ?? 1) : 1)

export const STEPS = ['画出开环零极点（起点 ×，终点 ○）', '确定实轴上的根轨迹区段', '画出渐近线及其中心', '求分离点与汇合点', '求出射角与入射角', '求与虚轴的交点', '让 K 从 0 增大到 ∞，描出完整轨迹']

/** 根轨迹与期望阻尼比射线的交点 */
export const useDamping = (p: Project, d: any) => {
  const z = p.rlocus.zeta
  const params = { ...p.system.params }
  if (d) delete params[d.param]
  const r = useCompute('/rlocus/damping', { system: { ...p.system, params }, param: p.rlocus.param, zeta: z }, !!d && z !== null)
  return z === null ? { data: null, error: null } : { data: r.data?.zeta === z ? r.data : null, error: r.error }
}
export const sigmaOf = (z: number) => 100 * Math.exp((-Math.PI * z) / Math.sqrt(1 - z * z))
export const zetaOf = (sigma: number) => {
  const q = Math.log(100 / sigma)
  return q / Math.hypot(Math.PI, q)
}

function buildLocus(d: any, at: any, c: Palette, L: Layers, step: number, grow: number, damp: any, narrow: boolean) {
  const V = d.view * 1.35
  const cx = Math.min(0, d.asymptotes.center ?? 0) * 0.35
  const tr: any[] = []
  const shapes: any[] = []
  const ann: any[] = []
  const teach = step >= 0
  const on = (i: number) => !teach || step >= i
  if (L.grid && !teach) {
    for (const z of [0.2, 0.4, 0.6, 0.707, 0.8, 0.9]) {
      const r = 6 * V
      const x = -z * r
      const y = Math.sqrt(1 - z * z) * r
      tr.push({ x: [x, 0, x], y: [y, 0, -y], mode: 'lines', line: { color: c.grid, width: 1.2 }, hoverinfo: 'skip', showlegend: false, meta: 'aux' })
      const q = Math.min((V * 0.93) / Math.sqrt(1 - z * z), (V * 0.93 - cx) / z)
      if (!narrow || [0.4, 0.707, 0.9].includes(z)) ann.push({ x: -z * q, y: Math.sqrt(1 - z * z) * q, text: `ζ=${z}`, showarrow: false, font: { size: 10, color: c.muted }, bgcolor: c.bg })
    }
    const w0 = 10 ** Math.floor(Math.log10(V))
    const w = V / w0 > 5 ? w0 * 2 : V / w0 > 2 ? w0 : w0 / 2
    for (let r = w; r < V * 1.5; r += w) {
      const a = Array.from({ length: 61 }, (_, i) => Math.PI / 2 + (i * Math.PI) / 60)
      tr.push({ x: a.map((q) => r * Math.cos(q)), y: a.map((q) => r * Math.sin(q)), mode: 'lines', line: { color: c.grid, width: 1.2 }, hoverinfo: 'skip', showlegend: false, meta: 'aux' })
    }
  }
  if (teach && on(1)) {
    d.segments.forEach(([a, b]: any, i: number) => tr.push({ x: [a ?? -8 * V, b ?? 8 * V], y: [0, 0], mode: 'lines', name: '实轴根轨迹', legendgroup: 'seg', showlegend: i === 0, line: { color: c.s[0], width: 6 }, opacity: 0.45, hoverinfo: 'skip', meta: 'aux' }))
  }
  if (L.asym && on(2) && d.asymptotes.count > 1) {
    d.asymptotes.angles.forEach((g: number, i: number) => {
      const r = 9 * V
      const t = (g * Math.PI) / 180
      tr.push({ x: [d.asymptotes.center, d.asymptotes.center + r * Math.cos(t)], y: [0, r * Math.sin(t)], mode: 'lines', name: '渐近线', legendgroup: 'as', showlegend: i === 0, line: { color: c.muted, width: 1.3, dash: 'dash' }, hovertemplate: `渐近线 φ=${fmt(g)}°<extra></extra>`, meta: 'aux' })
    })
    tr.push({ x: [d.asymptotes.center], y: [0], mode: 'markers', name: '渐近线中心', showlegend: false, marker: { symbol: 'triangle-up', size: 9, color: c.muted }, hovertemplate: `渐近线中心 σa=${fmt(d.asymptotes.center)}<extra></extra>`, meta: 'aux' })
  }
  if (on(6)) {
    const kmax = d.K.length
    const n = teach ? Math.max(1, Math.floor(kmax * grow)) : kmax
    d.branches.forEach((b: any, i: number) => {
      tr.push({
        x: b.re.slice(0, n), y: b.im.slice(0, n), customdata: d.K.slice(0, n), mode: 'lines', name: `分支 ${i + 1}`, showlegend: false, line: { color: c.s[i % 8], width: 2.5 }, connectgaps: false,
        hovertemplate: `${paramText(d.param)}=%{customdata:.4g}<br>s=%{x:.4g} + j%{y:.4g}<br>点击设为当前增益<extra></extra>`,
      })
      if (L.arrows && n === kmax) {
        // 在视野内弧长中点画箭头表示 K 增大方向
        const len: number[] = [0]
        for (let k = 1; k < kmax; k++) {
          const v = Math.hypot(b.re[k] - b.re[k - 1], b.im[k] - b.im[k - 1])
          const ins = Math.hypot(b.re[k], b.im[k]) < 1.2 * V
          len.push(len[k - 1] + (ins && Number.isFinite(v) ? v : 0))
        }
        const tot = len[kmax - 1]
        if (tot > 0.08 * V) {
          const k = len.findIndex((q) => q >= tot * 0.55)
          let j = k - 1
          while (j > 0 && len[k] - len[j] < 0.05 * V) j-- // 尾段只有几个像素时 Plotly 不绘制箭头
          if (j >= 0) ann.push({ x: b.re[k], y: b.im[k], ax: b.re[j], ay: b.im[j], xref: 'x', yref: 'y', axref: 'x', ayref: 'y', showarrow: true, arrowhead: 2, arrowsize: 1.3, arrowwidth: 2, arrowcolor: c.s[i % 8], text: '' })
        }
      }
    })
  }
  const pt = (rs: any[], name: string, symbol: string) =>
    tr.push({ x: rs.map((r) => r.re), y: rs.map((r) => r.im), mode: 'markers', name, marker: { symbol, size: 11, color: c.ink, line: { width: 2, color: c.ink } }, text: rs.map((r) => fmtC(r) + (r.mult > 1 ? `（${r.mult} 重）` : '')), hovertemplate: `${name} %{text}<extra></extra>` })
  pt(d.poles, '开环极点', 'x-thin')
  if (d.zeros.length) pt(d.zeros, '开环零点', 'circle-open')
  if (L.marks && on(3)) {
    const b = d.breakaway.filter((q: any) => q.K > 0).flatMap((q: any) => (q.im ? [q, { ...q, im: -q.im }] : [q]))
    if (b.length) {
      tr.push({ x: b.map((q: any) => q.re), y: b.map((q: any) => q.im), mode: 'markers', name: '分离/汇合点', marker: { symbol: 'square', size: 8, color: c.bg, line: { width: 2, color: c.good } }, text: b.map((q: any) => `${q.kind} d=${fmtC(q)}<br>${paramText(d.param)}=${fmt(q.K)}`), hovertemplate: '%{text}<extra></extra>' })
      b.filter((q: any) => q.im >= 0).forEach((q: any) => ann.push({ x: q.re, y: q.im, ax: 0, ay: 26, text: `d=${fmtC(q)}`, showarrow: true, arrowhead: 0, arrowwidth: 1, arrowcolor: c.muted, font: { size: 11, color: c.ink2 }, bgcolor: c.bg }))
    }
  }
  if (L.marks && on(4) && d.angles.length && (teach || d.angles.length < 4)) {
    d.angles.forEach((q: any) => q.angles.forEach((a: number) => {
      for (const s of [1, -1]) {
        const t = ((s * a) * Math.PI) / 180
        const r = 0.2 * V
        const dir = q.type === 'pole' ? 1 : -1
        const tip = [q.re + r * Math.cos(t), s * q.im + r * Math.sin(t)]
        if (teach) ann.push({ x: dir > 0 ? tip[0] : q.re, y: dir > 0 ? tip[1] : s * q.im, ax: dir > 0 ? q.re : tip[0], ay: dir > 0 ? s * q.im : tip[1], xref: 'x', yref: 'y', axref: 'x', ayref: 'y', showarrow: true, arrowhead: 2, arrowwidth: 1.8, arrowcolor: c.warn, text: '' })
        if (s > 0) ann.push({ x: q.re, y: q.im, xshift: 10, yshift: 12, xanchor: 'left', text: `${q.type === 'pole' ? '出射角' : '入射角'} ${fmt(a)}°`, showarrow: false, font: { size: 11, color: c.warn }, bgcolor: c.bg })
      }
    }))
  }
  if (L.marks && on(5)) {
    const q = d.crossings.flatMap((x: any) => (x.w ? [{ ...x }, { ...x, w: -x.w }] : [x]))
    if (q.length) {
      tr.push({ x: q.map(() => 0), y: q.map((x: any) => x.w), mode: 'markers', name: '与虚轴交点', marker: { symbol: 'circle', size: 8, color: c.bg, line: { width: 2, color: c.bad } }, text: q.map((x: any) => `ω=${fmt(x.w)} rad/s<br>${paramText(d.param)}=${fmt(x.K)}`), hovertemplate: '%{text}<extra></extra>' })
      d.crossings.filter((x: any) => x.w > 0).forEach((x: any) => ann.push({ x: 0, y: x.w, xshift: 8, xanchor: 'left', text: `j${fmt(x.w)}，${paramText(d.param)}=${fmt(x.K)}`, showarrow: false, font: { size: 11, color: c.bad }, bgcolor: c.bg }))
    }
  }
  if (damp && !teach) {
    const z = damp.zeta
    const r = 6 * V
    const y = Math.sqrt(1 - z * z) * r
    tr.push({ x: [-z * r, 0, -z * r], y: [y, 0, -y], mode: 'lines', name: `ζ=${fmt(z, 3)} 等阻尼比线`, line: { color: c.s[6], width: 1.8, dash: 'dashdot' }, hoverinfo: 'skip', meta: 'aux' })
    const q = damp.points.flatMap((x: any) => [x, { ...x, im: -x.im }])
    if (q.length) tr.push({ x: q.map((x: any) => x.re), y: q.map((x: any) => x.im), mode: 'markers', name: '期望阻尼比对应的极点', showlegend: false, marker: { symbol: 'circle-open', size: 17, color: c.s[6], line: { width: 2.2, color: c.s[6] } }, text: q.map((x: any) => `${paramText(d.param)}=${fmt(x.K)}`), hovertemplate: `ζ=${fmt(z, 3)}，%{text}<br>s=%{x:.4g} + j%{y:.4g}<extra></extra>` })
  }
  if (at && !teach) tr.push({ x: at.poles.map((r: any) => r.re), y: at.poles.map((r: any) => r.im), mode: 'markers', name: `当前闭环极点`, marker: { symbol: 'diamond', size: 11, color: c.s[7], line: { width: 1.5, color: c.bg } }, text: at.poles.map((r: any) => `${fmtC(r)}${r.im ? `<br>ζ=${fmt(r.zeta)}，ωn=${fmt(r.wn)}` : ''}`), hovertemplate: '闭环极点 %{text}<extra></extra>' })
  shapes.push({ type: 'rect', xref: 'x', yref: 'paper', x0: 0, x1: 1e3 * V, y0: 0, y1: 1, fillcolor: c.dark ? 'rgba(239,129,130,.06)' : 'rgba(179,41,44,.045)', line: { width: 0 }, layer: 'below' })
  return [tr, { showlegend: true, shapes, annotations: ann, margin: { l: 58, r: 18, t: 34, b: 44 }, xaxis: axis(c, '实轴 σ (1/s)', { range: [cx - V, cx + V], constrain: 'domain' }), yaxis: axis(c, '虚轴 jω (rad/s)', { scaleanchor: 'x', range: [-V, V] }) }] as const
}

export function LocusChart({ p, id, layers = ALL, step = -1, grow = 1, pick }: { p: Project; id: string; layers?: Layers; step?: number; grow?: number; pick?: (re: number, im: number) => void }) {
  const c = usePalette()
  const { data, error } = useLocus(p)
  const at = useCompute('/rlocus/at', { system: p.system, param: p.rlocus.param, K: kOf(p, data), band: p.time.band }, !!data).data
  const damp = useDamping(p, data).data
  const narrow = useMobile()
  const [tr, layout] = useMemo(() => (data ? buildLocus(data, at, c, layers, step, grow, damp, narrow) : [[], { xaxis: axis(c, '实轴'), yaxis: axis(c, '虚轴') }]), [data, at, c, layers, step, grow, damp, narrow])
  return (
    <div className="relative h-full">
      <ErrorBox error={error} />
      <Plot id={id} title="根轨迹图" data={tr as any[]} layout={layout} rev={data?.charLatex ?? ''} onPoint={pick} />
    </div>
  )
}

function StepAt({ p, d }: { p: Project; d: any }) {
  const c = usePalette()
  const { data } = useCompute('/rlocus/at', { system: p.system, param: p.rlocus.param, K: kOf(p, d), band: p.time.band }, !!d)
  const [tr, layout] = useMemo(() => {
    const s = data?.step
    if (!s) return [[], { xaxis: axis(c, '时间 t (s)'), yaxis: axis(c, '输出 y(t)') }]
    const a = stepAnnotations(s.metrics, p.time.band, c, s.t.at(-1), { band: true, marks: true, narrow: true })
    return [[{ x: s.t, y: s.y, mode: 'lines', name: '单位阶跃响应', line: { color: data.stability.state === 'stable' ? c.s[0] : c.s[7], width: 2.5 }, hovertemplate: 't=%{x:.4g} s<br>y=%{y:.5g}<extra></extra>' }], { xaxis: axis(c, '时间 t (s)', { range: [0, s.t.at(-1)] }), yaxis: axis(c, '输出 y(t)'), shapes: a.shapes, annotations: a.ann, margin: { l: 58, r: 14, t: 40, b: 44 } }]
  }, [data, c, p.time.band])
  return <Plot id="rlocus-step" title="当前增益下的单位阶跃响应" data={tr as any[]} layout={layout} />
}

export default function RlocusModule() {
  const p = useProject((s) => s.p)
  const up = useProject((s) => s.up)
  const { data: d } = useLocus(p)
  const K = kOf(p, d)
  const { data: at } = useCompute('/rlocus/at', { system: p.system, param: p.rlocus.param, K, band: p.time.band }, !!d)
  const damp = useDamping(p, d)
  const setZeta = (zeta: number | null) => up({ rlocus: { zeta } })
  const [L, setL] = useState(ALL)
  const [step, setStep] = useState(-1)
  const [grow, setGrow] = useState(1)
  const [play, setPlay] = useState(false)
  const pr = useRef(p)
  pr.current = p
  const setK = useCallback((k: number, key = 'rl-k') => {
    const q = pr.current
    if (!d) return
    if (d.param === 'K*') up({ rlocus: { kstar: k } }, key)
    else up({ system: { params: { ...q.system.params, [d.param]: k } } }, key)
  }, [d, up])
  const pick = useCallback((re: number, im: number) => {
    const q = pr.current
    api('/rlocus/pick', { system: { ...q.system }, param: q.rlocus.param, re, im }).then((r: any) => {
      if (r.distance > 0.12 * (d?.view ?? 1)) return toast('info', '点击位置离根轨迹较远，请点击轨迹曲线')
      setK(Number(r.K.toPrecision(6)), '')
      toast('ok', `s=${fmtC(r)} 处的增益 ${paramText(d.param)}=${fmt(r.K)}`)
    }, (e) => toast('error', e.message))
  }, [d, setK])
  // 分步动画
  useEffect(() => {
    if (step < 0 || !play) return
    if (step < 6) {
      const t = setTimeout(() => {
        setStep(step + 1)
        if (step === 5) setGrow(0)
      }, 1700)
      return () => clearTimeout(t)
    }
    let raf = 0
    let g = grow
    let last = performance.now()
    const f = (now: number) => {
      g = Math.min(1, g + (now - last) / 5000)
      last = now
      setGrow(g)
      if (g < 1) raf = requestAnimationFrame(f)
      else setPlay(false)
    }
    raf = requestAnimationFrame(f)
    return () => cancelAnimationFrame(raf)
    // eslint-disable-next-line
  }, [step, play])
  const rg = useMemo(() => {
    if (!d) return { min: 0.01, max: 100 }
    const cr = Math.max(0, ...d.crossings.map((x: any) => x.K), ...d.breakaway.map((x: any) => x.K))
    const max = Number((cr > 0 ? cr * 2.5 : Math.max(10, Math.abs(K) * 4)).toPrecision(1))
    return { min: 0, max: Math.max(max, 1) }
    // eslint-disable-next-line
  }, [d])
  const custom = d && p.ranges[d.param]
  const R = custom ?? rg
  const ranges = d?.ranges ?? []
  const s = at?.step
  return (
    <Frame
      module="rlocus"
      title="根轨迹"
      toolbar={
        step < 0 ? (
          <Button onClick={() => { setStep(0); setGrow(0); setPlay(true) }}>
            <Play size={14} />
            分步绘制演示
          </Button>
        ) : (
          <div className="flex min-w-0 items-center gap-1 rounded-md border border-line bg-sunken px-1">
            <IconBtn label="上一步" disabled={step <= 0} onClick={() => { setPlay(false); setStep(step - 1) }}><SkipBack size={14} /></IconBtn>
            <IconBtn label={play ? '暂停' : '播放'} onClick={() => { if (step === 6 && grow >= 1) { setStep(0); setGrow(0) } setPlay(!play) }}>{play ? <Pause size={14} /> : <Play size={14} />}</IconBtn>
            <IconBtn label="下一步" disabled={step >= 6} onClick={() => { setPlay(step === 5); if (step === 5) setGrow(0); setStep(step + 1) }}><SkipForward size={14} /></IconBtn>
            <span className="px-1 text-sm">第 {step + 1}/7 步：{STEPS[step]}</span>
            <IconBtn label="退出演示" onClick={() => { setStep(-1); setPlay(false); setGrow(1) }}><X size={14} /></IconBtn>
          </div>
        )
      }
      main={<Split dir="x" init={0.6} a={<LocusChart p={p} id="rlocus" layers={L} step={step} grow={grow} pick={step < 0 ? pick : undefined} />} b={<StepAt p={p} d={d} />} />}
      panel={
        <>
          <Section title="增益调节" right={at && <Badge tone={stTone(at.stability.state)}>{stText(at.stability.state)}</Badge>}>
            {d && (
              <>
                {d.candidates.length > 1 && (
                  <Field label="可变参数">
                    <Select value={d.param} options={d.candidates.map((x: string) => ({ v: x, t: paramText(x) }))} onChange={(param) => up({ rlocus: { param } })} />
                  </Field>
                )}
                <Slider label={paramText(d.param)} tex={paramTex(d.param)} value={K} min={R.min} max={R.max} onChange={(v) => setK(v)} onRange={(min, max) => up({ ranges: { ...p.ranges, [d.param]: { min, max } } })} />
                {d.param === 'K*' && <p className="text-xs text-ink3">传递函数中没有可变参数，K* 为附加的可调增益，K*=1 对应原系统。</p>}
                {!d.isGain && <Notice>{paramText(d.param)} 不是开环增益，已按等效开环传递函数绘制参数根轨迹。</Notice>}
                <p className="text-xs text-ink3">在根轨迹上点击任意位置，可反求该点对应的 {paramText(d.param)}。</p>
              </>
            )}
          </Section>
          <Section title="按阻尼比求增益">
            <Field label="期望阻尼比 ζ"><Num label="期望阻尼比" value={p.rlocus.zeta} min={0.01} max={0.99} placeholder="例如 0.707" width="6.5rem" allowEmpty onChange={setZeta} /></Field>
            <Field label="或期望超调量 σ%"><Num label="期望超调量" value={p.rlocus.zeta === null ? null : Number(sigmaOf(p.rlocus.zeta).toPrecision(4))} min={0.01} max={96} unit="%" placeholder="例如 5" width="6.5rem" allowEmpty onChange={(v) => setZeta(v === null ? null : Number(zetaOf(v).toPrecision(6)))} /></Field>
            {p.rlocus.zeta === null && <p className="text-xs text-ink3">填写任意一项，软件会求出等阻尼比线与根轨迹的交点及对应的增益。</p>}
            {damp.error && <Notice tone="warn">{damp.error.message}</Notice>}
            {damp.data && !damp.error && !damp.data.points.length && <Notice tone="warn">根轨迹与 ζ={fmt(damp.data.zeta, 3)} 的等阻尼比线不相交，只调 {paramText(d.param)} 达不到，需要改变零极点分布。</Notice>}
            {damp.data?.points.map((x: any, i: number) => (
              <div key={i} className="border-b border-line/60 py-1 last:border-0">
                <div className="flex items-center justify-between gap-2">
                  <span className="num text-base font-medium">{paramText(d.param)}={fmt(x.K)}</span>
                  <Button onClick={() => setK(Number(x.K.toPrecision(8)), '')}>应用</Button>
                </div>
                <div className="num text-xs text-ink3">s={fmt(x.re)}±j{fmt(x.im)}，ωn={fmt(x.wn)} rad/s</div>
                {!x.stable ? <div className="text-xs text-bad">此增益下系统不稳定，不可取。</div> : x.ratio != null && x.ratio < 5 && <div className="text-xs text-warn">{x.ratio < 1 ? '还有离虚轴更近的闭环极点，这对极点不是主导极点' : `其余极点到虚轴的距离只有这对极点的 ${fmt(x.ratio, 2)} 倍，主导性不强`}，实际超调量以仿真为准。</div>}
              </div>
            ))}
          </Section>
          <Section title="当前增益下的性能">
            {at && <div className="text-sm"><div className="text-xs text-ink3">闭环极点</div><RootList roots={at.poles} /></div>}
            {at && at.stability.state !== 'stable' ? <Notice tone="warn">{at.stability.text}，暂态指标无定义。</Notice> : s?.metrics && <MetricsTable m={s.metrics} t={s.theory} band={p.time.band} />}
          </Section>
          <Section title="根轨迹特征量">
            {d && (
              <>
                <Metric name={`稳定的 ${paramText(d.param)} 范围`} value={ranges.length ? ranges.map((r: any) => (toNum(r.hi) === Infinity ? `> ${fmt(r.lo)}` : `${fmt(r.lo)}～${fmt(r.hi)}`)).join('，') : '无'} tone={ranges.length ? 'good' : 'bad'} />
                <Metric name="分支数" value={d.branches.length} />
                {d.asymptotes.count > 0 && <Metric name="渐近线中心 σa" value={fmt(d.asymptotes.center)} />}
                {d.asymptotes.count > 0 && <Metric name="渐近线夹角" value={d.asymptotes.angles.map((a: number) => fmt(a) + '°').join('，')} />}
                {d.breakaway.filter((b: any) => b.K > 0).map((b: any, i: number) => <Metric key={i} name={b.kind} value={`${fmtC(b)}（${paramText(d.param)}=${fmt(b.K)}）`} />)}
                {d.angles.map((a: any, i: number) => <Metric key={'a' + i} name={`${a.type === 'pole' ? '出射角' : '入射角'}（${fmtC(a)}）`} value={a.angles.map((q: number) => fmt(q) + '°').join('，')} />)}
                {d.crossings.map((x: any, i: number) => <Metric key={'c' + i} name="虚轴交点" value={`${x.w ? '±j' + fmt(x.w) : '0'}（${paramText(d.param)}=${fmt(x.K)}）`} />)}
                <div className="py-1 text-sm">
                  <div className="text-xs text-ink3">实轴上的根轨迹</div>
                  <span className="num">{d.segments.map(([a, b]: any) => `[${a == null ? '−∞' : fmt(a)}, ${b == null ? '+∞' : fmt(b)}]`).join('，') || '无'}</span>
                </div>
              </>
            )}
          </Section>
          <Section title="显示图层" open={false}>
            {([['grid', '等阻尼比线与等自然频率圆'], ['asym', '渐近线'], ['marks', '分离点、出射角与虚轴交点'], ['arrows', '增益增大方向']] as const).map(([k, t]) => <Check key={k} on={L[k]} onChange={(v) => setL({ ...L, [k]: v })}>{t}</Check>)}
          </Section>
          <SystemCard exclude={d ? [d.param] : []} />
        </>
      }
    />
  )
}
export { Tex }
