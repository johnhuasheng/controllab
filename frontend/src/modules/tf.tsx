import { Clock, Star, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { ErrorBox, Frame } from '../components/Frame'
import { Plot, axis } from '../components/Plot'
import { Split } from '../components/Split'
import { Tex } from '../components/Tex'
import { Button, IconBtn, Metric, Notice, Section, Segmented } from '../components/ui'
import { api } from '../lib/api'
import { fmt, fmtC, type Root } from '../lib/fmt'
import { usePalette } from '../lib/theme'
import type { Project, SystemSpec } from '../lib/types'
import { useProject } from '../store/project'
import { toast } from '../store/ui'
import { ExprInput, ParamSliders, RootList, StabilityRow, addFavorite, useTf } from './common'

export function PzChart({ p, id }: { p: Project; id: string }) {
  const c = usePalette()
  const { data, error } = useTf(p.system)
  const [traces, layout] = useMemo(() => {
    const mk = (rs: Root[] | undefined, name: string, symbol: string, color: string, size = 11) => ({
      x: (rs ?? []).map((r) => r.re), y: (rs ?? []).map((r) => r.im), name, mode: 'markers', type: 'scatter',
      marker: { symbol, size, color: symbol.includes('open') || symbol === 'x-thin' ? color : color, line: { width: 2, color } },
      text: (rs ?? []).map((r) => `${fmtC(r)}${r.mult > 1 ? `（${r.mult} 重）` : ''}${r.zeta != null && r.im !== 0 ? `<br>ζ=${fmt(r.zeta)}，ωn=${fmt(r.wn)}` : ''}`), hovertemplate: `${name}：%{text}<extra></extra>`,
    })
    const all = [...(data?.openPoles ?? []), ...(data?.openZeros ?? []), ...(data?.closedPoles ?? [])]
    const R = Math.max(1e-6, ...all.map((r) => Math.max(Math.abs(r.re), Math.abs(r.im)))) * 1.25
    return [
      [mk(data?.openPoles, '开环极点', 'x-thin', c.s[0]), mk(data?.openZeros, '开环零点', 'circle-open', c.s[0]), mk(data?.closedPoles, '闭环极点', 'diamond', c.s[1], 9)],
      {
        showlegend: true, xaxis: axis(c, '实轴 σ (1/s)', { range: [-R, R * 0.6] }), yaxis: axis(c, '虚轴 jω (rad/s)', { scaleanchor: 'x' }),
        shapes: [{ type: 'rect', xref: 'x', yref: 'paper', x0: 0, x1: R * 1e3, y0: 0, y1: 1, fillcolor: c.dark ? 'rgba(239,129,130,.07)' : 'rgba(179,41,44,.05)', line: { width: 0 }, layer: 'below' }],
      },
    ]
  }, [data, c])
  return (
    <div className="relative h-full">
      <ErrorBox error={error} />
      <Plot id={id} title="零极点分布图" data={traces} layout={layout} rev={p.system.expr + p.system.mode} />
    </div>
  )
}

const Row = ({ name, tex }: { name: string; tex?: string }) => (
  <div className="flex min-w-0 flex-col gap-0.5 border-b border-line/70 py-2 sm:flex-row sm:items-center sm:gap-4">
    <span className="w-32 shrink-0 text-sm text-ink2">{name}</span>
    {tex && <Tex block tex={tex} className="min-w-0 flex-1 text-[1.05rem]" />}
  </div>
)

function CoefEditor() {
  const system = useProject((s) => s.p.system)
  const up = useProject((s) => s.up)
  const [d, setD] = useState(system)
  const [err, setErr] = useState('')
  const zpk = system.mode === 'zpk'
  const sig = JSON.stringify([system.mode, system.num, system.den, system.zeros, system.poles, system.gain])
  useEffect(() => {
    setD(system)
    setErr('')
    // eslint-disable-next-line
  }, [sig])
  const change = (k: keyof SystemSpec, v: string) => {
    const n = { ...d, [k]: v }
    setD(n)
    api('/tf/analyze', { system: { ...n, params: system.params } }).then(
      () => {
        setErr('')
        up({ system: { [k]: v, num: n.num, den: n.den, zeros: n.zeros, poles: n.poles, gain: n.gain } }, 'coef-' + k)
      },
      (e) => setErr(e.message),
    )
  }
  const inp = (k: 'num' | 'den' | 'zeros' | 'poles' | 'gain', label: string, ph: string) => (
    <label key={k} className="flex flex-col gap-1 text-sm text-ink2 sm:flex-row sm:items-center">
      <span className="w-40 shrink-0">{label}</span>
      <input spellCheck={false} value={d[k]} placeholder={ph} onChange={(e) => change(k, e.target.value)} className="h-9 min-w-0 flex-1 rounded-md border border-line2 bg-panel px-2.5 font-[Consolas,Menlo,monospace] text-md text-ink outline-none focus:border-accent" />
    </label>
  )
  return (
    <div className="space-y-2">
      {zpk ? [inp('zeros', '零点（逗号分隔）', '例如 -2, -1±3j，没有则留空'), inp('poles', '极点（逗号分隔）', '例如 0, -30'), inp('gain', '零极点增益 K*', '可含参数，例如 2K')] : [inp('num', '分子系数（降幂）', '例如 1, 2 或 K, 2K'), inp('den', '分母系数（降幂）', '例如 1, 30, 0')]}
      {err && <p className="text-xs text-bad">{err}</p>}
    </div>
  )
}

const LIB: [string, string][] = [
  ['一型二阶系统', 'K/[s(s+30)]'], ['三阶系统', 'K/[(s+1)(s+2)(s+3)]'], ['典型二阶系统', 'wn^2/[s(s+2ζωn)]'], ['欠阻尼环节', '100/(s²+10s+100)'], ['含零点系统', 'K(s+2)/(s²+2s+3)'], ['非最小相位', 'K(1-0.5s)/[(s+1)(s+2)]'], ['开环不稳定', '10(s+3)/[s(s-1)]'], ['双积分对象', 'K(s+1)/s²'],
]

interface Saved {
  id: number
  data: SystemSpec & { latex: string }
}
function SavedList({ kind }: { kind: 'history' | 'favorite' }) {
  const up = useProject((s) => s.up)
  const system = useProject((s) => s.p.system)
  const [list, setList] = useState<Saved[]>([])
  const load = useCallback(() => void api<Saved[]>('/systems/' + kind).then(setList, () => {}), [kind])
  useEffect(() => {
    load()
    const t = setTimeout(load, 2600)
    return () => clearTimeout(t)
  }, [load, system.expr, system.num, system.den, system.poles, system.zeros])
  const del = (id: number) => void api(`/systems/${kind}/${id}`, undefined, 'DELETE').then(load, (e) => toast('error', e.message))
  return (
    <Section title={kind === 'history' ? '历史记录' : '收藏的系统'} open={kind === 'favorite'} right={list.length > 0 && kind === 'history' && <IconBtn label="清空历史记录" onClick={() => del(0)}><Trash2 size={13} /></IconBtn>}>
      {list.length === 0 && <p className="text-sm text-ink3">{kind === 'history' ? '输入过的系统会自动记录在这里。' : '点击“收藏”可把当前系统保存到这里。'}</p>}
      <ul className="-mx-1">
        {list.map((x) => (
          <li key={x.id} className="group flex items-center rounded-md hover:bg-hover">
            <button type="button" className="min-w-0 flex-1 overflow-hidden px-1 py-1.5 text-left" onClick={() => { const { latex: _l, latexH: _h, ...sys } = x.data as any; up({ system: sys }) }} title="载入该系统">
              <Tex tex={x.data.latex} />
            </button>
            <IconBtn label="删除" className="opacity-0 group-hover:opacity-100 focus-visible:opacity-100" onClick={() => del(x.id)}>
              <Trash2 size={13} />
            </IconBtn>
          </li>
        ))}
      </ul>
    </Section>
  )
}

export default function TfModule() {
  const p = useProject((s) => s.p)
  const up = useProject((s) => s.up)
  const { data, error } = useTf(p.system)
  const sys = p.system
  const k = data?.constants
  const n = data?.rlocusParams ? data : null
  return (
    <Frame
      module="tf"
      title="传递函数"
      main={
        <Split
          dir="y"
          init={0.56}
          a={
            <div className="h-full overflow-auto px-4 py-3 sm:px-6">
              <div className="mb-2 flex flex-wrap items-center gap-2">
                <Segmented label="输入方式" value={sys.mode} onChange={(mode) => up({ system: { mode } })} options={[{ v: 'expr', t: '数学表达式' }, { v: 'coeff', t: '分子分母系数' }, { v: 'zpk', t: '零极点增益' }]} />
                <Button onClick={() => void addFavorite(sys)}>
                  <Star size={14} />
                  收藏
                </Button>
              </div>
              {sys.mode === 'expr' ? (
                <label className="flex flex-col gap-1 sm:flex-row sm:items-start">
                  <span className="w-16 shrink-0 text-md leading-10 text-ink2">G(s) =</span>
                  <div className="min-w-0 flex-1">
                    <ExprInput big label="开环传递函数 G(s)" field="expr" value={sys.expr} onCommit={(expr) => up({ system: { expr }, ranges: {} })} placeholder="例如 K/[s(s+30)]" />
                  </div>
                </label>
              ) : (
                <CoefEditor />
              )}
              <label className="mt-2 flex flex-col gap-1 sm:flex-row sm:items-start">
                <span className="w-16 shrink-0 text-md leading-8 text-ink2">H(s) =</span>
                <div className="min-w-0 flex-1 sm:max-w-md">
                  <ExprInput label="反馈传递函数 H(s)" field="h" value={sys.h} onCommit={(h) => up({ system: { h: h || '1' } })} placeholder="1 表示单位负反馈" />
                </div>
              </label>
              {sys.mode === 'expr' && (
                <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-sm">
                  <span className="text-ink3">常用系统</span>
                  {LIB.map(([t, e]) => (
                    <button key={t} type="button" className="text-accent hover:underline" title={e} onClick={() => up({ system: { mode: 'expr', expr: e, h: '1', params: { K: 10, wn: 5, zeta: 0.5 } }, ranges: {} })}>
                      {t}
                    </button>
                  ))}
                </div>
              )}
              {data?.hint && <div className="mt-2"><Notice tone="warn">{data.hint}</Notice></div>}
              {error && <div className="mt-2"><Notice tone="bad">{error.message}</Notice></div>}
              {data?.error && <div className="mt-2"><Notice tone="warn">{data.error}</Notice></div>}
              {data && !error && (
                <div className="mt-3">
                  <Row name="输入的 G(s)" tex={'G(s)=' + data.latex} />
                  {n && data.names.length > 0 && <Row name="代入参数" tex={'G(s)=' + data.numeric} />}
                  {n && <Row name="零极点形式" tex={'G(s)=' + data.zpk} />}
                  {n && <Row name="时间常数形式" tex={'G(s)=' + data.bode} />}
                  {n && !data.unity && <Row name="开环传递函数" tex={'G(s)H(s)=' + data.loop} />}
                  {n && <Row name="闭环传递函数" tex={'\\Phi(s)=' + (data.unity ? '\\frac{G(s)}{1+G(s)}' : '\\frac{G(s)}{1+G(s)H(s)}') + '=' + data.closed} />}
                  {n && <Row name="误差传递函数" tex={'\\Phi_e(s)=\\frac{1}{1+G(s)' + (data.unity ? '' : 'H(s)') + '}=' + data.errorTf} />}
                  {n && <Row name="闭环特征方程" tex={data.charPoly + '=0'} />}
                </div>
              )}
            </div>
          }
          b={<PzChart p={p} id="pz" />}
        />
      }
      panel={
        <>
          <Section title="参数">
            {data?.names.length ? <ParamSliders names={data.names} /> : <p className="text-sm text-ink3">表达式中的字母（s 除外）会自动识别为参数并生成滑块。</p>}
          </Section>
          {n && (
            <Section title="系统特性">
              <StabilityRow s={data?.stability} />
              <Metric name="系统型别" value={`${Math.max(0, k!.type)} 型`} />
              <Metric name="开环增益 K" value={fmt(k!.K)} note="时间常数（尾一）形式的增益" />
              <Metric name="根轨迹增益 K*" value={fmt(data?.rootGain)} note="零极点（首一）形式的增益" />
              <Metric name="位置误差系数 Kp" value={fmt(k!.Kp)} />
              <Metric name="速度误差系数 Kv" value={fmt(k!.Kv)} />
              <Metric name="加速度误差系数 Ka" value={fmt(k!.Ka)} />
              {data?.cancel && <Notice tone="warn">G(s) 存在零极点对消，公因子为 <Tex tex={data.cancel} />。</Notice>}
              {data?.proper === false && <Notice tone="warn">分子阶次高于分母，物理上不可实现，无法进行时域仿真。</Notice>}
            </Section>
          )}
          {n && (
            <Section title="零点与极点">
              {([['开环零点', data?.openZeros], ['开环极点', data?.openPoles], ['闭环零点', data?.closedZeros], ['闭环极点', data?.closedPoles]] as const).map(([t, r]) => (
                <div key={t} className="py-0.5 text-sm">
                  <div className="text-xs text-ink3">{t}</div>
                  <RootList roots={r} />
                </div>
              ))}
            </Section>
          )}
          <SavedList kind="favorite" />
          <SavedList kind="history" />
        </>
      }
    />
  )
}
export { Clock }
