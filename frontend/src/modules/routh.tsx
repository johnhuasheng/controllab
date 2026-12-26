import { Pause, Play, SkipBack, SkipForward } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Frame } from '../components/Frame'
import { Plot, axis } from '../components/Plot'
import { Split } from '../components/Split'
import { Tex } from '../components/Tex'
import { Badge, Button, Check, IconBtn, Metric, Notice, Num, Section, Slider, cx, stText, stTone } from '../components/ui'
import { api, toNum, useCompute } from '../lib/api'
import { fmt, fmtC, paramTex, paramText } from '../lib/fmt'
import { usePalette } from '../lib/theme'
import type { Project } from '../lib/types'
import { useProject } from '../store/project'
import { toast } from '../store/ui'
import { RootList, defaultRange } from './common'

const useRouth = (p: Project) => useCompute('/routh', p.routh)

export function RootChart({ p, id }: { p: Project; id: string }) {
  const c = usePalette()
  const { data: d } = useRouth(p)
  const [tr, lay] = useMemo(() => {
    const rs = d?.roots ?? []
    const R = Math.max(1e-6, ...rs.map((r: any) => Math.max(Math.abs(r.re), Math.abs(r.im)))) * 1.3
    const ok = rs.filter((r: any) => r.re < -1e-9)
    const bad = rs.filter((r: any) => r.re >= -1e-9)
    const m = (q: any[], name: string, color: string) => ({ x: q.map((r) => r.re), y: q.map((r) => r.im), name, mode: 'markers', marker: { symbol: 'x-thin', size: 13, line: { width: 2.5, color } }, text: q.map((r) => fmtC(r)), hovertemplate: '%{text}<extra></extra>' })
    return [[m(ok, '左半平面特征根', c.s[0]), m(bad, '虚轴及右半平面特征根', c.s[7])], { showlegend: true, xaxis: axis(c, '实轴 σ (1/s)', { range: [-R, R] }), yaxis: axis(c, '虚轴 jω (rad/s)', { scaleanchor: 'x' }), shapes: [{ type: 'rect', xref: 'x', yref: 'paper', x0: 0, x1: 1e3 * R, y0: 0, y1: 1, fillcolor: c.dark ? 'rgba(239,129,130,.07)' : 'rgba(179,41,44,.05)', line: { width: 0 }, layer: 'below' }] }]
  }, [d, c])
  return <Plot id={id} title="特征根分布图" data={tr as any[]} layout={lay} rev={p.routh.text} />
}

function Region({ p, d }: { p: Project; d: any }) {
  const c = usePalette()
  const [a, b] = d.free
  const [rx, setRx] = useState({ min: 0, max: 10 })
  const [ry, setRy] = useState({ min: 0, max: 10 })
  const { data: g, error } = useCompute('/routh/region', { text: p.routh.text, params: p.routh.params, x: { name: a, ...rx }, y: { name: b, ...ry } })
  const [tr, lay] = useMemo(() => [
    g ? [
      { type: 'heatmap', x: g.x, y: g.y, z: g.max_re.map((r: any[]) => r.map((v) => (v == null ? null : v < 0 ? 1 : 0))), zmin: 0, zmax: 1, showscale: false, colorscale: [[0, c.dark ? '#33232a' : '#f7e4e4'], [0.499, c.dark ? '#33232a' : '#f7e4e4'], [0.5, c.dark ? '#1c4730' : '#c3e6d0'], [1, c.dark ? '#1c4730' : '#c3e6d0']], hovertemplate: `${paramText(a)}=%{x:.4g}，${paramText(b)}=%{y:.4g}<extra></extra>`, name: '稳定域' },
      { type: 'contour', x: g.x, y: g.y, z: g.max_re, contours: { start: 0, end: 0, size: 1, coloring: 'lines' }, line: { width: 2.5 }, colorscale: [[0, c.good], [1, c.good]], showscale: false, hoverinfo: 'skip', name: '临界边界' },
      { x: [p.routh.params[a] ?? 1], y: [p.routh.params[b] ?? 1], mode: 'markers', marker: { size: 11, symbol: 'diamond', color: c.s[7], line: { width: 1.5, color: c.bg } }, name: '当前参数', hovertemplate: '当前参数<extra></extra>' },
    ] : [],
    { xaxis: axis(c, paramText(a)), yaxis: axis(c, paramText(b)), margin: { l: 58, r: 18, t: 28, b: 44 }, annotations: [{ xref: 'paper', yref: 'paper', x: 0, y: 1, yanchor: 'bottom', yshift: 3, xanchor: 'left', text: '绿色为稳定域，红色为不稳定域，绿线为临界边界', showarrow: false, font: { size: 11, color: c.ink2 } }] },
  ], [g, c, a, b, p.routh.params])
  return (
    <div className="flex h-full flex-col">
      <div className="flex flex-wrap items-center gap-2 border-b border-line px-3 py-1.5 text-sm">
        {([[a, rx, setRx], [b, ry, setRy]] as const).map(([n, r, set]) => (
          <span key={n} className="flex items-center gap-1">
            {paramText(n)}
            <Num width="4rem" label={n + ' 最小值'} value={r.min} onChange={(v) => v !== null && v < r.max && set({ ...r, min: v })} />～
            <Num width="4rem" label={n + ' 最大值'} value={r.max} onChange={(v) => v !== null && v > r.min && set({ ...r, max: v })} />
          </span>
        ))}
      </div>
      {error && <Notice tone="bad">{error.message}</Notice>}
      <Plot id="routh-region" title="两参数稳定域" data={tr as any[]} layout={lay} className="min-h-0 w-full flex-1" />
    </div>
  )
}

function Table({ d, n, sel, onSel }: { d: any; n: number; sel: [number, number] | null; onSel: (v: [number, number]) => void }) {
  let idx = 0
  return (
    <table className="mx-auto border-collapse text-[1.05rem]">
      <tbody>
        {d.rows.map((r: any, i: number) => {
          const flip = d.where.includes(i) && n >= 1e6
          return (
            <tr key={i}>
              <th scope="row" className="border-r-2 border-line2 px-4 py-2 text-ink2">
                <Tex tex={`s^{${r.power}}`} />
              </th>
              {Array.from({ length: d.width }, (_, j) => {
                const has = j < r.cells.length
                const at = i < 2 ? -1 : has ? idx++ : -1
                const show = has && (i < 2 || at < n)
                const cur = at === n - 1
                const sg = j === 0 ? r.sign : null
                return (
                  <td key={j} className="p-0.5">
                    {has && (
                      <button
                        type="button"
                        disabled={!show || i < 2}
                        onClick={() => onSel([i, j])}
                        className={cx('flex min-h-11 min-w-20 items-center justify-center gap-2 rounded-md border px-3 py-1.5', !show ? 'border-dashed border-line text-transparent' : j === 0 && flip ? 'border-bad bg-bad-soft' : sel?.[0] === i && sel[1] === j ? 'border-accent bg-accent-soft' : cur ? 'border-accent bg-accent-soft' : j === 0 ? 'border-line2 bg-sunken' : 'border-transparent hover:bg-hover')}
                      >
                        {show ? <Tex tex={r.cells[j]} /> : '·'}
                        {show && sg != null && <span className={cx('text-xs', sg < 0 ? 'text-bad' : 'text-good')}>{sg > 0 ? '＋' : sg < 0 ? '－' : '0'}</span>}
                      </button>
                    )}
                  </td>
                )
              })}
              <td className="pl-3 text-left text-xs text-ink3">
                {r.kind === 'aux' && '全零行，由辅助方程求导得到'}
                {r.eps && '首列为 0，以 ε→0⁺ 代替'}
                {flip && <span className="font-medium text-bad">符号变化</span>}
              </td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}

export default function RouthModule() {
  const p = useProject((s) => s.p)
  const up = useProject((s) => s.up)
  const { data: d, error } = useRouth(p)
  const [txt, setTxt] = useState(p.routh.text)
  const [prev, setPrev] = useState(p.routh.text)
  if (prev !== p.routh.text) {
    setPrev(p.routh.text)
    setTxt(p.routh.text)
  }
  const total = useMemo(() => (d ? d.rows.slice(2).reduce((a: number, r: any) => a + r.cells.length, 0) : 0), [d])
  const [n, setN] = useState(1e6)
  const [play, setPlay] = useState(false)
  const [sel, setSel] = useState<[number, number] | null>(null)
  useEffect(() => {
    setN(1e6)
    setPlay(false)
    setSel(null)
  }, [d?.charLatex])
  useEffect(() => {
    if (!play) return
    if (n >= total) {
      setPlay(false)
      setN(1e6)
      return
    }
    const t = setTimeout(() => setN(n + 1), 1500)
    return () => clearTimeout(t)
  }, [play, n, total])
  const done = n >= 1e6
  // 当前步对应的单元格
  const cur = useMemo(() => {
    if (!d) return null
    if (sel) return sel
    if (done) return null
    let k = 0
    for (let i = 2; i < d.rows.length; i++) for (let j = 0; j < d.rows[i].cells.length; j++) if (k++ === n - 1) return [i, j] as [number, number]
    return null
  }, [d, n, sel, done])
  const names: string[] = d?.names ?? []
  const free: string[] = d?.free ?? []
  const fromSystem = async () => {
    try {
      const { closedCoeffs } = await api('/tf/char', { system: p.system })
      up({ routh: { text: closedCoeffs.text, params: { ...p.system.params }, free: null } })
      toast('ok', '已载入当前系统的闭环特征方程')
    } catch (e) {
      toast('error', (e as Error).message)
    }
  }
  const apply = () => txt.trim() && txt !== p.routh.text && up({ routh: { text: txt }, ranges: {} })
  return (
    <Frame
      module="routh"
      title="劳斯判据"
      toolbar={
        <div className="flex items-center gap-1">
          <Button onClick={() => { setSel(null); setN(1); setPlay(true) }} disabled={!total}>
            <Play size={14} />
            逐步计算
          </Button>
          <IconBtn label="上一步" disabled={done ? total === 0 : n <= 1} onClick={() => { setPlay(false); setSel(null); setN(done ? total - 1 : n - 1) }}><SkipBack size={14} /></IconBtn>
          <IconBtn label={play ? '暂停' : '继续'} disabled={done} onClick={() => setPlay(!play)}>{play ? <Pause size={14} /> : <Play size={14} />}</IconBtn>
          <IconBtn label="下一步" disabled={done} onClick={() => { setPlay(false); setSel(null); setN(n >= total ? 1e6 : n + 1) }}><SkipForward size={14} /></IconBtn>
          {!done && <span className="num text-xs text-ink3">{n}/{total}</span>}
        </div>
      }
      main={
        <Split
          dir="y"
          init={0.62}
          a={
            <div className="h-full overflow-auto px-4 py-3">
              <div className="mx-auto max-w-4xl">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-md text-ink2">D(s) =</span>
                  <input aria-label="特征多项式" value={txt} spellCheck={false} onChange={(e) => setTxt(e.target.value)} onBlur={apply} onKeyDown={(e) => e.key === 'Enter' && apply()} className="h-9 min-w-48 flex-1 rounded-md border border-line2 bg-panel px-2.5 font-[Consolas,Menlo,monospace] text-md outline-none focus:border-accent" />
                  <Button onClick={() => void fromSystem()}>取当前系统的特征方程</Button>
                </div>
                <p className="mt-1 text-xs text-ink3">可输入多项式（s^3+6s^2+11s+6+K）或降幂系数（1, 6, 11, 6+K），可以含参数。</p>
                {error && <div className="mt-2"><Notice tone="bad">{error.message}</Notice></div>}
                {d && !error && (
                  <div className="mt-3 space-y-3">
                    <Tex block tex={`D(s)=${d.charLatex}=0`} className="text-center text-[1.1rem]" />
                    <div className="overflow-x-auto"><Table d={d} n={n} sel={sel} onSel={(s) => setSel(s)} /></div>
                    <div className="min-h-12 text-center">
                      {cur && d.rows[cur[0]].formulas[cur[1]] ? (
                        <div className="rounded-md bg-sunken py-2">
                          <span className="text-xs text-ink3">第 s<sup>{d.rows[cur[0]].power}</sup> 行第 {cur[1] + 1} 列</span>
                          <Tex block tex={d.rows[cur[0]].formulas[cur[1]]} className="text-[1.1rem]" />
                        </div>
                      ) : (
                        <p className="text-sm text-ink3">点击表中任意元素可查看它的计算公式。</p>
                      )}
                    </div>
                  </div>
                )}
              </div>
            </div>
          }
          b={d && free.length === 2 ? <Split dir="x" init={0.5} a={<RootChart p={p} id="routh-roots" />} b={<Region p={p} d={d} />} /> : <RootChart p={p} id="routh-roots" />}
        />
      }
      panel={
        <>
          {names.length > 0 && (
            <Section title="参数">
              {names.map((x) => (
                <div key={x}>
                  <Slider auto={!p.ranges['routh:' + x]} label={paramText(x)} tex={paramTex(x)} value={p.routh.params[x] ?? 1} {...(p.ranges['routh:' + x] ?? defaultRange(x, p.routh.params[x] ?? 1))} onChange={(v) => up({ routh: { params: { ...p.routh.params, [x]: v } } }, 'routh-' + x)} onRange={(min, max) => up({ ranges: { ...p.ranges, ['routh:' + x]: { min, max } } })} />
                  <Check on={free.includes(x)} onChange={(v) => up({ routh: { free: v ? [...free, x] : free.filter((q) => q !== x) } })}>在表中保留符号 {paramText(x)}</Check>
                </div>
              ))}
            </Section>
          )}
          <Section title="判断结果" right={d?.stability && <Badge tone={stTone(d.stability.state)}>{stText(d.stability.state)}</Badge>}>
            {d && (
              <>
                <p className="text-sm text-ink2">{d.stability?.text}{names.length > 0 && free.length > 0 ? '（按当前参数值）' : ''}</p>
                {d.changes >= 0 && <Metric name="首列符号变化次数" value={d.changes} tone={d.changes ? 'bad' : 'good'} />}
                {d.changes >= 0 && <Metric name="右半平面特征根" value={`${d.changes} 个`} tone={d.changes ? 'bad' : 'good'} />}
                <div className="py-1 text-sm"><div className="text-xs text-ink3">特征根</div><RootList roots={d.roots} /></div>
                {d.auxRoots.length > 0 && <div className="py-1 text-sm"><div className="text-xs text-ink3">辅助方程的对称根</div><RootList roots={d.auxRoots} /></div>}
                {d.events.some((e: any) => e.type === 'zero_first') && <Notice>出现首列为零，用小正数 ε 代替后继续计算。</Notice>}
                {d.events.some((e: any) => e.type === 'zero_row') && <Notice>出现整行为零，用上一行构造辅助方程并求导代替该行。</Notice>}
              </>
            )}
          </Section>
          {d?.range && (
            <Section title={`${paramText(free[0])} 的稳定范围`}>
              {d.range.conditions.map((q: any) => <div key={q.power} className="flex items-center gap-3 text-sm"><span className="w-14 text-ink3">s<sup>{q.power}</sup> 行</span><Tex tex={q.latex} /></div>)}
              <div className="rounded-md bg-good-soft px-2 py-2 text-center text-good">
                {d.range.ranges.length ? <Tex tex={d.range.ranges.map((r: any) => r.latex).join('\\ \\text{或}\\ ')} /> : '不存在稳定范围'}
              </div>
              {d.range.ranges.map((r: any, i: number) => [['lo', r.lo, r.loW], ['hi', r.hi, r.hiW]].map(([k, v, w]) => w && Number.isFinite(toNum(v)) && <Metric key={`${i}${k}`} name={`${paramText(free[0])}=${fmt(v)} 时临界振荡频率`} value={fmt(w)} unit="rad/s" />))}
            </Section>
          )}
          {d?.conditions && (
            <Section title="稳定条件（同时成立）">
              {d.conditions.map((q: any) => <div key={q.power} className="flex items-center gap-3 py-0.5 text-sm"><span className="w-14 text-ink3">s<sup>{q.power}</sup> 行</span><Tex tex={q.latex} /></div>)}
            </Section>
          )}
        </>
      }
    />
  )
}
