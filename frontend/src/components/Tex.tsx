import katex from 'katex'
import { memo, useMemo, type ReactNode } from 'react'

const cache = new Map<string, string>()
function html(tex: string, display: boolean): string {
  const k = (display ? 'D' : 'I') + tex
  let h = cache.get(k)
  if (h === undefined) {
    h = katex.renderToString(tex, { displayMode: display, throwOnError: false, strict: false, trust: false, output: 'html' })
    if (cache.size > 3000) cache.clear()
    cache.set(k, h)
  }
  return h
}

export const Tex = memo(({ tex, block, className }: { tex: string; block?: boolean; className?: string }) => {
  const h = useMemo(() => html(tex, !!block), [tex, block])
  // KaTeX 输出由本地库生成（trust: false），不含用户提供的原始 HTML
  return block ? <div className={'tex-block ' + (className ?? '')} dangerouslySetInnerHTML={{ __html: h }} /> : <span className={className} dangerouslySetInnerHTML={{ __html: h }} />
})

/** 含 $行内公式$ 与 **加粗** 的文本 */
export const Rich = memo(({ text }: { text: string }) => {
  const parts = useMemo(
    () => {
      const ps = text.split(/(\$[^$]+\$|\*\*[^*]+\*\*)/)
      return ps.map((t, i): ReactNode => {
        // 公式后的标点跟随公式，不单独落到下一行行首；公式很长时仍允许换行
        const glue = (s: string | undefined, f: string | undefined) => (f?.startsWith('$') && f.length <= 60 && s?.match(/^[，。；：、？！）]+/)?.[0]) || ''
        if (t.startsWith('$') && t.length > 2) {
          const q = glue(ps[i + 1], t)
          const x = <Tex key={i} tex={t.slice(1, -1)} />
          return q ? <span key={i} className="whitespace-nowrap">{x}{q}</span> : x
        }
        if (t.startsWith('**') && t.length > 4) return <strong key={i}>{t.slice(2, -2)}</strong>
        return t.slice(glue(t, ps[i - 1]).length)
      })
    },
    [text],
  )
  return <>{parts}</>
})
