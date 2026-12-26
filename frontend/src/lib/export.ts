import { Plotly, charts, type ChartReg } from '../components/Plot'
import { useUi } from '../store/ui'

export function download(data: Blob | string, name: string, type = 'text/plain;charset=utf-8') {
  const b = typeof data === 'string' ? new Blob([data], { type }) : data
  const a = document.createElement('a')
  a.href = URL.createObjectURL(b)
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 10000)
}
export const safeName = (s: string) => s.replace(/[\\/:*?"<>|\s]+/g, '_').slice(0, 80)

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))
/** 深色模式下临时切换到浅色导出，保证白底黑字 */
export async function withLight<T>(light: boolean, f: () => Promise<T>): Promise<T> {
  const ui = useUi.getState()
  const old = ui.theme
  if (!light || document.documentElement.dataset.theme !== 'dark') return f()
  ui.set({ theme: 'light' })
  await sleep(500)
  try {
    return await f()
  } finally {
    ui.set({ theme: old })
  }
}

export async function chartImage(c: ChartReg, format: 'png' | 'svg', w = 1200, h = 750, scale = 3): Promise<string> {
  return Plotly.toImage(c.el, { format, width: w, height: h, scale: format === 'svg' ? 1 : scale })
}

export async function exportChart(c: ChartReg, format: 'png' | 'svg' | 'pdf', w: number, h: number) {
  const name = safeName(c.title)
  if (format === 'pdf') return download(await chartPdf(c, w, h), name + '.pdf')
  const url = await chartImage(c, format, w, h)
  download(await (await fetch(url)).blob(), `${name}.${format}`)
}

let fontB64: string | null = null
async function font(): Promise<string> {
  if (fontB64) return fontB64
  const r = await fetch('/fonts/NotoSansSC-subset.ttf')
  if (!r.ok) throw new Error('缺少 PDF 字体文件')
  const u = new Uint8Array(await r.arrayBuffer())
  let s = ''
  for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode(...u.subarray(i, i + 0x8000))
  return (fontB64 = btoa(s))
}

/** 矢量 PDF：把 Plotly 的 SVG 转成 PDF，并嵌入中文字体 */
export async function chartPdf(c: ChartReg, w: number, h: number): Promise<Blob> {
  const [{ jsPDF }, { svg2pdf }] = await Promise.all([import('jspdf'), import('svg2pdf.js')])
  const url = await chartImage(c, 'svg', w, h)
  const doc = new DOMParser().parseFromString(await (await fetch(url)).text(), 'image/svg+xml')
  const svg = document.importNode(doc.documentElement, true) as unknown as SVGSVGElement
  svg.querySelectorAll<SVGElement>('text,tspan').forEach((t) => {
    t.style.fontFamily = 'NotoSC'
    t.style.fontWeight = 'normal'
    t.setAttribute('font-family', 'NotoSC')
    // 字体子集不含数学减号等字符时替换为等价字符
    for (const n of t.childNodes) if (n.nodeType === 3 && n.nodeValue) n.nodeValue = n.nodeValue.replace(/\u2212/g, '-')
  })
  svg.style.position = 'fixed'
  svg.style.left = '-99999px'
  document.body.appendChild(svg)
  try {
    const pdf = new jsPDF({ orientation: w > h ? 'l' : 'p', unit: 'pt', format: [w * 0.75, h * 0.75], compress: true })
    pdf.addFileToVFS('NotoSC.ttf', await font())
    pdf.addFont('NotoSC.ttf', 'NotoSC', 'normal')
    pdf.setFont('NotoSC')
    await svg2pdf(svg, pdf, { x: 0, y: 0, width: w * 0.75, height: h * 0.75 })
    return pdf.output('blob')
  } finally {
    svg.remove()
  }
}

const strip = (s: string) => s.replace(/<[^>]+>/g, '')
/** 导出图中所有数据曲线。每条曲线占两列（x、y），数值为计算结果原值 */
export function chartCsv(c: ChartReg): string {
  const L = c.el.layout
  const tr = (c.el.data as any[]).filter((t) => t.x?.length && t.y?.length && t.meta !== 'aux' && (t.type ?? 'scatter') === 'scatter')
  const ax = (id: string | undefined, d: 'x' | 'y') => strip(L[(id ?? d).replace(d, d + 'axis')]?.title?.text ?? d)
  const head = tr.flatMap((t) => [`${strip(t.name ?? '曲线')} - ${ax(t.xaxis, 'x')}`, `${strip(t.name ?? '曲线')} - ${ax(t.yaxis, 'y')}`])
  const n = Math.max(0, ...tr.map((t) => t.x.length))
  const q = (v: any) => (v === null || v === undefined || Number.isNaN(v) ? '' : typeof v === 'number' ? String(v) : `"${String(v).replace(/"/g, '""')}"`)
  const rows = [head.map((x) => `"${x.replace(/"/g, '""')}"`).join(',')]
  for (let i = 0; i < n; i++) rows.push(tr.flatMap((t) => [q(t.x[i]), q(t.y[i])]).join(','))
  return '\ufeff' + rows.join('\r\n')
}

export const listCharts = () => [...charts.values()].filter((c) => c.el?.isConnected && c.el.data)
