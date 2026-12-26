import { useEffect, useRef, useState } from 'react'

export class ApiError extends Error {
  position?: number | null
  constructor(message: string, position?: number | null) {
    super(message)
    this.position = position
  }
}

export async function api<T = any>(url: string, body?: unknown, method?: string, signal?: AbortSignal): Promise<T> {
  let r: Response
  try {
    r = await fetch('/api' + url, {
      method: method ?? (body === undefined ? 'GET' : 'POST'),
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    })
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e
    throw new ApiError('无法连接计算服务，请确认 ControlLab 启动窗口没有关闭')
  }
  const d = await r.json().catch(() => null)
  if (!r.ok) throw new ApiError(d?.error ?? `请求失败（${r.status}）`, d?.position)
  return d as T
}

/** 后端用字符串 "inf" 表示无穷大 */
export const toNum = (x: unknown): number => (x === 'inf' ? Infinity : x === '-inf' ? -Infinity : x == null ? NaN : Number(x))

const shared = new Map<string, Promise<any>>()
/** 同一份参数的计算结果在多个组件间共享（图表与指标面板只请求一次） */
export function apiShared<T>(url: string, body: unknown, key = url + JSON.stringify(body)): Promise<T> {
  let q = shared.get(key)
  if (!q) {
    q = api<T>(url, body)
    shared.set(key, q)
    q.catch(() => shared.delete(key))
    if (shared.size > 40) shared.delete(shared.keys().next().value!)
  }
  return q
}

export interface Computed<T> {
  data: T | null
  error: ApiError | null
  loading: boolean
}

/**
 * 参数连续变化时的计算请求：同一时刻只有一个请求在途，完成后立即用最新参数再算，
 * 因此拖动滑块时曲线连续刷新且不会积压。旧结果会保留到新结果返回，避免图像闪烁。
 */
export function useCompute<T = any>(url: string, body: unknown, enabled = true): Computed<T> {
  const key = enabled ? url + JSON.stringify(body) : ''
  const [st, setSt] = useState<Computed<T>>({ data: null, error: null, loading: true })
  const busy = useRef(false)
  const want = useRef({ key: '', url, body })
  const alive = useRef(true)
  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])
  useEffect(() => {
    if (!enabled) return
    want.current = { key, url, body }
    const run = async () => {
      if (busy.current) return
      busy.current = true
      setSt((s) => (s.loading ? s : { ...s, loading: true }))
      let done = ''
      while (alive.current && done !== want.current.key) {
        const w = want.current
        try {
          const data = await apiShared<T>(w.url, w.body, w.key)
          if (alive.current) setSt({ data, error: null, loading: w.key !== want.current.key })
        } catch (e) {
          if (alive.current) setSt((s) => ({ data: s.data, error: e as ApiError, loading: false }))
        }
        done = w.key
      }
      busy.current = false
    }
    void run()
    // key 已包含 url 与 body 的全部内容
    // eslint-disable-next-line
  }, [key])
  return st
}
