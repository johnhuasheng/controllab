import { motion } from 'framer-motion'
import { ChevronLeft, ChevronRight, ChevronsRight, Pause, Play, RotateCcw } from 'lucide-react'
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { breakTex } from '../lib/texbreak'
import type { Solution, Step } from '../lib/types'
import { Button, IconBtn, Notice, cx } from './ui'
import { Rich, Tex } from './Tex'

const TAG: Record<Step['tag'], string> = { derive: '推导', subst: '代入', calc: '计算', result: '结论' }

export function SolTable({ t }: { t: NonNullable<Step['table']> }) {
  return (
    <div className="my-1.5 overflow-x-auto">
      <table className="mx-auto border-collapse text-center text-[0.95em]">
        {t.head.length > 0 && (
          <thead>
            <tr>
              {t.head.map((h, i) => (
                <th key={i} className="border border-line2 px-3 py-1 font-semibold">
                  <Rich text={h} />
                </th>
              ))}
            </tr>
          </thead>
        )}
        <tbody>
          {t.rows.map((r, i) => (
            <tr key={i} className={t.changes?.includes(i) ? 'bg-bad-soft' : undefined}>
              {r.map((c, j) => (
                <td key={j} className={cx('border border-line2 px-3 py-1', t.head.length === 0 && j === 0 && 'border-r-2 text-ink2')}>
                  <Rich text={c} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function StepLine({ s }: { s: Step }) {
  return (
    <div className="avoid-break grid grid-cols-[2.6em_1fr] gap-x-2 py-1">
      <span className={cx('pt-[0.15em] font-sans text-2xs', s.tag === 'result' ? 'font-semibold text-accent' : 'text-ink3')}>{TAG[s.tag]}</span>
      <div className="min-w-0">
        {s.text && (
          <p>
            <Rich text={s.text} />
          </p>
        )}
        {s.latex && <div className="py-1"><Formula tex={s.latex} center /></div>}
        {s.table && <SolTable t={s.table} />}
      </div>
    </div>
  )
}

/** 栏宽不够时只在等式之间换行；单行仍放不下时缩小字号，最多缩到 70%，再长才横向滚动 */
const Formula = ({ tex, center }: { tex: string; center?: boolean }) => {
  const ref = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => {
    const el = ref.current
    const box = el?.parentElement
    if (!el || !box) return
    let width = -1
    const fit = () => {
      width = box.clientWidth
      for (const x of el.children as Iterable<HTMLElement>) {
        x.style.fontSize = ''
        if (x.clientWidth > 0 && x.scrollWidth > x.clientWidth + 1) x.style.fontSize = `${Math.max(0.7, (x.clientWidth / x.scrollWidth) * 0.985)}em`
      }
    }
    fit()
    void document.fonts.ready.then(fit)
    const ro = new ResizeObserver(() => box.clientWidth !== width && fit())
    ro.observe(box)
    return () => ro.disconnect()
  }, [tex])
  const parts = breakTex(tex).map((t, i) => <Tex key={i} tex={'\\displaystyle ' + t} className={cx('tex-line', center && i > 0 && !t.startsWith('{}') && 'ml-[1.4em]')} />)
  return <div ref={ref} className={center ? 'flex flex-wrap items-baseline justify-center gap-y-1' : 'contents'}>{parts}</div>
}

const Head = ({ children }: { children: ReactNode }) => <h3 className="break-after-avoid mt-4 mb-1 border-b border-line pb-0.5 text-[1.05em] font-bold">{children}</h3>

/** 卷面条目：把整份解答展开为可逐行显示的序列 */
function flatten(sol: Solution, figure?: (i: number) => ReactNode): ReactNode[] {
  const out: ReactNode[] = []
  out.push(
    <>
      <Head>已知条件</Head>
      {sol.given.map((g, i) => (
        <p key={i} className="py-0.5 pl-[1.5em]">
          <Rich text={g} />
        </p>
      ))}
      <p className="py-0.5 pl-[1.5em]">
        <strong>求：</strong>
        <Rich text={sol.asks.join('；') + '。'} />
      </p>
    </>,
  )
  out.push(
    <>
      <Head>所用公式</Head>
      {sol.formulas.map((f, i) => (
        <div key={i} className="avoid-break flex flex-wrap items-center gap-x-4 gap-y-0.5 py-1 pl-[1.5em]">
          <span>{f.name}</span>
          <Formula tex={f.latex} />
          {f.cond && (
            <span className="text-[0.9em] text-ink3">
              （<Rich text={f.cond} />）
            </span>
          )}
        </div>
      ))}
    </>,
  )
  sol.sections.forEach((s, i) =>
    s.steps.forEach((q, j) =>
      out.push(
        <>
          {j === 0 && (
            <Head>
              {i === 0 && <span className="mr-1">解：</span>}
              <Rich text={s.title} />
            </Head>
          )}
          <StepLine s={q} />
        </>,
      ),
    ),
  )
  if (figure && sol.figures.length)
    out.push(
      <>
        <Head>对应图像</Head>
        {sol.figures.map((f, i) => (
          <figure key={i} className="avoid-break my-2">
            {figure(i)}
            <figcaption className="text-center text-[0.9em] text-ink2">
              图 {i + 1}　<Rich text={f.caption} />
            </figcaption>
          </figure>
        ))}
      </>,
    )
  out.push(
    <>
      <Head>最终答案</Head>
      <div className="avoid-break border-l-[3px] border-accent py-1 pl-3">
        <span className="font-bold">答：</span>
        {sol.answer.map((a, i) => (
          <p key={i} className="py-0.5">
            <Rich text={a} />
          </p>
        ))}
      </div>
    </>,
  )
  out.push(
    <>
      <Head>易错点提示</Head>
      <ul className="list-disc space-y-1 pl-[2.2em]">
        {sol.pitfalls.map((a, i) => (
          <li key={i}>
            <Rich text={a} />
          </li>
        ))}
      </ul>
    </>,
  )
  return out
}

export function Paper({ sol, figure, upto }: { sol: Solution; figure?: (i: number) => ReactNode; upto?: number }) {
  const items = useMemo(() => flatten(sol, figure), [sol, figure])
  const n = upto ?? items.length
  return (
    <article className="font-serif text-[1.02rem] leading-[1.75]">
      <h2 className="text-center text-[1.2em] font-bold">{sol.title}</h2>
      {sol.statement && (
        <p className="mt-2 indent-[2em]">
          <strong>题目　</strong>
          <Rich text={sol.statement} />
        </p>
      )}
      {items.slice(0, n).map((x, i) =>
        upto !== undefined && i === n - 1 && i > 0 ? (
          <motion.div key={i} data-last initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.22 }}>
            {x}
          </motion.div>
        ) : (
          <div key={i}>{x}</div>
        ),
      )}
    </article>
  )
}

/** 教学解题视图：逐步展开 */
export function StepSolution({ sol, error, header }: { sol: Solution | null; error?: string | null; header?: ReactNode }) {
  const total = useMemo(() => (sol ? flatten(sol).length : 0), [sol])
  const [n, setN] = useState(2)
  const [play, setPlay] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const title = sol?.title
  useEffect(() => {
    setN(2)
    setPlay(false)
  }, [title])
  useEffect(() => {
    if (!play) return
    if (n >= total) return setPlay(false)
    const t = setTimeout(() => setN((x) => x + 1), 1800)
    return () => clearTimeout(t)
  }, [play, n, total])
  useEffect(() => {
    if (n > 2 && n <= total) box.current?.querySelector('[data-last]')?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [n, total])
  useEffect(() => {
    const f = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement
      if (/^(INPUT|TEXTAREA|SELECT|BUTTON)$/.test(t.tagName) || t.getAttribute?.('role') === 'separator' || e.ctrlKey || e.altKey || document.querySelector('[role=dialog]')) return
      if (e.key === 'ArrowRight' || e.key === ' ') {
        e.preventDefault()
        setN((x) => Math.min(total, x + 1))
      } else if (e.key === 'ArrowLeft') setN((x) => Math.max(1, x - 1))
    }
    addEventListener('keydown', f)
    return () => removeEventListener('keydown', f)
  }, [total])
  const shown = Math.min(n, total)
  return (
    <div className="flex h-full min-h-0 flex-col bg-sunken">
      {header}
      <div ref={box} className="min-h-0 flex-1 overflow-auto px-3 py-4 sm:px-6">
        <div className="mx-auto max-w-[52rem] border border-line bg-paper px-5 py-6 sm:px-9">
          {error ? <Notice tone="bad">{error}</Notice> : sol ? <Paper sol={sol} upto={shown} /> : <p className="py-10 text-center text-ink3">正在推导…</p>}
          {sol && shown < total && (
            <button type="button" onClick={() => setN(shown + 1)} className="mt-4 h-9 w-full rounded-md border border-dashed border-line2 font-sans text-sm text-accent hover:bg-accent-soft">
              下一步，显示下一行计算过程（空格键或 →）
            </button>
          )}
        </div>
      </div>
      <div className="flex h-11 shrink-0 items-center gap-1.5 border-t border-line bg-panel px-3">
        <Button kind="primary" onClick={() => setN(Math.min(total, shown + 1))} disabled={!sol || shown >= total}>
          下一步
          <ChevronRight size={15} />
        </Button>
        <IconBtn label="上一步" onClick={() => setN(Math.max(1, shown - 1))} disabled={!sol || shown <= 1}>
          <ChevronLeft size={16} />
        </IconBtn>
        <IconBtn label={play ? '暂停播放' : '自动播放'} onClick={() => setPlay(!play)} disabled={!sol || shown >= total} active={play}>
          {play ? <Pause size={15} /> : <Play size={15} />}
        </IconBtn>
        <IconBtn label="从头开始" onClick={() => setN(1)} disabled={!sol}>
          <RotateCcw size={15} />
        </IconBtn>
        <Button kind="ghost" onClick={() => setN(total)} disabled={!sol || shown >= total}>
          <ChevronsRight size={15} />
          全部展开
        </Button>
        <span className="num ml-auto text-xs text-ink3">
          {sol ? `${shown} / ${total}` : ''}
        </span>
      </div>
    </div>
  )
}
