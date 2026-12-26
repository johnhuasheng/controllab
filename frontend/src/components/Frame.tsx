import { ChevronDown, ChevronUp, PanelRight } from 'lucide-react'
import { Suspense, useCallback, useEffect, useState, type ReactNode } from 'react'
import { api, useCompute } from '../lib/api'
import { useMobile } from '../lib/theme'
import type { ModuleId, Project, Solution } from '../lib/types'
import { effective, merge, useProject } from '../store/project'
import { useUi } from '../store/ui'
import { FIGURES } from '../modules/figures'
import { Paper, StepSolution } from './Solution'
import { Handle, Split } from './Split'
import { IconBtn, Notice, Segmented } from './ui'
import { Tex } from './Tex'

/** 教学求解器需要的状态子集，避免无关参数变化触发重算 */
export function teachBody(p: Project, m: ModuleId) {
  const q = effective(p, m)
  const { params, ...rest } = q.system
  const sys = { ...rest, params }
  if (m === 'routh') return { routh: q.routh }
  if (m === 'lab') return { lab: { kind: q.lab.kind, params: q.lab.params, ctrl: q.lab.ctrl } }
  if (m === 'ss') return { ss: q.ss }
  if (m === 'nl') {
    const { starts: _a, view: _v, ...nl } = q.nl
    return { system: sys, nl }
  }
  if (m === 'sfg') {
    const { params: _p, ...sfg } = q.sfg
    return { sfg }
  }
  if (m === 'dz') return q.dz.source === 'gz' ? { dz: q.dz } : { system: sys, dz: q.dz }
  if (m === 'time') {
    const { compare: _c, std: _s, source: _o, ...time } = q.time
    return { system: sys, time }
  }
  if (m === 'pid') return { system: sys, pid: { c: q.pid.c, opt: q.pid.opt, tune: q.pid.tune } }
  if (m === 'comp') return { system: sys, comp: q.comp }
  if (m === 'rlocus') return { system: sys, rlocus: { param: q.rlocus.param, zeta: q.rlocus.zeta } }
  if (m === 'bode') return { system: sys, bode: { pm: q.bode.pm } }
  return { system: sys }
}

export function useSolution(m: ModuleId, on: boolean) {
  const p = useProject((s) => s.p)
  return useCompute<Solution>(`/teach/${m}`, teachBody(p, m), on)
}

/** 例题解答：仅当项目状态与载入时一致才视为“例题原题” */
export function useExampleSolution() {
  const id = useProject((s) => s.exampleId)
  const [sol, setSol] = useState<Solution | null>(null)
  useEffect(() => {
    setSol(null)
    if (id === null) return
    let on = true
    api<Solution>(`/examples/${id}/solution`).then((d) => on && setSol(d), () => {})
    return () => {
      on = false
    }
  }, [id])
  return { id, sol }
}

export function FigureView({ module, patch, id }: { module: ModuleId; patch: any; id: string }) {
  const p = useProject((s) => s.p)
  const C = FIGURES[module]
  if (!C) return null
  return (
    <Suspense fallback={null}>
      <C p={merge(p, patch ?? {})} id={id} />
    </Suspense>
  )
}

export function Frame({ module, title, main, panel, toolbar }: { module: ModuleId; title: string; main: ReactNode; panel: ReactNode; toolbar?: ReactNode }) {
  const ui = useUi()
  const mobile = useMobile()
  const teach = ui.mode === 'teach'
  const ex = useExampleSolution()
  const [src, setSrc] = useState<'example' | 'current'>('example')
  const [fig, setFig] = useState(0)
  const useEx = teach && ex.id !== null && src === 'example'
  const cur = useSolution(module, (teach && !useEx) || (!teach && ui.bottomOpen))
  const sol = useEx ? ex.sol : cur.data
  useEffect(() => setFig(0), [sol?.title, src])
  const figs = sol?.figures ?? []
  const F = figs[Math.min(fig, figs.length - 1)]
  const onRight = useCallback((d: number) => useUi.getState().set({ rightW: Math.min(620, Math.max(250, useUi.getState().rightW - d / useUi.getState().scale)) }), [])
  const onBottom = useCallback((d: number) => useUi.getState().set({ bottomH: Math.min(innerHeight - 260, Math.max(110, useUi.getState().bottomH - d)) }), [])
  const showRight = mobile ? ui.mobileRight : ui.rightOpen && !ui.present
  return (
    <div className="flex h-full min-h-0 min-w-0 flex-1">
      <main className="flex min-h-0 min-w-0 flex-1 flex-col">
        <div className="flex min-h-10 shrink-0 flex-wrap items-center gap-x-2 gap-y-1 border-b border-line bg-panel px-3 py-1">
          <h1 className="mr-1 text-md font-semibold whitespace-nowrap">{title}</h1>
          <Segmented label="工作模式" value={ui.mode} onChange={(mode) => ui.set({ mode })} options={[{ v: 'sim', t: '工程仿真' }, { v: 'teach', t: '教学解题' }]} />
          {!teach && toolbar && <div className="flex flex-wrap items-center gap-x-2 gap-y-1 max-[820px]:order-last max-[820px]:w-full">{toolbar}</div>}
          <span className="flex-1" />
          <IconBtn label={showRight ? '隐藏参数面板' : '显示参数面板'} active={showRight} onClick={() => (mobile ? ui.set({ mobileRight: !ui.mobileRight }) : ui.set({ rightOpen: !ui.rightOpen }))}>
            <PanelRight size={16} />
          </IconBtn>
        </div>
        {teach ? (
          <div className="min-h-0 flex-1">
            <Split
              dir="x"
              init={mobile ? 0.55 : 0.54}
              a={
                <StepSolution
                  sol={sol}
                  error={useEx ? null : cur.error?.message}
                  header={
                    ex.id !== null && (
                      <div className="flex h-10 shrink-0 items-center gap-2 border-b border-line bg-panel px-3">
                        <Segmented value={src} onChange={setSrc} options={[{ v: 'example', t: '例题标准解答' }, { v: 'current', t: '按当前参数求解' }]} />
                      </div>
                    )
                  }
                />
              }
              b={
                <div className="flex h-full min-h-0 flex-col bg-panel">
                  <div className="flex min-h-10 shrink-0 flex-wrap items-center gap-2 border-b border-line px-3 py-1">
                    <span className="text-sm font-semibold">对应图像</span>
                    {figs.length > 1 && <Segmented value={fig} onChange={setFig} options={figs.map((_, i) => ({ v: i, t: `图 ${i + 1}` }))} />}
                    <span className="truncate text-xs text-ink3">{F?.caption}</span>
                  </div>
                  <div className="min-h-0 flex-1 max-[820px]:overflow-y-auto">{F && <div className="h-full max-[820px]:min-h-[300px]"><FigureView key={F.module + fig} module={F.module} patch={useEx ? F.patch : {}} id={`teach-${F.module}`} /></div>}</div>
                </div>
              }
            />
          </div>
        ) : (
          <>
            <div className="min-h-0 flex-1 bg-panel">{main}</div>
            {!ui.present && (
              <>
                {ui.bottomOpen && <Handle dir="y" onDelta={onBottom} label="调整计算过程面板高度" />}
                <div className="flex shrink-0 flex-col border-t border-line bg-panel">
                  <button type="button" onClick={() => ui.set({ bottomOpen: !ui.bottomOpen })} aria-expanded={ui.bottomOpen} className="flex h-8 items-center gap-2 px-3 text-left text-sm font-semibold hover:bg-hover">
                    {ui.bottomOpen ? <ChevronDown size={15} /> : <ChevronUp size={15} />}
                    公式推导与计算过程
                    <span className="font-normal text-ink3">{ui.bottomOpen ? '' : '点击展开'}</span>
                  </button>
                  {ui.bottomOpen && (
                    <div className="overflow-auto border-t border-line px-4 py-3 sm:px-8" style={{ height: ui.bottomH }}>
                      {cur.error ? <Notice tone="bad">{cur.error.message}</Notice> : cur.data ? <Paper sol={cur.data} /> : <p className="text-ink3">正在推导…</p>}
                    </div>
                  )}
                </div>
              </>
            )}
          </>
        )}
      </main>
      {showRight && (
        <>
          {!mobile && <Handle dir="x" onDelta={onRight} label="调整参数面板宽度" />}
          <aside
            aria-label="参数与性能指标"
            className={mobile ? 'fixed inset-x-0 bottom-0 z-30 max-h-[62vh] overflow-auto rounded-t-lg border-t border-line2 bg-panel pb-6 shadow-[0_-6px_24px_rgba(0,0,0,.18)]' : 'shrink-0 overflow-auto bg-panel'}
            style={mobile ? undefined : { width: ui.rightW * ui.scale }}
          >
            {mobile && (
              <button type="button" className="sticky top-0 z-10 flex h-9 w-full items-center justify-center border-b border-line bg-panel text-sm text-ink2" onClick={() => ui.set({ mobileRight: false })}>
                收起
                <ChevronDown size={15} />
              </button>
            )}
            {panel}
          </aside>
        </>
      )}
    </div>
  )
}

export function ErrorBox({ error }: { error: { message: string } | null }) {
  return error ? (
    <div className="absolute inset-x-3 top-3 z-20">
      <Notice tone="bad">{error.message}</Notice>
    </div>
  ) : null
}
export { Tex }
