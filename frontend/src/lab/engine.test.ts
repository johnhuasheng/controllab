import { describe, expect, it } from 'vitest'
import { DEFAULT } from '../store/project'
import type { LabKind } from '../lib/types'
import { DT, LAB, Sim, defaults, deriv, rk4 } from './engine'
import fixtures from './fixtures.json'

const U: Record<string, (t: number) => number> = { zero: () => 0, const: () => 12, sin: (t) => 5 * Math.sin(3 * t), small: (t) => 0.1 * Math.sin(3 * t) }

describe('RK4 与 SciPy DOP853 参考解一致', () => {
  for (const [i, f] of fixtures.entries())
    it(`${i + 1} ${f.kind}`, () => {
      const kind = f.kind as LabKind
      const p = { ...defaults(kind), ...(f.params as object) }
      // 把时间扩充为状态，使输入在 RK 各级取到正确时刻
      const g = (z: number[]) => [...deriv(kind, z.slice(0, -1), U[f.u](z.at(-1)!), p, { f: 0, f2: 0 }), 1]
      let z = [...f.x0, 0]
      let n = 0
      f.t.forEach((t, j) => {
        for (; n < Math.round(t / DT); n++) z = rk4(g, z, DT)
        f.x[j].forEach((v, k) => expect(Math.abs(z[k] - v)).toBeLessThan(1e-6 * Math.max(1, Math.abs(v))))
      })
    })
})

const mk = (k: LabKind, x0: number[], ref = {}) => new Sim(k, defaults(k), DEFAULT.lab.ctrl[k], ref, x0)

describe('默认控制器的闭环行为', () => {
  it('倒立摆从 10° 恢复直立并回到原点', () => {
    const s = mk('pendulum', [0, 0, (10 * Math.PI) / 180, 0])
    s.advance(10)
    expect(Math.abs(s.x[2])).toBeLessThan(1e-3)
    expect(Math.abs(s.x[0])).toBeLessThan(1e-2)
  })
  it('倒立摆受推动后仍能恢复', () => {
    const s = mk('pendulum', [0, 0, 0, 0])
    for (const k of LAB.pendulum.kicks) {
      s.kick(k.id)
      s.advance(8)
      expect(Math.abs(s.x[2])).toBeLessThan(5e-3)
    }
  })
  it('不加控制时倒立摆倒下', () => {
    const s = mk('pendulum', [0, 0, 0.05, 0])
    s.c = { mode: 'off' }
    s.advance(1.5)
    expect(Math.abs(s.x[2])).toBeGreaterThan(1)
  })
  it('电机转速无静差，加负载后恢复', () => {
    const s = mk('motor', [0, 0])
    s.advance(3)
    expect(s.x[1]).toBeCloseTo(60, 2)
    s.kick('load')
    s.advance(3)
    expect(s.x[1]).toBeCloseTo(60, 2)
    expect(s.x[0]).toBeCloseTo((0.2 + 0.0001 * 60) / 0.05, 2)
  })
  it('水箱液位到达设定值，稳态电压与解析值一致', () => {
    const s = mk('tank', [0.4])
    s.advance(600)
    expect(s.x[0]).toBeCloseTo(1, 3)
    expect(s.u).toBeCloseTo((0.004 * Math.sqrt(2 * 9.81)) / 0.002, 2)
  })
  it('球杆系统把小球带回目标', () => {
    const s = mk('ballbeam', [0.25, 0, 0, 0], { ballbeam: 0.1 })
    s.advance(10)
    expect(s.x[0]).toBeCloseTo(0.1, 3)
  })
  it('弹簧自由振动的能量衰减符合解析解', () => {
    const s = mk('msd', [0.5, 0])
    s.advance(5)
    const z = 0.8 / 2
    const wd = Math.sqrt(20 - z * z)
    const x = 0.5 * Math.exp(-z * 5) * (Math.cos(wd * 5) + (z / wd) * Math.sin(wd * 5))
    expect(s.x[0]).toBeCloseTo(x, 6)
  })
})
