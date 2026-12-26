import { Camera, Pause, Play, RotateCcw, SkipForward, View } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Frame } from '../components/Frame'
import { Plot, axis } from '../components/Plot'
import { Split } from '../components/Split'
import { Button, Check, Field, IconBtn, Metric, Notice, Num, Section, Segmented, Select, Slider } from '../components/ui'
import { DT, LAB, Sim, defaults, type P } from '../lab/engine'
import { Stage } from '../lab/scenes'
import { api } from '../lib/api'
import { download, safeName } from '../lib/export'
import { fmt } from '../lib/fmt'
import { useDark, usePalette } from '../lib/theme'
import type { LabCtrl, LabKind, Project } from '../lib/types'
import { useProject } from '../store/project'
import { toast } from '../store/ui'

const KINDS = (Object.keys(LAB) as LabKind[]).map((v) => ({ v, t: LAB[v].title }))
const EMPTY: P = {}
export const labParams = (p: Project, k: LabKind): P => ({ ...defaults(k), ...p.lab.params[k] })
const refOf = (p: Project, k: LabKind) => p.lab.ref[k] ?? LAB[k].ref.def

const fix = (x: number) => (Math.abs(x) < 5e-4 ? 0 : x).toFixed(Math.abs(x) >= 100 ? 1 : Math.abs(x) >= 10 ? 2 : 3).replace('-', '−')

/** 由仿真记录绘制与动画同步的曲线 */
function useCurves(sim: Sim | null, tick: number, win: number) {
  const c = usePalette()
  return useMemo(() => {
    if (!sim) return [[], {}] as [any[], any]
    const m = LAB[sim.kind]
    const h = sim.hist
    const T1 = Math.max(win, h.t.at(-1)!)
    const T0 = T1 - win
    let a = 0
    if (T0 > h.t[0]) {
      let lo = 0
      let hi = h.t.length - 1
      while (lo < hi) {
        const q = (lo + hi) >> 1
        if (h.t[q] < T0) lo = q + 1
        else hi = q
      }
      a = Math.max(0, lo - 1)
    }
    const st = Math.max(1, Math.ceil((h.t.length - a) / 1500))
    const pick = <T,>(v: T[]) => {
      const o: T[] = []
      for (let i = a; i < v.length; i += st) o.push(v[i])
      if ((v.length - 1 - a) % st) o.push(v.at(-1)!)
      return o
    }
    const t = pick(h.t)
    const X = pick(h.x)
    const n = m.plots.length + 1
    // 手机上曲线较矮，只保留符号与单位，避免相邻纵轴标题重叠
    const short = innerWidth < 640
    const ttl = (x: string) => (short ? x.slice(x.indexOf(' ') + 1) : x)
    const gap = 0.045
    const H = (1 - gap * (n - 1)) / n
    const L: any = { showlegend: false, hovermode: 'x', margin: { l: 58, r: 14, t: 12, b: 40 }, xaxis: axis(c, '时间 t (s)', { range: [T0, T1], mirror: 'all', anchor: `y${n}` }), shapes: [], annotations: [] }
    const D: any[] = []
    m.plots.forEach((q, i) => {
      const y = i ? `y${i + 1}` : 'y'
      const k = m.states[q.i].show ?? 1
      L['yaxis' + (i ? i + 1 : '')] = axis(c, ttl(q.label), { domain: [1 - (i + 1) * H - i * gap, 1 - i * (H + gap)] })
      if (q.ref && !(sim.kind === 'msd' && sim.c.mode === 'force')) D.push({ x: t, y: pick(h.r), yaxis: y, name: '目标值', mode: 'lines', line: { color: c.muted, width: 1.5, dash: 'dash' }, hovertemplate: '目标 %{y:.4g}<extra></extra>' })
      D.push({ x: t, y: X.map((v) => v[q.i] * k), yaxis: y, name: m.states[q.i].name, mode: 'lines', line: { color: c.s[i], width: 2.2 }, hovertemplate: `${m.states[q.i].name} %{y:.4g} ${m.states[q.i].unit}<extra></extra>` })
    })
    L['yaxis' + n] = axis(c, ttl(`${m.u.name} (${m.u.unit})`), { domain: [0, H] })
    D.push({ x: t, y: pick(h.u), yaxis: 'y' + n, name: m.u.name, mode: 'lines', line: { color: c.s[2], width: 1.8 }, hovertemplate: `${m.u.name} %{y:.4g} ${m.u.unit}<extra></extra>` })
    return [D, L] as [any[], any]
    // tick 表示记录已更新
    // eslint-disable-next-line
  }, [sim, tick, c, win])
}

/** 三维画面 + 同步曲线。teach 为教学页中的精简版 */
export function LabView({ p, id, api: out }: { p: Project; id: string; api?: (a: { sim: Sim; reset: () => void }) => void }) {
  const kind = p.lab.kind
  const prm = useMemo(() => labParams(p, kind), [p, kind])
  const canvas = useRef<HTMLCanvasElement>(null)
  const stage = useRef<Stage | null>(null)
  const [err, setErr] = useState('')
  const [run, setRun] = useState(true)
  const [speed, setSpeed] = useState(1)
  const [win, setWin] = useState(0)
  const [tick, setTick] = useState(0)
  const [ver, setVer] = useState(0)
  const dark = useDark()
  const meta = LAB[kind]
  const x0 = meta.states.map(() => 0)
  for (const q of meta.init) x0[q.i] = (p.lab.ref[`${kind}_i${q.i}`] ?? q.def) / (q.show ?? 1)
  const x0key = x0.join()
  const x0r = useRef(x0)
  x0r.current = x0
  const live = useRef({ p, prm, run, speed })
  live.current = { p, prm, run, speed }
  const sim = useMemo(() => new Sim(kind, live.current.prm, live.current.p.lab.ctrl[kind], live.current.p.lab.ref, x0r.current), [kind, ver, x0key]) // eslint-disable-line
  // 参数、控制器、目标值实时生效
  sim.p = prm
  sim.c = p.lab.ctrl[kind]
  sim.ref = p.lab.ref
  const simr = useRef(sim)
  simr.current = sim
  const reset = useCallback(() => {
    setVer((v) => v + 1)
    setTick((v) => v + 1)
  }, [])
  useEffect(() => out?.({ sim, reset }), [sim, reset, out])

  useEffect(() => {
    let S: Stage
    try {
      S = new Stage(canvas.current!)
    } catch {
      setErr('当前浏览器没有启用 WebGL，无法显示三维画面。物理仿真与曲线不受影响。')
      return
    }
    stage.current = S
    const box = canvas.current!.parentElement!
    const ro = new ResizeObserver(() => S.resize(box.clientWidth, box.clientHeight))
    ro.observe(box)
    S.resize(box.clientWidth, box.clientHeight)
    return () => {
      ro.disconnect()
      S.dispose()
      stage.current = null
    }
  }, [])
  useEffect(() => stage.current?.theme(dark), [dark])
  const geo = JSON.stringify([kind, prm])
  useEffect(() => stage.current?.build(kind, live.current.prm), [geo]) // eslint-disable-line

  useEffect(() => {
    let raf = 0
    let last = 0
    let acc = 0
    let shown = 0
    const loop = (now: number) => {
      raf = requestAnimationFrame(loop)
      const s = simr.current
      const { run, speed, prm, p } = live.current
      const dt = last ? Math.min(0.1, (now - last) / 1000) : 0
      last = now
      if (run) {
        acc += dt * speed
        const n = Math.min(4000, Math.floor(acc / DT))
        acc = Math.min(DT, acc - n * DT)
        for (let i = 0; i < n; i++) s.step()
      }
      stage.current?.render(s, prm, refOf(p, s.kind))
      if (run && now - shown > 90) {
        shown = now
        setTick((v) => v + 1)
      }
    }
    raf = requestAnimationFrame(loop)
    return () => cancelAnimationFrame(raf)
  }, [])

  const W = win || (kind === 'tank' ? 300 : 10)
  const [data, layout] = useCurves(sim, tick, W)
  const speeds = kind === 'tank' ? [1, 10, 30, 60] : [0.1, 0.25, 0.5, 1, 2]
  useEffect(() => {
    setSpeed(kind === 'tank' ? 10 : 1)
    setWin(0)
  }, [kind])
  return (
    <Split
      dir="x"
      init={0.58}
      a={
        <div className="flex h-full flex-col">
          <div className="flex min-h-9 shrink-0 flex-wrap items-center gap-1 border-b border-line px-2 py-1">
            <IconBtn label={run ? '暂停' : '继续'} onClick={() => setRun(!run)} active={!run}>{run ? <Pause size={15} /> : <Play size={15} />}</IconBtn>
            <IconBtn label="单步（10 ms）" disabled={run} onClick={() => { sim.advance(0.01); setTick(tick + 1) }}><SkipForward size={15} /></IconBtn>
            <IconBtn label="重置到初始状态" onClick={reset}><RotateCcw size={15} /></IconBtn>
            <Select label="仿真速度" value={String(speed)} onChange={(v) => setSpeed(Number(v))} options={speeds.map((v) => ({ v: String(v), t: v === 1 ? '实时' : v < 1 ? `慢放 ${v}×` : `加速 ${v}×` }))} />
            <span className="num ml-1 text-sm text-ink2">t = {sim.t.toFixed(2)} s</span>
            <span className="flex-1" />
            <IconBtn label="恢复默认视角" onClick={() => stage.current?.view()}><View size={15} /></IconBtn>
            <IconBtn label="保存三维画面为 PNG" onClick={() => void (stage.current && fetch(stage.current.shot()).then((r) => r.blob()).then((b) => download(b, safeName(meta.title) + '_三维画面.png')))}><Camera size={15} /></IconBtn>
          </div>
          <div className="relative min-h-0 flex-1">
            <canvas ref={canvas} className="absolute inset-0 h-full w-full touch-none outline-none" aria-label={meta.title + '三维仿真画面，拖动旋转，滚轮缩放'} />
            {err && <div className="absolute inset-x-3 top-3"><Notice tone="warn">{err}</Notice></div>}
            <div className="num pointer-events-none absolute top-2 left-2 rounded bg-panel/85 px-2 py-1 text-xs text-ink2">
              {meta.states.map((s, i) => <div key={s.name} className="flex justify-between gap-3"><span>{s.name}</span><span className="text-ink">{fix(sim.x[i] * (s.show ?? 1))} {s.unit}</span></div>)}
              <div className="flex justify-between gap-3"><span>{meta.u.name}</span><span className="text-ink">{fix(sim.u)} {meta.u.unit}</span></div>
            </div>
            {(sim.tripped || sim.event) && <div className="pointer-events-none absolute inset-x-0 bottom-2 text-center"><span className="rounded bg-panel/90 px-2 py-1 text-sm text-warn">{sim.tripped ? '摆角超过 60°，线性控制律已切除，请重置' : sim.event}</span></div>}
          </div>
        </div>
      }
      b={
        <div className="flex h-full flex-col">
          <div className="flex min-h-9 shrink-0 items-center gap-2 border-b border-line px-3 text-sm">
            <span className="truncate font-semibold">响应曲线</span>
            <span className="flex-1" />
            <span className="whitespace-nowrap">时间窗</span>
            <Select label="时间窗" value={String(W)} onChange={(v) => setWin(Number(v))} options={(kind === 'tank' ? [60, 300, 600] : [5, 10, 30, 60]).map((v) => ({ v: String(v), t: `${v} s` }))} />
          </div>
          <Plot id={id} title={meta.title + '响应曲线'} data={data} layout={layout} rev={tick} className="min-h-0 w-full flex-1" />
        </div>
      }
    />
  )
}

export default function LabModule() {
  const p = useProject((s) => s.p)
  const up = useProject((s) => s.up)
  const kind = p.lab.kind
  const m = LAB[kind]
  const c = p.lab.ctrl[kind]
  const prm = labParams(p, kind)
  const ref = p.lab.ref
  const h = useRef<{ sim: Sim; reset: () => void } | null>(null)
  const grab = useCallback((a: { sim: Sim; reset: () => void }) => { h.current = a }, [])
  const [poles, setPoles] = useState<any[] | null>(null)
  const [, force] = useState(0)
  const setC = (x: Partial<LabCtrl>, key?: string) => up({ lab: { ctrl: { [kind]: x } } }, key)
  const setR = (k: string, v: number, key = 'ref-' + k) => up({ lab: { ref: { [k]: v } } }, key)
  const lqr = kind === 'pendulum' || kind === 'ballbeam'
  const design = async (q = c.q!, r = c.r!, key = '') => {
    try {
      const d = await api('/lab/lqr', { kind, params: p.lab.params[kind] ?? EMPTY, q, r })
      setC({ K: d.K.map((x: number) => Number(x.toPrecision(5))), q, r }, key)
      setPoles(d.poles)
    } catch (e) {
      toast('error', (e as Error).message)
    }
  }
  useEffect(() => setPoles(null), [kind])
  const MODES: Record<LabKind, { v: string; t: string }[]> = {
    pendulum: [{ v: 'lqr', t: '状态反馈（LQR）' }, { v: 'off', t: '不加控制' }],
    ballbeam: [{ v: 'lqr', t: '状态反馈（LQR）' }, { v: 'off', t: '手动给定' }],
    motor: [{ v: 'pid', t: 'PID 调速' }, { v: 'off', t: '开环电压' }],
    tank: [{ v: 'pid', t: 'PID 控制' }, { v: 'off', t: '开环电压' }],
    msd: [{ v: 'force', t: '外力激励' }, { v: 'pid', t: 'PID 定位' }],
  }
  const lims: Record<string, [number, number, number]> = { motor: [2, 20, 0.05], tank: [100, 5, 50], msd: [300, 300, 60] }
  return (
    <Frame
      module="lab"
      title="3D 物理实验室"
      toolbar={<Segmented label="实验" value={kind} onChange={(v) => up({ lab: { kind: v } })} options={KINDS} />}
      main={<LabView p={p} id="lab" api={grab} />}
      panel={
        <>
          <Section title="控制器">
            <Segmented full value={c.mode} onChange={(mode) => setC({ mode })} options={MODES[kind]} />
            {(c.mode === 'lqr' || c.mode === 'pid') && <Slider label={m.ref.name} value={refOf(p, kind)} min={m.ref.min} max={m.ref.max} unit={m.ref.unit} onChange={(v) => setR(kind, v)} />}
            {c.mode === 'off' && kind !== 'pendulum' && <Slider label={m.u.name} value={ref[kind + '_u'] ?? 0} min={m.u.min} max={m.u.max} unit={m.u.unit} onChange={(v) => setR(kind + '_u', v)} />}
            {c.mode === 'force' && (
              <>
                <Slider label="外力幅值" value={ref.msd_F ?? 0} min={-20} max={20} unit="N" onChange={(v) => setR('msd_F', v)} />
                <Slider label="激励角频率（0 为恒力）" value={ref.msd_w ?? 0} min={0} max={15} unit="rad/s" onChange={(v) => setR('msd_w', v)} />
                <Button onClick={() => up({ lab: { ref: { msd_F: ref.msd_F || 4, msd_w: Number(Math.sqrt(prm.k / prm.m).toPrecision(4)) } } })}>设为固有频率，观察共振</Button>
              </>
            )}
            {c.mode === 'pid' && (['kp', 'ki', 'kd'] as const).map((k, i) => <Slider key={kind + k} label={['Kp', 'Ki', 'Kd'][i]} tex={['K_p', 'K_i', 'K_d'][i]} value={c[k] ?? 0} min={0} max={lims[kind][i]} onChange={(v) => setC({ [k]: v }, 'lab-' + k)} />)}
            {c.mode === 'lqr' && (
              <>
                <p className="pt-1 text-xs text-ink3">反馈增益 u = −K(x − x_r)</p>
                <div className="grid grid-cols-2 gap-1.5">
                  {m.states.map((s, i) => <Field key={i} label={<>k<sub>{i + 1}</sub></>}><Num label={`反馈增益 ${s.name}`} width="5.6rem" value={c.K?.[i] ?? 0} onChange={(v) => v !== null && setC({ K: c.K!.map((x, j) => (j === i ? v : x)) })} /></Field>)}
                </div>
                <p className="pt-1 text-xs text-ink3">LQR 权重：Q 越大该状态收敛越快，R 越大控制越省力</p>
                {m.states.map((s, i) => <Slider key={kind + i} label={`q${i + 1}（${s.name}）`} log value={c.q?.[i] ?? 1} min={0.1} max={1000} onChange={(v) => void design(c.q!.map((x, j) => (j === i ? v : x)), c.r!, 'lqr' + i)} />)}
                <Slider label="R（控制量）" log value={c.r ?? 1} min={0.01} max={10} onChange={(v) => void design(c.q!, v, 'lqr-r')} />
                <Button onClick={() => void design()}>按当前物理参数重新设计</Button>
                {poles && <div className="text-xs text-ink2">线性化闭环极点：<span className="num">{poles.filter((z) => z.im >= 0).map((z) => (z.im ? `${fmt(z.re, 3)}±j${fmt(z.im, 3)}` : fmt(z.re, 3))).join('，')}</span></div>}
              </>
            )}
          </Section>
          <Section title="施加扰动">
            <div className="grid grid-cols-2 gap-1.5">
              {m.kicks.map((k) => <Button key={k.id} active={['load', 'valve'].includes(k.id) ? !!h.current?.sim.hold : undefined} onClick={() => { h.current?.sim.kick(k.id); force((v) => v + 1) }}>{k.t}</Button>)}
            </div>
            {kind === 'motor' && <Slider label="负载转矩" value={ref.motor_TL ?? 0.2} min={0} max={1} unit="N·m" onChange={(v) => { setR('motor_TL', v); if (h.current?.sim.hold) h.current.sim.hold = v }} />}
          </Section>
          <Section title="物理参数" right={<Button kind="ghost" onClick={() => up({ lab: { params: { ...p.lab.params, [kind]: { ...defaults(kind) } } } })}>恢复默认</Button>}>
            {m.params.map((q) => <Slider key={kind + q.k} label={q.name} value={prm[q.k]} min={q.min} max={q.max} unit={q.unit} onChange={(v) => up({ lab: { params: { ...p.lab.params, [kind]: { ...prm, [q.k]: Math.max(v, q.min > 0 ? q.min / 10 : 0) } } } }, 'lab-' + q.k)} />)}
            {lqr && <Check on={!!ref.auto} onChange={(v) => setR('auto', v ? 1 : 0)}>参数变化时自动重新设计 LQR</Check>}
            {kind === 'msd' && <Metric name="阻尼比 ζ" value={fmt(prm.c / (2 * Math.sqrt(prm.k * prm.m)))} />}
            {kind === 'msd' && <Metric name="固有频率 ωn" value={fmt(Math.sqrt(prm.k / prm.m))} unit="rad/s" />}
          </Section>
          <Section title="初始状态">
            {m.init.map((q) => <Slider key={kind + q.i} label={q.name} value={ref[`${kind}_i${q.i}`] ?? q.def} min={q.min} max={q.max} unit={q.unit} onChange={(v) => setR(`${kind}_i${q.i}`, v)} />)}
            <p className="text-xs text-ink3">修改后从新的初始状态重新开始仿真。画面由四阶龙格-库塔法（步长 0.5 ms）求解非线性微分方程得到。</p>
          </Section>
          <AutoLqr on={lqr && !!ref.auto && c.mode === 'lqr'} dep={JSON.stringify(p.lab.params[kind] ?? {})} run={() => void design(c.q, c.r, 'lab-auto')} />
        </>
      }
    />
  )
}

function AutoLqr({ on, dep, run }: { on: boolean; dep: string; run: () => void }) {
  const first = useRef(true)
  useEffect(() => {
    if (first.current) {
      first.current = false
      return
    }
    if (!on) return
    const t = setTimeout(run, 250)
    return () => clearTimeout(t)
    // eslint-disable-next-line
  }, [dep, on])
  return null
}
