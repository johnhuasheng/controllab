import { expect, test } from 'vitest'
import { DEFAULT, merge, sanitize } from './project'

const fix = (x: any) => merge(DEFAULT, sanitize(DEFAULT, x))

test('完整项目原样通过校验', () => {
  const p = merge(DEFAULT, {
    system: { mode: 'zpk', params: { K: 3 } }, comp: { method: 'auto', error_kind: 'Kv', error_value: 10 }, routh: { free: ['K'] }, rlocus: { zeta: 0.5 }, bode: { pm: 45 },
    time: { compare: [{ name: '甲', visible: false, loop: 'open', system: DEFAULT.system }] },
    pid: { tune: 'rc', schemes: [{ name: 'P', visible: true, c: { kp: 8, ki: 0, kd: 0, n: 100 } }] },
    nl: { kind: 'sat', starts: [[1, 0], [0, -2]], view: 'phase' }, lab: { params: { pendulum: { m: 0.2 } }, ref: { auto: true, pendulum: 0.3 } },
  })
  expect(fix(structuredClone(p))).toEqual(p)
})

test('损坏的字段被丢弃，其余保留', () => {
  const p = fix({
    system: { mode: 'x', expr: '1/(s+1)', params: { K: 'a', T: 2 } }, ranges: { K: null, T: { min: 0, max: 5 } },
    time: { compare: [null, { name: '乙' }] }, pid: { schemes: [3, { c: { kp: 5, ki: null } }], tune: '?' },
    sfg: { edges: [null, 'x', { a: 1, b: 'C' }] }, nl: { kind: '?', M: null, starts: [null, [1], ['a', 'b'], [1, 2]] },
    lab: { kind: '?', params: { pendulum: null, motor: { J: 'x', R: 1 } }, ref: { a: 'x' }, ctrl: { pendulum: { K: [1] } } },
  })
  expect(p.system).toEqual({ ...DEFAULT.system, expr: '1/(s+1)', params: { T: 2 } })
  expect(p.ranges).toEqual({ T: { min: 0, max: 5 } })
  expect(p.time.compare).toEqual([{ name: '乙', visible: true, loop: 'closed', system: DEFAULT.system }])
  expect(p.pid.schemes).toEqual([{ name: '方案', visible: true, c: { ...DEFAULT.pid.c, kp: 5 } }])
  expect(p.sfg.edges).toEqual([{ a: '', b: 'C', g: '1' }])
  expect(p.nl).toEqual({ ...DEFAULT.nl, starts: [[1, 2]] })
  expect(p.lab).toEqual({ ...DEFAULT.lab, params: { motor: { R: 1 } } })
  expect(sanitize(DEFAULT, null)).toBeUndefined()
})
