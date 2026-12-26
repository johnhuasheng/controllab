import { lazy, type ComponentType } from 'react'
import type { ModuleId, Project } from '../lib/types'
import { effective } from '../store/project'
import { BodeChart } from './bode'
import { CompFigure } from './comp'
import { DzFigure } from './dz'
import { NlFigure } from './nl'
import { NyquistChart } from './nyquist'
import { PidFigure } from './pid'
import { LocusChart } from './rlocus'
import { RootChart } from './routh'
import { PzChart } from './tf'
import { SfgGraph } from './sfg'
import { SsFigure } from './ss'
import { TimeChart } from './time'

type Fig = ComponentType<{ p: Project; id: string }>
/** 教学解答中引用的图：与仿真模式使用同一套组件与数据 */
export const FIGURES: Partial<Record<ModuleId, Fig>> = {
  tf: PzChart as Fig,
  time: ({ p, id }) => <TimeChart p={effective(p, 'time')} id={id} />,
  rlocus: LocusChart as Fig,
  bode: BodeChart as Fig,
  nyquist: NyquistChart as Fig,
  routh: RootChart,
  pid: PidFigure,
  comp: CompFigure,
  ss: SsFigure,
  dz: DzFigure,
  sfg: SfgGraph,
  nl: NlFigure,
  lab: lazy(() => import('./lab').then((m) => ({ default: m.LabView as Fig }))),
}
