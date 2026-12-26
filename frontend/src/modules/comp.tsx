import { useMemo, useState } from 'react'
import { CircleCheck, CircleX } from 'lucide-react'
import { ErrorBox, Frame } from '../components/Frame'
import { Plot, axis } from '../components/Plot'
import { Split } from '../components/Split'
import { Tex } from '../components/Tex'
import { Button, Check, Field, Notice, Num, Section, Segmented, Select, stText } from '../components/ui'
import { useCompute } from '../lib/api'
import { fmt } from '../lib/fmt'
import { usePalette } from '../lib/theme'
import type { Project } from '../lib/types'
import { useProject } from '../store/project'
import { toast, useUi } from '../store/ui'
import { ExprInput, SystemCard } from './common'

const useComp = (p: Project) => useCompute('/comp', { system: p.system, spec: p.comp })
const NAME: Record<string, string> = { lead: '超前校正', lag: '滞后校正', laglead: '滞后-超前校正', manual: '自定义校正器', gain: '仅调整增益' }

export function CompBode({ p, id, gc = true }: { p: Project; id: string; gc?: boolean }) {
  const c = usePalette()
  const { data: d } = useComp(p)
  const [tr, lay] = useMemo(() => {
    const L: any = {
      showlegend: true, hovermode: 'x', margin: { l: 62, r: 18, t: 32, b: 44 }, shapes: [], annotations: [],
      xaxis: axis(c, '角频率 ω (rad/s)', { type: 'log', dtick: 1, minor: { showgrid: true, dtick: 'D1', gridcolor: c.grid, griddash: 'dot' }, zeroline: false, mirror: 'all', anchor: 'y2' }),
      yaxis: axis(c, '幅值 (dB)', { domain: [0.47, 1] }), yaxis2: axis(c, '相角 (°)', { domain: [0, 0.43] }),
    }
    if (!d) return [[], L]
    const T: any[] = []
    const add = (k: string, name: string, col: string, dash?: string) => {
      const b = d.bode[k]
      if (!b) return
      for (const [f, ya, u] of [['mag', 'y', ' dB'], ['phase', 'y2', '°']]) T.push({ x: d.w, y: b[f], yaxis: ya, name, legendgroup: k, showlegend: f === 'mag', mode: 'lines', line: { color: col, width: k === 'after' ? 2.8 : 2, dash }, hovertemplate: `${name}：%{y:.4g}${u}<extra></extra>` })
    }
    add('before', '校正前', c.s[0], d.feasible ? 'dash' : undefined)
    if (gc) add('comp', '校正装置 Gc', c.s[2], 'dot')
    add('after', '校正后', c.s[1])
    L.shapes.push({ type: 'line', xref: 'paper', x0: 0, x1: 1, yref: 'y2', y0: -180, y1: -180, line: { color: c.bad, width: 1, dash: 'dash' } })
    for (const [k, col] of [['before', c.s[0]], ['after', c.s[1]]] as const) {
      const m = d[k]
      if (!m?.wc) continue
      L.shapes.push({ type: 'line', xref: 'x', yref: 'paper', x0: m.wc, x1: m.wc, y0: 0, y1: 1, line: { color: col, width: 1, dash: 'dot' } })
      L.annotations.push({ x: Math.log10(m.wc), y: k === 'after' ? 0.44 : 0, xref: 'x', yref: 'paper', yanchor: 'bottom', xanchor: 'left', xshift: 4, text: `${k === 'after' ? '校正后' : '校正前'} ωc=${fmt(m.wc, 3)}，γ=${fmt(m.pm, 3)}°`, showarrow: false, font: { size: 11, color: c.ink2 }, bgcolor: c.bg })
    }
    return [T, L]
  }, [d, c, gc])
  return <Plot id={id} title="校正前后伯德图" data={tr} layout={lay} rev={(d?.g0 ?? '') + (d?.gc ?? '')} />
}

export function CompStep({ p, id }: { p: Project; id: string }) {
  const c = usePalette()
  const { data: d } = useComp(p)
  const [tr, lay] = useMemo(() => {
    const L: any = { showlegend: true, hovermode: 'x', xaxis: axis(c, '时间 t (s)'), yaxis: axis(c, '单位阶跃响应') }
    if (!d) return [[], L]
    const T: any[] = []
    for (const [k, n, col] of [['before', '校正前', c.s[0]], ['after', '校正后', c.s[1]]] as const) if (d.step[k]) T.push({ x: d.step[k].t, y: d.step[k].y, name: n, mode: 'lines', line: { color: col, width: k === 'after' ? 2.8 : 2, dash: k === 'before' && d.feasible ? 'dash' : undefined }, hovertemplate: `${n}：%{y:.4g}<extra></extra>` })
    const ok = [d.after, d.before].find((m: any) => m?.state.state === 'stable')
    if (ok) {
      L.xaxis.range = [0, ok.T]
      if (d.before.state.state !== 'stable') L.yaxis.range = [-0.5, 2.5]
    }
    L.shapes = [{ type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 1, y1: 1, line: { color: c.muted, width: 1, dash: 'dash' } }]
    return [T, L]
  }, [d, c])
  return <Plot id={id} title="校正前后阶跃响应" data={tr} layout={lay} rev={(d?.g0 ?? '') + (d?.gc ?? '')} />
}

/** 教学模式中的组合图 */
export const CompFigure = ({ p, id }: { p: Project; id: string }) => <Split dir="y" stack={190} init={0.62} a={<CompBode p={p} id={id} />} b={<CompStep p={p} id={id + '-step'} />} />

export default function CompModule() {
  const p = useProject((s) => s.p)
  const up = useProject((s) => s.up)
  const go = useUi((s) => s.go)
  const { data: d, error } = useComp(p)
  const [gc, setGc] = useState(true)
  const q = p.comp
  const so = (x: any, key?: string) => up({ comp: x }, key)
  const apply = () => {
    if (!d?.gcExpr) return
    const base = p.system.mode === 'expr' ? p.system.expr.replace(/^.*=/, '') : d.gExpr
    up({ system: { mode: 'expr', expr: `${d.gcExpr}*(${base})` } })
    toast('ok', '已将校正装置并入开环传递函数，可用撤销恢复')
    go('time')
  }
  const row = (n: string, k: string, u: string) => (
    <tr key={k} className="border-t border-line/60">
      <td className="py-1 text-ink2">{n}</td>
      <td className="num py-1 text-right">{d.before[k] == null ? '—' : fmt(d.before[k]) + u}</td>
      <td className="num py-1 text-right font-medium">{!d.after ? '—' : d.after[k] == null ? '—' : fmt(d.after[k]) + u}</td>
    </tr>
  )
  return (
    <Frame
      module="comp"
      title="串联校正设计"
      toolbar={<Segmented label="校正方式" value={q.method} onChange={(method) => so({ method })} options={[{ v: 'auto', t: '自动选择' }, { v: 'lead', t: '超前' }, { v: 'lag', t: '滞后' }, { v: 'laglead', t: '滞后-超前' }, { v: 'manual', t: '自定义' }]} />}
      main={
        <div className="relative h-full">
          <ErrorBox error={error} />
          <Split dir="x" init={0.56} a={<CompBode p={p} id="comp-bode" gc={gc} />} b={<CompStep p={p} id="comp-step" />} />
        </div>
      }
      panel={
        <>
          <SystemCard plant />
          <Section title={q.method === 'manual' ? '校正器与验算指标' : '设计指标'}>
            {q.method === 'manual' && (
              <>
                <Tex tex="G_c(s)" />
                <ExprInput label="校正器 Gc(s)" value={q.gc} onCommit={(v) => so({ gc: v })} />
              </>
            )}
            <Field label="相位裕度 γ ≥"><Num value={q.pm} min={1} max={89} onChange={(v) => v && so({ pm: v })} unit="°" /></Field>
            <Field label="截止频率 ωc ≥"><Num value={q.wc} allowEmpty placeholder="不限" min={0} onChange={(v) => so({ wc: v || null })} unit="rad/s" width="7rem" /></Field>
            <Field label="幅值裕度 ≥"><Num value={q.gm_db} allowEmpty placeholder="不限" onChange={(v) => so({ gm_db: v })} unit="dB" width="7rem" /></Field>
            <Field label="稳态要求">
              <Select label="稳态要求类型" value={q.error_kind} onChange={(v) => so({ error_kind: v, error_value: v === 'none' ? null : v.startsWith('ess') ? 0.1 : 10 })} options={[{ v: 'none', t: '不要求' }, { v: 'ess_step', t: '阶跃误差 ≤' }, { v: 'ess_ramp', t: '斜坡误差 ≤' }, { v: 'Kp', t: 'Kp ≥' }, { v: 'Kv', t: 'Kv ≥' }, { v: 'Ka', t: 'Ka ≥' }]} />
            </Field>
            {q.error_kind !== 'none' && <Field label="指标数值"><Num value={q.error_value} min={0} onChange={(v) => v && so({ error_value: v })} /></Field>}
          </Section>
          <Section title="设计结果">
            {d && !d.feasible && (/不需要|无需/.test(d.reason) ? <Notice><strong>无需此校正。</strong>{d.reason}</Notice> : /只适用于/.test(d.reason) ? <Notice tone="warn"><strong>此方法不适用。</strong>{d.reason}</Notice> : <Notice tone="bad"><strong>指标无法满足。</strong>{d.reason}</Notice>)}
            {d?.feasible && (
              <>
                <div className="text-sm">{d.params?.stages === 2 ? '两级' : ''}{NAME[d.method]}</div>
                <Tex block tex={`G_c(s)=${d.gc}`} />
                {d.checks.map((x: any) => (
                  <div key={x.name} className="flex items-center gap-2 text-sm">
                    {x.ok ? <CircleCheck size={15} className="shrink-0 text-good" /> : <CircleX size={15} className="shrink-0 text-bad" />}
                    <span className="flex-1 whitespace-nowrap">{x.name}{typeof x.value !== 'string' && <span className="ml-1 text-xs text-ink3">要求 {x.target}</span>}</span>
                    <span className="num text-right font-medium">{typeof x.value === 'string' && !x.value.includes('inf') ? x.value.split('（')[0] : `${fmt(x.value)}${x.unit ? ' ' + x.unit : ''}`}</span>
                  </div>
                ))}
                {d.checks.some((x: any) => !x.ok) && <Notice tone="warn">验算有指标未达到，请调整指标或换用其他校正方式。</Notice>}
                <Button onClick={apply}>将 Gc(s) 并入系统并查看时域响应</Button>
              </>
            )}
            <p className="text-xs text-ink3">完整设计过程见下方“公式推导与计算过程”，或切换到教学解题模式。</p>
          </Section>
          <Section title="校正前后性能对比">
            {d && (
              <table className="w-full text-sm">
                <thead><tr className="text-xs text-ink3"><th className="text-left font-normal">指标</th><th className="text-right font-normal">校正前</th><th className="text-right font-normal">校正后</th></tr></thead>
                <tbody>
                  <tr className="border-t border-line/60"><td className="py-1 text-ink2">闭环稳定性</td><td className="text-right">{stText(d.before.state.state)}</td><td className="text-right font-medium">{d.after ? stText(d.after.state.state) : '—'}</td></tr>
                  {row('截止频率 ωc', 'wc', '')}
                  {row('相位裕度 γ', 'pm', '°')}
                  {row('幅值裕度 (dB)', 'gm_db', '')}
                  {row('超调量 σ%', 'overshoot', '%')}
                  {row('上升时间 (s)', 'rise', '')}
                  {row('调节时间 (s)', 'settling', '')}
                  {row('稳态输出', 'steady', '')}
                </tbody>
              </table>
            )}
            <Check on={gc} onChange={setGc}>图中显示校正装置曲线</Check>
          </Section>
        </>
      }
    />
  )
}
