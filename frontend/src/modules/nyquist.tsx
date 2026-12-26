import { useMemo, useState } from 'react'
import { ErrorBox, Frame } from '../components/Frame'
import { Plot, axis } from '../components/Plot'
import { Check, Metric, Notice, Section, Segmented, Slider } from '../components/ui'
import { useCompute } from '../lib/api'
import { fmt, fmtC } from '../lib/fmt'
import { usePalette } from '../lib/theme'
import type { Project } from '../lib/types'
import { useProject } from '../store/project'
import { StabilityRow, SystemCard } from './common'

type View = 'crit' | 'all' | 'comp'
/** 直接由开环多项式求 G(jω)H(jω)，不取最近的采样点 */
function at(d: any, w: number) {
  const val = (p: number[]) => p.reduce(([a, b], k) => [k - b * w, a * w], [0, 0])
  const [a, b] = val(d.num)
  const [e, f] = val(d.den)
  const q = e * e + f * f
  return { re: (a * e + b * f) / q, im: (b * e - a * f) / q }
}
const useNy = (p: Project) => useCompute('/nyquist', { system: p.system })

export function NyquistChart({ p, id, view = 'crit', full = true, w }: { p: Project; id: string; view?: View; full?: boolean; w?: number }) {
  const c = usePalette()
  const { data: d, error } = useNy(p)
  const [tr, layout] = useMemo(() => {
    const lay: any = { showlegend: true, shapes: [], annotations: [], xaxis: axis(c, '实部 Re'), yaxis: axis(c, '虚部 Im', { scaleanchor: 'x' }) }
    if (!d) return [[], lay]
    const mag = d.re.map((x: number, i: number) => Math.hypot(x, d.im[i]))
    // 有限部分的显示半径
    const fin = mag.filter((m: number) => Number.isFinite(m))
    const cross = d.margins.phase_cross.map((x: any) => x.mag)
    const top = Math.max(...fin)
    let R = d.arcs.length ? Math.max(2, ...cross.map((x: number) => 1.8 * x), Math.min(top, 3)) : top * 1.15
    if (view === 'crit') R = Math.min(Math.max(2, ...cross.map((x: number) => 1.6 * x)), Math.max(top * 1.15, 1.6))
    if (view === 'crit' && R > 60) R = 60
    const compress = view === 'comp'
    const Ra = compress ? 1 : R * 3 // 无穷大圆弧的绘制半径
    const f = (x: number, y: number): [number, number] => {
      if (!compress) {
        const r = Math.hypot(x, y)
        return r > Ra ? [(x / r) * Ra, (y / r) * Ra] : [x, y]
      }
      const r = Math.hypot(x, y)
      return r === 0 ? [0, 0] : [x / (1 + r), y / (1 + r)]
    }
    // 按虚轴极点把曲线断开
    const br = d.arcs.filter((a: any) => a.w > 0).map((a: any) => a.w)
    const X: (number | null)[] = []
    const Y: (number | null)[] = []
    const W: (number | null)[] = []
    d.w.forEach((q: number, i: number) => {
      if (i && br.some((b: number) => d.w[i - 1] < b && q > b)) {
        X.push(null)
        Y.push(null)
        W.push(null)
      }
      const [a, b] = f(d.re[i], d.im[i])
      X.push(a)
      Y.push(b)
      W.push(q)
    })
    const T: any[] = []
    const hov = (s: string) => `${s}ω=%{customdata:.4g} rad/s<br>Re=%{x:.4g}，Im=%{y:.4g}<extra></extra>`
    const hc = compress ? `ω=%{customdata:.4g} rad/s<extra></extra>` : null
    T.push({ x: X, y: Y, customdata: W, mode: 'lines', name: 'ω: 0⁺→+∞', line: { color: c.s[0], width: 2.6 }, hovertemplate: hc ?? hov('') })
    if (full) T.push({ x: X, y: Y.map((v) => (v === null ? null : -v)), customdata: W, mode: 'lines', name: 'ω: −∞→0⁻', line: { color: c.s[0], width: 1.6, dash: 'dash' }, hovertemplate: hc ?? hov('−') })
    d.arcs.forEach((a: any, k: number) => {
      const from = a.w === 0 && !full ? a.half_start : a.start
      const pts = Array.from({ length: 121 }, (_, i) => ((from + ((a.end - from) * i) / 120) * Math.PI) / 180)
      const put = (sg: number, sl: boolean) => T.push({ x: pts.map((t) => Ra * Math.cos(t)), y: pts.map((t) => sg * Ra * Math.sin(t)), mode: 'lines', name: '无穷大圆弧', legendgroup: 'arc', showlegend: sl, line: { color: c.s[1], width: 2, dash: 'dot' }, hovertemplate: `s=${a.w ? 'j' + fmt(a.w) : '0'} 处 ${a.mult} 重极点对应的无穷大圆弧<extra></extra>`, meta: 'aux' })
      put(1, k === 0)
      if (a.w > 0 && full) put(-1, false)
    })
    // 方向箭头
    const cum = [0]
    const vis = (i: number) => X[i] !== null && Math.hypot(X[i]!, Y[i]!) < (compress ? 1 : R * 1.2)
    for (let i = 1; i < X.length; i++) cum.push(cum[i - 1] + (vis(i) && vis(i - 1) ? Math.hypot(X[i]! - X[i - 1]!, Y[i]! - Y[i - 1]!) : 0))
    const S = compress ? 1 : R
    for (const q of [0.35, 0.75]) {
      const i = cum.findIndex((v) => v >= q * cum.at(-1)!)
      let j = i
      while (j > 0 && cum[i] - cum[j] < 0.05 * S) j-- // 尾段只有几个像素时 Plotly 不绘制箭头
      if (i > 0 && j < i && X[j] !== null && X[i] !== null) {
        lay.annotations.push({ x: X[i], y: Y[i], ax: X[j], ay: Y[j], xref: 'x', yref: 'y', axref: 'x', ayref: 'y', text: '', showarrow: true, arrowhead: 2, arrowsize: 1.4, arrowwidth: 2, arrowcolor: c.s[0] })
        if (full) lay.annotations.push({ x: X[j], y: -Y[j]!, ax: X[i], ay: -Y[i]!, xref: 'x', yref: 'y', axref: 'x', ayref: 'y', text: '', showarrow: true, arrowhead: 2, arrowsize: 1.4, arrowwidth: 1.6, arrowcolor: c.s[0] })
      }
    }
    // 单位圆与临界点
    const th = Array.from({ length: 121 }, (_, i) => (i * Math.PI) / 60)
    const u = compress ? 0.5 : 1
    T.push({ x: th.map((t) => u * Math.cos(t)), y: th.map((t) => u * Math.sin(t)), mode: 'lines', name: '单位圆', line: { color: c.muted, width: 1, dash: 'dot' }, hoverinfo: 'skip', meta: 'aux' })
    T.push({ x: [-u], y: [0], mode: 'markers', name: '临界点 (−1, j0)', marker: { symbol: 'cross-thin', size: 14, line: { width: 3, color: c.bad } }, hovertemplate: '临界点 (−1, j0)<extra></extra>' })
    d.margins.phase_cross.forEach((x: any) => {
      const [a, b] = f(-x.mag, 0)
      T.push({ x: [a], y: [b], mode: 'markers', showlegend: false, name: '负实轴交点', marker: { size: 8, color: c.bg, line: { width: 2, color: c.warn } }, hovertemplate: `ωx=${fmt(x.w)} rad/s<br>交点 −${fmt(x.mag)}<extra></extra>` })
      if (Math.abs(a) < S) lay.annotations.push({ x: a, y: b, ax: 14, ay: -30, text: `−${fmt(x.mag)}（ω=${fmt(x.w)}）`, showarrow: true, arrowhead: 0, arrowwidth: 1, arrowcolor: c.muted, font: { size: 11, color: c.ink2 }, bgcolor: c.bg })
    })
    if (w) {
      const g = at(d, w)
      const [a, b] = f(g.re, g.im)
      T.push({ x: [0, a], y: [0, b], mode: 'lines+markers', name: `ω=${fmt(w)}`, line: { color: c.s[7], width: 2 }, marker: { size: [0, 9], color: c.s[7] }, hovertemplate: `G(jω)=${fmtC(g)}<extra></extra>` })
    }
    const lim = compress ? 1.12 : R
    let rx = [-lim, lim]
    if (view === 'all') {
      const xs = X.filter((v): v is number => v !== null && Math.abs(v) <= Ra)
      const m = d.arcs.length ? Ra * 1.1 : Math.max(1.3, ...xs.map(Math.abs)) * 1.1
      rx = [-m, m]
    }
    lay.xaxis = axis(c, compress ? '实部方向（径向按 r/(1+r) 压缩）' : '实部 Re', { range: rx, constrain: 'domain', showticklabels: !compress })
    lay.yaxis = axis(c, compress ? '虚部方向' : '虚部 Im', { range: rx, scaleanchor: 'x', showticklabels: !compress })
    return [T, lay]
  }, [d, c, view, full, w])
  return (
    <div className="relative h-full">
      <ErrorBox error={error} />
      <Plot id={id} title="奈奎斯特图" data={tr} layout={layout} rev={view + JSON.stringify(p.system.expr)} />
    </div>
  )
}

export default function NyquistModule() {
  const p = useProject((s) => s.p)
  const { data: d } = useNy(p)
  const [view, setView] = useState<View>('crit')
  const [full, setFull] = useState(true)
  const [lw, setLw] = useState<number | null>(null)
  const lo = d ? Math.log10(d.w[0]) : -2
  const hi = d ? Math.log10(d.w.at(-1)) : 2
  const w = lw ?? Number((d?.margins.wc ?? d?.margins.wg ?? 1).toPrecision(4))
  const g = d ? at(d, w) : { re: 0, im: 0 }
  return (
    <Frame
      module="nyquist"
      title="奈奎斯特图"
      toolbar={<Segmented label="显示范围" value={view} onChange={setView} options={[{ v: 'crit', t: '临界点附近' }, { v: 'all', t: '完整范围' }, { v: 'comp', t: '压缩全貌' }]} />}
      main={<NyquistChart p={p} id="nyquist" view={view} full={full} w={w} />}
      panel={
        <>
          <SystemCard />
          <Section title="奈奎斯特判据">
            {d && (
              <>
                <StabilityRow s={d.stability} />
                <Metric name="开环右半平面极点 P" value={d.P} />
                <Metric name="逆时针包围圈数 R" value={d.R ?? '无定义'} note="由完整奈氏曲线的辐角累计得到" />
                <Metric name="穿越次数 N=R/2" value={d.N == null ? '无定义' : fmt(d.N)} />
                <Metric name="闭环右半平面极点 Z=P−R" value={d.Z_nyq ?? '无定义'} tone={d.Z_nyq === 0 ? 'good' : 'bad'} />
                <Metric name="校核：由特征根得 Z" value={d.Z} />
                {d.on_critical && <Notice tone="warn">曲线恰好穿过 (−1, j0)，系统处于临界状态，包围圈数没有定义。</Notice>}
                {d.arcs.length > 0 && <Notice>虚轴上有开环极点（{d.jw.map((x: any) => `s=${x.w ? '±j' + fmt(x.w) : '0'}，${x.mult} 重`).join('；')}），奈氏围线从右侧绕过，对应补画无穷大圆弧。</Notice>}
                {d.hidden && <Notice tone="warn">开环存在零极点对消，曲线不反映被对消的模态。</Notice>}
                {view === 'comp' && <Notice>压缩图把半径 r 映射为 r/(1+r)，无穷远落在单位圆上，包围关系保持不变。</Notice>}
              </>
            )}
          </Section>
          <Section title="频率游标">
            {d && (
              <>
                <Slider label="ω" tex="\omega" unit="rad/s" log min={10 ** lo} max={10 ** hi} value={w} onChange={(v) => setLw(v)} />
                <Metric name="G(jω)H(jω)" value={fmtC(g)} />
                <Metric name="幅值" value={fmt(Math.hypot(g.re, g.im))} />
                <Metric name="相角" value={fmt((Math.atan2(g.im, g.re) * 180) / Math.PI)} unit="°" />
              </>
            )}
            <Check on={full} onChange={setFull}>显示 ω 为负的镜像曲线</Check>
          </Section>
          <Section title="稳定裕度">
            {d && (
              <>
                <Metric name="相位裕度 γ" value={fmt(d.margins.pm)} unit="°" />
                <Metric name="幅值裕度 h" value={d.margins.gm == null ? '∞' : fmt(d.margins.gm)} />
                <Metric name="截止频率 ωc" value={fmt(d.margins.wc)} unit="rad/s" />
                <Metric name="相位交叉频率 ωx" value={fmt(d.margins.wg)} unit="rad/s" />
              </>
            )}
          </Section>
        </>
      }
    />
  )
}
