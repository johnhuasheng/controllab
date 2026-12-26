import { api } from '../lib/api'
import { download, safeName } from '../lib/export'
import { DEFAULT, sanitize, useProject } from '../store/project'
import { toast, useUi } from '../store/ui'

const err = (e: unknown) => toast('error', (e as Error).message)

export async function save(name?: string, asNew = false): Promise<boolean> {
  const s = useProject.getState()
  if (!name && s.id === null) {
    useUi.getState().set({ dialog: 'save' })
    return false
  }
  const p = s.p
  const nm = name ?? s.name
  try {
    const { id } = await api('/projects', { id: asNew ? null : s.id, name: nm, data: p })
    // 保存期间若又有修改，仍保持未保存标记
    useProject.getState().mark({ id, name: nm, dirty: useProject.getState().p !== p })
    toast('ok', `已保存“${nm}”`)
    return true
  } catch (e) {
    err(e)
    return false
  }
}
export async function openProject(id: number) {
  try {
    const r = await api(`/projects/${id}`)
    useProject.getState().load(sanitize(DEFAULT, r.data) ?? {}, { name: r.name, id: r.id })
    useUi.getState().set({ dialog: null })
    toast('ok', `已打开“${r.name}”`)
  } catch (e) {
    err(e)
  }
}
export function newProject() {
  useProject.getState().load({}, {})
  toast('info', '已新建项目，按 Ctrl+Z 可恢复之前的内容')
}
export function exportJson() {
  const { p, name } = useProject.getState()
  download(JSON.stringify({ format: 'controllab', version: 1, name, saved: new Date().toISOString(), data: p }, null, 2), safeName(name) + '.controllab.json', 'application/json')
}
export async function importFile(f: File) {
  try {
    if (f.size > 5e6) throw new Error('文件过大，不是有效的 ControlLab 项目文件')
    let j: any
    try {
      j = JSON.parse(await f.text())
    } catch {
      throw new Error('文件不是有效的 JSON，无法导入')
    }
    const d = j?.format === 'controllab' ? sanitize(DEFAULT, j.data) : null
    if (!d) throw new Error('这不是 ControlLab 项目文件')
    useProject.getState().load(d, { name: String(j.name || f.name.replace(/(\.controllab)?\.json$/i, '')).slice(0, 80) })
    toast('ok', '项目已导入，按 Ctrl+Z 可恢复之前的内容')
  } catch (e) {
    err(e)
  }
}
export function pickFile() {
  const i = document.createElement('input')
  i.type = 'file'
  i.accept = '.json,application/json'
  i.onchange = () => i.files?.[0] && void importFile(i.files[0])
  i.click()
}
export function present(on?: boolean) {
  const v = on ?? !useUi.getState().present
  useUi.getState().set({ present: v })
  if (v) void document.documentElement.requestFullscreen?.().catch(() => {})
  else if (document.fullscreenElement) void document.exitFullscreen()
}
