import { AnimatePresence, motion } from 'framer-motion'
import { ChevronDown, CircleAlert, CircleCheck, Info, X } from 'lucide-react'
import { useEffect, useId, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { fmt, niceStep, plainNum } from '../lib/fmt'
import { useToast } from '../store/ui'
import { Tex } from './Tex'

export const cx = (...a: (string | false | null | undefined)[]) => a.filter(Boolean).join(' ')

type BtnProps = { children?: ReactNode; onClick?: () => void; kind?: 'primary' | 'default' | 'ghost' | 'danger'; disabled?: boolean; title?: string; active?: boolean; className?: string; type?: 'button' | 'submit' }
export function Button({ children, kind = 'default', active, className, type = 'button', ...p }: BtnProps) {
  return (
    <button
      type={type}
      {...p}
      aria-pressed={active === undefined ? undefined : active}
      className={cx(
        'inline-flex h-7 shrink-0 items-center justify-center gap-1.5 rounded-md px-2.5 text-sm whitespace-nowrap transition-colors disabled:opacity-45',
        kind === 'primary' && 'bg-accent font-medium text-accent-ink enabled:hover:opacity-90',
        kind === 'default' && (active ? 'border border-accent bg-accent-soft text-accent' : 'border border-line2 bg-panel text-ink enabled:hover:bg-hover'),
        kind === 'ghost' && (active ? 'bg-accent-soft text-accent' : 'text-ink2 enabled:hover:bg-hover enabled:hover:text-ink'),
        kind === 'danger' && 'border border-line2 bg-panel text-bad enabled:hover:bg-bad-soft',
        className,
      )}
    >
      {children}
    </button>
  )
}

export function IconBtn({ label, children, active, className, ...p }: { label: string; children: ReactNode; onClick?: () => void; active?: boolean; disabled?: boolean; className?: string }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      {...p}
      className={cx('inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md transition-colors disabled:opacity-35', active ? 'bg-accent-soft text-accent' : 'text-ink2 enabled:hover:bg-hover enabled:hover:text-ink', className)}
    >
      {children}
    </button>
  )
}

export function Segmented<T extends string | number>({ value, options, onChange, full, label }: { value: T; options: { v: T; t: string; d?: boolean }[]; onChange: (v: T) => void; full?: boolean; label?: string }) {
  return (
    <div role="radiogroup" aria-label={label} className={cx('inline-flex max-w-full overflow-x-auto rounded-md border border-line bg-sunken p-0.5', full && 'flex w-full')}>
      {options.map((o) => (
        <button
          key={o.v}
          type="button"
          role="radio"
          aria-checked={o.v === value}
          disabled={o.d}
          onClick={() => onChange(o.v)}
          className={cx('h-6 shrink-0 rounded-[4px] px-2.5 text-sm whitespace-nowrap transition-colors disabled:opacity-40', full && 'flex-1 px-1', o.v === value ? 'bg-panel font-medium text-ink shadow-[0_0_0_1px_var(--c-line2)]' : 'text-ink2 hover:text-ink')}
        >
          {o.t}
        </button>
      ))}
    </div>
  )
}

export function Select<T extends string>({ value, options, onChange, label, className }: { value: T; options: { v: T; t: string }[]; onChange: (v: T) => void; label?: string; className?: string }) {
  return (
    <span className={cx('relative inline-flex', className)}>
      <select aria-label={label} value={value} onChange={(e) => onChange(e.target.value as T)} className="h-7 w-full appearance-none rounded-md border border-line2 bg-panel pr-7 pl-2 text-sm text-ink hover:bg-hover">
        {options.map((o) => (
          <option key={o.v} value={o.v}>
            {o.t}
          </option>
        ))}
      </select>
      <ChevronDown size={14} className="pointer-events-none absolute top-1.5 right-2 text-ink3" />
    </span>
  )
}

export function Switch({ on, onChange, children }: { on: boolean; onChange: (v: boolean) => void; children?: ReactNode }) {
  return (
    <button type="button" role="switch" aria-checked={on} onClick={() => onChange(!on)} className="flex min-h-6 items-center gap-2 text-left text-sm text-ink">
      <span className={cx('relative h-4 w-7 shrink-0 rounded-full transition-colors', on ? 'bg-accent' : 'bg-line2')}>
        <span className={cx('absolute top-0.5 h-3 w-3 rounded-full bg-panel transition-[left]', on ? 'left-3.5' : 'left-0.5')} />
      </span>
      {children}
    </button>
  )
}

export function Check({ on, onChange, children, color }: { on: boolean; onChange: (v: boolean) => void; children?: ReactNode; color?: string }) {
  return (
    <label className="flex min-h-6 cursor-pointer items-center gap-2 text-sm">
      <input type="checkbox" checked={on} onChange={(e) => onChange(e.target.checked)} className="h-3.5 w-3.5 accent-(--c-accent)" />
      {color && <span className="h-0.5 w-4 shrink-0 rounded" style={{ background: color }} />}
      <span className="min-w-0">{children}</span>
    </label>
  )
}

/** 数字输入：编辑期间保留原始文本，回车或失焦时提交 */
export function Num({ value, onChange, min, max, unit, width = '5rem', label, placeholder, allowEmpty }: { value: number | null; onChange: (v: number | null) => void; min?: number; max?: number; unit?: string; width?: string; label?: string; placeholder?: string; allowEmpty?: boolean }) {
  const [txt, setTxt] = useState<string | null>(null)
  const commit = () => {
    if (txt === null) return
    const t = txt.trim().replace('−', '-')
    setTxt(null)
    if (t === '') {
      if (allowEmpty) onChange(null)
      return
    }
    let v = Number(t)
    if (!Number.isFinite(v)) return
    if (min !== undefined) v = Math.max(min, v)
    if (max !== undefined) v = Math.min(max, v)
    if (v !== value) onChange(v)
  }
  return (
    <span className="inline-flex h-7 items-center rounded-md border border-line2 bg-panel focus-within:border-accent" style={{ width }}>
      <input
        aria-label={label}
        inputMode="decimal"
        placeholder={placeholder}
        className="num h-full w-full min-w-0 bg-transparent px-2 text-right text-sm outline-none placeholder:text-ink3"
        value={txt ?? (value === null ? '' : plainNum(value, 7))}
        onFocus={(e) => e.target.select()}
        onChange={(e) => setTxt(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === 'Enter') (e.target as HTMLInputElement).blur()
          if (e.key === 'Escape') setTxt(null)
        }}
      />
      {unit && <span className="shrink-0 pr-2 text-xs text-ink3">{unit}</span>}
    </span>
  )
}

export function Field({ label, children, hint }: { label: ReactNode; children: ReactNode; hint?: string }) {
  return (
    <div className="flex min-h-7 items-center justify-between gap-3">
      <span className="min-w-0 text-sm text-ink2" title={hint}>
        {label}
      </span>
      {children}
    </div>
  )
}

/** 参数滑块：数值可直接输入，范围可编辑 */
export function Slider({ label, tex, value, min, max, step, onChange, onRange, unit, log, auto }: { /** 范围由当前值推算而非用户指定：拖动期间保持不变，避免范围随数值漂移 */ auto?: boolean; label: string; tex?: string; value: number; min: number; max: number; step?: number; onChange: (v: number) => void; onRange?: (min: number, max: number) => void; unit?: string; log?: boolean }) {
  const [edit, setEdit] = useState(false)
  const id = useId()
  const held = useRef([min, max])
  if (!auto || value < held.current[0] || value > held.current[1] * 1.0001) held.current = [min, max]
  const lo = Math.min(held.current[0], value)
  const hi = Math.max(held.current[1], value)
  const L = log && lo > 0
  const toS = (v: number) => (L ? Math.log10(v / lo) / Math.log10(hi / lo) : v)
  const fromS = (q: number) => (L ? Number((lo * (hi / lo) ** q).toPrecision(3)) : q)
  const st = L ? 0.001 : (step ?? niceStep(lo, hi))
  const frac = L ? toS(value) : (value - lo) / (hi - lo || 1)
  return (
    <div className="py-1">
      <div className="flex items-center justify-between gap-2">
        <label htmlFor={id} className="flex min-w-0 items-center gap-1.5 text-sm text-ink">
          {tex ? <Tex tex={tex} /> : label}
          {onRange && (
            <button type="button" className="text-2xs text-ink3 hover:text-accent" onClick={() => setEdit(!edit)} title="修改滑块范围">
              {fmt(lo, 3)}～{fmt(hi, 3)}
            </button>
          )}
        </label>
        <Num value={value} onChange={(v) => v !== null && onChange(v)} unit={unit} width={unit ? `${4.4 + unit.length * 0.44}rem` : '5rem'} label={label} />
      </div>
      {edit && onRange && (
        <div className="my-1 flex items-center gap-2 text-xs text-ink3">
          范围
          <Num value={lo} width="4.5rem" label="最小值" onChange={(v) => v !== null && v < hi && onRange(v, hi)} />～
          <Num value={hi} width="4.5rem" label="最大值" onChange={(v) => v !== null && v > lo && onRange(lo, v)} />
        </div>
      )}
      <input
        id={id}
        type="range"
        min={L ? 0 : lo}
        max={L ? 1 : hi}
        step={st}
        value={toS(value)}
        style={{ '--fill': `${Math.min(100, Math.max(0, frac * 100))}%` } as CSSProperties}
        onChange={(e) => onChange(L ? fromS(Number(e.target.value)) : Number(Number(e.target.value).toPrecision(8)))}
      />
    </div>
  )
}

export function Section({ title, children, right, open: init = true }: { title: string; children: ReactNode; right?: ReactNode; open?: boolean }) {
  const [open, setOpen] = useState(init)
  return (
    <section className="border-b border-line">
      <div className="flex h-9 items-center gap-1 pr-2 pl-3">
        <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className="flex min-w-0 flex-1 items-center gap-1.5 text-left text-sm font-semibold text-ink">
          <ChevronDown size={14} className={cx('shrink-0 text-ink3 transition-transform', !open && '-rotate-90')} />
          {title}
        </button>
        {right}
      </div>
      {open && <div className="space-y-1.5 px-3 pb-3">{children}</div>}
    </section>
  )
}

export type Tone = 'good' | 'bad' | 'warn' | 'none'
export function Badge({ tone, children }: { tone: Tone; children: ReactNode }) {
  const I = tone === 'good' ? CircleCheck : tone === 'none' ? Info : CircleAlert
  return (
    <span className={cx('inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-xs font-medium', tone === 'good' && 'bg-good-soft text-good', tone === 'bad' && 'bg-bad-soft text-bad', tone === 'warn' && 'bg-warn-soft text-warn', tone === 'none' && 'bg-hover text-ink2')}>
      <I size={13} className="shrink-0" />
      {children}
    </span>
  )
}
export const stTone = (s?: string): Tone => (s === 'stable' ? 'good' : s === 'marginal' ? 'warn' : s ? 'bad' : 'none')
export const stText = (s?: string) => (s === 'stable' ? '稳定' : s === 'marginal' ? '临界稳定' : s === 'unstable' ? '不稳定' : '—')

/** 指标行：名称、数值、单位、次要说明 */
export function Metric({ name, value, unit, note, tone }: { name: ReactNode; value: ReactNode; unit?: string; note?: string; tone?: Tone }) {
  return (
    <div className="flex items-baseline justify-between gap-3 border-b border-line/60 py-1 last:border-0" title={note}>
      <span className="min-w-0 text-sm text-ink2">{name}</span>
      <span className={cx('num shrink-0 text-right text-base font-medium', tone === 'bad' ? 'text-bad' : tone === 'good' ? 'text-good' : tone === 'warn' ? 'text-warn' : 'text-ink')}>
        {value}
        {unit && value !== '—' && value !== '∞' && <span className="ml-1 text-xs font-normal text-ink3">{unit}</span>}
      </span>
    </div>
  )
}

export function Notice({ tone = 'none', children }: { tone?: Tone; children: ReactNode }) {
  const I = tone === 'none' ? Info : tone === 'good' ? CircleCheck : CircleAlert
  return (
    <div className={cx('flex gap-2 rounded-md px-2.5 py-2 text-sm', tone === 'bad' ? 'bg-bad-soft text-bad' : tone === 'warn' ? 'bg-warn-soft text-warn' : tone === 'good' ? 'bg-good-soft text-good' : 'bg-sunken text-ink2')}>
      <I size={15} className="mt-0.5 shrink-0" />
      <div className="min-w-0">{children}</div>
    </div>
  )
}

export function Dialog({ title, onClose, children, width = '34rem', footer }: { title: string; onClose: () => void; children: ReactNode; width?: string; footer?: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null
    ref.current?.focus()
    const f = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation()
        onClose()
      }
    }
    addEventListener('keydown', f, true)
    return () => {
      removeEventListener('keydown', f, true)
      prev?.focus?.()
    }
    // 只在挂载时绑定
    // eslint-disable-next-line
  }, [])
  return (
    <motion.div className="fixed inset-0 z-50 flex items-start justify-center bg-black/35 p-4 pt-[8vh]" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.12 }} onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <motion.div ref={ref} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title} initial={{ y: 8 }} animate={{ y: 0 }} transition={{ duration: 0.15 }} className="flex max-h-[82vh] w-full flex-col rounded-lg border border-line bg-panel shadow-xl outline-none" style={{ maxWidth: width }}>
        <div className="flex h-11 shrink-0 items-center justify-between border-b border-line pr-2 pl-4">
          <h2 className="text-md font-semibold">{title}</h2>
          <IconBtn label="关闭" onClick={onClose}>
            <X size={16} />
          </IconBtn>
        </div>
        <div className="min-h-0 flex-1 overflow-auto p-4">{children}</div>
        {footer && <div className="flex shrink-0 justify-end gap-2 border-t border-line px-4 py-3">{footer}</div>}
      </motion.div>
    </motion.div>
  )
}

export function Toasts() {
  const { list, drop } = useToast()
  return (
    <div className="pointer-events-none fixed bottom-9 left-1/2 z-[60] flex -translate-x-1/2 flex-col items-center gap-2" aria-live="polite">
      <AnimatePresence>
        {list.map((t) => (
          <motion.div key={t.id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.15 }} onClick={() => drop(t.id)} className="pointer-events-auto flex max-w-[90vw] items-center gap-2 rounded-md border border-line2 bg-panel px-3 py-2 text-sm shadow-lg">
            {t.kind === 'ok' ? <CircleCheck size={16} className="shrink-0 text-good" /> : t.kind === 'error' ? <CircleAlert size={16} className="shrink-0 text-bad" /> : <Info size={16} className="shrink-0 text-accent" />}
            {t.text}
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  )
}

/** 下拉菜单 */
export function Menu({ trigger, items }: { trigger: (open: () => void, on: boolean) => ReactNode; items: ({ t: string; k?: string; icon?: ReactNode; run: () => void; d?: boolean } | '-')[] }) {
  const [on, setOn] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!on) return
    const f = (e: MouseEvent) => !ref.current?.contains(e.target as Node) && setOn(false)
    const g = (e: KeyboardEvent) => e.key === 'Escape' && setOn(false)
    addEventListener('mousedown', f)
    addEventListener('keydown', g)
    return () => {
      removeEventListener('mousedown', f)
      removeEventListener('keydown', g)
    }
  }, [on])
  return (
    <div ref={ref} className="relative">
      {trigger(() => setOn(!on), on)}
      {on && (
        <div role="menu" className="absolute right-0 z-40 mt-1 min-w-52 rounded-md border border-line2 bg-panel py-1 shadow-lg">
          {items.map((it, i) =>
            it === '-' ? (
              <div key={i} className="my-1 border-t border-line" />
            ) : (
              <button
                key={i}
                type="button"
                role="menuitem"
                disabled={it.d}
                onClick={() => {
                  setOn(false)
                  it.run()
                }}
                className="flex h-8 w-full items-center gap-2 px-3 text-left text-sm hover:bg-hover disabled:opacity-40"
              >
                <span className="w-4 text-ink3">{it.icon}</span>
                <span className="flex-1">{it.t}</span>
                {it.k && <span className="text-xs text-ink3">{it.k}</span>}
              </button>
            ),
          )}
        </div>
      )}
    </div>
  )
}
