import { FolderInput, Search } from 'lucide-react'
import { Suspense, useEffect, useMemo, useState } from 'react'
import { StepSolution } from '../components/Solution'
import { Split } from '../components/Split'
import { Rich } from '../components/Tex'
import { Badge, Button, Notice, Segmented, Select, cx } from '../components/ui'
import { api } from '../lib/api'
import { useMobile } from '../lib/theme'
import type { Example, Solution } from '../lib/types'
import { DEFAULT, merge, useProject } from '../store/project'
import { toast, useUi } from '../store/ui'
import { FIGURES } from './figures'

export function openExample(e: Example) {
  useProject.getState().load(e.state, { name: `例题 ${e.id} ${e.title}`, exampleId: e.id })
  toast('ok', `已载入例题 ${e.id}，按 Ctrl+Z 可恢复之前的内容`)
}

export default function ExamplesModule() {
  const [list, setList] = useState<Example[]>([])
  const [err, setErr] = useState('')
  const [q, setQ] = useState('')
  const [cat, setCat] = useState('全部')
  const [lv, setLv] = useState('全部')
  const cur = useProject((s) => s.exampleId)
  const [id, setId] = useState(cur ?? 1)
  const [sol, setSol] = useState<Solution | null>(null)
  const [solErr, setSolErr] = useState('')
  const [fig, setFig] = useState(0)
  const ui = useUi()
  const mobile = useMobile()
  const [detail, setDetail] = useState(false)
  useEffect(() => void api<Example[]>('/examples').then(setList, (e) => setErr(e.message)), [])
  useEffect(() => {
    setSol(null)
    setSolErr('')
    setFig(0)
    let on = true
    api<Solution>(`/examples/${id}/solution`).then((d) => on && setSol(d), (e) => on && setSolErr(e.message))
    return () => {
      on = false
    }
  }, [id])
  const cats = useMemo(() => ['全部', ...new Set(list.map((e) => e.category))], [list])
  const lvs = useMemo(() => ['全部', ...new Set(list.map((e) => e.level))], [list])
  const show = list.filter((e) => (cat === '全部' || e.category === cat) && (lv === '全部' || e.level === lv) && (!q || (e.title + e.statement + e.category).includes(q.trim())))
  const ex = list.find((e) => e.id === id)
  const base = useMemo(() => ex && merge(DEFAULT, ex.state), [ex])
  const F = sol?.figures[Math.min(fig, sol.figures.length - 1)]
  const C = F && FIGURES[F.module]
  const go = (mode: 'sim' | 'teach') => {
    if (!ex) return
    openExample(ex)
    ui.set({ mode })
    ui.go(ex.module)
  }
  const listEl = (
    <div className="flex h-full min-h-0 flex-col bg-panel">
      <div className="space-y-2 border-b border-line p-3">
        <label className="flex h-8 items-center gap-2 rounded-md border border-line2 px-2 focus-within:border-accent">
          <Search size={15} className="text-ink3" />
          <input aria-label="搜索例题" placeholder="搜索题目或关键词" value={q} onChange={(e) => setQ(e.target.value)} className="min-w-0 flex-1 bg-transparent text-sm outline-none" />
        </label>
        <div className="flex gap-2">
          <Select className="flex-1" label="分类" value={cat} onChange={setCat} options={cats.map((v) => ({ v, t: v === '全部' ? '全部分类' : v }))} />
          <Select className="flex-1" label="难度" value={lv} onChange={setLv} options={lvs.map((v) => ({ v, t: v === '全部' ? '全部难度' : v }))} />
        </div>
        <div className="text-xs text-ink3">共 {show.length} 道例题</div>
      </div>
      {err && <Notice tone="bad">{err}</Notice>}
      <ul className="min-h-0 flex-1 overflow-auto">
        {show.map((e) => (
          <li key={e.id}>
            <button type="button" onClick={() => { setId(e.id); setDetail(true) }} aria-current={e.id === id} className={cx('flex w-full items-baseline gap-2 border-b border-line/60 px-3 py-2 text-left', e.id === id ? 'bg-accent-soft' : 'hover:bg-hover')}>
              <span className="num w-5 shrink-0 text-right text-sm text-ink3">{e.id}</span>
              <span className="min-w-0 flex-1">
                <span className={cx('block text-base', e.id === id && 'font-semibold text-accent')}>{e.title}</span>
                <span className="text-xs text-ink3">{e.category}，{e.level}</span>
              </span>
            </button>
          </li>
        ))}
        {!show.length && !err && <li className="p-6 text-center text-sm text-ink3">没有符合条件的例题，请更换关键词或分类。</li>}
      </ul>
    </div>
  )
  const head = ex && (
    <div className="border-b border-line bg-panel px-4 py-2.5">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="text-lg font-semibold">例题 {ex.id}　{ex.title}</h1>
        <Badge tone="none">{ex.level}</Badge>
        <span className="flex-1" />
        <Button kind="primary" onClick={() => go('sim')}><FolderInput size={14} />载入并仿真</Button>
        <Button onClick={() => go('teach')}>在教学模式中打开</Button>
      </div>
      <p className="mt-1.5 text-base leading-relaxed text-ink2"><Rich text={ex.statement} /></p>
    </div>
  )
  const body = ex && (
    <div className="flex h-full min-h-0 min-w-0 flex-1 flex-col">
      {mobile && <button type="button" onClick={() => setDetail(false)} className="h-9 border-b border-line bg-panel px-3 text-left text-sm text-accent">返回例题列表</button>}
      {head}
      <div className="min-h-0 flex-1">
        <Split
          dir="x"
          init={0.52}
          a={<StepSolution sol={sol} error={solErr} />}
          b={
            <div className="flex h-full min-h-0 flex-col bg-panel">
              <div className="flex min-h-10 shrink-0 flex-wrap items-center gap-2 border-b border-line px-3 py-1">
                <span className="text-sm font-semibold">对应图像</span>
                {sol && sol.figures.length > 1 && <Segmented value={fig} onChange={setFig} options={sol.figures.map((_, i) => ({ v: i, t: `图 ${i + 1}` }))} />}
                <span className="truncate text-xs text-ink3">{F?.caption}</span>
              </div>
              <div className="min-h-0 flex-1 max-[820px]:overflow-y-auto">
                <div className="h-full max-[820px]:min-h-[300px]">
                  <Suspense fallback={null}>{C && base && <C key={`${id}-${fig}`} p={merge(base, F.patch ?? {})} id={'ex-' + F.module} />}</Suspense>
                </div>
              </div>
            </div>
          }
        />
      </div>
    </div>
  )
  if (mobile) return <div className="h-full min-w-0 flex-1">{detail ? body : listEl}</div>
  return (
    <div className="flex h-full min-w-0 flex-1">
      <div className="w-72 shrink-0 border-r border-line">{listEl}</div>
      {body}
    </div>
  )
}
