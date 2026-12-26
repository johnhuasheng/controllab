import { Pause, Play, SkipBack, SkipForward, X } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { ErrorBox, Frame } from '../components/Frame'
import { Plot, axis } from '../components/Plot'
import { Tex } from '../components/Tex'
import { Button, Check, Field, IconBtn, Metric, Notice, Num, Section, Segmented } from '../components/ui'
import { useCompute } from '../lib/api'
import { fmt, paramText } from '../lib/fmt'
import { useMobile, usePalette } from '../lib/theme'
import type { Project } from '../lib/types'
import { useProject } from '../store/project'
import { StabilityRow, SystemCard } from './common'

interface Opt {
  exact: boolean
  asym: boolean
  slopes: boolean
  marks: boolean
  factors: number[]
}
const DEF: Opt = { exact: true, asym: true, slopes: true, marks: true, factors: [] }
export const useBode = (p: Project) => useCompute('/bode', { system: p.system, target: p.bode.target })

/** 只调开环增益以达到期望相位裕度 */
const useGain = (p: Project) => {
  const pm = p.bode.pm
  const on = pm !== null && p.bode.target === 'open'
  const r = useCompute('/bode/gain', { system: p.system, pm }, on)
  return on ? r : { data: null, error: null }
}

export function BodeChart({ p, id, opt = DEF, step = -1 }: { p: Project; id: string; opt?: Opt; step?: number }) {
  const c = usePalette()
  const narrow = useMobile()
  const { data: d, error } = useBode(p)
  const want = useGain(p).data?.solutions[0]
  const [tr, layout] = useMemo(() => {
    const xa = (t: string, e: any = {}) => axis(c, t, { type: 'log', dtick: 1, minor: { ticks: '', showgrid: true, gridcolor: c.grid, griddash: 'dot', dtick: 'D1' }, zeroline: false, ...e })
    const lay: any = {
      showlegend: true, hovermode: 'x', margin: { l: 62, r: 20, t: 34, b: 44 },
      xaxis: xa('', { anchor: 'y', showticklabels: false, matches: 'x2' }), xaxis2: xa('角频率 ω (rad/s)', { anchor: 'y2' }),
      yaxis: axis(c, '幅值 L(ω) (dB)', { domain: [0.46, 1] }), yaxis2: axis(c, '相角 φ(ω) (°)', { domain: [0, 0.42] }), shapes: [], annotations: [],
    }
    if (!d) return [[], lay]
    const T: any[] = []
    const line = (y: any, name: string, color: string, o: any = {}, phase = false) => ({
      x: d.w, y, name, mode: 'lines', line: { color, width: o.width ?? 2, dash: o.dash }, xaxis: phase ? 'x2' : 'x', yaxis: phase ? 'y2' : 'y', legendgroup: name, showlegend: !phase,
      hovertemplate: `${name}：%{y:.4g}${phase ? '°' : ' dB'}<extra></extra>`, opacity: o.opacity ?? 1,
    })
    const n = d.factors.length
    const teach = step >= 0
    const K = teach ? Math.min(step + 1, n) : n
    const sum = (k: string) => d.w.map((_: number, i: number) => d.factors.slice(0, K).reduce((a: number, f: any) => a + (f[k][i] ?? 0), 0))
    if (teach) {
      d.factors.slice(0, K).forEach((f: any, i: number) => {
        const nm = `${i + 1}. ${f.name}`
        const o = { width: i === K - 1 ? 2.2 : 1.3, dash: 'dot', opacity: i === K - 1 ? 1 : 0.6 }
        T.push(line(f.magA, nm, c.s[(i % 7) + 1], o), line(f.phase, nm, c.s[(i % 7) + 1], o, true))
      })
      T.push(line(sum('magA'), `前 ${K} 个环节叠加（渐近线）`, c.muted, { dash: 'dash', width: 1.8 }))
      T.push(line(sum('mag'), `前 ${K} 个环节叠加`, c.s[0], { width: 3 }), line(sum('phase'), `前 ${K} 个环节叠加`, c.s[0], { width: 3 }, true))
    } else {
      d.factors.forEach((f: any, i: number) => {
        if (!opt.factors.includes(i)) return
        const nm = `${i + 1}. ${f.name}`
        T.push(line(f.mag, nm, c.s[(i % 7) + 1], { width: 1.6, dash: 'dot' }), line(f.phase, nm, c.s[(i % 7) + 1], { width: 1.6, dash: 'dot' }, true))
      })
      if (opt.asym) T.push(line(d.magA, '渐近线', c.muted, { width: 1.8, dash: 'dash' }), line(d.phaseA, '渐近线', c.muted, { width: 1.5, dash: 'dash' }, true))
      if (opt.exact) T.push(line(d.mag, '精确曲线', c.s[0], { width: 2.6 }), line(d.phase, '精确曲线', c.s[0], { width: 2.6 }, true))
    }
    const lg = Math.log10
    if (opt.slopes && !teach) {
      d.segments.forEach((s: any, i: number) => {
        if (lg(s.w1 / s.w0) < 0.12) return
        const xm = (lg(s.w0) + lg(s.w1)) / 2
        lay.annotations.push({ x: xm, y: (s.y0 + s.y1) / 2, xref: 'x', yref: 'y', text: `${s.slope > 0 ? '+' : ''}${s.slope} dB/dec`.replace('-', '−'), showarrow: false, xshift: narrow ? -32 : 34, yshift: narrow ? -14 : 12, font: { size: 11, color: c.ink2 }, bgcolor: c.bg })
        if (i > 0) {
          lay.shapes.push({ type: 'line', xref: 'x', yref: 'y domain', x0: s.w0, x1: s.w0, y0: 0, y1: 1, line: { color: c.zero, width: 1, dash: 'dot' } })
          lay.annotations.push({ x: lg(s.w0), y: 0, xref: 'x', yref: 'y domain', yanchor: 'bottom', xanchor: 'left', xshift: 2, text: fmt(s.w0, 3), showarrow: false, font: { size: 11, color: c.muted } })
        }
      })
    }
    if (opt.marks && !teach && p.bode.target === 'open') {
      const m = d.margins
      lay.shapes.push({ type: 'line', xref: 'paper', x0: 0, x1: 1, yref: 'y2', y0: -180, y1: -180, line: { color: c.bad, width: 1, dash: 'dash' } })
      if (m.wc != null) {
        const g = m.gain_cross.find((q: any) => q.w === m.wc)
        const k = Math.round((g.phase - m.pm) / 1) // -180 或其等价角
        lay.shapes.push({ type: 'line', xref: 'x', yref: 'paper', x0: m.wc, x1: m.wc, y0: 0, y1: 1, line: { color: c.good, width: 1, dash: 'dot' } }, { type: 'line', xref: 'x2', yref: 'y2', x0: m.wc, x1: m.wc, y0: k, y1: g.phase, line: { color: c.good, width: 4 } })
        lay.annotations.push({ x: lg(m.wc), y: g.phase, xref: 'x2', yref: 'y2', xanchor: 'left', xshift: 8, text: `γ=${fmt(m.pm)}°`, showarrow: false, font: { size: 12, color: c.good }, bgcolor: c.bg }, { x: lg(m.wc), y: 1, xref: 'x', yref: 'y domain', yanchor: 'top', xanchor: 'left', xshift: 4, text: `ωc=${fmt(m.wc)}`, showarrow: false, font: { size: 12, color: c.good }, bgcolor: c.bg })
      }
      if (m.wg != null) {
        lay.shapes.push({ type: 'line', xref: 'x', yref: 'paper', x0: m.wg, x1: m.wg, y0: 0, y1: 1, line: { color: c.warn, width: 1, dash: 'dot' } }, { type: 'line', xref: 'x', yref: 'y', x0: m.wg, x1: m.wg, y0: 0, y1: -m.gm_db, line: { color: c.warn, width: 4 } })
        lay.annotations.push({ x: lg(m.wg), y: -m.gm_db, xref: 'x', yref: 'y', xanchor: 'left', yanchor: 'top', xshift: 8, text: `h=${fmt(m.gm_db)} dB`, showarrow: false, font: { size: 12, color: c.warn }, bgcolor: c.bg }, { x: lg(m.wg), y: 0, xref: 'x2', yref: 'y2 domain', yanchor: 'bottom', xanchor: 'left', xshift: 4, text: `ωx=${fmt(m.wg)}`, showarrow: false, font: { size: 12, color: c.warn }, bgcolor: c.bg })
      }
    }
    if (want && !teach && p.bode.target === 'open' && Math.abs(want.db) > 0.01) {
      // 图解：在新的截止频率处把幅频曲线平移到 0 dB
      const x = lg(want.wc)
      lay.annotations.push(
        { x, y: 0, ax: x, ay: -want.db, xref: 'x', yref: 'y', axref: 'x', ayref: 'y', showarrow: true, arrowhead: 2, arrowsize: 1.2, arrowwidth: 2.4, arrowcolor: c.s[6], text: '' },
        { x, y: -want.db / 2, xref: 'x', yref: 'y', ...(x - lg(d.range[0]) > 0.55 * lg(d.range[1] / d.range[0]) ? { xanchor: 'right', xshift: -8 } : { xanchor: 'left', xshift: 8 }), text: `γ=${fmt(p.bode.pm)}° 需${want.db > 0 ? '上移' : '下移'} ${fmt(Math.abs(want.db))} dB`, showarrow: false, font: { size: 12, color: c.s[6] }, bgcolor: c.bg },
      )
      lay.shapes.push({ type: 'line', xref: 'x', yref: 'paper', x0: want.wc, x1: want.wc, y0: 0, y1: 1, line: { color: c.s[6], width: 1, dash: 'dashdot' } })
    }
    lay.xaxis.range = lay.xaxis2.range = [lg(d.range[0]), lg(d.range[1])]
    return [T, lay]
  }, [d, c, opt, step, narrow, p.bode.target, p.bode.pm, want])
  return (
    <div className="relative h-full">
      <ErrorBox error={error} />
      <Plot id={id} title={p.bode.target === 'open' ? '开环伯德图' : '闭环伯德图'} data={tr} layout={layout} rev={(d?.form ?? '') + p.bode.target} />
    </div>
  )
}

export default function BodeModule() {
  const p = useProject((s) => s.p)
  const up = useProject((s) => s.up)
  const { data: d } = useBode(p)
  const c = usePalette()
  const [o, setO] = useState<Opt>(DEF)
  const [step, setStep] = useState(-1)
  const [play, setPlay] = useState(false)
  const n = d?.factors.length ?? 0
  useEffect(() => {
    if (!play || step < 0) return
    if (step >= n - 1) return setPlay(false)
    const t = setTimeout(() => setStep(step + 1), 1800)
    return () => clearTimeout(t)
  }, [play, step, n])
  const m = d?.margins
  const res = d?.resonance
  const gain = useGain(p)
  const g = gain.data
  const best = g?.solutions[0]
  const canWrap = p.system.mode === 'expr' && !/K/.test(p.system.expr + p.system.h)
  const applyGain = () => {
    if (g.param) up({ system: { params: { ...p.system.params, [g.param]: Number((g.value * best.mult).toPrecision(8)) } } })
    else up({ system: { expr: `K*(${p.system.expr.replace(/^.*=/, '')})`, params: { ...p.system.params, K: Number(best.mult.toPrecision(8)) } } })
  }
  return (
    <Frame
      module="bode"
      title="伯德图"
      toolbar={
        <>
          <Segmented label="对象" value={p.bode.target} onChange={(target) => up({ bode: { target } })} options={[{ v: 'open', t: '开环 GH' }, { v: 'closed', t: '闭环 Φ' }]} />
          {step < 0 ? (
            <Button onClick={() => { setStep(0); setPlay(true) }} disabled={!d}>
              <Play size={14} />
              分步叠加绘图
            </Button>
          ) : (
            <div className="flex items-center gap-1 rounded-md border border-line bg-sunken px-1">
              <IconBtn label="上一步" disabled={step === 0} onClick={() => { setPlay(false); setStep(step - 1) }}><SkipBack size={14} /></IconBtn>
              <IconBtn label={play ? '暂停' : '播放'} onClick={() => { if (step >= n - 1) setStep(0); setPlay(!play) }}>{play ? <Pause size={14} /> : <Play size={14} />}</IconBtn>
              <IconBtn label="下一步" disabled={step >= n - 1} onClick={() => { setPlay(false); setStep(step + 1) }}><SkipForward size={14} /></IconBtn>
              <span className="px-1 text-sm">第 {step + 1}/{n} 步：叠加{d?.factors[step]?.name}</span>
              <IconBtn label="退出分步" onClick={() => { setStep(-1); setPlay(false) }}><X size={14} /></IconBtn>
            </div>
          )}
        </>
      }
      main={<BodeChart p={p} id="bode" opt={o} step={step} />}
      panel={
        <>
          <SystemCard />
          <Section title="稳定裕度">
            {m && p.bode.target === 'open' && (
              <>
                <StabilityRow s={d.stability} />
                <Metric name="截止（穿越）频率 ωc" value={m.wc == null ? '不存在' : fmt(m.wc)} unit={m.wc == null ? undefined : 'rad/s'} />
                <Metric name="渐近线估算 ωc′" value={fmt(d.asymWc)} unit="rad/s" />
                <Metric name="相位裕度 γ" value={m.pm == null ? '不存在' : fmt(m.pm)} unit={m.pm == null ? undefined : '°'} tone={d.minPhase && m.pm != null ? (m.pm > 0 ? 'good' : 'bad') : undefined} />
                <Metric name="相位交叉频率 ωx" value={m.wg == null ? '不存在' : fmt(m.wg)} unit={m.wg == null ? undefined : 'rad/s'} />
                <Metric name="幅值裕度 h" value={m.gm == null ? '∞' : `${fmt(m.gm)}（${fmt(m.gm_db)} dB）`} tone={d.minPhase && m.gm != null ? (m.gm > 1 ? 'good' : 'bad') : undefined} />
                {m.gain_cross.length > 1 && <Notice>幅频特性多次穿越 0 dB（ω={m.gain_cross.map((g: any) => fmt(g.w)).join('、')}），表中为裕度最小的一处。</Notice>}
                {!d.minPhase && <Notice tone="warn">开环为非最小相位系统，裕度的正负不能直接判定稳定性，上方结论由闭环极点得到。</Notice>}
              </>
            )}
            {p.bode.target === 'closed' && <p className="text-sm text-ink3">裕度由开环特性定义，请切换到“开环 GH”查看。</p>}
          </Section>
          {p.bode.target === 'open' && (
            <Section title="按相位裕度求增益">
              <Field label="期望相位裕度 γ"><Num label="期望相位裕度" value={p.bode.pm} min={1} max={179} unit="°" placeholder="例如 45" width="6.5rem" allowEmpty onChange={(pm) => up({ bode: { pm } })} /></Field>
              {p.bode.pm === null && <p className="text-xs text-ink3">只调节开环增益时，相频特性不变，幅频特性整体上下平移。填写后会求出所需的增益。</p>}
              {gain.error && <Notice tone="warn">{gain.error.message}</Notice>}
              {g && !gain.error && !best && <Notice tone="warn">任何增益都达不到 {fmt(p.bode.pm)}°，需要加入校正装置，可到“串联校正”中设计。</Notice>}
              {best && (
                <>
                  <Metric name="开环增益变为原来的" value={`${fmt(best.mult)} 倍`} note={`即 ${fmt(best.db)} dB`} />
                  {g.param && <Metric name={`对应的 ${paramText(g.param)}`} value={fmt(g.value * best.mult)} />}
                  <Metric name="新的截止频率 ωc" value={fmt(best.wc)} unit="rad/s" />
                  <Metric name="此时幅值裕度" value={best.gm_db == null ? '∞' : fmt(best.gm_db)} unit={best.gm_db == null ? undefined : 'dB'} />
                  {!best.stable ? <Notice tone="bad">该增益下闭环系统不稳定，不可取。</Notice> : !best.exact && <Notice tone="warn">幅频特性多次穿越 0 dB，最小裕度出现在另一处。</Notice>}
                  {best.stable && (g.param || canWrap) && <Button onClick={applyGain} disabled={Math.abs(best.mult - 1) < 1e-6}>{Math.abs(best.mult - 1) < 1e-6 ? '当前增益已满足' : g.param ? `应用 ${paramText(g.param)}=${fmt(g.value * best.mult)}` : `乘以可调增益 K=${fmt(best.mult)}`}</Button>}
                </>
              )}
            </Section>
          )}
          {res?.dc != null && (
            <Section title="闭环频域指标">
              <Metric name="零频值 M(0)" value={fmt(res.dc)} />
              <Metric name="谐振峰值 Mr" value={res.Mr == null ? '无谐振' : fmt(res.Mr)} />
              <Metric name="谐振频率 ωr" value={res.wr == null ? '无谐振' : fmt(res.wr)} unit={res.wr == null ? undefined : 'rad/s'} />
              <Metric name="带宽 ωb（−3 dB）" value={fmt(res.wb)} unit="rad/s" />
            </Section>
          )}
          <Section title="典型环节" right={n > 0 && <Button kind="ghost" onClick={() => setO({ ...o, factors: o.factors.length === n ? [] : Array.from({ length: n }, (_, i) => i) })}>{o.factors.length === n ? '全部隐藏' : '全部显示'}</Button>}>
            {d && <Tex block tex={`${p.bode.target === 'open' ? 'G(s)H(s)' : '\\Phi(s)'}=${d.form}`} className="pb-1" />}
            {d?.factors.map((f: any, i: number) => (
              <Check key={i} color={c.s[(i % 7) + 1]} on={o.factors.includes(i)} onChange={(v) => setO({ ...o, factors: v ? [...o.factors, i] : o.factors.filter((x) => x !== i) })}>
                <span className="flex flex-wrap items-center gap-x-2">
                  {f.name}
                  <Tex tex={f.latex} />
                  {f.wc && <span className="num text-xs text-ink3">转折 {fmt(f.wc)} rad/s</span>}
                </span>
              </Check>
            ))}
          </Section>
          <Section title="显示图层" open={false}>
            <Check on={o.exact} onChange={(exact) => setO({ ...o, exact })}>精确曲线</Check>
            <Check on={o.asym} onChange={(asym) => setO({ ...o, asym })}>渐近线</Check>
            <Check on={o.slopes} onChange={(slopes) => setO({ ...o, slopes })}>各频段斜率与转折频率</Check>
            <Check on={o.marks} onChange={(marks) => setO({ ...o, marks })}>稳定裕度标注</Check>
          </Section>
        </>
      }
    />
  )
}
