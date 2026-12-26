import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import type { ModuleId } from '../lib/types'

interface Ui {
  module: ModuleId
  mode: 'sim' | 'teach'
  theme: 'light' | 'dark' | 'system'
  nav: boolean
  rightW: number
  bottomH: number
  bottomOpen: boolean
  rightOpen: boolean
  scale: number
  present: boolean
  mobileNav: boolean
  mobileRight: boolean
  dialog: null | 'projects' | 'save' | 'export' | 'report' | 'keys' | 'settings' | 'history'
  set: (p: Partial<Ui>) => void
  go: (m: ModuleId) => void
}

export const useUi = create<Ui>()(
  persist(
    (set) => ({
      module: 'tf',
      mode: 'sim',
      theme: 'light',
      nav: true,
      rightW: 320,
      bottomH: 250,
      bottomOpen: false,
      rightOpen: true,
      scale: 1,
      present: false,
      mobileNav: false,
      mobileRight: false,
      dialog: null,
      set: (p) => set(p),
      go: (module) => set({ module, mobileNav: false, mobileRight: false }),
    }),
    {
      name: 'controllab-ui',
      partialize: (s) => ({ module: s.module, mode: s.mode, theme: s.theme, nav: s.nav, rightW: s.rightW, bottomH: s.bottomH, bottomOpen: s.bottomOpen, rightOpen: s.rightOpen, scale: s.scale }),
    },
  ),
)

export interface Toast {
  id: number
  kind: 'ok' | 'error' | 'info'
  text: string
}
export const useToast = create<{ list: Toast[]; push: (kind: Toast['kind'], text: string) => void; drop: (id: number) => void }>((set) => ({
  list: [],
  push: (kind, text) => {
    const id = Date.now() + Math.random()
    set((s) => ({ list: [...s.list.slice(-3), { id, kind, text }] }))
    setTimeout(() => set((s) => ({ list: s.list.filter((t) => t.id !== id) })), kind === 'error' ? 6000 : 2800)
  },
  drop: (id) => set((s) => ({ list: s.list.filter((t) => t.id !== id) })),
}))
export const toast = (kind: Toast['kind'], text: string) => useToast.getState().push(kind, text)
