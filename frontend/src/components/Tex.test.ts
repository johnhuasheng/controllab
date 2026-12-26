import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { expect, test } from 'vitest'
import { Rich } from './Tex'

const html = (text: string) => renderToStaticMarkup(createElement(Rich, { text }))

test('公式后的标点与公式不分行，文字不丢失', () => {
  const x = html('取 $K=1$。分别求解，**结果**，完')
  expect(x).toMatch(/whitespace-nowrap.*。<\/span>分别求解/)
  expect(x).toContain('</strong>，完')
  expect(html('$K=1$ 时')).not.toContain('whitespace-nowrap')
})
