import { Trash2 } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { createPortal } from 'react-dom'
import { teachBody } from '../components/Frame'
import { Paper } from '../components/Solution'
import { Rich } from '../components/Tex'
import { Button, Check, Dialog, Field, IconBtn, Notice, Num, Segmented, stText } from '../components/ui'
import { api } from '../lib/api'
import { chartCsv, chartImage, download, exportChart, listCharts, safeName, withLight } from '../lib/export'
import { paramText, fmt, fmtC } from '../lib/fmt'
import type { ModuleId, Project, Solution } from '../lib/types'
import { DEFAULT, sanitize, useProject } from '../store/project'
import { toast, useUi } from '../store/ui'
import { openProject, save } from './actions'
import { KEYS } from './keys'

const close = () => useUi.getState().set({ dialog: null })
const when = (t: number) => new Date(t * 1000).toLocaleString('zh-CN', { hour12: false })
const input = 'h-8 w-full rounded-md border border-line2 bg-panel px-2.5 text-base outline-none focus:border-accent'

function SaveDialog() {
  const s = useProject()
  const [name, setName] = useState(s.name === '未命名项目' ? '' : s.name)
  const go = async (asNew: boolean) => name.trim() && (await save(name.trim(), asNew)) && close()
  return (
    <Dialog title="保存项目" onClose={close} width="26rem" footer={<>
      {s.id !== null && <Button onClick={() => void go(true)} disabled={!name.trim()}>另存为新项目</Button>}
      <Button kind="primary" onClick={() => void go(false)} disabled={!name.trim()}>保存</Button>
    </>}>
      <label className="block text-sm text-ink2">项目名称
        <input autoFocus className={input + ' mt-1'} value={name} maxLength={80} onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && void go(false)} placeholder="例如：三阶系统校正" />
      </label>
    </Dialog>
  )
}

function Projects() {
  const [list, setList] = useState<any[] | null>(null)
  const [ask, setAsk] = useState<number | null>(null)
  const id = useProject((s) => s.id)
  const load = () => void api('/projects').then(setList, (e) => { setList([]); toast('error', e.message) })
  useEffect(load, [])
  const del = async (x: any) => {
    await api(`/projects/${x.id}`, undefined, 'DELETE').catch((e) => toast('error', e.message))
    if (x.id === id) useProject.getState().mark({ id: null, dirty: true })
    setAsk(null)
    load()
  }
  return (
    <Dialog title="打开项目" onClose={close}>
      {list?.length === 0 && <p className="py-8 text-center text-ink3">还没有保存过项目。按 Ctrl+S 保存当前内容。</p>}
      <ul>
        {list?.map((x) => (
          <li key={x.id} className="flex items-center gap-1 border-b border-line last:border-0">
            <button type="button" className="min-w-0 flex-1 rounded px-2 py-2 text-left hover:bg-hover" onClick={() => void openProject(x.id)}>
              <span className="block truncate text-base font-medium">{x.name}{x.id === id && <span className="ml-2 text-xs font-normal text-accent">当前项目</span>}</span>
              <span className="text-xs text-ink3">修改于 {when(x.updated)}</span>
            </button>
            {ask === x.id ? <><Button kind="danger" onClick={() => void del(x)}>确认删除</Button><Button kind="ghost" onClick={() => setAsk(null)}>取消</Button></> : <IconBtn label={`删除 ${x.name}`} onClick={() => setAsk(x.id)}><Trash2 size={14} /></IconBtn>}
          </li>
        ))}
      </ul>
    </Dialog>
  )
}

function History() {
  const [list, setList] = useState<any[] | null>(null)
  useEffect(() => void api('/history').then(setList, (e) => { setList([]); toast('error', e.message) }), [])
  const open = async (x: any) => {
    try {
      const r = await api(`/history/${x.id}`)
      useProject.getState().load(sanitize(DEFAULT, r.data) ?? {}, { name: r.name })
      toast('ok', '已恢复历史版本，按 Ctrl+Z 可撤销')
      close()
    } catch (e) {
      toast('error', (e as Error).message)
    }
  }
  return (
    <Dialog title="历史版本" onClose={close}>
      <p className="mb-2 text-sm text-ink3">编辑过程中每隔几分钟自动留存一份，最多保留 60 份。</p>
      {list?.length === 0 && <p className="py-8 text-center text-ink3">还没有历史版本。</p>}
      {list?.map((x) => (
        <button key={x.id} type="button" onClick={() => void open(x)} className="flex w-full items-center justify-between gap-3 border-b border-line px-2 py-2 text-left last:border-0 hover:bg-hover">
          <span className="truncate text-base">{x.name || '未命名项目'}</span>
          <span className="num shrink-0 text-xs text-ink3">{when(x.updated)}</span>
        </button>
      ))}
    </Dialog>
  )
}

function Export() {
  const [list] = useState(listCharts)
  const [sel, setSel] = useState(list.map((c) => c.id))
  const [f, setF] = useState<'png' | 'svg' | 'pdf' | 'csv'>('png')
  const [w, setW] = useState(1200)
  const [h, setH] = useState(750)
  const [light, setLight] = useState(true)
  const [busy, setBusy] = useState(false)
  const run = async () => {
    setBusy(true)
    try {
      const on = list.filter((c) => sel.includes(c.id))
      if (f === 'csv') for (const c of on) download(chartCsv(c), safeName(c.title) + '.csv', 'text/csv;charset=utf-8')
      else await withLight(light, async () => { for (const c of on) await exportChart(c, f, w, h) })
      toast('ok', `已导出 ${on.length} 个文件`)
      close()
    } catch (e) {
      toast('error', '导出失败：' + (e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Dialog title="导出图像与数据" onClose={close} width="30rem" footer={<Button kind="primary" disabled={!sel.length || busy} onClick={() => void run()}>{busy ? '正在导出…' : '导出'}</Button>}>
      {!list.length ? <p className="py-6 text-center text-ink3">当前页面没有图表。请先切换到分析模块。</p> : (
        <div className="space-y-3">
          <div><div className="mb-1 text-sm text-ink2">选择图表</div>{list.map((c) => <Check key={c.id} on={sel.includes(c.id)} onChange={(v) => setSel(v ? [...sel, c.id] : sel.filter((x) => x !== c.id))}>{c.title}</Check>)}</div>
          <Field label="格式"><Segmented value={f} onChange={setF} options={[{ v: 'png', t: 'PNG' }, { v: 'svg', t: 'SVG' }, { v: 'pdf', t: 'PDF' }, { v: 'csv', t: 'CSV 数据' }]} /></Field>
          {f !== 'csv' && <>
            <Field label="尺寸（像素）"><span className="flex items-center gap-1"><Num value={w} min={300} max={4000} onChange={(v) => v && setW(v)} label="宽度" />×<Num value={h} min={200} max={4000} onChange={(v) => v && setH(v)} label="高度" /></span></Field>
            <Check on={light} onChange={setLight}>使用白色背景（适合打印和插入文档）</Check>
            <p className="text-xs text-ink3">{f === 'png' ? `按 3 倍精度输出，实际 ${w * 3}×${h * 3} 像素。` : 'SVG 与 PDF 为矢量格式，放大不失真。'}</p>
          </>}
          {f === 'csv' && <p className="text-xs text-ink3">包含图中每条曲线的计算数据，可用 Excel 直接打开。</p>}
        </div>
      )}
    </Dialog>
  )
}

const MODNAME: Record<ModuleId, string> = { tf: '传递函数分析', time: '时域分析', rlocus: '根轨迹分析', bode: '频域分析（伯德图）', nyquist: '奈奎斯特稳定性分析', routh: '劳斯稳定判据', pid: 'PID 控制器设计', comp: '串联校正设计', ss: '状态空间分析与设计', dz: '采样控制系统分析', sfg: '信号流图与梅森公式', nl: '非线性系统分析', lab: '物理系统仿真', examples: '', help: '' }

/** 报告中的指标表：数值来自与界面相同的计算接口 */
async function metrics(m: ModuleId, p: Project): Promise<[string, string][]> {
  const u = (v: any, s: string) => (v == null ? '—' : `${fmt(v)} ${s}`.trim())
  const { system } = p
  const roots = (rs: any[]) => rs.map((r) => fmtC(r)).join('，')
  if (m === 'ss') {
    const r = await api('/ss', p.ss)
    const a: [string, string][] = [['特征值', roots(r.eig)], ['稳定性', stText(r.stability.state)], ['能控性', `${r.rankC === r.n ? '完全能控' : '不完全能控'}（秩 ${r.rankC}，阶数 ${r.n}）`], ['能观性', `${r.rankO === r.n ? '完全能观' : '不完全能观'}（秩 ${r.rankO}，阶数 ${r.n}）`]]
    if (r.fbEig) a.push(['状态反馈后的闭环极点', roots(r.fbEig)])
    if (r.obsEig) a.push(['观测器极点', roots(r.obsEig)])
    return a
  }
  if (m === 'tf') {
    const r = await api('/tf/analyze', { system })
    if (r.error) return []
    const k = r.constants
    return [['开环极点', roots(r.openPoles)], ['开环零点', r.openZeros.length ? roots(r.openZeros) : '无'], ['闭环极点', roots(r.closedPoles)], ['闭环稳定性', r.stability.text], ['系统型别', `${Math.max(0, k.type)} 型`], ['开环增益 K', fmt(k.K)], ['静态误差系数', `Kp=${fmt(k.Kp)}，Kv=${fmt(k.Kv)}，Ka=${fmt(k.Ka)}`]]
  }
  if (m === 'routh') {
    const r = await api('/routh', p.routh)
    const a: [string, string][] = []
    if (r.changes >= 0) a.push(['首列符号变化次数', String(r.changes)], ['右半平面特征根', `${r.changes} 个`])
    if (r.range) {
      const n = paramText(r.free[0])
      const one = (q: any) => (q.lo === '-inf' && q.hi === 'inf' ? '任意值' : q.hi === 'inf' ? `${n}>${fmt(q.lo)}` : q.lo === '-inf' ? `${n}<${fmt(q.hi)}` : `${fmt(q.lo)}<${n}<${fmt(q.hi)}`)
      a.push([`${n} 的稳定范围`, r.range.ranges.map(one).join(' 或 ') || '不存在'])
    }
    if (r.stability) a.push([r.free.length ? '当前参数下的稳定性' : '稳定性', r.stability.text])
    if (r.roots) a.push(['特征根', roots(r.roots)])
    return a
  }
  if (m === 'nl') {
    const r = await api('/nl', { nl: p.nl, system })
    const a: [string, string][] = [['非线性环节', r.name], ['结论', r.text]]
    r.cycles.forEach((c: any) => a.push([c.stable ? '自激振荡（描述函数法）' : '不稳定极限环', `A=${fmt(c.A)}，ω=${fmt(c.w)} rad/s`]))
    if (r.sim.measured) a.push(['仿真实测振荡', `A=${fmt(r.sim.measured.A)}，ω=${fmt(r.sim.measured.w)} rad/s`])
    return a
  }
  if (m === 'sfg') {
    const r = await api('/sfg', p.sfg)
    const a: [string, string][] = [['前向通路', `${r.paths.length} 条`], ['单独回路', `${r.loops.length} 个`], ['两两互不接触回路', `${r.groups[0]?.length ?? 0} 组`]]
    if (r.dynamic) a.push(['总传递函数的极点', roots(r.poles)], ['稳定性', stText(r.stability.state)])
    return a
  }
  if (m === 'dz') {
    const r = await api('/dz', p.dz.source === 'gz' ? { dz: p.dz } : { dz: p.dz, system })
    const a: [string, string][] = [['采样周期', `${fmt(p.dz.T)} s`], ['闭环极点', roots(r.roots)], ['稳定性', stText(r.stability.state)], ['系统型别', `${Math.max(0, r.constants.type)} 型`], ['稳态误差', r.ess === null ? '无定义' : fmt(r.ess)]]
    if (r.metrics) a.push(['超调量（采样点）', u(r.metrics.overshoot, '%')], ['调节时间（采样点，±5%）', r.metrics.settling_k === null ? '—' : `${fmt(r.metrics.settling_k * p.dz.T)} s`])
    return a
  }
  if (m === 'time') {
    const { effective } = await import('../store/project')
    const q = effective(p, 'time')
    const r = (await api('/time', { systems: [{ name: '', system: q.system, loop: q.time.loop }], options: q.time })).items[0]
    const a: [string, string][] = [['闭环稳定性', r.stability.text], ['稳态值', u(r.steady, '')]]
    if (r.metrics) a.push(['超调量 σ%', u(r.metrics.overshoot, '%')], ['峰值时间 tp', u(r.metrics.peak_time, 's')], ['上升时间 tr', u(r.metrics.rise_time, 's')], [`调节时间 ts（±${q.time.band * 100}%）`, u(r.metrics.settling, 's')])
    return a
  }
  if (m === 'bode' || m === 'nyquist') {
    const r = await api('/bode', { system, target: 'open' })
    const g = r.margins
    return [['闭环稳定性', r.stability.text], ['截止频率 ωc', u(g.wc, 'rad/s')], ['相位裕度 γ', u(g.pm, '°')], ['相位交叉频率 ωx', u(g.wg, 'rad/s')], ['幅值裕度 h', g.gm == null ? '∞' : `${fmt(g.gm)}（${fmt(g.gm_db)} dB）`]]
  }
  if (m === 'pid') {
    const r = (await api('/pid/simulate', { system, runs: [{ name: '', c: p.pid.c }], options: p.pid.opt })).runs[0]
    const c = p.pid.c
    return [['控制器参数', `Kp=${fmt(c.kp)}，Ki=${fmt(c.ki)}，Kd=${fmt(c.kd)}`], ['闭环稳定性', r.stability.text], ['超调量 σ%', u(r.metrics.overshoot, '%')], ['上升时间', u(r.metrics.rise_time, 's')], ['调节时间', u(r.metrics.settling, 's')], r.ess != null || r.stability.state === 'unstable' ? ['稳态误差', u(r.ess, '')] : ['末段平均误差', u(r.metrics.ess, '')], ['ITAE', u(r.metrics.itae, '')]]
  }
  if (m === 'comp') {
    const r = await api('/comp', { system, spec: p.comp })
    const two = (k: string, s: string) => `${u(r.before[k], s)}　→　${r.after ? u(r.after[k], s) : '—'}`
    return [['截止频率 ωc（校正前后）', two('wc', 'rad/s')], ['相位裕度 γ（校正前后）', two('pm', '°')], ['超调量（校正前后）', two('overshoot', '%')], ['调节时间（校正前后）', two('settling', 's')]]
  }
  if (m === 'rlocus') {
    const { kOf } = await import('../modules/rlocus')
    const d = await api('/rlocus', { system, param: p.rlocus.param })
    const K = kOf(p, d)
    const r = await api('/rlocus/at', { system, param: p.rlocus.param, K, band: p.time.band })
    const a: [string, string][] = [['当前增益', `${paramText(d.param)}=${fmt(K)}`], ['闭环稳定性', r.stability.text]]
    if (r.step) a.push(['稳态值', u(r.step.steady, '')])
    const t = r.step?.metrics
    if (t) a.push(['超调量 σ%', u(t.overshoot, '%')], ['峰值时间 tp', t.peak_time == null ? '无峰值' : u(t.peak_time, 's')], [`上升时间 tr（${t.rise_def ?? '10%→90%'}）`, u(t.rise_time, 's')], [`调节时间 ts（±${p.time.band * 100}%）`, u(t.settling, 's')])
    return a
  }
  return []
}

function Report() {
  const st = useProject()
  const m = useUi((s) => s.module)
  const [charts] = useState(listCharts)
  const [sel, setSel] = useState(charts.map((c) => c.id))
  const saved = useMemo(() => { try { return JSON.parse(localStorage.getItem('controllab-report') || '{}') } catch { return {} } }, [])
  const [v, setV] = useState({ title: '自动控制原理实验报告', project: MODNAME[m] || st.name, author: saved.author ?? '', student_id: saved.student_id ?? '', class_name: saved.class_name ?? '', date: new Date().toLocaleDateString('sv'), purpose: '', notes: '' })
  const [src, setSrc] = useState<'example' | 'current' | 'none'>(st.exampleId !== null ? 'example' : MODNAME[m] ? 'current' : 'none')
  const [pit, setPit] = useState(true)
  const [busy, setBusy] = useState('')
  const [doc, setDoc] = useState<{ sol: Solution | null; metrics: [string, string][]; figures: { png: string; caption: string }[] } | null>(null)
  const set = (k: string) => (e: any) => setV({ ...v, [k]: e.target.value })
  const collect = async () => {
    localStorage.setItem('controllab-report', JSON.stringify({ author: v.author, student_id: v.student_id, class_name: v.class_name }))
    const sol: Solution | null = src === 'none' ? null : await api(src === 'example' ? `/examples/${st.exampleId}/solution` : `/teach/${m}`, src === 'example' ? undefined : teachBody(st.p, m))
    const figures = await withLight(true, async () => {
      const o = []
      for (const c of charts.filter((c) => sel.includes(c.id))) o.push({ png: await chartImage(c, 'png', 1000, 620, 2), caption: c.title })
      return o
    })
    return { sol, metrics: await metrics(m, st.p), figures }
  }
  const word = async () => {
    setBusy('word')
    try {
      const d = await collect()
      const r = await fetch('/api/report/docx', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...v, solution: d.sol, metrics: d.metrics, figures: d.figures, include_pitfalls: pit }) })
      if (!r.ok) throw new Error((await r.json().catch(() => null))?.error ?? '生成失败')
      download(await r.blob(), safeName(`${v.title}_${v.project}`) + '.docx')
      toast('ok', 'Word 报告已生成')
    } catch (e) {
      toast('error', (e as Error).message)
    } finally {
      setBusy('')
    }
  }
  const pdf = async () => {
    setBusy('pdf')
    try {
      setDoc(await collect())
      await document.fonts.ready
      await new Promise((r) => setTimeout(r, 400))
      const t = document.title
      document.title = safeName(`${v.title}_${v.project}`)
      window.print()
      document.title = t
    } catch (e) {
      toast('error', (e as Error).message)
    } finally {
      setBusy('')
    }
  }
  const F = (k: keyof typeof v, t: string, type = 'text') => <label className="block text-sm text-ink2">{t}<input type={type} className={input + ' mt-0.5'} value={v[k]} onChange={set(k)} /></label>
  return (
    <Dialog title="生成实验报告" onClose={close} width="42rem" footer={<>
      <Button disabled={!!busy} onClick={() => void pdf()}>{busy === 'pdf' ? '正在排版…' : '打印或另存为 PDF'}</Button>
      <Button kind="primary" disabled={!!busy} onClick={() => void word()}>{busy === 'word' ? '正在生成…' : '导出 Word 文档'}</Button>
    </>}>
      <div className="grid gap-3 sm:grid-cols-2">
        {F('title', '报告标题')}{F('project', '实验项目')}{F('author', '姓名')}{F('student_id', '学号')}{F('class_name', '班级')}{F('date', '日期', 'date')}
      </div>
      <label className="mt-3 block text-sm text-ink2">实验目的（可留空）<textarea rows={2} className={input + ' mt-0.5 h-auto py-1.5'} value={v.purpose} onChange={set('purpose')} /></label>
      <label className="mt-3 block text-sm text-ink2">实验分析与思考（可留空）<textarea rows={3} className={input + ' mt-0.5 h-auto py-1.5'} value={v.notes} onChange={set('notes')} /></label>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <div>
          <div className="text-sm text-ink2">解题过程</div>
          <Segmented value={src} onChange={setSrc} options={[{ v: 'example', t: '例题解答', d: st.exampleId === null }, { v: 'current', t: '当前参数', d: !MODNAME[m] }, { v: 'none', t: '不包含' }]} />
          <Check on={pit} onChange={setPit}>包含易错点</Check>
        </div>
        <div><div className="text-sm text-ink2">插入图像</div>{charts.length ? charts.map((c) => <Check key={c.id} on={sel.includes(c.id)} onChange={(x) => setSel(x ? [...sel, c.id] : sel.filter((q) => q !== c.id))}>{c.title}</Check>) : <p className="text-sm text-ink3">当前页面没有图表</p>}</div>
      </div>
      {src === 'example' && <div className="mt-3"><Notice>将使用例题 {st.exampleId} 的标准解答。若已修改参数，请改选“当前参数”。</Notice></div>}
      {doc && createPortal(<PrintDoc v={v} d={doc} pit={pit} />, document.getElementById('print-root')!)}
    </Dialog>
  )
}

function PrintDoc({ v, d, pit }: { v: any; d: { sol: Solution | null; metrics: [string, string][]; figures: { png: string; caption: string }[] }; pit: boolean }) {
  const H = ({ children }: { children: string }) => <h2 className="break-after-avoid mt-5 mb-1 text-[1.15em] font-bold">{children}</h2>
  return (
    <div className="leading-relaxed">
      <h1 className="mb-3 text-center text-[1.7em] font-bold">{v.title}</h1>
      <table className="w-full border-collapse"><tbody>{[['实验项目', v.project], ['姓名', v.author], ['学号', v.student_id], ['班级', v.class_name], ['日期', v.date]].map(([a, b]) => <tr key={a}><th className="w-28 border border-line2 px-2 py-1 text-left">{a}</th><td className="border border-line2 px-2 py-1">{b}</td></tr>)}</tbody></table>
      {v.purpose && <><H>实验目的</H><p className="whitespace-pre-wrap">{v.purpose}</p></>}
      {d.sol && <><H>分析与计算过程</H><Paper sol={pit ? d.sol : { ...d.sol, pitfalls: [] }} /></>}
      {d.metrics.length > 0 && <><H>性能指标</H><table className="w-full border-collapse"><tbody>{d.metrics.map(([a, b]) => <tr key={a}><td className="border border-line2 px-2 py-1"><Rich text={a} /></td><td className="border border-line2 px-2 py-1">{b}</td></tr>)}</tbody></table></>}
      {d.figures.length > 0 && <><H>仿真曲线</H>{d.figures.map((f, i) => <figure key={i} className="avoid-break my-3 text-center"><img src={f.png} alt={f.caption} className="mx-auto w-full" /><figcaption className="text-[0.9em]">图 {i + 1}　{f.caption}</figcaption></figure>)}</>}
      {v.notes && <><H>实验分析与思考</H><p className="whitespace-pre-wrap">{v.notes}</p></>}
    </div>
  )
}

function Settings() {
  const ui = useUi()
  return (
    <Dialog title="设置" onClose={close} width="28rem">
      <div className="space-y-3">
        <Field label="主题"><Segmented value={ui.theme} onChange={(theme) => ui.set({ theme })} options={[{ v: 'light', t: '浅色' }, { v: 'dark', t: '深色' }, { v: 'system', t: '跟随系统' }]} /></Field>
        <Field label="界面缩放" hint="同时调整文字、按钮和图表字号"><Segmented value={ui.scale} onChange={(scale) => ui.set({ scale })} options={[0.9, 1, 1.15, 1.3, 1.5, 1.75].map((v) => ({ v, t: `${Math.round(v * 100)}%` }))} /></Field>
        <Field label="面板布局"><Button onClick={() => ui.set({ rightW: 320, bottomH: 250, rightOpen: true, bottomOpen: false, nav: true })}>恢复默认</Button></Field>
        <p className="text-xs text-ink3">在 2K 或 4K 显示器上如果觉得文字偏小，可把界面缩放调到 115% 以上。</p>
      </div>
    </Dialog>
  )
}

export function Dialogs() {
  const d = useUi((s) => s.dialog)
  if (d === 'save') return <SaveDialog />
  if (d === 'projects') return <Projects />
  if (d === 'history') return <History />
  if (d === 'export') return <Export />
  if (d === 'report') return <Report />
  if (d === 'settings') return <Settings />
  if (d === 'keys') return <Dialog title="键盘快捷键" onClose={close} width="28rem">{KEYS.map(([a, b]) => <Field key={a} label={b}><kbd className="font-sans text-sm text-ink">{a}</kbd></Field>)}</Dialog>
  return null
}
