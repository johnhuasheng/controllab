// 各模块截图：node e2e/shots.mjs 输出目录 [宽] [高] [light|dark] [sim|teach] [模块...]
import { chromium } from 'playwright-core'
const [, , out = 'shots', w = '1920', h = '1080', theme = 'light', mode = 'sim', ...mods] = process.argv
const all = mods.length ? mods : ['tf', 'time', 'rlocus', 'bode', 'nyquist', 'routh', 'pid', 'comp', 'ss', 'dz', 'sfg', 'nl', 'lab', 'examples', 'help']
const b = await chromium.launch({ channel: process.env.CHROME ? undefined : 'chrome', executablePath: process.env.CHROME, args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--no-sandbox'] })
const scale = Number(process.env.UISCALE || 1)
await Promise.all([0, 1, 2].map(async (k) => {
  for (const m of all.filter((_, i) => i % 3 === k)) {
    const c = await b.newContext({ viewport: { width: +w, height: +h }, isMobile: +w < 600, hasTouch: +w < 600 })
    const p = await c.newPage()
    p.on('console', (e) => ['error', 'warning'].includes(e.type()) && !/GPU|WebGL|GL Driver/.test(e.text()) && console.log(m, e.type(), e.text().slice(0, 300)))
    p.on('pageerror', (e) => console.log(m, 'EXC', e.message))
    p.on('response', (r) => r.status() >= 400 && console.log(m, r.status(), r.url()))
    await p.addInitScript(([m, theme, mode, scale]) => localStorage.setItem('controllab-ui', JSON.stringify({ state: { module: m, theme, mode, nav: true, rightW: 320, bottomH: 250, bottomOpen: false, rightOpen: true, scale }, version: 0 })), [m, theme, mode, scale])
    if (process.env.LAB) await p.route('**/api/autosave', (r) => r.fulfill({ json: { data: { p: { lab: { kind: process.env.LAB } } } } }))
    await p.goto(process.env.URL_ || 'http://127.0.0.1:18650/')
    await p.waitForTimeout(m === 'lab' ? 6000 : 3500)
    await p.screenshot({ path: `${out}/${m}-${w}-${theme}-${mode}${process.env.LAB || ''}.png` })
    await c.close()
  }
}))
await b.close()
