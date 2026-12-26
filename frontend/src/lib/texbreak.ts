const REL = new Set(['=', '\\Rightarrow', '\\Leftrightarrow', '\\approx'])
const TOKEN = /\\(?:[a-zA-Z]+|.)|[\s\S]/g

/** 粗略估计显示宽度（字符数），分式只计较长的一半 */
const width = (t: string) => t.replace(/\\(?:left|right|displaystyle|text|mathcal)/g, '').replace(/\\[a-zA-Z]+/g, 'x').replace(/[{}^_\s]/g, '').length

/** 很长的多项式再从最外层的加减号处分段，加减号留在后一段开头 */
function breakSum(tex: string): string[] {
  if (width(tex) <= 32) return [tex]
  const out: string[] = []
  let cur = ''
  let depth = 0
  let prev = ''
  for (const t of tex.match(TOKEN) ?? []) {
    if (t === '\\left' || t === '\\right') return [tex]
    if (t === '\\begin' || '{(['.includes(t)) depth++
    else if (t === '\\end' || '})]'.includes(t)) depth--
    if (depth === 0 && (t === '+' || t === '-') && prev && !'=<>^_'.includes(prev) && !REL.has(prev) && width(cur) >= 12) {
      out.push(cur)
      cur = '{}'
    }
    cur += t
    if (t.trim()) prev = t
  }
  return [...out, cur]
}

/** 把长公式拆成若干段，供窄栏内换行。只在最外层的 \quad、等号和推出号处断开，括号、分式、矩阵内部不动。拆不清时整条返回。 */
export function breakTex(tex: string): string[] {
  const out: string[] = []
  let cur = ''
  let rel = 0
  let depth = 0
  let skip = false // \left、\right 之后的定界符不计入括号层数
  const push = () => {
    // 首尾的“\ ”间距要整体去掉，只去空格会留下孤立的反斜杠
    const x = cur.replace(/^(?:\\ |\s)+/, '').replace(/(?:\\ |\s)+$/, '')
    if (x) out.push(x)
    cur = ''
    rel = 0
  }
  for (const t of tex.match(TOKEN) ?? []) {
    if (skip) {
      skip = t === ' '
      cur += t
      continue
    }
    if (t === '\\left' || t === '\\right') {
      depth += t === '\\left' ? 1 : -1
      skip = true
    } else if (t === '\\begin' || '{(['.includes(t)) depth++
    else if (t === '\\end' || '})]'.includes(t)) depth--
    if (depth < 0) return [tex]
    if (depth === 0 && (t === '\\quad' || t === '\\qquad')) {
      push()
      continue
    }
    // 首个关系符与左端连在一起，从第二个起可另起一行
    if (depth === 0 && REL.has(t) && cur.trim() && ++rel > 1) {
      push()
      cur = '{}'
      rel = t === '=' || t === '\\approx' ? 1 : 0 // 推出号后面的等式保持完整
    }
    cur += t
  }
  if (depth !== 0) return [tex]
  push()
  return out.length ? out.flatMap(breakSum) : [tex]
}
