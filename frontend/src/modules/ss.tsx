import { ArrowRight, Import } from 'lucide-react'
import { useMemo, useState } from 'react'
import { ErrorBox, Frame } from '../components/Frame'
import { Plot, axis } from '../components/Plot'
import { Split } from '../components/Split'
import { Tex } from '../components/Tex'
import { Badge, Button, Field, Metric, Notice, Num, Section, Segmented, Select, Switch, cx, stText, stTone } from '../components/ui'
import { api, useCompute } from '../lib/api'
import { usePalette } from '../lib/theme'
import type { Project } from '../lib/types'
import { useProject } from '../store/project'
import { toast, useUi } from '../store/ui'
import { RootList } from './common'

export const useSs = (p: Project) => useCompute('/ss', p.ss)

const grid = (t: string) => t.trim().split(/[;；\n]/).filter((r) => r.trim()).map((r) => (/[,，]/.test(r) ? r.split(/[,，]/) : r.trim().split(/\s+/)).map((c) => c.trim()))
const text = (g: string[][]) => g.map((r) => r.join(', ')).join('; ')

/** 单元格在失去焦点或回车时提交；内容可以是小数或分数 */
function Cell({ value, label, onCommit }: { value: string; label: string; onCommit: (v: string) => void }) {
  const [txt, setTxt] = useState<string | null>(null)
  const commit = () => {
    const v = txt?.trim()
    setTxt(null)
    if (v && v !== value) onCommit(v)
  }
  return <input aria-label={label} value={txt ?? value} spellCheck={false} onFocus={(e) => e.target.select()} onChange={(e) => setTxt(e.target.value)} onBlur={commit} onKeyDown={(e) => e.key === 'Enter' && commit()} className="num h-8 w-16 rounded border border-line2 bg-panel px-1.5 text-center text-base outline-none focus:border-accent" />
}

export function MatrixInput({ name, value, rows, cols, onChange }: { name: string; value: string; rows: number; cols: number; onChange: (v: string) => void }) {
  const g = grid(value)
  const at = (i: number, j: number) => (g.length === 1 && rows > 1 && cols === 1 ? g[0][i] : g[i]?.[j]) ?? '0'
  const full = Array.from({ length: rows }, (_, i) => Array.from({ length: cols }, (_, j) => at(i, j)))
  return (
    <div className="flex items-center gap-2">
      <Tex tex={`${name}=`} />
      <div className="grid gap-1 rounded-md border-x-2 border-ink3 px-1.5 py-1" style={{ gridTemplateColumns: `repeat(${cols}, auto)` }}>
        {full.map((r, i) => r.map((v, j) => <Cell key={`${i}-${j}`} label={`${name} 第 ${i + 1} 行第 ${j + 1} 列`} value={v} onCommit={(x) => onChange(text(full.map((q, a) => q.map((w, b) => (a === i && b === j ? x : w)))))} />))}
      </div>
    </div>
  )
}

const SERIES = [['open', '原系统'], ['fb', '状态反馈'], ['obs', '带观测器的状态反馈']] as const

export function SsFigure({ p, id }: { p: Project; id: string }) {
  const c = usePalette()
  const { data: d, error } = useSs(p)
  const s = d?.sim
  const last = s && (s.obs ? 'obs' : s.fb ? 'fb' : 'open')
  const [ty, ly] = useMemo(() => {
    const lay: any = { showlegend: true, hovermode: 'x unified', margin: { l: 58, r: 18, t: 34, b: 40 }, xaxis: axis(c, '时间 t (s)'), yaxis: axis(c, '输出 y(t)') }
    if (!s) return [[], lay]
    lay.xaxis.range = [0, s.T]
    const T: any[] = s.r ? [{ x: [0, s.T], y: [s.r, s.r], mode: 'lines', name: '参考输入 r', line: { color: c.muted, width: 1.3, dash: 'dash' }, hoverinfo: 'skip' }] : []
    SERIES.forEach(([k, name], i) => {
      // 原系统发散时会把其余曲线压扁，已有闭环曲线时不再画出
      if (s[k] && !(k === 'open' && s.fb && d.stability.state === 'unstable')) T.push({ x: s.t, y: s[k].y, mode: 'lines', name, line: { color: c.s[i], width: k === last ? 2.6 : 1.8, dash: k === 'obs' ? 'dash' : 'solid' }, hovertemplate: '%{y:.4g}' })
    })
    return [T, lay]
  }, [s, c, d, last])
  const [tx, lx] = useMemo(() => {
    const lay: any = { showlegend: true, hovermode: 'x unified', margin: { l: 58, r: 18, t: 34, b: 44 }, xaxis: axis(c, '时间 t (s)'), yaxis: axis(c, '状态 x(t)') }
    if (!s || !last) return [[], lay]
    lay.xaxis.range = [0, s.T]
    const T: any[] = []
    s[last].x.forEach((y: number[], i: number) => T.push({ x: s.t, y, mode: 'lines', name: `x${i + 1}`, line: { color: c.s[i % 8], width: 2.2 }, hovertemplate: '%{y:.4g}' }))
    s[last].xh?.forEach((y: number[], i: number) => T.push({ x: s.t, y, mode: 'lines', name: `x̂${i + 1}（估计）`, line: { color: c.s[i % 8], width: 1.8, dash: 'dot' }, hovertemplate: '%{y:.4g}' }))
    return [T, lay]
  }, [s, c, last])
  const rev = `${s?.T}${last}`
  return (
    <div className="relative h-full">
      <ErrorBox error={error} />
      <Split dir="y" stack={190} init={0.5} a={<Plot id={id} title="输出响应" data={ty} layout={ly} rev={rev} />} b={<Plot id={id + '-x'} title={`状态响应（${SERIES.find(([k]) => k === last)?.[1] ?? ''}）`} data={tx} layout={lx} rev={rev} />} />
    </div>
  )
}

const PRESETS: [string, any][] = [
  ['串联积分器', { A: '0, 1; 0, 0', B: '0; 1', C: '1, 0', D: '0', poles: '-2±2j', opoles: '-8, -8', x0: '0.5, 0' }],
  ['二阶系统', { A: '0, 1; -2, -3', B: '0; 1', C: '1, 0', D: '0', poles: '-4±4j', opoles: '-15, -15', x0: '0.5, 0' }],
  ['不稳定系统', { A: '0, 1; 2, 1', B: '0; 1', C: '1, 0', D: '0', poles: '-2±2j', opoles: '-8, -8', x0: '0.5, 0' }],
  ['三阶系统', { A: '0, 1, 0; 0, 0, 1; -6, -11, -6', B: '0; 0; 1', C: '6, 0, 0', D: '0', poles: '-2±2j, -8', opoles: '-10, -11, -12', x0: '1, 0, 0' }],
  ['不完全能控', { A: '-1, 0; 0, -2', B: '1; 0', C: '1, 1', D: '0', poles: '-3, -4', opoles: '-8, -8', x0: '1, 1' }],
  ['倒立摆（线性化）', { A: '0, 1, 0, 0; 0, 0, -1.43, 0; 0, 0, 0, 1; 0, 0, 16.8, 0', B: '0; 0.952; 0; -1.43', C: '1, 0, 0, 0', D: '0', poles: '-2±1j, -4, -5', opoles: '-12, -13, -14, -15', x0: '0, 0, 0.1, 0' }],
]

/** 改变阶次时保留左上角原有元素 */
const resize = (q: Project['ss'], n: number) => {
  const f = (t: string, r: number, k: number) => {
    const g = grid(t)
    return text(Array.from({ length: r }, (_, i) => Array.from({ length: k }, (_, j) => g[i]?.[j] ?? '0')))
  }
  const cut = (t: string, d: (i: number) => string) => Array.from({ length: n }, (_, i) => d(i)).join(', ') || t
  return { A: f(q.A, n, n), B: f(q.B, n, 1), C: f(q.C, 1, n), x0: f(q.x0, 1, n), poles: cut(q.poles, (i) => String(-2 - i)), opoles: cut(q.opoles, (i) => String(-10 - i)) }
}

function PoleInput({ value, onCommit, label }: { value: string; onCommit: (v: string) => void; label: string }) {
  const [txt, setTxt] = useState<string | null>(null)
  const commit = () => {
    if (txt !== null && txt.trim() && txt !== value) onCommit(txt.trim())
    setTxt(null)
  }
  return (
    <label className="block text-sm text-ink2">
      {label}
      <input aria-label={label} value={txt ?? value} spellCheck={false} onChange={(e) => setTxt(e.target.value)} onBlur={commit} onKeyDown={(e) => e.key === 'Enter' && commit()} className="num mt-0.5 h-8 w-full rounded-md border border-line2 bg-panel px-2.5 text-base text-ink outline-none focus:border-accent" />
    </label>
  )
}

export default function SsModule() {
  const p = useProject((s) => s.p)
  const up = useProject((s) => s.up)
  const go = useUi((s) => s.go)
  const { data: d, error } = useSs(p)
  const q = p.ss
  const n = grid(q.A).length || 1
  const set = (patch: Partial<Project['ss']>, key?: string) => up({ ss: patch }, key)
  const load = async () => {
    try {
      const r = await api('/ss/from-tf', { system: p.system })
      const k = grid(r.A).length
      set({ ...r, x0: Array(k).fill('0').join(', '), poles: Array.from({ length: k }, (_, i) => -2 - i).join(', '), opoles: Array.from({ length: k }, (_, i) => -10 - i).join(', ') })
      toast('ok', '已按能控标准型写出 G(s) 的状态空间表达式')
    } catch (e) {
      toast('error', (e as Error).message)
    }
  }
  const toTf = async () => {
    try {
      const r = await api('/ss/to-tf', q)
      up({ system: { mode: 'coeff', num: r.num, den: r.den, h: '1' }, ranges: {} })
      toast('ok', '已作为开环传递函数载入，可用撤销恢复')
      go('tf')
    } catch (e) {
      toast('error', (e as Error).message)
    }
  }
  const ok = d && !error
  return (
    <Frame
      module="ss"
      title="状态空间"
      toolbar={
        <>
          <Select label="常用系统" value="" onChange={(v) => { const x = PRESETS.find(([t]) => t === v); if (x) set(x[1]) }} options={[{ v: '', t: '常用系统…' }, ...PRESETS.map(([t]) => ({ v: t, t }))]} />
          <Button onClick={() => void load()} title="把传递函数页的 G(s) 写成能控标准型"><Import size={14} />由 G(s) 生成</Button>
          <Button onClick={() => void toTf()} title="求出传递函数并载入其他模块" disabled={!ok}>转为传递函数<ArrowRight size={14} /></Button>
        </>
      }
      main={
        <Split
          dir="y"
          init={0.36}
          a={
            <div className="h-full overflow-auto px-4 py-3">
              <div className="mb-2 flex flex-wrap items-center gap-3">
                <Tex tex="\dot x=Ax+Bu,\quad y=Cx+Du" />
                <Field label="阶数"><Segmented label="阶数" value={n} onChange={(v) => set(resize(q, v))} options={[1, 2, 3, 4, 5, 6].map((v) => ({ v, t: String(v) }))} /></Field>
              </div>
              <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
                <MatrixInput name="A" value={q.A} rows={n} cols={n} onChange={(A) => set({ A })} />
                <MatrixInput name="B" value={q.B} rows={n} cols={1} onChange={(B) => set({ B })} />
                <MatrixInput name="C" value={q.C} rows={1} cols={n} onChange={(C) => set({ C })} />
                <MatrixInput name="D" value={q.D} rows={1} cols={1} onChange={(D) => set({ D })} />
              </div>
              {error && <div className="mt-2"><Notice tone="bad">{error.message}</Notice></div>}
              {ok && <Tex block tex={`G(s)=C(sI-A)^{-1}B+D=${d.tf}`} className="mt-3 text-[1.05rem]" />}
              {ok && d.cancelled && <Notice tone="warn">分子分母约去了公因子 {d.cancelled}，说明有模态不能控或不能观，传递函数不能反映它。</Notice>}
            </div>
          }
          b={<SsFigure p={p} id="ss" />}
        />
      }
      panel={
        <>
          <Section title="系统分析" right={ok && <Badge tone={stTone(d.stability.state)}>{stText(d.stability.state)}</Badge>}>
            {ok && (
              <>
                <div className="py-1 text-sm"><div className="text-xs text-ink3">特征值</div><RootList roots={d.eig} /></div>
                <Metric name="能控性" value={d.rankC === d.n ? '完全能控' : '不完全能控'} tone={d.rankC === d.n ? 'good' : 'bad'} note={`能控性矩阵的秩为 ${d.rankC}，系统阶数为 ${d.n}`} />
                <Metric name="能观性" value={d.rankO === d.n ? '完全能观' : '不完全能观'} tone={d.rankO === d.n ? 'good' : 'bad'} note={`能观性矩阵的秩为 ${d.rankO}，系统阶数为 ${d.n}`} />
                <p className="text-xs text-ink3">秩：能控性矩阵 {d.rankC}，能观性矩阵 {d.rankO}，阶数 {d.n}</p>
                {d.modes.filter((m: any) => !m.ctrb || !m.obsv).map((m: any, i: number) => (
                  <div key={i} className="text-sm text-warn">模态 <RootList roots={[m]} />：{[!m.ctrb && '不能控', !m.obsv && '不能观'].filter(Boolean).join('、')}</div>
                ))}
              </>
            )}
          </Section>
          <Section title="状态反馈">
            <Switch on={q.feedback} onChange={(feedback) => set({ feedback })}>配置闭环极点</Switch>
            {q.feedback && (
              <>
                <PoleInput label={`期望闭环极点（${n} 个）`} value={q.poles} onCommit={(poles) => set({ poles })} />
                <p className="text-xs text-ink3">例如 -2±2j, -5。复数极点须成共轭对。</p>
                {ok && d.error && <Notice tone="warn">{d.error}</Notice>}
                {ok && d.K && <Tex block tex={`K=${d.latex.K}`} />}
                {ok && d.K && (d.latex.Nr ? <Tex block tex={`u=-Kx${d.latex.Nr.startsWith('-') ? '' : '+'}${d.latex.Nr}\\,r`} /> : <Notice tone="warn">闭环直流增益为零，输出不能跟踪阶跃输入。</Notice>)}
                {ok && d.fbEig && <div className="py-1 text-sm"><div className="text-xs text-ink3">实际闭环极点</div><RootList roots={d.fbEig} /></div>}
              </>
            )}
          </Section>
          <Section title="状态观测器">
            <Switch on={q.observer} onChange={(observer) => set({ observer })}>设计全维观测器</Switch>
            {q.observer && (
              <>
                <PoleInput label={`观测器极点（${n} 个）`} value={q.opoles} onCommit={(opoles) => set({ opoles })} />
                {ok && d.oerror && <Notice tone="warn">{d.oerror}</Notice>}
                {ok && d.L && <Tex block tex={`L=${d.latex.L}`} />}
                {ok && d.L && !d.K && <p className="text-xs text-ink3">打开“配置闭环极点”后，图中会画出估计状态 x̂ 及带观测器的闭环响应。</p>}
                {ok && d.L && d.K && <p className="text-xs text-ink3">观测器从零初值开始估计，虚线为估计值 x̂。</p>}
              </>
            )}
          </Section>
          <Section title="仿真设置">
            <Field label="参考输入"><Segmented label="参考输入" value={q.input} onChange={(input) => set({ input })} options={[{ v: 'step', t: '阶跃' }, { v: 'zero', t: '零输入' }]} /></Field>
            {q.input === 'step' && <Field label="阶跃幅值"><Num label="阶跃幅值" value={q.r} onChange={(r) => r !== null && set({ r })} /></Field>}
            <PoleInput label="初始状态 x(0)" value={q.x0} onCommit={(x0) => set({ x0 })} />
            <Field label="仿真时长"><Num label="仿真时长" value={q.duration || null} allowEmpty placeholder={d?.sim ? `自动 ${d.sim.T}` : '自动'} min={0} unit="s" width="6.5rem" onChange={(v) => set({ duration: v ?? 0 })} /></Field>
            <p className={cx('text-xs text-ink3', q.feedback && 'hidden')}>原系统的输入就是参考输入。</p>
          </Section>
        </>
      }
    />
  )
}
