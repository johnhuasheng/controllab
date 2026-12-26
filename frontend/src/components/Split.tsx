import { useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { useMobile } from '../lib/theme'

/** 可拖动的分隔条；键盘方向键同样可以调整 */
export function Handle({ dir, onDelta, label }: { dir: 'x' | 'y'; onDelta: (d: number) => void; label: string }) {
  const [on, setOn] = useState(false)
  const last = useRef(0)
  return (
    <div
      role="separator"
      aria-label={label}
      aria-orientation={dir === 'x' ? 'vertical' : 'horizontal'}
      tabIndex={0}
      onKeyDown={(e) => {
        const d = { ArrowLeft: -16, ArrowUp: -16, ArrowRight: 16, ArrowDown: 16 }[e.key]
        if (d) {
          e.preventDefault()
          onDelta(d)
        }
      }}
      onPointerDown={(e) => {
        ;(e.target as HTMLElement).setPointerCapture(e.pointerId)
        last.current = dir === 'x' ? e.clientX : e.clientY
        setOn(true)
      }}
      onPointerMove={(e) => {
        if (!on) return
        const v = dir === 'x' ? e.clientX : e.clientY
        onDelta(v - last.current)
        last.current = v
      }}
      onPointerUp={() => setOn(false)}
      onPointerCancel={() => setOn(false)}
      className={`relative z-10 shrink-0 touch-none transition-colors ${dir === 'x' ? 'w-px cursor-col-resize before:absolute before:inset-y-0 before:-left-1 before:w-2' : 'h-px cursor-row-resize before:absolute before:inset-x-0 before:-top-1 before:h-2'} before:content-[''] ${on ? 'bg-accent' : 'bg-line hover:bg-accent'}`}
    />
  )
}

/** 两格可调布局，移动端或可用宽度不足时自动改为纵向堆叠。stack 用于图表：上下排列且高度不足时保持最小高度并滚动，可分别指定两格 */
export function Split({ dir, a, b, init = 0.5, min = 0.2, stack }: { dir: 'x' | 'y'; a: ReactNode; b: ReactNode; init?: number; min?: number; stack?: number | [number, number] }) {
  const [f, setF] = useState(init)
  const ref = useRef<HTMLDivElement>(null)
  const mobile = useMobile()
  const [narrow, setNarrow] = useState(false)
  useLayoutEffect(() => {
    const el = ref.current!
    const check = () => el.clientWidth > 0 && setNarrow(el.clientWidth < 560)
    check()
    const ro = new ResizeObserver(check)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  const d = mobile || narrow ? 'y' : dir
  const [la, lb] = d === 'y' && stack ? (Array.isArray(stack) ? stack : [stack, stack]) : []
  return (
    <div ref={ref} className={`flex h-full min-h-0 w-full min-w-0 ${d === 'x' ? 'flex-row' : `flex-col ${stack ? 'overflow-y-auto' : ''}`}`}>
      <div className="min-h-0 min-w-0 overflow-hidden" style={{ flex: `${f} 1 0%`, minHeight: la }}>
        {a}
      </div>
      <Handle
        dir={d}
        label="调整图表大小"
        onDelta={(q) => {
          const r = ref.current!.getBoundingClientRect()
          setF((v) => Math.min(1 - min, Math.max(min, v + q / (d === 'x' ? r.width : r.height))))
        }}
      />
      <div className="min-h-0 min-w-0 overflow-hidden" style={{ flex: `${1 - f} 1 0%`, minHeight: lb }}>
        {b}
      </div>
    </div>
  )
}
