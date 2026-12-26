import { useMemo } from 'react'
import { ErrorBox, Frame } from '../components/Frame'
import { Plot, axis } from '../components/Plot'
import { Split } from '../components/Split'
import { Tex } from '../components/Tex'
import { Badge, Check, Field, Metric, Notice, Num, Section, Segmented, Select, Slider, stText, stTone } from '../components/ui'
import { toNum, useCompute } from '../lib/api'
import { fmt, fmtC, paramTex, paramText } from '../lib/fmt'
import { useMobile, usePalette } from '../lib/theme'
import type { Project } from '../lib/types'
import { useProject } from '../store/project'
import { ExprInput, SystemCard, defaultRange } from './common'

export const dzBody = (p: Project) => (p.dz.source === 'gz' ? { dz: p.dz } : { dz: p.dz, system: p.system })
const useDz = (p: Project) => useCompute('/dz', dzBody(p))

/** 输出响应：采样点、采样点之间的真实输出，以及去掉采样器的连续系统 */
export function DzResponse({ p, id }: { p: Project; id: string }) {
  const c = usePalette()
  const { data: d, error } = useDz(p)
  const s = d?.sim
  const [tr, lay] = useMemo(() => {
    const l: any = { showlegend: true, hovermode: 'closest', margin: { l: 58, r: 18, t: 34, b: 40 }, xaxis: axis(c, '时间 t (s)'), yaxis: axis(c, '输出 c(t)') }
    if (!s) return [[], l]
    const T = s.tk[s.N]
    l.xaxis.range = [0, T]
    const t: any[] = [{ x: s.t ?? s.tk, y: s.rt ?? s.r, mode: 'lines', name: '参考输入 r', line: { color: c.muted, width: 1.3, dash: 'dash' }, hoverinfo: 'skip' }]
    if (s.yc && !(d.contStable === 'unstable' && d.stability.state !== 'unstable')) t.push({ x: s.yc.t, y: s.yc.y, mode: 'lines', name: '连续系统', line: { color: c.s[2], width: 1.8, dash: 'dash' }, hovertemplate: 't=%{x:.4g} s<br>c=%{y:.4g}<extra>连续系统</extra>' })
    if (s.t) t.push({ x: s.t, y: s.y, mode: 'lines', name: '采样系统 c(t)', line: { color: c.s[0], width: 2.4 }, hovertemplate: 't=%{x:.4g} s<br>c=%{y:.4g}<extra>采样系统</extra>' })
    t.push({ x: s.tk, y: s.c, mode: s.t ? 'markers' : 'lines+markers', name: '采样时刻 c(kT)', line: { color: c.grid, width: 1.2, dash: 'dot' }, marker: { color: c.s[1], size: s.N > 80 ? 5 : 8, line: { width: 1, color: c.bg } }, customdata: s.k, hovertemplate: 'k=%{customdata}<br>t=%{x:.4g} s<br>c=%{y:.5g}<extra>采样时刻</extra>' })
    return [t, l]
  }, [s, c, d])
  return (
    <div className="relative h-full">
      <ErrorBox error={error} />
      <Plot id={id} title="采样系统输出响应" data={tr} layout={lay} rev={`${p.dz.input}${s?.tk[s.N]}`} />
    </div>
  )
}

/** 作用于对象的信号：零阶保持器输出的阶梯波，或理想采样的脉冲强度 */
function DzHold({ p, id }: { p: Project; id: string }) {
  const c = usePalette()
  const { data: d } = useDz(p)
  const s = d?.sim
  const zoh = p.dz.source === 'plant' && p.dz.hold === 'zoh'
  const [tr, lay] = useMemo(() => {
    const l: any = { showlegend: true, margin: { l: 58, r: 18, t: 34, b: 44 }, xaxis: axis(c, '时间 t (s)'), yaxis: axis(c, zoh ? '保持器输出' : '误差采样值') }
    if (!s) return [[], l]
    l.xaxis.range = [0, s.tk[s.N]]
    const stem = { x: s.tk.flatMap((t: number) => [t, t, null]), y: s.e.flatMap((e: number) => [0, e, null]), mode: 'lines', showlegend: false, hoverinfo: 'skip', line: { color: c.s[1], width: 1.6 } }
    const pts = { x: s.tk, y: s.e, mode: 'markers', name: '误差采样值 e(kT)', marker: { color: c.s[1], size: s.N > 80 ? 4 : 7 }, customdata: s.k, hovertemplate: 'k=%{customdata}<br>e=%{y:.5g}<extra></extra>' }
    return [zoh ? [{ x: s.tk, y: s.e, mode: 'lines', name: '保持器输出 u(t)', line: { color: c.s[0], width: 2.2, shape: 'hv' }, hoverinfo: 'skip' }, pts] : [stem, pts], l]
  }, [s, c, zoh])
  return <Plot id={id} title={zoh ? '零阶保持器输出' : '误差采样序列'} data={tr} layout={lay} rev={`${p.dz.input}${s?.tk[s.N]}`} />
}

export function DzPlane({ p, id }: { p: Project; id: string }) {
  const c = usePalette()
  const { data: d } = useDz(p)
  const [tr, lay] = useMemo(() => {
    const all = d ? [...d.roots, ...d.poles, ...d.zeros] : []
    // 过远的开环零点不参与定标，否则单位圆会缩得看不清
    const R = Math.min(4, Math.max(1, ...all.map((r: any) => r.abs))) * 1.25
    const a = Array.from({ length: 181 }, (_, i) => (i * Math.PI) / 90)
    const m = (q: any[], name: string, color: string, symbol: string, size: number) => ({ x: q.map((r) => r.re), y: q.map((r) => r.im), name, mode: 'markers', marker: { symbol, size, color: symbol === 'circle-open' ? color : undefined, line: { width: 2.4, color } }, text: q.map((r) => `${fmtC(r)}<br>|z|=${fmt(r.abs)}`), hovertemplate: '%{text}<extra>' + name + '</extra>' })
    const t = [
      { x: a.map(Math.cos), y: a.map(Math.sin), mode: 'lines', name: '单位圆', line: { color: c.good, width: 1.8 }, fill: 'toself', fillcolor: c.dark ? 'rgba(70,170,110,.09)' : 'rgba(40,150,80,.07)', hoverinfo: 'skip' },
      ...(d?.locus?.branches ?? []).map((b: any, i: number) => ({ x: b.re, y: b.im, mode: 'lines', name: `根轨迹（${paramText(d.locus.name)}：0→∞）`, legendgroup: 'loc', showlegend: i === 0, line: { color: c.s[1], width: 1.6 }, text: d.locus.K.map((k: any) => `${paramText(d.locus.name)}=${fmt(k)}`), hovertemplate: '%{text}<br>%{x:.4g}, %{y:.4g}<extra>根轨迹</extra>' })),
      ...(d?.locus?.cross.length ? [{ x: d.locus.cross.flatMap((q: any) => [q.re, q.re]), y: d.locus.cross.flatMap((q: any) => [q.im, -q.im]), mode: 'markers', name: '临界点', marker: { size: 9, color: c.bg, line: { width: 2, color: c.s[1] } }, text: d.locus.cross.flatMap((q: any) => Array(2).fill(`${paramText(d.locus.name)}=${fmt(q.K)}`)), hovertemplate: '%{text}<extra>穿过单位圆</extra>' }] : []),
      ...(d ? [m(d.zeros, '开环零点', c.muted, 'circle-open', 9), m(d.poles, '开环极点', c.muted, 'x-thin', 9), m(d.roots, '闭环极点', d.stability.state === 'stable' ? c.s[0] : c.s[7], 'x-thin', 13)] : []),
    ]
    return [t, { showlegend: true, margin: { l: 58, r: 18, t: 34, b: 44 }, xaxis: axis(c, '实轴', { range: [-R, R] }), yaxis: axis(c, '虚轴', { scaleanchor: 'x', range: [-R, R] }) }]
  }, [d, c])
  return <Plot id={id} title="z 平面根轨迹与极点" data={tr as any[]} layout={lay} rev={p.dz.source} />
}

export const DzFigure = ({ p, id }: { p: Project; id: string }) => <Split dir="y" stack={[190, 320]} init={0.52} a={<DzResponse p={p} id={id} />} b={<DzPlane p={p} id={id + '-z'} />} />

export default function DzModule() {
  const p = useProject((s) => s.p)
  const up = useProject((s) => s.up)
  const { data: d, error } = useDz(p)
  const mobile = useMobile()
  const q = p.dz
  const set = (x: Partial<Project['dz']>, key?: string) => up({ dz: x }, key)
  const plant = q.source === 'plant'
  const ok = d && !error
  const lim = toNum(d?.tLimit)
  const r = p.ranges['dz:T']
  const k = d?.constants
  const m = d?.metrics
  return (
    <Frame
      module="dz"
      title="离散系统"
      toolbar={
        <>
          <Select label="输入信号" value={q.input} onChange={(input) => set({ input })} options={[{ v: 'step', t: '阶跃 A·1(t)' }, { v: 'ramp', t: '斜坡 A·t' }, { v: 'parabola', t: '抛物线 A·t²/2' }]} />
          {plant && <Segmented label="保持器" value={q.hold} onChange={(hold) => set({ hold })} options={[{ v: 'zoh', t: '零阶保持器' }, { v: 'none', t: '无保持器' }]} />}
        </>
      }
      main={
        <div className="flex h-full min-h-0 flex-col">
          {ok && (
            <div className="max-h-[32%] shrink-0 overflow-auto border-b border-line px-3 py-2 text-center">
              <div className="flex flex-wrap items-center justify-center gap-x-8 gap-y-1">
                <Tex tex={`\\displaystyle ${d.unity ? 'G' : 'GH'}(z)=${d.latex.GH}`} />
                <Tex tex={`\\displaystyle \\Phi(z)=${d.latex.Phi}`} />
              </div>
            </div>
          )}
          <div className="min-h-0 flex-1">
            <Split dir="y" init={0.55} stack={mobile ? [260, 580] : undefined} a={<DzResponse p={p} id="dz" />} b={<Split dir="x" init={mobile ? 0.4 : 0.55} stack={200} a={<DzHold p={p} id="dz-hold" />} b={<DzPlane p={p} id="dz-z" />} />} />
          </div>
        </div>
      }
      panel={
        <>
          <Section title="开环来源">
            <Segmented full label="开环来源" value={q.source} onChange={(source) => set({ source })} options={[{ v: 'plant', t: '当前系统加采样' }, { v: 'gz', t: '直接输入 G(z)' }]} />
            {!plant && (
              <>
                <ExprInput label="开环脉冲传递函数 G(z)" value={q.gz} placeholder="例如 K(z+0.7)/((z-1)(z-0.4))" onCommit={(gz) => set({ gz })} />
                <p className="text-xs text-ink3">以 z 为变量，也可写成 z^-1 的形式，按单位反馈计算。</p>
                {(d?.names ?? []).map((n: string) => <Slider key={n} auto={!p.ranges['dz:' + n]} label={paramText(n)} tex={paramTex(n)} value={q.params[n] ?? 1} {...(p.ranges['dz:' + n] ?? defaultRange(n, q.params[n] ?? 1))} onChange={(v) => set({ params: { ...q.params, [n]: v } }, 'dz-' + n)} onRange={(min, max) => up({ ranges: { ...p.ranges, ['dz:' + n]: { min, max } } })} />)}
              </>
            )}
          </Section>
          {plant && <SystemCard />}
          {error && <Notice tone="bad">{error.message}</Notice>}
          <Section title="采样与仿真">
            <Slider auto={!r} label="采样周期 T" tex="T" unit="s" value={q.T} {...(r ?? defaultRange('T', q.T))} onChange={(T) => set({ T: Math.max(1e-4, T) }, 'dz-T')} onRange={(min, max) => up({ ranges: { ...p.ranges, 'dz:T': { min, max } } })} />
            {ok && Number.isFinite(lim) && <p className="text-xs text-ink3">当前参数下，采样周期小于 {fmt(lim)} s 时闭环稳定。</p>}
            <Field label="输入幅值 A"><Num label="输入幅值" value={q.amplitude} onChange={(v) => v && set({ amplitude: v })} /></Field>
            <Field label="仿真步数" hint="留空表示自动选择"><Num label="仿真步数" allowEmpty placeholder={`自动 ${d?.sim?.N ?? ''}`} width="6.5rem" min={0} max={2000} value={q.N || null} onChange={(v) => set({ N: Math.round(v ?? 0) })} /></Field>
            {plant && <Check on={q.compare} onChange={(compare) => set({ compare })}>与连续系统对比</Check>}
          </Section>
          <Section title="稳定性" right={ok && <Badge tone={stTone(d.stability.state)}>{stText(d.stability.state)}</Badge>}>
            {ok && (
              <>
                <p className="text-sm text-ink2">{d.stability.text}</p>
                <Tex block tex={`D(z)=${d.latex.D}=0`} />
                <table className="w-full text-sm">
                  <thead><tr className="text-left text-xs text-ink3"><th className="pb-1 font-normal">闭环极点</th><th className="pb-1 text-right font-normal">模</th></tr></thead>
                  <tbody>
                    {d.roots.filter((x: any) => x.im >= 0).map((x: any, i: number) => (
                      <tr key={i} className="border-t border-line/60">
                        <td className="num py-1">{x.im > 0 ? `${fmt(x.re)}±j${fmt(x.im)}` : fmt(x.re)}{x.mult > 1 && `（${x.mult} 重）`}</td>
                        <td className={`num py-1 text-right font-medium ${x.abs > 1 + 1e-9 ? 'text-bad' : x.abs > 1 - 1e-9 ? 'text-warn' : 'text-good'}`}>{fmt(x.abs)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {d.contStable && d.contStable !== d.stability.state && <Notice tone="warn">去掉采样器后的连续系统{stText(d.contStable)}，采样改变了系统的稳定性。</Notice>}
                {d.range && (
                  <div>
                    <div className="pt-1 text-xs text-ink3">{paramText(d.range.name)} 的稳定范围</div>
                    <div className="mt-1 rounded-md bg-good-soft px-2 py-2 text-center text-good">{d.range.latex.length ? <Tex tex={d.range.latex.join('\\ \\text{或}\\ ')} /> : '不存在稳定范围'}</div>
                  </div>
                )}
              </>
            )}
          </Section>
          <Section title="稳态误差">
            {ok && (
              <>
                <Metric name="系统型别" value={`${Math.max(0, k.type)} 型`} />
                <Metric name={<Tex tex="K_p" />} value={fmt(k.Kp)} />
                <Metric name={<Tex tex="K_v" />} value={fmt(k.Kv)} note="这里取 lim (z-1)G(z)，斜坡误差为 AT/Kv" />
                <Metric name={<Tex tex="K_a" />} value={fmt(k.Ka)} note="这里取 lim (z-1)²G(z)，抛物线误差为 AT²/Ka" />
                <Metric name="稳态误差" value={d.ess === null ? '系统不稳定，无定义' : fmt(d.ess)} />
              </>
            )}
          </Section>
          {ok && m && (
            <Section title="阶跃响应指标（按采样点）">
              <Metric name="稳态值" value={fmt(m.final)} />
              <Metric name="超调量 σ%" value={fmt(m.overshoot)} unit="%" />
              <Metric name="峰值时刻" value={m.peak_k === null ? '无峰值' : `${m.peak_k}T = ${fmt(m.peak_k * q.T)}`} unit={m.peak_k === null ? '' : 's'} />
              <Metric name="调节时间（±5%）" value={m.settling_k === null ? '超出仿真步数' : `${m.settling_k}T = ${fmt(m.settling_k * q.T)}`} unit={m.settling_k === null ? '' : 's'} />
              <p className="text-xs text-ink3">峰值可能出现在两个采样时刻之间，请以图中连续曲线为准。</p>
            </Section>
          )}
        </>
      }
    />
  )
}
