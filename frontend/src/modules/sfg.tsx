import { ArrowRight, Plus, X } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { ErrorBox, Frame } from '../components/Frame'
import { Plot, axis } from '../components/Plot'
import { Split } from '../components/Split'
import { Tex } from '../components/Tex'
import { Badge, Button, IconBtn, Metric, Notice, Section, Select, Slider, cx, stText, stTone } from '../components/ui'
import { useCompute } from '../lib/api'
import { paramTex, paramText } from '../lib/fmt'
import { usePalette } from '../lib/theme'
import type { Project, SfgEdge } from '../lib/types'
import { useProject } from '../store/project'
import { toast, useUi } from '../store/ui'
import { RootList, defaultRange } from './common'

const useSfg = (p: Project) => useCompute('/sfg', p.sfg)
type Pt = [number, number]
const SEG = 40

/** 支路曲线：主通路上相邻节点画直线，向前跨越的在上方，向后反馈的在下方，自回路画成小圈 */
export function curves(nodes: { name: string; x: number; y: number }[], edges: { a: string; b: string }[]): Pt[][] {
  const at = new Map(nodes.map((n) => [n.name, n]))
  const seen = new Map<string, number>()
  return edges.map((e) => {
    const p = at.get(e.a)!
    const q = at.get(e.b)!
    const key = `${e.a}>${e.b}`
    const k = seen.get(key) ?? 0
    seen.set(key, k + 1)
    if (e.a === e.b) {
      const r = 0.2 + 0.12 * k
      return Array.from({ length: SEG + 1 }, (_, i) => {
        const t = -Math.PI / 2 + (2 * Math.PI * i) / SEG
        return [p.x + r * Math.cos(t), p.y + r + r * Math.sin(t)]
      })
    }
    const dx = q.x - p.x
    const dy = q.y - p.y
    let h = 0
    if (p.y === 0 && q.y === 0) {
      const span = Math.abs(dx)
      h = dx > 0 ? (span <= 1 ? k * 0.42 : 0.3 + 0.2 * span + 0.25 * k) : -(0.18 + 0.24 * span + 0.25 * k)
    } else h = (edges.some((o) => o.a === e.b && o.b === e.a) ? 0.16 : 0) + 0.25 * k
    const flat = p.y === 0 && q.y === 0
    const len = Math.hypot(dx, dy) || 1
    // 二次贝塞尔曲线，控制点偏移为最高点的两倍
    const c: Pt = flat ? [p.x + dx / 2, 2 * h] : [p.x + dx / 2 - (dy / len) * 2 * h, p.y + dy / 2 + (dx / len) * 2 * h]
    return Array.from({ length: SEG + 1 }, (_, i) => {
      const t = i / SEG
      const w = 1 - t
      return [w * w * p.x + 2 * w * t * c[0] + t * t * q.x, w * w * p.y + 2 * w * t * c[1] + t * t * q.y]
    })
  })
}

export function SfgGraph({ p, id, on }: { p: Project; id: string; on?: number[] | null }) {
  const c = usePalette()
  const { data: d, error } = useSfg(p)
  const [tr, lay] = useMemo(() => {
    const hide = { visible: false, showgrid: false, zeroline: false }
    if (!d) return [[], { xaxis: hide, yaxis: hide }]
    const cs = curves(d.nodes, d.edges)
    const order = cs.map((_, i) => i).sort((a, b) => Number(!!on?.includes(a)) - Number(!!on?.includes(b)))
    const col = (i: number) => (on ? (on.includes(i) ? c.s[1] : c.grid) : c.s[0])
    const t: any[] = order.map((i) => ({ x: cs[i].map((v) => v[0]), y: cs[i].map((v) => v[1]), mode: 'lines', line: { color: col(i), width: on?.includes(i) ? 3.6 : 2 }, hoverinfo: 'skip' }))
    const end = (n: string) => n === p.sfg.src || n === p.sfg.dst
    t.push({ x: d.nodes.map((n: any) => n.x), y: d.nodes.map((n: any) => n.y), mode: 'markers', marker: { size: 13, color: d.nodes.map((n: any) => (end(n.name) ? c.s[0] : c.bg)), line: { width: 2.2, color: c.ink } }, text: d.nodes.map((n: any) => `节点 ${n.label}${n.name === p.sfg.src ? '（输入）' : n.name === p.sfg.dst ? '（输出）' : ''}`), hovertemplate: '%{text}<extra></extra>' })
    const ann: any[] = []
    order.forEach((i) => {
      const m = SEG / 2 + 2
      const [a, b] = [cs[i][m - 2], cs[i][m]]
      ann.push({ x: b[0], y: b[1], ax: a[0], ay: a[1], xref: 'x', yref: 'y', axref: 'x', ayref: 'y', text: '', showarrow: true, arrowhead: 2, arrowsize: 1.3, arrowwidth: 2, arrowcolor: col(i) })
      const mid = cs[i][SEG / 2]
      const down = d.edges[i].a !== d.edges[i].b && mid[1] < -0.05
      ann.push({ x: mid[0], y: mid[1], text: d.edges[i].label, showarrow: false, yshift: down ? -14 : 14, bgcolor: c.bg, borderpad: 0, font: { size: 14, color: on && !on.includes(i) ? c.muted : c.ink } })
    })
    d.nodes.forEach((n: any) => ann.push({ x: n.x, y: n.y, text: `<b>${n.label}</b>`, showarrow: false, xshift: n.y === 0 ? 0 : 16, yshift: n.y === 0 ? -20 : 0, font: { size: 14, color: c.ink } }))
    const pts = cs.flat()
    const rg = (k: 0 | 1, m: number) => {
      const v = [...pts.map((q) => q[k]), ...d.nodes.map((n: any) => (k ? n.y : n.x))]
      return [Math.min(...v) - m, Math.max(...v) + m]
    }
    return [t, { margin: { l: 8, r: 8, t: 26, b: 8 }, xaxis: { ...hide, range: rg(0, 0.35) }, yaxis: { ...hide, range: rg(1, 0.35), scaleanchor: 'x' }, annotations: ann }]
  }, [d, c, on, p.sfg.src, p.sfg.dst])
  return (
    <div className="relative h-full">
      <ErrorBox error={error} />
      <Plot id={id} title="信号流图" data={tr as any[]} layout={lay} rev={d?.nodes.map((n: any) => n.name).join()} />
    </div>
  )
}

function SfgStep({ d }: { d: any }) {
  const c = usePalette()
  const [tr, lay] = useMemo(() => [
    d.step ? [{ x: d.step.t, y: d.step.y, mode: 'lines', line: { color: c.s[0], width: 2.4 }, hovertemplate: 't=%{x:.4g} s<br>%{y:.4g}<extra></extra>' }] : [],
    { margin: { l: 58, r: 18, t: 34, b: 44 }, xaxis: axis(c, '时间 t (s)', d.step ? { range: [0, d.step.T] } : {}), yaxis: axis(c, '输出节点'), annotations: [{ xref: 'paper', yref: 'paper', x: 0, y: 1, yanchor: 'bottom', yshift: 4, xanchor: 'left', text: '输入节点加单位阶跃时输出节点的响应', showarrow: false, font: { size: 12, color: c.ink2 } }] },
  ], [d, c])
  return <Plot id="sfg-step" title="总传递函数的阶跃响应" data={tr as any[]} layout={lay} rev={d.expr} empty={d.step ? '' : '在右侧“环节定义”中给出各增益的传递函数后，这里显示阶跃响应'} />
}

const E = (t: string): SfgEdge[] => t.split(' ').map((q) => { const [a, b, g] = q.split(','); return { a, b, g } })
const PRESETS: [string, Project['sfg']][] = [
  ['单回路负反馈', { edges: E('R,E,1 E,C,G1 C,E,-H1'), src: 'R', dst: 'C', defs: 'G1 = K/(s(s+2)); H1 = 1', params: { K: 5 } }],
  ['多回路反馈', { edges: E('R,E,1 E,x1,G1 x1,x2,G2 x2,C,G3 x2,E,-H1 C,x1,-H2 C,E,-1'), src: 'R', dst: 'C', defs: 'G1 = K; G2 = 1/(s+1); G3 = 1/s; H1 = 0.5; H2 = 0.2', params: { K: 4 } }],
  ['含互不接触回路', { edges: E('R,x1,1 x1,x2,G1 x2,x3,G2 x3,x4,G3 x4,C,1 x2,x1,-H1 x4,x3,-H2 x1,x4,G4'), src: 'R', dst: 'C', defs: 'G1 = 2/(s+1); G2 = 1; G3 = 3/(s+2); G4 = 0.5; H1 = 1; H2 = 1', params: {} }],
  ['两条前向通路', { edges: E('R,E,1 E,x1,G1 x1,x2,G2 x2,C,G3 x1,C,G4 C,E,-H1 x2,x1,-H2'), src: 'R', dst: 'C', defs: 'G1 = 5; G2 = 1/(s+1); G3 = 1/s; G4 = 0.2; H1 = 1; H2 = 0.3', params: {} }],
  ['顺馈补偿', { edges: E('R,E,1 E,x1,G1 R,x1,G3 x1,C,G2 C,E,-1'), src: 'R', dst: 'C', defs: 'G1 = 4; G2 = 2/(s(s+3)); G3 = 0.5s/(0.05s+1)', params: {} }],
  ['扰动作用下的输出', { edges: E('N,x1,1 E,x1,G1 x1,C,G2 C,E,-H1'), src: 'N', dst: 'C', defs: 'G1 = K; G2 = 1/(s(s+1)); H1 = 1', params: { K: 4 } }],
]

function Cell({ value, label, onCommit, className }: { value: string; label: string; onCommit: (v: string) => void; className?: string }) {
  const [t, setT] = useState<string | null>(null)
  const done = () => {
    if (t !== null && t.trim() !== value) onCommit(t.trim())
    setT(null)
  }
  return <input aria-label={label} value={t ?? value} spellCheck={false} autoComplete="off" onChange={(e) => setT(e.target.value)} onBlur={done} onKeyDown={(e) => e.key === 'Enter' && done()} className={cx('h-7 min-w-0 rounded border border-line2 bg-panel px-1.5 font-[Consolas,Menlo,monospace] text-sm outline-none focus:border-accent', className)} />
}

export default function SfgModule() {
  const p = useProject((s) => s.p)
  const up = useProject((s) => s.up)
  const go = useUi((s) => s.go)
  const { data: d, error } = useSfg(p)
  const q = p.sfg
  const set = (x: Partial<Project['sfg']>, key?: string) => up({ sfg: x }, key)
  const [sel, setSel] = useState<string | null>(null)
  const [defs, setDefs] = useState(q.defs)
  useEffect(() => setDefs(q.defs), [q.defs])
  useEffect(() => setSel(null), [q.edges, q.src, q.dst])
  const edit = (i: number, x: Partial<SfgEdge>) => set({ edges: q.edges.map((e, k) => (k === i ? { ...e, ...x } : e)) })
  const names = [...new Set(q.edges.flatMap((e) => [e.a, e.b]))].filter(Boolean)
  const opts = (v: string) => (names.includes(v) ? names : [v, ...names]).map((n) => ({ v: n, t: n || '未选择' }))
  const ok = d && !error
  const item = sel && ok ? (sel[0] === 'P' ? d.paths : d.loops)[Number(sel.slice(1))] : null
  const load = () => {
    up({ system: { mode: 'expr', expr: d.expr, h: '1', params: Object.fromEntries(d.names.map((n: string) => [n, q.params[n] ?? 1])) }, time: { source: 'system', loop: 'open' }, ranges: {} })
    toast('ok', '总传递函数已作为 G(s) 载入，时域分析按“开环 G(s)”显示其响应')
    go('time')
  }
  const Row = ({ id, sym, x, extra }: { id: string; sym: string; x: any; extra?: string }) => (
    <button type="button" aria-pressed={sel === id} onClick={() => setSel(sel === id ? null : id)} className={cx('flex w-full flex-wrap items-center gap-x-4 gap-y-1 rounded-md border px-2.5 py-1.5 text-left', sel === id ? 'border-accent bg-accent-soft' : 'border-transparent hover:bg-hover')}>
      <Tex tex={`${sym}=${x.latex}`} />
      <span className="text-sm text-ink3"><Tex tex={x.via} /></span>
      {extra && <Tex tex={extra} />}
    </button>
  )
  return (
    <Frame
      module="sfg"
      title="信号流图"
      toolbar={
        <>
          <Select label="典型结构" value="" onChange={(v) => { const x = PRESETS.find(([t]) => t === v); if (x) set(x[1]) }} options={[{ v: '', t: '典型结构…' }, ...PRESETS.map(([t]) => ({ v: t, t }))]} />
          <Button onClick={load} disabled={!ok || !d.dynamic} title={ok && !d.dynamic ? '总增益不含 s，请先填写环节定义' : '把总传递函数送到其他模块分析'}>载入总传递函数<ArrowRight size={14} /></Button>
        </>
      }
      main={
        <Split
          dir="y"
          init={0.5}
          a={<SfgGraph p={p} id="sfg" on={item?.edges ?? null} />}
          b={
            <Split
              dir="x"
              init={0.58}
              a={
                <div className="h-full overflow-auto px-3 py-2">
                  {ok && (
                    <>
                      <div className="text-xs text-ink3">前向通路 {d.paths.length} 条。点击任意一项，可在图上高亮。</div>
                      {d.paths.map((x: any, i: number) => <Row key={i} id={`P${i}`} sym={`P_{${i + 1}}`} x={x} extra={`\\Delta_{${i + 1}}=${x.delta}`} />)}
                      {!d.paths.length && <Notice tone="warn">从输入节点沿箭头方向到不了输出节点，总增益为 0。</Notice>}
                      <div className="mt-2 text-xs text-ink3">单独回路 {d.loops.length} 个</div>
                      {d.loops.map((x: any, i: number) => <Row key={i} id={`L${i}`} sym={`L_{${i + 1}}`} x={x} />)}
                      {d.groups.map((g: number[][], k: number) => (
                        <div key={k} className="mt-2 text-sm text-ink2">每 {k + 2} 个互不接触：<Tex tex={g.map((t) => t.map((i) => `L_{${i + 1}}`).join('')).join(',\\ ')} /></div>
                      ))}
                      {d.loops.length > 1 && !d.groups.length && <div className="mt-2 text-sm text-ink2">任意两个回路都相互接触。</div>}
                      <div className="mt-2 border-t border-line pt-2"><Tex block tex={`\\Delta=${d.delta}`} /><Tex block tex={`${d.lhs}=${d.T}`} /></div>
                    </>
                  )}
                </div>
              }
              b={ok ? <SfgStep d={d} /> : <div />}
            />
          }
        />
      }
      panel={
        <>
          <Section title="支路">
            <div className="grid grid-cols-[1fr_auto_1fr_1.6fr_auto] items-center gap-1 text-xs text-ink3">
              <span>起点</span><span /><span>终点</span><span>增益</span><span />
              {q.edges.map((e, i) => (
                <div key={i} className="contents">
                  <Cell label={`支路 ${i + 1} 起点`} value={e.a} onCommit={(a) => edit(i, { a })} />
                  <ArrowRight size={12} />
                  <Cell label={`支路 ${i + 1} 终点`} value={e.b} onCommit={(b) => edit(i, { b })} />
                  <Cell label={`支路 ${i + 1} 增益`} value={e.g} onCommit={(g) => edit(i, { g: g || '1' })} />
                  <IconBtn label={`删除支路 ${i + 1}`} disabled={q.edges.length < 2} onClick={() => set({ edges: q.edges.filter((_, k) => k !== i) })}><X size={13} /></IconBtn>
                </div>
              ))}
            </div>
            <Button onClick={() => set({ edges: [...q.edges, { a: q.dst, b: q.edges[0].b, g: '-1' }] })}><Plus size={14} />添加支路</Button>
            {error && <Notice tone="bad">{error.message}</Notice>}
            <div className="grid grid-cols-2 gap-2 pt-1 text-sm text-ink2">
              <label>输入节点<Select className="w-full" label="输入节点" value={q.src} onChange={(src) => set({ src })} options={opts(q.src)} /></label>
              <label>输出节点<Select className="w-full" label="输出节点" value={q.dst} onChange={(dst) => set({ dst })} options={opts(q.dst)} /></label>
            </div>
            <p className="text-xs text-ink3">增益可以是符号（G1、-H1）、数字或传递函数（K/(s+1)）。</p>
          </Section>
          <Section title="环节定义">
            <textarea aria-label="环节定义" rows={5} value={defs.split(/;\s*/).join('\n')} spellCheck={false} onChange={(e) => setDefs(e.target.value.split('\n').join(';'))} onBlur={() => defs !== q.defs && set({ defs })} placeholder={'G1 = 10/(s+1)\nH1 = 0.5'} className="w-full resize-y rounded-md border border-line2 bg-panel px-2 py-1.5 font-[Consolas,Menlo,monospace] text-sm outline-none focus:border-accent" />
            <p className="text-xs text-ink3">每行写一个，点击别处后生效。留空时只做符号推导。</p>
            {ok && (d.dynamic || q.defs.trim()) && d.names.map((n: string) => (
              <Slider key={n} auto={!p.ranges['sfg:' + n]} label={paramText(n)} tex={paramTex(n)} value={q.params[n] ?? 1} {...(p.ranges['sfg:' + n] ?? defaultRange(n, q.params[n] ?? 1))} onChange={(v) => set({ params: { ...q.params, [n]: v } }, 'sfg-' + n)} onRange={(min, max) => up({ ranges: { ...p.ranges, ['sfg:' + n]: { min, max } } })} />
            ))}
          </Section>
          {ok && d.dynamic && (
            <Section title="总传递函数" right={<Badge tone={stTone(d.stability.state)}>{stText(d.stability.state)}</Badge>}>
              <Tex block tex={`${d.lhs}=${d.sub}`} />
              <div className="py-1 text-sm"><div className="text-xs text-ink3">极点</div><RootList roots={d.poles} /></div>
              <Metric name="互不接触回路" value={d.groups.length ? `${d.groups[0].length} 对` : '无'} />
            </Section>
          )}
        </>
      }
    />
  )
}
