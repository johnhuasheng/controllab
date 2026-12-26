import { Eye, EyeOff, Plus, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { ErrorBox, Frame } from '../components/Frame'
import { Plot, axis } from '../components/Plot'
import { Badge, Button, Check, Field, IconBtn, Metric, Notice, Num, Section, Segmented, Select, Slider, stText, stTone } from '../components/ui'
import { Tex } from '../components/Tex'
import { toNum, useCompute } from '../lib/api'
import { fmt } from '../lib/fmt'
import { useMobile, usePalette, type Palette } from '../lib/theme'
import type { InputKind, Project } from '../lib/types'
import { effective, useProject } from '../store/project'
import { toast } from '../store/ui'
import { KindBadge, MetricsTable, RootList, SystemCard } from './common'

const INPUTS: { v: InputKind; t: string }[] = [
  { v: 'step', t: '阶跃 A·1(t)' }, { v: 'impulse', t: '脉冲 A·δ(t)' }, { v: 'ramp', t: '斜坡 A·t' }, { v: 'parabola', t: '抛物线 A·t²/2' }, { v: 'sine', t: '正弦 A·sin(ωt)' }, { v: 'custom', t: '自定义 r(t)' },
]
const NAMES: Record<InputKind, string> = { step: '阶跃', impulse: '脉冲', ramp: '斜坡', parabola: '抛物线', sine: '正弦', custom: '自定义输入' }

export function useTime(p0: Project) {
  const p = effective(p0, 'time')
  const { source: _s, std: _d, compare, ...options } = p.time
  const systems = [{ name: p0.time.source === 'std2' ? '典型二阶系统' : '当前系统', system: p.system, loop: p.time.loop }, ...compare.filter((c) => c.visible).map((c) => ({ name: c.name, system: c.system, loop: c.loop }))]
  return useCompute('/time', { systems, options })
}

export function stepAnnotations(m: any, band: number, c: Palette, T: number, o: { band: boolean; marks: boolean; narrow?: boolean } = { band: true, marks: true }) {
  const shapes: any[] = []
  const ann: any[] = []
  const ys = toNum(m?.steady)
  if (!m || !Number.isFinite(ys) || ys === 0) return { shapes, ann }
  if (o.band) {
    shapes.push({ type: 'rect', xref: 'paper', x0: 0, x1: 1, y0: ys * (1 - band), y1: ys * (1 + band), fillcolor: c.band, line: { width: 0 }, layer: 'below' })
    ann.push({ xref: 'paper', x: 0.995, y: ys * (1 - band), yanchor: 'top', xanchor: 'right', text: `±${band * 100}% 误差带`, showarrow: false, font: { size: 11, color: c.good } })
  }
  if (o.marks) {
    shapes.push({ type: 'line', xref: 'paper', x0: 0, x1: 1, y0: ys, y1: ys, line: { color: c.muted, width: 1, dash: 'dash' } })
    ann.push({ xref: 'paper', x: 0.995, y: ys * (1 + band), yanchor: 'bottom', xanchor: 'right', text: `稳态值 ${fmt(ys)}`, showarrow: false, font: { size: 11, color: c.ink2 } })
    const tp = toNum(m.peak_time)
    if (Number.isFinite(tp) && tp <= T && m.overshoot > 0.01) {
      shapes.push({ type: 'line', x0: tp, x1: tp, y0: 0, y1: toNum(m.peak), line: { color: c.muted, width: 1, dash: 'dot' } })
      ann.push({ x: tp, y: toNum(m.peak), ...(tp > 0.6 * T ? { ax: -36, xanchor: 'right' } : { ax: 36, xanchor: 'left' }), ay: -22, align: 'left', text: `σ%=${fmt(m.overshoot)}%${o.narrow ? '<br>' : '，'}tp=${fmt(tp)} s`, arrowcolor: c.muted, arrowwidth: 1, arrowhead: 0, font: { size: 12, color: c.ink } })
    }
    const ts = toNum(m.settling)
    if (Number.isFinite(ts) && ts > 0 && ts <= T) {
      shapes.push({ type: 'line', x0: ts, x1: ts, y0: 0, y1: ys * (1 + band), line: { color: c.good, width: 1.5, dash: 'dot' } })
      ann.push({ x: ts, y: 0, yref: 'y', yanchor: 'bottom', xanchor: 'left', xshift: 4, text: `ts=${fmt(ts)} s`, showarrow: false, font: { size: 12, color: c.good } })
    }
  }
  return { shapes, ann }
}

export function TimeChart({ p, id, marks = true, band = true, input = true }: { p: Project; id: string; marks?: boolean; band?: boolean; input?: boolean }) {
  const c = usePalette()
  const narrow = useMobile()
  const { data, error } = useTime(p)
  const [traces, layout] = useMemo(() => {
    if (!data) return [[], { xaxis: axis(c, '时间 t (s)'), yaxis: axis(c, '幅值') }]
    const items = data.items as any[]
    const main = items[0]
    const tr: any[] = []
    if (input && p.time.input !== 'impulse') tr.push({ x: main.t, y: main.r, name: '输入 r(t)', mode: 'lines', line: { color: c.muted, width: 1.5, dash: 'dash' }, hovertemplate: 't=%{x:.4g} s<br>r=%{y:.4g}<extra></extra>' })
    items.forEach((q, i) => {
      if (q.error) return
      tr.push({ x: q.t, y: q.y, name: q.name + (i === 0 && items.length === 1 ? ' y(t)' : ''), mode: 'lines', line: { color: c.s[i % 8], width: i === 0 ? 2.5 : 2 }, hovertemplate: `${q.name}<br>t=%{x:.4g} s<br>y=%{y:.5g}<extra></extra>` })
    })
    const a = p.time.input === 'step' ? stepAnnotations(main.metrics, main.band, c, data.T, { band, marks, narrow }) : { shapes: [], ann: [] }
    return [tr, { showlegend: true, xaxis: axis(c, '时间 t (s)', { range: [0, data.T] }), yaxis: axis(c, '输出 y(t)'), shapes: a.shapes, annotations: a.ann }]
  }, [data, c, marks, band, input, narrow, p.time.input])
  return (
    <div className="relative h-full">
      <ErrorBox error={error} />
      <Plot id={id} title={`${NAMES[p.time.input]}响应曲线`} data={traces} layout={layout} rev={`${p.time.input}${data?.T}`} />
    </div>
  )
}

export default function TimeModule() {
  const p = useProject((s) => s.p)
  const up = useProject((s) => s.up)
  const { data } = useTime(p)
  const t = p.time
  const [marks, setMarks] = useState(true)
  const [band, setBand] = useState(true)
  const [inp, setInp] = useState(true)
  const it = data?.items?.[0]
  const m = it?.metrics
  const th = it?.theory
  const set = (x: Partial<Project['time']>, key?: string) => up({ time: x }, key)
  const addCompare = () => {
    if (t.compare.length >= 7) return toast('info', '最多同时对比 8 个系统')
    const q = effective(p, 'time')
    const v = Object.entries(q.system.params).filter(([k]) => (q.system.expr + q.system.num + q.system.den + q.system.gain + q.system.h).includes(k === 'zeta' ? 'z' : k[0])).map(([k, x]) => `${{ zeta: 'ζ', wn: 'ωn' }[k] ?? k}=${fmt(x, 3)}`).join('，')
    set({ compare: [...t.compare, { name: v || `系统 ${t.compare.length + 1}`, visible: true, loop: q.time.loop, system: q.system }] })
    toast('ok', '已固定当前曲线，修改参数后可直接对比')
  }
  return (
    <Frame
      module="time"
      title="时域分析"
      toolbar={
        <>
          <Select label="输入信号" value={t.input} options={INPUTS} onChange={(input) => set({ input })} />
          <Segmented label="误差带" value={t.band} options={[{ v: 0.02, t: '±2%' }, { v: 0.05, t: '±5%' }]} onChange={(b) => set({ band: b })} />
          <Button onClick={addCompare}>
            <Plus size={14} />
            固定为对比曲线
          </Button>
        </>
      }
      main={<TimeChart p={p} id="time" marks={marks} band={band} input={inp} />}
      panel={
        <>
          <Section title="信号来源">
            <Segmented full value={t.source} onChange={(source) => set({ source })} options={[{ v: 'system', t: '当前系统' }, { v: 'std2', t: '典型二阶系统' }]} />
            {t.source === 'std2' ? (
              <>
                <Tex block tex="\Phi(s)=\frac{K\omega_n^2}{s^2+2\zeta\omega_ns+\omega_n^2}" className="py-1" />
                <Slider label="阻尼比 ζ" tex="\zeta" value={t.std.zeta} min={0} max={2.5} step={0.01} onChange={(zeta) => set({ std: { ...t.std, zeta } }, 'std-z')} />
                <Slider label="自然频率 ωn" tex="\omega_n" unit="rad/s" value={t.std.wn} min={0.5} max={20} step={0.1} onChange={(wn) => set({ std: { ...t.std, wn: Math.max(0.001, wn) } }, 'std-w')} />
                <Slider label="增益 K" tex="K" value={t.std.k} min={0.1} max={5} step={0.05} onChange={(k) => set({ std: { ...t.std, k } }, 'std-k')} />
              </>
            ) : (
              <Field label="响应对象">
                <Segmented value={t.loop} onChange={(loop) => set({ loop })} options={[{ v: 'closed', t: '闭环' }, { v: 'open', t: '开环 G(s)' }]} />
              </Field>
            )}
          </Section>
          {t.source === 'system' && <SystemCard />}
          <Section title="输入与仿真设置">
            {t.input === 'custom' ? (
              <TimeExpr value={t.expr} onChange={(expr) => set({ expr })} />
            ) : (
              <Field label="幅值 A">
                <Num label="输入幅值" value={t.amplitude} onChange={(v) => v && set({ amplitude: v })} />
              </Field>
            )}
            {t.input === 'sine' && <Slider label="角频率 ω" tex="\omega" unit="rad/s" value={t.omega} min={0.1} max={20} onChange={(omega) => set({ omega: Math.max(1e-6, omega) }, 'omega')} />}
            <Field label="仿真时长" hint="留空表示按闭环极点自动选择">
              <Num label="仿真时长" allowEmpty placeholder={`自动 ${fmt(data?.T, 3)}`} unit="s" width="7rem" value={t.duration || null} min={0} onChange={(v) => set({ duration: v ?? 0 })} />
            </Field>
            <Check on={inp} onChange={setInp}>显示输入信号</Check>
            <Check on={marks} onChange={setMarks}>标注峰值、超调量与调节时间</Check>
            <Check on={band} onChange={setBand}>显示误差带</Check>
          </Section>
          <Section title="性能指标" right={it && <Badge tone={stTone(it.stability.state)}>{stText(it.stability.state)}</Badge>}>
            {it?.warnings?.map((w: string) => <Notice key={w} tone="warn">{w}</Notice>)}
            {it && t.input === 'step' && it.stability.state !== 'stable' && <Notice tone="warn">{it.stability.text}。暂态指标没有定义，不进行计算。</Notice>}
            {it && t.input === 'step' && it.stability.state === 'stable' && (
              <>
                <MetricsTable m={m} t={th} band={it.band} />
                {!th && <p className="text-xs text-ink3">系统不是无零点的二阶系统，二阶公式不适用，只给出数值仿真结果。{it.dominant && (it.dominant.valid ? '满足主导极点条件，可近似降阶。' : `不能用主导极点近似：${it.dominant.reason}。`)}</p>}
                {th?.kind === 'under' && <p className="text-xs text-ink3">调节时间的理论值是包络线近似 <Tex tex={`t_s\\approx ${th.settling_note}`} />，与精确值有差别。</p>}
                {th?.kind === 'over' && <p className="text-xs text-ink3">过阻尼系统没有峰值，不能使用欠阻尼公式。{th.settling_note && <>调节时间按一阶近似 <Tex tex={`t_s\\approx ${th.settling_note}`} /> 计算。</>}</p>}
              </>
            )}
            {it && (
              <div className="pt-1">
                {th && (
                  <>
                    <div className="flex items-center justify-between py-0.5"><span className="text-sm text-ink2">阻尼状态</span><KindBadge t={th} /></div>
                    <Metric name="阻尼比 ζ" value={fmt(th.zeta)} />
                    <Metric name="自然频率 ωn" value={fmt(th.wn)} unit="rad/s" />
                    <Metric name="阻尼振荡频率 ωd" value={th.wd == null ? '不适用' : fmt(th.wd)} unit={th.wd == null ? undefined : 'rad/s'} />
                  </>
                )}
                {it.steady != null && <Metric name="稳态值" value={fmt(it.steady)} />}
                {m?.undershoot != null && <Metric name="反向超调" value={fmt(m.undershoot)} unit="%" tone="warn" />}
                {it.closed && ['step', 'ramp', 'parabola'].includes(t.input) && <Metric name="稳态误差 ess" value={it.ess == null ? '不存在' : fmt(it.ess)} note="由终值定理计算，按输入端定义 E=R-HY" />}
                <div className="py-1 text-sm"><div className="text-xs text-ink3">{it.closed ? '闭环极点' : '极点'}</div><RootList roots={it.poles} /></div>
              </div>
            )}
          </Section>
          <Section title={`对比曲线（${t.compare.length}）`}>
            {t.compare.length === 0 && <p className="text-sm text-ink3">点击上方“固定为对比曲线”，可保留当前响应并与新参数比较。</p>}
            {t.compare.map((c, i) => {
              const r = data?.items?.find((q: any, k: number) => k > 0 && q.name === c.name)
              const set1 = (x: any) => set({ compare: t.compare.map((q, k) => (k === i ? { ...q, ...x } : q)) }, 'cmp' + i)
              return (
                <div key={i} className="rounded-md border border-line px-2 py-1">
                  <div className="flex items-center gap-1">
                    <input aria-label="曲线名称" value={c.name} onChange={(e) => set1({ name: e.target.value })} className="min-w-0 flex-1 bg-transparent text-sm outline-none" />
                    <IconBtn label={c.visible ? '隐藏' : '显示'} onClick={() => set1({ visible: !c.visible })}>{c.visible ? <Eye size={14} /> : <EyeOff size={14} />}</IconBtn>
                    <IconBtn label="删除" onClick={() => set({ compare: t.compare.filter((_, k) => k !== i) })}><Trash2 size={14} /></IconBtn>
                  </div>
                  {r?.metrics?.overshoot != null && <p className="num text-xs text-ink3">σ%={fmt(r.metrics.overshoot)}%，ts={fmt(r.metrics.settling)} s</p>}
                  {r?.error && <p className="text-xs text-bad">{r.error}</p>}
                </div>
              )
            })}
          </Section>
        </>
      }
    />
  )
}

function TimeExpr({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const [txt, setTxt] = useState(value)
  const [prev, setPrev] = useState(value)
  if (value !== prev) {
    setPrev(value)
    setTxt(value)
  }
  const go = () => txt.trim() && txt !== value && onChange(txt)
  return (
    <div>
      <div className="flex gap-1.5">
        <input aria-label="自定义输入信号" value={txt} spellCheck={false} onChange={(e) => setTxt(e.target.value)} onBlur={go} onKeyDown={(e) => e.key === 'Enter' && go()} className="h-8 min-w-0 flex-1 rounded-md border border-line2 bg-panel px-2 font-[Consolas,Menlo,monospace] text-base outline-none focus:border-accent" />
      </div>
      <p className="mt-1 text-xs text-ink3">可用 t、pi、sin、cos、exp、sqrt、abs、u(t)、square、tri、min、max，例如 u(t)-u(t-2)</p>
    </div>
  )
}
