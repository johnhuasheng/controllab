import Plotly from 'plotly.js-cartesian-dist-min'
import zhCN from 'plotly.js-locales/zh-cn'
import { memo, useEffect, useMemo, useRef } from 'react'
import { usePalette, type Palette } from '../lib/theme'
import { useUi } from '../store/ui'

Plotly.register(zhCN)
export { Plotly }

export interface ChartReg {
  id: string
  title: string
  el: any
}
/** 当前页面上的图表，供导出与报告使用 */
export const charts = new Map<string, ChartReg>()

export const FONT = "'Inter Variable','Microsoft YaHei UI','Microsoft YaHei','PingFang SC','Noto Sans SC','WenQuanYi Zen Hei',sans-serif"

export function axis(p: Palette, title: string, extra: any = {}) {
  return {
    title: { text: title, standoff: 8, font: { size: 12, color: p.ink2 } },
    gridcolor: p.grid, gridwidth: 1, zeroline: true, zerolinecolor: p.zero, zerolinewidth: 1,
    linecolor: p.zero, showline: true, mirror: true, ticks: 'outside', ticklen: 4, tickcolor: p.zero,
    tickfont: { size: 11, color: p.ink2 }, automargin: true, exponentformat: 'power', ...extra,
  }
}

/** Plotly 默认会按像素误差抽稀折线，放大后能看出折角；曲线点数适中时关闭抽稀 */
const smooth = (data: any[]) => data.map((t) => (t.line && t.x?.length > 2 && t.x.length <= 6000 ? { ...t, line: { simplify: false, ...t.line } } : t))

interface Props {
  id: string
  title: string
  data: any[]
  layout: any
  className?: string
  /** 值改变时重置缩放；相同则保留用户缩放 */
  rev?: string | number
  /** 点击绘图区任意位置，返回数据坐标 */
  onPoint?: (x: number, y: number) => void
  empty?: string
}

function scaleFonts(o: any, k: number): any {
  if (k === 1) return o
  const f = (v: any): any => {
    if (Array.isArray(v)) return v.map(f)
    if (v && typeof v === 'object') {
      const r: any = {}
      for (const q of Object.keys(v)) r[q] = q === 'font' || q === 'tickfont' ? { ...v[q], size: Math.round((v[q].size ?? 12) * k) } : f(v[q])
      return r
    }
    return v
  }
  return f(o)
}

export const Plot = memo(({ id, title, data, layout, className, rev = 0, onPoint, empty }: Props) => {
  const ref = useRef<HTMLDivElement>(null)
  const p = usePalette()
  const scale = useUi((s) => s.scale)
  const cb = useRef(onPoint)
  cb.current = onPoint
  const pending = useRef<any>(null)
  const full = useMemo(
    () =>
      scaleFonts(
        {
          autosize: true, margin: { l: 58, r: 18, t: 30, b: 44 }, paper_bgcolor: p.bg, plot_bgcolor: p.bg,
          font: { family: FONT, size: 12, color: p.ink }, hovermode: 'closest', dragmode: 'pan', showlegend: false,
          hoverlabel: { font: { family: FONT, size: 12, color: p.ink }, bgcolor: p.bg, bordercolor: p.zero },
          legend: { orientation: 'h', x: 0, y: 1.0, yanchor: 'bottom', font: { size: 12, color: p.ink }, bgcolor: 'rgba(0,0,0,0)' },
          ...layout, uirevision: rev,
        },
        scale,
      ),
    [layout, p, rev, scale],
  )

  useEffect(() => {
    const el = ref.current as any
    if (!el) return
    pending.current = Plotly.react(el, smooth(data), full, { responsive: false, displaylogo: false, showSendToCloud: false, showEditInChartStudio: false, scrollZoom: true, displayModeBar: matchMedia('(hover: none)').matches ? false : 'hover', locale: 'zh-CN', doubleClick: 'reset', modeBarButtonsToRemove: ['toImage', 'select2d', 'lasso2d', 'autoScale2d', 'toggleSpikelines', 'hoverClosestCartesian', 'hoverCompareCartesian'] })
  }, [data, full])

  useEffect(() => {
    const el = ref.current as any
    if (!el) return
    charts.set(id, { id, title, el })
    let raf = 0
    const ro = new ResizeObserver(() => {
      cancelAnimationFrame(raf)
      raf = requestAnimationFrame(() => {
        if (el._fullLayout && el.offsetWidth > 20 && el.offsetHeight > 20) pending.current = Plotly.Plots.resize(el)
      })
    })
    ro.observe(el)
    let down: [number, number] | null = null
    const md = (e: PointerEvent) => (down = [e.clientX, e.clientY])
    const mu = (e: PointerEvent) => {
      if (!cb.current || !down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4) return
      const l = el._fullLayout
      if (!l?.xaxis || (e.target as HTMLElement).closest?.('.modebar')) return
      const b = el.getBoundingClientRect()
      const px = e.clientX - b.left - l.xaxis._offset
      const py = e.clientY - b.top - l.yaxis._offset
      if (px < 0 || py < 0 || px > l.xaxis._length || py > l.yaxis._length) return
      cb.current(l.xaxis.p2d(px), l.yaxis.p2d(py))
    }
    el.addEventListener('pointerdown', md, true)
    addEventListener('pointerup', mu, true)
    return () => {
      ro.disconnect()
      cancelAnimationFrame(raf)
      el.removeEventListener('pointerdown', md, true)
      removeEventListener('pointerup', mu, true)
      if (charts.get(id)?.el === el) charts.delete(id)
    }
  }, [id, title])

  // 绘制与自适应边距是异步的，等最近一次完成后再清理，否则快速切换页面时 Plotly 会访问已删除的布局
  useEffect(() => {
    const el = ref.current
    return () => {
      const done = () => el && !el.isConnected && Plotly.purge(el)
      void Promise.resolve(pending.current).then(done, done)
    }
  }, [])

  return (
    <div className={'relative min-h-0 min-w-0 ' + (className ?? 'h-full w-full')} style={{ background: p.bg }}>
      <div ref={ref} className="absolute inset-0" role="img" aria-label={title} />
      {empty && <div className="pointer-events-none absolute inset-0 flex items-center justify-center p-6 text-center text-sm text-ink3">{empty}</div>}
    </div>
  )
})
