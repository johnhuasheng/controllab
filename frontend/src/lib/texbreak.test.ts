import { expect, test } from 'vitest'
import { breakTex } from './texbreak'

test('短公式不拆', () => {
  expect(breakTex('a=b')).toEqual(['a=b'])
  expect(breakTex('\\sum_{i=1}^{m}x_i=0')).toEqual(['\\sum_{i=1}^{m}x_i=0'])
})
test('在并列项和第二个等号处断开', () => {
  expect(breakTex('\\omega=1,\\quad K=2')).toEqual(['\\omega=1,', 'K=2'])
  expect(breakTex('s=a(-b+c)=d=e')).toEqual(['s=a(-b+c)', '{}=d', '{}=e'])
  expect(breakTex('x=1\\Rightarrow y=2')).toEqual(['x=1', '{}\\Rightarrow y=2'])
})
test('括号、分式、矩阵内部不断开', () => {
  for (const t of ['\\left[a=b=c\\right]', '\\frac{a=b=c}{d\\quad e}', '\\begin{cases}a=b=c\\\\ d\\quad e\\end{cases}', '(a=b=c]']) expect(breakTex(t)).toEqual([t])
})
test('括号不配对时整条返回', () => expect(breakTex('a)=b=c')).toEqual(['a)=b=c']))
test('拼接后内容不丢', () => {
  const t = '\\lambda=\\frac{1}{|G(j\\omega)|}=\\frac{1}{2}=0.5\\quad(-6\\ \\text{dB})'
  expect(breakTex(t).join('').replaceAll('{}=', '=')).toBe(t.replace('\\quad', ''))
})
test('断开处的控制空格一并去掉', () => expect(breakTex('a=b\\ \\Leftrightarrow\\ c=0')).toEqual(['a=b', '{}\\Leftrightarrow\\ c=0']))

test('很长的多项式从加减号处分段，拼接后内容不变', () => {
  const t = 'c(k)=1.4107c(k-1)-1.0295c(k-2)+0.067377c(k-3)+0.17018r(k-1)+0.12566r(k-2)-0.020123r(k-3)'
  const r = breakTex(t)
  expect(r.length).toBeGreaterThan(2)
  expect(r.map((x) => x.replace(/^\{\}/, '')).join('')).toBe(t)
  expect(r.slice(1).every((x) => /^\{\}[+-]/.test(x))).toBe(true)
  expect(breakTex('y=x+1')).toEqual(['y=x+1'])
})
