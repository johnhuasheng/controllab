import { useEffect, useState } from 'react'
import { useUi } from '../store/ui'

export interface Palette {
  dark: boolean
  bg: string
  ink: string
  ink2: string
  grid: string
  zero: string
  /** 分类色，顺序固定；两套均通过色觉障碍可分性校验 */
  s: string[]
  good: string
  bad: string
  warn: string
  muted: string
  band: string
}
export const LIGHT: Palette = {
  dark: false, bg: '#ffffff', ink: '#1b2230', ink2: '#4d5768', grid: '#e8ebf0', zero: '#aab2bf',
  s: ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647'],
  good: '#17763a', bad: '#b3292c', warn: '#8f5a00', muted: '#7d8796', band: 'rgba(0,150,110,0.11)',
}
export const DARK: Palette = {
  dark: true, bg: '#181c22', ink: '#e6eaf0', ink2: '#aeb7c4', grid: '#272e38', zero: '#4d5868',
  s: ['#338ced', '#e76624', '#00a888', '#d28e05', '#e24d8b', '#0aac23', '#9887ef', '#eb6263'],
  good: '#5cc583', bad: '#ef8182', warn: '#e0ac4e', muted: '#8791a0', band: 'rgba(0,168,136,0.16)',
}

export function useDark(): boolean {
  const theme = useUi((s) => s.theme)
  const [sys, setSys] = useState(() => matchMedia('(prefers-color-scheme: dark)').matches)
  useEffect(() => {
    const m = matchMedia('(prefers-color-scheme: dark)')
    const f = () => setSys(m.matches)
    m.addEventListener('change', f)
    return () => m.removeEventListener('change', f)
  }, [])
  return theme === 'dark' || (theme === 'system' && sys)
}
export const usePalette = (): Palette => (useDark() ? DARK : LIGHT)

export function useMedia(q: string): boolean {
  const [v, setV] = useState(() => matchMedia(q).matches)
  useEffect(() => {
    const m = matchMedia(q)
    const f = () => setV(m.matches)
    f()
    m.addEventListener('change', f)
    return () => m.removeEventListener('change', f)
  }, [q])
  return v
}
export const useMobile = () => useMedia('(max-width: 820px)')
