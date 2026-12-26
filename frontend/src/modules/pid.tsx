import { Copy, Plus, Trash2, Wand2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { ErrorBox, Frame } from '../components/Frame'
import { Plot, axis } from '../components/Plot'
import { Split } from '../components/Split'
import { Tex } from '../components/Tex'
import { Button, Check, Field, IconBtn, Metric, Notice, Num, Section, Segmented, Select, Slider, Switch } from '../components/ui'
import { api, useCompute } from '../lib/api'
import { fmt } from '../lib/fmt'
import { usePalette } from '../lib/theme'
import type { PidC, PidOpt, Project } from '../lib/types'
import { useProject } from '../store/project'
import { toast } from '../store/ui'
import { RootList, StabilityRow, SystemCard } from './common'

export const usePid = (p: Project) => useCompute('/pid/simulate', { system: p.system, runs: [{ name: '当前参数', c: p.pid.c }, ...p.pid.schemes.filter((s) => s.visible).map((s) => ({ name: s.name, c: s.c }))], options: p.pid.opt })

export function PidChart({ p, id }: { p: Project; id: string }) {
  const c = usePalette()
  const { data: d, error } = usePid(p)
  const o = p.pid.opt
  const [tr, lay] = useMemo(() => {
    const ax = (t: string, dom: [number, number], e: any = {}) => axis(c, t, { domain: dom, ...e })
    const L: any = {
      showlegend: true, hovermode: 'x', margin: { l: 62, r: 18, t: 32, b: 44 }, shapes: [], annotations: [],
      xaxis: axis(c, '时间 t (s)', { mirror: 'all', anchor: 'y3', range: d ? [0, d.T] : undefined }),
      yaxis: ax('输出 y', [0.46, 1]), yaxis2: ax('误差 e', [0.24, 0.42]), yaxis3: ax('控制量 u', [0, 0.19]),
    }
    if (!d) return [[], L]
    const T: any[] = [{ x: d.runs[0].t, y: d.runs[0].r, name: '设定值 r', mode: 'lines', line: { color: c.muted, width: 1.6, dash: 'dash' }, hovertemplate: 'r=%{y:.4g}<extra></extra>' }]
    d.runs.forEach((r: any, i: number) => {
      const col = c.s[i % c.s.length]
      const w = i === 0 ? 2.6 : 1.8
      const mk = (k: string, ya: string, l: string) => T.push({ x: r.t, y: r[k], yaxis: ya, name: r.name, legendgroup: r.name + i, showlegend: k === 'y', mode: 'lines', line: { color: col, width: w }, hovertemplate: `${r.name} ${l}=%{y:.4g}<extra></extra>` })
      mk('y', 'y', 'y')
      mk('e', 'y2', 'e')
      if (o.saturation_on) T.push({ x: r.t, y: r.v, yaxis: 'y3', name: `${r.name} 限幅前`, showlegend: false, mode: 'lines', line: { color: col, width: 1, dash: 'dot' }, opacity: 0.7, hovertemplate: `${r.name} 限幅前 v=%{y:.4g}<extra></extra>` })
      mk('u', 'y3', 'u')
    })
    if (o.saturation_on) for (const q of [o.umax, o.umin]) L.shapes.push({ type: 'line', xref: 'paper', x0: 0, x1: 1, yref: 'y3', y0: q, y1: q, line: { color: c.bad, width: 1, dash: 'dash' } })
    if (o.saturation_on) {
      const v = d.runs.flatMap((r: any) => r.u).filter((x: any) => x != null)
      const lo = Math.min(...v)
      const hi = Math.max(...v)
      const pad = (hi - lo || 1) * 0.25
      L.yaxis3.range = [lo - pad, hi + pad]
    }
    if (o.disturbance_on) {
      L.shapes.push({ type: 'line', xref: 'x', yref: 'paper', x0: o.disturbance_time, x1: o.disturbance_time, y0: 0, y1: 1, line: { color: c.warn, width: 1, dash: 'dot' } })
      L.annotations.push({ x: o.disturbance_time, y: 0.46, xref: 'x', yref: 'paper', yanchor: 'bottom', xanchor: 'left', xshift: 4, text: '加入扰动', showarrow: false, font: { size: 11, color: c.warn } })
    }
    if (o.reference === 'step') {
      L.shapes.push({ type: 'rect', xref: 'paper', x0: 0, x1: 1, yref: 'y', y0: o.setpoint * (1 - o.band), y1: o.setpoint * (1 + o.band), fillcolor: c.dark ? 'rgba(90,190,130,.12)' : 'rgba(20,120,70,.08)', line: { width: 0 }, layer: 'below' })
      const m = d.runs[0].metrics
      if (m.peak != null && d.runs[0].stability.state !== 'unstable') {
        T.push({ x: [m.peak_time], y: [m.peak], mode: 'markers', showlegend: false, name: '峰值', marker: { size: 9, color: c.bg, line: { width: 2, color: c.s[0] } }, hovertemplate: `峰值 ${fmt(m.peak)}，t=${fmt(m.peak_time)} s<extra></extra>` })
        L.annotations.push({ x: m.peak_time, y: m.peak, xref: 'x', yref: 'y', text: `σ=${fmt(m.overshoot, 3)}%`, showarrow: false, yshift: 14, xshift: 24, font: { size: 11, color: c.ink2 }, bgcolor: c.bg })
      }
      if (m.settling && m.settling <= d.T) {
        L.shapes.push({ type: 'line', xref: 'x', yref: 'y', x0: m.settling, x1: m.settling, y0: 0, y1: o.setpoint * (1 + o.band), line: { color: c.good, width: 1.5, dash: 'dot' } })
        L.annotations.push({ x: m.settling, y: 0, xref: 'x', yref: 'y', yanchor: 'bottom', xanchor: m.settling > 0.85 * d.T ? 'right' : 'left', xshift: m.settling > 0.85 * d.T ? -4 : 4, text: `ts=${fmt(m.settling)} s`, showarrow: false, font: { size: 12, color: c.good } })
      }
    }
    return [T, L]
  }, [d, c, o])
  return (
    <div className="relative h-full">
      <ErrorBox error={error} />
      <Plot id={id} title="PID 控制响应" data={tr} layout={lay} rev={`${o.reference}${o.duration}${JSON.stringify(p.system.expr)}`} />
    </div>
  )
}

type Tune = Project['pid']['tune']
const isCurve = (t: Tune) => t === 'rc' || t === 'cc'

/** 响应曲线法图解：对象开环阶跃响应、拐点切线（或渐近线）与等效滞后 */
export function ReactionChart({ p, id }: { p: Project; id: string }) {
  const c = usePalette()
  const { data: d, error } = useCompute('/pid/tune', { system: p.system, method: p.pid.tune }, isCurve(p.pid.tune))
  const [tr, lay] = useMemo(() => {
    const q = d?.curve
    const L: any = { showlegend: true, margin: { l: 62, r: 18, t: 32, b: 44 }, xaxis: axis(c, '时间 t (s)', q ? { range: [0, q.end] } : {}), yaxis: axis(c, '对象开环输出'), shapes: [], annotations: [] }
    if (!q) return [[], L]
    const top = q.integrating ? q.R * (q.end - q.L) : q.K
    const x1 = q.integrating ? q.end : q.L + q.T
    const T: any[] = [
      { x: q.t, y: q.y, mode: 'lines', name: '开环单位阶跃响应', line: { color: c.s[0], width: 2.4 }, hovertemplate: 't=%{x:.4g} s<br>y=%{y:.4g}<extra></extra>' },
      { x: [q.L, x1], y: [0, top], mode: 'lines', name: q.integrating ? '渐近线' : '拐点切线', line: { color: c.s[1], width: 1.8, dash: 'dash' }, hoverinfo: 'skip' },
    ]
    if (q.ti != null) T.push({ x: [q.ti], y: [q.yi], mode: 'markers', name: '拐点', marker: { size: 9, color: c.s[1], line: { width: 1.5, color: c.bg } }, hovertemplate: 't=%{x:.4g} s<br>y=%{y:.4g}<extra>拐点</extra>' })
    if (!q.integrating) {
      L.shapes.push({ type: 'line', xref: 'paper', x0: 0, x1: 1, y0: q.K, y1: q.K, line: { color: c.muted, width: 1, dash: 'dot' } }, { type: 'line', x0: x1, x1, y0: 0, y1: q.K, line: { color: c.muted, width: 1, dash: 'dot' } })
      L.annotations.push({ x: 0.995, xref: 'paper', y: q.K, xanchor: 'right', yanchor: 'top', text: `K=${fmt(q.K)}`, showarrow: false, font: { size: 12, color: c.ink2 } }, { x: x1, y: q.K * 0.4, xanchor: 'left', yanchor: 'middle', xshift: 4, text: `L+T=${fmt(x1)} s`, showarrow: false, font: { size: 12, color: c.ink2 } })
    }
    L.annotations.push({ x: q.L, y: 0, xanchor: 'left', yanchor: 'bottom', xshift: 30, text: `L=${fmt(q.L)} s`, showarrow: false, font: { size: 12, color: c.ink2 } })
    return [T, L]
  }, [d, c])
  return (
    <div className="relative h-full">
      <ErrorBox error={error} />
      <Plot id={id} title="响应曲线法图解" data={tr as any[]} layout={lay} rev={d?.curve.end} />
    </div>
  )
}

export const PidFigure = ({ p, id }: { p: Project; id: string }) => (isCurve(p.pid.tune) ? <Split dir="y" stack={190} init={0.62} a={<PidChart p={p} id={id} />} b={<ReactionChart p={p} id={id + '-rc'} />} /> : <PidChart p={p} id={id} />)

const FORM = { P: 'K_p', PI: 'K_p+\\dfrac{K_i}{s}', PD: 'K_p+K_d\\dfrac{Ns}{s+N}', PID: 'K_p+\\dfrac{K_i}{s}+K_d\\dfrac{Ns}{s+N}' }
type Kind = keyof typeof FORM
const strip = (t: Kind, c: PidC): PidC => ({ ...c, ki: t.includes('I') ? c.ki : 0, kd: t.includes('D') ? c.kd : 0 })
const upper = (v: number) => Math.max(1, Number((Math.abs(v) * 3 || 10).toPrecision(1)))

export default function PidModule() {
  const p = useProject((s) => s.p)
  const up = useProject((s) => s.up)
  const { data: d } = usePid(p)
  const c = usePalette()
  const { type, c: k, opt: o, schemes } = p.pid
  const [busy, setBusy] = useState('')
  const [tuned, setTuned] = useState('')
  const [tunedBad, setTunedBad] = useState(false)
  const set = (patch: Partial<PidC>, key?: string) => up({ pid: { c: patch } }, key)
  const so = (patch: Partial<PidOpt>, key?: string) => up({ pid: { opt: patch } }, key)
  const setType = (t: Kind) => {
    const q = strip(t, k)
    if (t.includes('I') && !q.ki) q.ki = Number((k.kp || 1).toPrecision(2))
    if (t.includes('D') && !q.kd) q.kd = Number(((k.kp || 1) / 20).toPrecision(2))
    up({ pid: { type: t, c: q } })
  }
  const tune = async (method: Exclude<Tune, ''>) => {
    setBusy(method)
    try {
      const r = await api('/pid/tune', { system: p.system, method, kind: type, c: k, options: o })
      const q = r[type]
      if (!q) throw new Error(`该方法没有给出 ${type} 控制器的公式，请改选 P、PI 或 PID`)
      const rd = (x: number) => Number((x || 0).toPrecision(4))
      up({ pid: { tune: method, c: { kp: rd(q.kp), ki: rd(q.ki), kd: rd(q.kd) } } })
      setTunedBad(q.stable === false)
      setTuned(method === 'zn' ? `临界增益 Ku=${fmt(r.Ku)}，临界周期 Tu=${fmt(r.Tu)} s，按齐格勒-尼科尔斯公式取值。该方法超调通常偏大，可作为微调起点。` : r.curve ? `${r.curve.integrating ? `上升斜率 R=${fmt(r.curve.R)}` : `增益 K=${fmt(r.curve.K)}，时间常数 T=${fmt(r.curve.T)} s`}，等效滞后 L=${fmt(r.curve.L)} s，已按${method === 'rc' ? '齐格勒-尼科尔斯' : ' Cohen-Coon '}公式取值。图解见下方图表，步骤见“教学解题”。` : 'ITAE 数值寻优完成。目标函数含控制量惩罚，由同一仿真内核计算。')
    } catch (e) {
      toast('error', (e as Error).message)
    } finally {
      setBusy('')
    }
  }
  const r0 = d?.runs[0]
  const m = r0?.metrics
  const gain = (n: 'kp' | 'ki' | 'kd', tex: string) => {
    const key = tex
    const r = p.ranges[key] ?? { min: 0, max: upper(k[n]) }
    return <Slider key={n} auto={!p.ranges[key]} label={key} tex={key.replace(/(\w)(\w)/, '$1_$2')} value={k[n]} min={r.min} max={r.max} onChange={(v) => set({ [n]: v }, 'pid-' + n)} onRange={(min, max) => up({ ranges: { ...p.ranges, [key]: { min, max } } })} />
  }
  return (
    <Frame
      module="pid"
      title="PID 控制器"
      toolbar={<Segmented label="控制器类型" value={type} onChange={setType} options={(['P', 'PI', 'PD', 'PID'] as const).map((v) => ({ v, t: v }))} />}
      main={<PidFigure p={p} id="pid" />}
      panel={
        <>
          <Section title="控制器参数">
            <Tex block tex={`C(s)=${FORM[type]}`} />
            {gain('kp', 'Kp')}
            {type.includes('I') && gain('ki', 'Ki')}
            {type.includes('D') && gain('kd', 'Kd')}
            {type.includes('D') && (
              <>
                <Field label="微分滤波系数 N" hint="微分环节的滤波带宽，越大越接近理想微分，也越容易放大噪声"><Num value={k.n} min={0.1} onChange={(n) => n && set({ n })} unit="rad/s" width="7rem" /></Field>
                <Check on={o.d_on_measurement} onChange={(v) => so({ d_on_measurement: v })}>微分先行（仅对测量值微分）</Check>
              </>
            )}
            <div className="flex flex-wrap gap-2 pt-1">
              <Button disabled={!!busy} onClick={() => void tune('zn')} title="齐格勒-尼科尔斯临界比例度法"><Wand2 size={14} />{busy === 'zn' ? '计算中…' : '临界比例度法'}</Button>
              <Button disabled={!!busy} onClick={() => void tune('rc')} title="由对象开环阶跃响应的滞后和斜率取值（齐格勒-尼科尔斯第一法）"><Wand2 size={14} />响应曲线法</Button>
              <Button disabled={!!busy} onClick={() => void tune('cc')} title="响应曲线法的改进公式，适合滞后较大的对象"><Wand2 size={14} />Cohen-Coon</Button>
              <Button disabled={!!busy} onClick={() => void tune('itae')} title="以 ITAE 指标数值寻优"><Wand2 size={14} />{busy === 'itae' ? '寻优中…' : 'ITAE 寻优'}</Button>
            </div>
            {tuned && <Notice>{tuned}</Notice>}
            {tuned && tunedBad && <Notice tone="bad">经验公式不保证稳定，这组整定值使闭环不稳定。请减小 Kp，或改用其他整定方法。</Notice>}
            {p.pid.tune && <button type="button" className="text-xs text-accent hover:underline" onClick={() => { up({ pid: { tune: '' } }); setTuned('') }}>不再显示整定图解和步骤</button>}
          </Section>
          <Section title="性能指标">
            {r0 && (
              <>
                <StabilityRow s={r0.stability} />
                {r0.stability.state === 'unstable' && <Notice tone="warn">闭环不稳定，响应发散，超调量、调节时间和稳态误差没有意义。</Notice>}
                {o.reference === 'step' && r0.stability.state !== 'unstable' && (
                  <>
                    <Metric name="超调量 σ%" value={fmt(m.overshoot)} unit="%" />
                    <Metric name="上升时间 tr（10%～90%）" value={fmt(m.rise_time)} unit="s" />
                    <Metric name={`调节时间 ts（±${o.band * 100}%）`} value={m.settling == null ? '仿真时段内未进入' : fmt(m.settling)} unit={m.settling == null ? undefined : 's'} />
                  </>
                )}
                {r0.ess != null && <Metric name="稳态误差 ess" value={fmt(r0.ess)} note="由终值定理计算，含已开启的扰动" />}
                {r0.ess == null && r0.stability.state !== 'unstable' && <Metric name="末段平均误差" value={fmt(m.ess)} note="仿真最后 5% 时段内误差的平均值" />}
                <Metric name="控制量范围" value={`${fmt(m.umin, 3)} ～ ${fmt(m.umax, 3)}`} />
                {r0.stability.state !== 'unstable' && <Metric name="ITAE" value={fmt(m.itae)} />}
                {o.disturbance_on && <Metric name="扰动最大偏差" value={fmt(m.dev)} />}
                {o.disturbance_on && <Metric name="扰动恢复时间" value={m.recover == null ? '未恢复' : fmt(m.recover)} unit={m.recover == null ? undefined : 's'} />}
                <div className="py-1 text-sm"><div className="text-xs text-ink3">闭环极点</div><RootList roots={r0.poles} /></div>
              </>
            )}
          </Section>
          <SystemCard plant />
          <Section title="给定信号">
            <Field label="类型"><Select label="给定信号类型" value={o.reference} onChange={(reference) => so({ reference })} options={[{ v: 'step', t: '阶跃' }, { v: 'square', t: '方波' }, { v: 'sine', t: '正弦' }, { v: 'ramp', t: '斜坡' }]} /></Field>
            <Field label={o.reference === 'ramp' ? '斜率' : '设定值'}><Num value={o.setpoint} onChange={(v) => v !== null && so({ setpoint: v })} /></Field>
            {(o.reference === 'square' || o.reference === 'sine') && <Field label="周期"><Num value={o.period} min={1e-6} onChange={(v) => v && so({ period: v })} unit="s" /></Field>}
            <Field label="误差带"><Segmented value={o.band} onChange={(band) => so({ band })} options={[{ v: 0.02, t: '±2%' }, { v: 0.05, t: '±5%' }]} /></Field>
            <Field label="仿真时长"><Num value={o.duration || null} allowEmpty placeholder="自动" min={0} onChange={(v) => so({ duration: v ?? 0 })} unit="s" /></Field>
          </Section>
          <Section title="扰动、噪声与执行器">
            <Switch on={o.disturbance_on} onChange={(v) => so({ disturbance_on: v })}>阶跃扰动</Switch>
            {o.disturbance_on && (
              <div className="space-y-1.5 pl-9">
                <Field label="作用点"><Segmented value={o.disturbance_at} onChange={(v) => so({ disturbance_at: v })} options={[{ v: 'input', t: '对象输入' }, { v: 'output', t: '对象输出' }]} /></Field>
                <Field label="幅值"><Num value={o.disturbance} onChange={(v) => v !== null && so({ disturbance: v })} /></Field>
                <Field label="加入时刻"><Num value={o.disturbance_time} min={0} onChange={(v) => v !== null && so({ disturbance_time: v })} unit="s" /></Field>
              </div>
            )}
            <Switch on={o.noise_on} onChange={(v) => so({ noise_on: v })}>测量噪声</Switch>
            {o.noise_on && (
              <div className="space-y-1.5 pl-9">
                <Field label="标准差"><Num value={o.noise} min={0} onChange={(v) => v !== null && so({ noise: v })} /></Field>
                <Field label="噪声序列编号" hint="同一编号产生同一噪声序列，便于公平比较不同参数"><Num value={o.seed} min={0} onChange={(v) => v !== null && so({ seed: Math.round(v) })} /></Field>
              </div>
            )}
            <Switch on={o.saturation_on} onChange={(v) => so({ saturation_on: v })}>执行器饱和</Switch>
            {o.saturation_on && (
              <div className="space-y-1.5 pl-9">
                <Field label="上限"><Num value={o.umax} onChange={(v) => v !== null && so({ umax: v })} /></Field>
                <Field label="下限"><Num value={o.umin} onChange={(v) => v !== null && so({ umin: v })} /></Field>
                <Field label="抗积分饱和"><Select label="抗积分饱和" value={o.antiwindup} onChange={(v) => so({ antiwindup: v })} options={[{ v: 'none', t: '不处理' }, { v: 'back', t: '反算法' }, { v: 'clamp', t: '条件积分' }]} /></Field>
                {o.antiwindup === 'back' && <Field label="跟踪时间 Tt"><Num value={o.tt || null} allowEmpty placeholder="自动" min={0} onChange={(v) => so({ tt: v ?? 0 })} unit="s" /></Field>}
              </div>
            )}
          </Section>
          <Section title="参数方案与对比" right={<IconBtn label="保存当前参数为方案" onClick={() => { up({ pid: { schemes: [...schemes, { name: `方案 ${schemes.length + 1}（${type}）`, visible: true, c: k }] } }); toast('ok', '已保存为方案') }} disabled={schemes.length >= 7}><Plus size={15} /></IconBtn>}>
            {!schemes.length && <p className="text-sm text-ink3">点击右上角加号保存当前参数，可与后续调整的参数对比。</p>}
            {schemes.map((s, i) => {
              const vi = schemes.slice(0, i).filter((x) => x.visible).length + 1
              const run = s.visible ? d?.runs[vi] : null
              const r = run?.metrics
              const edit = (patch: any) => up({ pid: { schemes: schemes.map((x, j) => (j === i ? { ...x, ...patch } : x)) } })
              return (
                <div key={i} className="border-b border-line pb-1.5 last:border-0">
                  <div className="flex items-center gap-1">
                    <Check color={s.visible ? c.s[vi % c.s.length] : c.muted} on={s.visible} onChange={(visible) => edit({ visible })} />
                    <input aria-label="方案名称" value={s.name} onChange={(e) => edit({ name: e.target.value })} className="h-6 min-w-0 flex-1 rounded border border-transparent bg-transparent px-1 text-sm hover:border-line2 focus:border-accent focus:outline-none" />
                    <IconBtn label="载入该方案" onClick={() => up({ pid: { c: s.c, type: s.c.ki && s.c.kd ? 'PID' : s.c.ki ? 'PI' : s.c.kd ? 'PD' : 'P' } })}><Copy size={14} /></IconBtn>
                    <IconBtn label="删除方案" onClick={() => up({ pid: { schemes: schemes.filter((_, j) => j !== i) } })}><Trash2 size={14} /></IconBtn>
                  </div>
                  <div className="num pl-6 text-xs text-ink3">
                    Kp={fmt(s.c.kp)}，Ki={fmt(s.c.ki)}，Kd={fmt(s.c.kd)}
                    {r && o.reference === 'step' && <><br />σ={fmt(r.overshoot, 3)}%，ts={r.settling == null ? '未进入' : fmt(r.settling, 3) + ' s'}{run.ess != null ? `，ess=${fmt(run.ess, 3)}` : run.stability.state !== 'unstable' && `，末段平均误差 ${fmt(r.ess, 3)}`}</>}
                  </div>
                </div>
              )
            })}
          </Section>
        </>
      }
    />
  )
}
