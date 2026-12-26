import { Activity, AudioWaveform, BookOpen, Box, ChartLine, ChartSpline, CircleHelp, Download, FileText, FolderOpen, FunctionSquare, ChartNoAxesColumn, Gauge, Grid3x3, History, Keyboard, ListChecks, Maximize, Menu as MenuIcon, Minimize, Moon, MoreHorizontal, Orbit, FilePlus, Redo2, Save, Settings, SlidersHorizontal, Sun, Undo2, Upload, Waypoints, Workflow } from 'lucide-react'
import { AnimatePresence } from 'framer-motion'
import { Component, Suspense, lazy, useEffect, useRef, useState, type ComponentType, type ReactNode } from 'react'
import { Button, IconBtn, Menu, Toasts, cx } from './components/ui'
import { api } from './lib/api'
import { useDark, useMobile } from './lib/theme'
import type { ModuleId } from './lib/types'
import { exportJson, importFile, newProject, pickFile, present, save } from './shell/actions'
import { Dialogs } from './shell/dialogs'
import { DEFAULT, sanitize, useProject } from './store/project'
import { useUi } from './store/ui'
import TfModule from './modules/tf'
import TimeModule from './modules/time'
import RlocusModule from './modules/rlocus'
import BodeModule from './modules/bode'
import NyquistModule from './modules/nyquist'
import RouthModule from './modules/routh'
import PidModule from './modules/pid'
import CompModule from './modules/comp'
import DzModule from './modules/dz'
import NlModule from './modules/nl'
import SfgModule from './modules/sfg'
import SsModule from './modules/ss'
import ExamplesModule from './modules/examples'
import HelpModule from './modules/help'

const MODS: { g: string; items: { id: ModuleId; t: string; I: ComponentType<{ size?: number; className?: string }>; C: ComponentType }[] }[] = [
  { g: '建模', items: [{ id: 'tf', t: '传递函数', I: FunctionSquare, C: TfModule }] },
  { g: '分析', items: [{ id: 'time', t: '时域分析', I: ChartLine, C: TimeModule }, { id: 'rlocus', t: '根轨迹', I: Waypoints, C: RlocusModule }, { id: 'bode', t: '伯德图', I: ChartSpline, C: BodeModule }, { id: 'nyquist', t: '奈奎斯特图', I: Orbit, C: NyquistModule }, { id: 'routh', t: '劳斯判据', I: ListChecks, C: RouthModule }] },
  { g: '设计', items: [{ id: 'pid', t: 'PID 控制器', I: SlidersHorizontal, C: PidModule }, { id: 'comp', t: '串联校正', I: Gauge, C: CompModule }] },
  { g: '现代与专题', items: [{ id: 'ss', t: '状态空间', I: Grid3x3, C: SsModule }, { id: 'dz', t: '离散系统', I: ChartNoAxesColumn, C: DzModule }, { id: 'sfg', t: '信号流图', I: Workflow, C: SfgModule }, { id: 'nl', t: '非线性系统', I: AudioWaveform, C: NlModule }] },
  { g: '实验与学习', items: [{ id: 'lab', t: '3D 物理实验室', I: Box, C: lazy(() => import('./modules/lab')) }, { id: 'examples', t: '例题库', I: BookOpen, C: ExamplesModule }, { id: 'help', t: '帮助', I: CircleHelp, C: HelpModule }] },
]
const ALL = MODS.flatMap((g) => g.items)
/** Alt+数字 的对应关系保持不变，后来增加的专题模块不占用 */
const QUICK: ModuleId[] = ['tf', 'time', 'rlocus', 'bode', 'nyquist', 'routh', 'pid', 'comp', 'lab']

class Boundary extends Component<{ children: ReactNode }, { e: Error | null }> {
  state = { e: null as Error | null }
  static getDerivedStateFromError(e: Error) {
    return { e }
  }
  componentDidCatch(e: Error) {
    console.error(e)
  }
  render() {
    if (!this.state.e) return this.props.children
    return (
      <div className="flex h-full flex-1 flex-col items-center justify-center gap-3 p-6 text-center">
        <p className="text-md font-semibold">这个页面显示出错了</p>
        <p className="max-w-md text-sm text-ink3">{this.state.e.message}</p>
        <div className="flex gap-2">
          <Button onClick={() => { useProject.getState().undo(); this.setState({ e: null }) }}>撤销上一步并重试</Button>
          <Button kind="primary" onClick={() => this.setState({ e: null })}>重试</Button>
        </div>
      </div>
    )
  }
}

function Sidebar({ wide }: { wide: boolean }) {
  const { module, go } = useUi()
  return (
    <nav aria-label="功能模块" className="flex h-full flex-col overflow-y-auto py-1">
      {MODS.map((g, i) => (
        <div key={g.g} className={cx('px-1.5 py-1', i > 0 && !wide && 'border-t border-line')}>
          {wide && <div className="px-2 pt-1.5 pb-1 text-xs text-ink3">{g.g}</div>}
          {g.items.map(({ id, t, I }) => (
            <button key={id} type="button" title={wide ? undefined : t} aria-label={t} aria-current={module === id ? 'page' : undefined} onClick={() => go(id)} className={cx('mb-0.5 flex h-8 w-full items-center gap-2.5 rounded-md text-base', wide ? 'px-2' : 'justify-center', module === id ? 'bg-accent-soft font-medium text-accent' : 'text-ink2 hover:bg-hover hover:text-ink')}>
              <I size={17} className="shrink-0" />
              {wide && t}
            </button>
          ))}
        </div>
      ))}
    </nav>
  )
}

function TopBar({ mobile }: { mobile: boolean }) {
  const s = useProject()
  const ui = useUi()
  const dark = useDark()
  const D = (d: typeof ui.dialog) => () => ui.set({ dialog: d })
  return (
    <header className="flex h-11 shrink-0 items-center gap-0.5 border-b border-line bg-panel px-2">
      <IconBtn label={ui.nav ? '收起导航' : '展开导航'} onClick={() => (mobile ? ui.set({ mobileNav: !ui.mobileNav }) : ui.set({ nav: !ui.nav }))}><MenuIcon size={17} /></IconBtn>
      {!mobile && <span className="mr-2 ml-1 text-md font-semibold tracking-tight">ControlLab</span>}
      <button type="button" onClick={D('save')} title="修改项目名称" className="flex min-w-0 items-center gap-1.5 rounded-md px-2 py-1 text-base hover:bg-hover">
        <span className="truncate">{s.name}</span>
        {s.dirty && <span className="shrink-0 text-xs text-ink3">未保存</span>}
      </button>
      <span className="flex-1" />
      {!mobile && <>
        <IconBtn label="新建项目" onClick={newProject}><FilePlus size={16} /></IconBtn>
        <IconBtn label="打开项目（Ctrl+O）" onClick={D('projects')}><FolderOpen size={16} /></IconBtn>
        <IconBtn label="保存（Ctrl+S）" onClick={() => void save()}><Save size={16} /></IconBtn>
        <span className="mx-1 h-5 border-l border-line" />
      </>}
      <IconBtn label="撤销（Ctrl+Z）" disabled={!s.past.length} onClick={s.undo}><Undo2 size={16} /></IconBtn>
      <IconBtn label="重做（Ctrl+Y）" disabled={!s.future.length} onClick={s.redo}><Redo2 size={16} /></IconBtn>
      {!mobile && <>
        <span className="mx-1 h-5 border-l border-line" />
        <Button kind="ghost" onClick={D('export')}><Download size={15} />导出</Button>
        <Button kind="ghost" onClick={D('report')}><FileText size={15} />实验报告</Button>
        <Button kind="ghost" onClick={() => present(true)}><Maximize size={15} />演示</Button>
        <IconBtn label={dark ? '切换到浅色主题' : '切换到深色主题'} onClick={() => ui.set({ theme: dark ? 'light' : 'dark' })}>{dark ? <Sun size={16} /> : <Moon size={16} />}</IconBtn>
      </>}
      <Menu
        trigger={(open, on) => <IconBtn label="更多" active={on} onClick={open}><MoreHorizontal size={17} /></IconBtn>}
        items={[
          ...(mobile ? [
            { t: '新建项目', icon: <FilePlus size={15} />, run: newProject }, { t: '打开项目', icon: <FolderOpen size={15} />, run: D('projects') }, { t: '保存', icon: <Save size={15} />, run: () => void save() }, '-' as const,
            { t: '导出图像与数据', icon: <Download size={15} />, run: D('export') }, { t: '实验报告', icon: <FileText size={15} />, run: D('report') }, { t: dark ? '浅色主题' : '深色主题', icon: <Sun size={15} />, run: () => ui.set({ theme: dark ? 'light' : 'dark' }) }, '-' as const,
          ] : []),
          { t: '导入项目文件', icon: <Upload size={15} />, run: pickFile },
          { t: '导出项目文件', icon: <Download size={15} />, run: exportJson },
          { t: '历史版本', icon: <History size={15} />, run: D('history') },
          '-',
          { t: '设置', icon: <Settings size={15} />, run: D('settings') },
          { t: '键盘快捷键', icon: <Keyboard size={15} />, run: D('keys') },
          { t: '帮助', k: 'F1', icon: <CircleHelp size={15} />, run: () => ui.go('help') },
        ]}
      />
    </header>
  )
}

function useShortcuts() {
  useEffect(() => {
    const f = (e: KeyboardEvent) => {
      const ui = useUi.getState()
      const s = useProject.getState()
      const k = e.key.toLowerCase()
      const inField = /^(INPUT|TEXTAREA)$/.test((e.target as HTMLElement).tagName) && (e.target as HTMLInputElement).type !== 'range'
      const act = (g: () => void) => {
        e.preventDefault()
        g()
      }
      if (e.key === 'F9') return act(() => present())
      if (e.key === 'F1') return act(() => ui.go('help'))
      if (e.key === 'Escape' && ui.present) return act(() => present(false))
      if (ui.dialog) return
      if (e.altKey && !e.ctrlKey && /^Digit[1-9]$/.test(e.code)) return act(() => ui.go(QUICK[Number(e.code[5]) - 1]))
      if (e.altKey && !e.ctrlKey && e.code === 'KeyT') return act(() => ui.set({ mode: ui.mode === 'sim' ? 'teach' : 'sim' }))
      if (!(e.ctrlKey || e.metaKey) || e.altKey) return
      if (k === 's') act(() => void save())
      else if (k === 'o') act(() => ui.set({ dialog: 'projects' }))
      else if (k === 'e') act(() => ui.set({ dialog: 'export' }))
      else if (k === 'p') act(() => ui.set({ dialog: 'report' }))
      else if (k === 'j') act(() => ui.set({ bottomOpen: !ui.bottomOpen }))
      else if (k === '\\') act(() => ui.set({ rightOpen: !ui.rightOpen }))
      // 文本框内的撤销交给浏览器处理
      else if (!inField && k === 'z') act(e.shiftKey ? s.redo : s.undo)
      else if (!inField && k === 'y') act(s.redo)
    }
    addEventListener('keydown', f)
    const fs = () => !document.fullscreenElement && useUi.getState().present && useUi.getState().set({ present: false })
    document.addEventListener('fullscreenchange', fs)
    return () => {
      removeEventListener('keydown', f)
      document.removeEventListener('fullscreenchange', fs)
    }
  }, [])
}

/** 自动保存、启动恢复与输入历史 */
function useAutosave() {
  const [ready, setReady] = useState(false)
  const [state, setState] = useState<'ok' | 'saving' | 'error'>('ok')
  const p = useProject((s) => s.p)
  const { name, id, exampleId, dirty } = useProject()
  useEffect(() => {
    const t = setTimeout(() => setReady(true), 4000)
    api('/autosave').then(({ data }) => {
      if (data?.p) {
        useProject.getState().load(sanitize(DEFAULT, data.p) ?? {}, { name: data.name, id: data.id, exampleId: data.exampleId })
        useProject.setState({ past: [], dirty: !!data.dirty })
      }
    }, () => setState('error')).finally(() => {
      clearTimeout(t)
      setReady(true)
    })
    return () => clearTimeout(t)
  }, [])
  const first = useRef(true)
  useEffect(() => {
    if (!ready) return
    if (first.current) {
      first.current = false
      return
    }
    setState('saving')
    const t = setTimeout(() => void api('/autosave', { p, name, id, exampleId, dirty }, 'PUT').then(() => setState('ok'), () => setState('error')), 1000)
    return () => clearTimeout(t)
  }, [ready, p, name, id, exampleId, dirty])
  const { expr, num, den, zeros, poles, gain, h, mode } = p.system
  useEffect(() => {
    if (!ready) return
    const t = setTimeout(() => void api('/systems/history', { system: useProject.getState().p.system }).catch(() => {}), 2000)
    return () => clearTimeout(t)
  }, [ready, expr, num, den, zeros, poles, gain, h, mode])
  return { ready, state }
}

export default function App() {
  const ui = useUi()
  const dark = useDark()
  const mobile = useMobile()
  const { ready, state } = useAutosave()
  useShortcuts()
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
  }, [dark])
  useEffect(() => {
    document.documentElement.style.setProperty('--ui-scale', String(ui.scale))
  }, [ui.scale])
  useEffect(() => {
    const over = (e: DragEvent) => e.dataTransfer?.types.includes('Files') && e.preventDefault()
    const drop = (e: DragEvent) => {
      const f = e.dataTransfer?.files[0]
      if (f) {
        e.preventDefault()
        void importFile(f)
      }
    }
    addEventListener('dragover', over)
    addEventListener('drop', drop)
    return () => {
      removeEventListener('dragover', over)
      removeEventListener('drop', drop)
    }
  }, [])
  const M = ALL.find((m) => m.id === ui.module) ?? ALL[0]
  return (
    <div className="flex h-full flex-col">
      {!ui.present && <TopBar mobile={mobile} />}
      <div className="flex min-h-0 flex-1">
        {!mobile && !ui.present && <div className={cx('shrink-0 border-r border-line bg-panel', ui.nav ? 'w-44' : 'w-12')}><Sidebar wide={ui.nav} /></div>}
        {mobile && ui.mobileNav && (
          <div className="fixed inset-0 z-40 bg-black/35" onClick={() => ui.set({ mobileNav: false })}>
            <div className="h-full w-60 bg-panel shadow-xl" onClick={(e) => e.stopPropagation()}><Sidebar wide /></div>
          </div>
        )}
        <Boundary key={M.id}>{ready ? <Suspense fallback={<p className="flex-1 self-center text-center text-ink3">正在加载三维引擎…</p>}><M.C /></Suspense> : <p className="flex-1 self-center text-center text-ink3">正在恢复上次的工作…</p>}</Boundary>
      </div>
      {ui.present ? (
        <button type="button" onClick={() => present(false)} className="fixed right-3 bottom-3 z-40 flex h-8 items-center gap-1.5 rounded-md border border-line2 bg-panel px-3 text-sm text-ink2 opacity-40 hover:opacity-100"><Minimize size={15} />退出演示</button>
      ) : (
        <footer className="flex h-6 shrink-0 items-center gap-3 border-t border-line bg-panel px-3 text-xs text-ink3">
          <span className={cx('flex items-center gap-1', state === 'error' && 'font-medium text-bad')}><Activity size={12} />{state === 'error' ? '计算服务未连接，请确认启动窗口没有关闭' : state === 'saving' ? '正在自动保存…' : '已自动保存到本机'}</span>
          <span className="flex-1" />
          {!mobile && <span>拖动平移，滚轮缩放，双击复位</span>}
        </footer>
      )}
      <AnimatePresence>{ui.dialog && <Dialogs key={ui.dialog} />}</AnimatePresence>
      <Toasts />
    </div>
  )
}
