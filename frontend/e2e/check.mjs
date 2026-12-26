// 端到端功能检查：node e2e/check.mjs  （需先启动后端；会写入后端的数据目录，请用独立的 CONTROLLAB_DATA）
import { chromium } from 'playwright-core'
import fs from 'node:fs'
import os from 'node:os'
import { join } from 'node:path'
const URL_ = process.env.URL_ || 'http://127.0.0.1:18650/'
const b = await chromium.launch({ channel: process.env.CHROME ? undefined : 'chrome', executablePath: process.env.CHROME, args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--no-sandbox'] })
let bad = 0
const log = (ok, name, x = '') => { if (!ok) bad++; console.log(ok ? '通过' : '失败', name, x) }
const open = async (m, mode = 'sim', auto = true) => {
  const c = await b.newContext({ viewport: { width: 1600, height: 900 }, acceptDownloads: true })
  const p = await c.newPage()
  p.errs = []
  p.on('console', (e) => e.type() === 'error' && !/422/.test(e.text()) && p.errs.push(e.text().slice(0, 300)))
  p.on('pageerror', (e) => p.errs.push('EXC ' + e.message))
  p.on('response', (r) => r.status() >= 500 && p.errs.push(r.status() + r.url()))
  await p.addInitScript(([m, mode]) => localStorage.getItem('controllab-ui') || localStorage.setItem('controllab-ui', JSON.stringify({ state: { module: m, mode, theme: 'light', nav: true, rightW: 320, bottomH: 250, rightOpen: true, scale: 1 }, version: 0 })), [m, mode])
  if (!auto) await p.route('**/api/autosave', (r) => r.fulfill({ json: { data: null } }))
  await p.goto(URL_)
  await p.waitForSelector('header')
  await p.waitForTimeout(1200)
  return p
}
const only = process.argv[2]
const jobs = []
// 1. 逐个点击每个模块中的所有按钮、开关、单选，确认无异常
for (const m of ['tf', 'time', 'rlocus', 'bode', 'nyquist', 'routh', 'pid', 'comp', 'ss', 'dz', 'sfg', 'nl', 'lab', 'examples', 'help'])
  jobs.push(async () => {
    const p = await open(m, 'sim', false)
    const seen = new Set()
    let n = 0
    for (let pass = 0; pass < 3; pass++) {
      const names = await p.evaluate(() => [...document.querySelectorAll('main button, aside button, #root > div > div > div:last-child li button, #root > div > div > div:last-child header + * button, main input[type=checkbox], aside input[type=checkbox], nav[aria-label=帮助目录] button')].map((e, i) => { e.dataset.t = i; return [i, (e.closest('label')?.textContent || e.getAttribute('aria-label') || e.textContent).trim().slice(0, 40)] }))
      for (const [i, name] of names) {
        if (seen.has(name) || /教学解题|保存三维/.test(name)) continue
        seen.add(name)
        const e = p.locator(`[data-t="${i}"]`).first()
        if (!(await e.count()) || !(await e.isVisible()) || !(await e.isEnabled())) continue
        await e.click({ timeout: 2000 }).catch(() => {})
        n++
        await p.waitForTimeout(70)
        if (await p.getByText('这个页面显示出错了').count()) { log(false, m, '点击后崩溃：' + name); return p.context().close() }
      }
    }
    await p.waitForTimeout(500)
    log(!p.errs.filter((e) => !/422/.test(e)).length, `${m} 点击 ${n} 个控件`, p.errs.filter((e) => !/422/.test(e)).join(' | '))
    await p.context().close()
  })
// 2. 教学模式逐步展开到底
for (const m of ['tf', 'time', 'rlocus', 'bode', 'nyquist', 'routh', 'pid', 'comp', 'ss', 'dz', 'sfg', 'nl', 'lab'])
  jobs.push(async () => {
    const p = await open(m, 'teach', false)
    await p.waitForSelector('article')
    const t = async () => (await p.locator('text=/^\\d+ \\/ \\d+$/').first().textContent()).split('/').map(Number)
    const [a] = await t()
    await p.getByRole('button', { name: '下一步', exact: true }).click()
    const [c] = await t()
    await p.getByRole('button', { name: '全部展开' }).click()
    const [x, y] = await t()
    const tex = await p.locator('.katex-error').count()
    log(c === a + 1 && x === y && !tex && !p.errs.length, `${m} 教学模式 ${y} 步`, p.errs.join('|') + (tex ? ` 公式错误 ${tex}` : ''))
    await p.context().close()
  })
await (async () => {
  const q = only === 'flow' ? [] : [...jobs]
  await Promise.all([0, 1, 2, 3].map(async () => { while (q.length) { const j = q.shift(); try { await j() } catch (e) { log(false, '任务异常', e.message.slice(0, 200)) } } }))
})()

// 3. 主流程：输入、滑块、撤销、保存、打开、导入导出、报告、恢复
const p = await open('tf')
await p.getByLabel('新建项目').click()
const arrows = () => p.locator('[role=img] .annotation-arrow-g path[marker-end], [role=img] .annotation-arrow-g path:not([d^="M0"])').count()
await p.keyboard.press('Alt+3'); await p.waitForTimeout(2500)
log(await arrows() >= 2, '默认系统根轨迹有增益方向箭头', await arrows())
log((await p.evaluate(() => [...document.querySelectorAll('.modebar-btn')].map((e) => e.dataset.title).filter((t) => /[A-Za-z]/.test(t)).join('|'))) === '', '图表工具栏没有英文或联网按钮')
await p.keyboard.press('Alt+1'); await p.waitForTimeout(600)
const expr = p.getByLabel('开环传递函数 G(s)')
await expr.fill('K/[s(s+1)(s+5)]')
await p.waitForTimeout(1500)
log((await p.locator('aside').textContent()).includes('−5'), '修改表达式后极点更新')
await expr.fill('K/[s(s+1')
await p.waitForTimeout(700)
log(await p.locator('text=/括号/').count() > 0, '错误表达式有提示')
await expr.fill('__import__("os").system("x")')
await p.waitForTimeout(700)
log((await expr.getAttribute('aria-invalid')) === 'true', '拒绝代码输入')
await expr.fill('K/[s(s+1)(s+5)]')
await p.waitForTimeout(700)
await p.keyboard.press('Alt+3')
await p.waitForTimeout(1000)
const kIn = p.locator('aside').getByLabel('K', { exact: true }).first()
await kIn.fill('29')
await kIn.press('Enter')
await p.locator('aside').getByText('0～30').first().waitFor({ timeout: 8000 }).catch(() => {}); await p.waitForTimeout(1000) // 刚启动时首次计算较慢；间隔过短的两次修改会合并撤销
log((await p.locator('aside').textContent()).includes('0 < K < 30') || /30/.test(await p.locator('aside').textContent()), '根轨迹给出临界增益 30')
await kIn.fill('31'); await kIn.press('Enter'); await p.waitForTimeout(900)
log((await p.locator('aside').textContent()).includes('不稳定'), 'K=31 判为不稳定')
await p.keyboard.press('Control+z'); await p.waitForTimeout(400)
log((await kIn.inputValue()) === '29', '撤销', await kIn.inputValue())
await p.keyboard.press('Control+y'); await p.waitForTimeout(400)
log((await kIn.inputValue()) === '31', '重做')
const pt = await p.evaluate(() => { const e = document.querySelector('[role=img][aria-label*=根轨迹]'); const l = e._fullLayout; const r = e.getBoundingClientRect(); return [r.left + l.xaxis._offset + l.xaxis.d2p(-0.3), r.top + l.yaxis._offset + l.yaxis.d2p(0)] })
await p.mouse.click(...pt); await p.waitForTimeout(900)
log(Math.abs((await kIn.inputValue()) - 0.987) < 0.1, '点击轨迹反求 K', await kIn.inputValue())
await p.keyboard.press('Control+s'); await p.waitForTimeout(300)
await p.getByLabel('项目名称').fill('端到端测试项目'); await p.keyboard.press('Enter'); await p.waitForTimeout(700)
log(await p.locator('header').getByText('端到端测试项目').count() === 1, '保存项目')
const dl = async (f) => { const [d] = await Promise.all([p.waitForEvent('download', { timeout: 30000 }), f()]); const path = join(os.tmpdir(), 'dl-' + d.suggestedFilename()); await d.saveAs(path); return [path, fs.statSync(path).size] }
for (const f of ['PNG', 'SVG', 'PDF', 'CSV 数据']) {
  await p.keyboard.press('Control+e')
  await p.getByRole('radio', { name: f }).click()
  const [path, size] = await dl(() => p.getByRole('dialog').getByRole('button', { name: '导出', exact: true }).click())
  log(size > 1500, '导出 ' + f, `${path} ${size}`)
  await p.waitForTimeout(1200)
}
await p.keyboard.press('Control+p')
await p.getByLabel('姓名').fill('测试')
{ const [path, size] = await dl(() => p.getByRole('button', { name: '导出 Word 文档' }).click()); log(size > 50000, '导出 Word', `${path} ${size}`) }
await p.evaluate(() => { window.print = () => (window.__printed = document.getElementById('print-root').innerHTML.length) })
await p.getByRole('button', { name: /打印/ }).click(); await p.waitForTimeout(4000)
log((await p.evaluate(() => window.__printed)) > 20000, '打印版报告有内容')
await p.emulateMedia({ media: 'print' }); await p.pdf({ path: join(os.tmpdir(), 'dl-report.pdf'), preferCSSPageSize: true }); await p.emulateMedia({ media: 'screen' })
await p.keyboard.press('Escape')
await p.getByLabel('更多').click()
const [json] = await dl(() => p.getByRole('menuitem', { name: '导出项目文件' }).click())
log(JSON.parse(fs.readFileSync(json)).data.system.expr === 'K/[s(s+1)(s+5)]', '导出 JSON')
await p.getByLabel('新建项目').click(); await p.waitForTimeout(300)
await p.getByLabel('更多').click()
{ const [fc] = await Promise.all([p.waitForEvent('filechooser'), p.getByRole('menuitem', { name: '导入项目文件' }).click()]); await fc.setFiles(json); await p.waitForTimeout(800) }
await p.keyboard.press('Alt+1'); await p.waitForTimeout(500)
log((await expr.inputValue()) === 'K/[s(s+1)(s+5)]', '导入 JSON')
await p.waitForTimeout(1500); await p.reload(); await p.waitForTimeout(1500)
log((await expr.inputValue()) === 'K/[s(s+1)(s+5)]', '重新打开后恢复自动保存')
await p.keyboard.press('Control+o'); await p.waitForTimeout(500)
await p.getByRole('dialog').getByText('端到端测试项目').first().click(); await p.waitForTimeout(600)
log(await p.locator('header').getByText('端到端测试项目').count() === 1, '打开已保存项目')
await p.getByLabel('更多').click(); await p.getByRole('menuitem', { name: '历史版本' }).click(); await p.waitForTimeout(400)
log(await p.getByRole('dialog').locator('button').count() > 1, '历史版本有记录'); await p.keyboard.press('Escape')
await p.keyboard.press('F9'); await p.waitForTimeout(500)
log(await p.getByText('退出演示').count() === 1 && !(await p.locator('header').count()), '演示模式'); await p.keyboard.press('F9'); await p.waitForTimeout(400)
await p.keyboard.press('Alt+t'); await p.waitForTimeout(400); log(await p.locator('article').count() > 0, 'Alt+T 切换教学模式'); await p.keyboard.press('Alt+t')
await p.keyboard.press('Alt+1'); await p.waitForTimeout(400); await p.getByRole('radio', { name: /系数/ }).first().click(); await p.waitForTimeout(800)
await p.keyboard.press('Alt+8'); await p.waitForTimeout(1200)
await p.locator('aside').getByLabel(/截止频率/).fill('2').catch(async () => p.locator('aside input[placeholder=不限]').first().fill('2')); await p.keyboard.press('Enter'); await p.waitForTimeout(1500)
log(await p.locator('aside').getByText('指标无法满足').count() === 0, '给出截止频率后校正可行')
await p.getByRole('button', { name: /并入系统/ }).click(); await p.waitForTimeout(1200)
log(await p.getByRole('heading', { name: '时域分析' }).count() + await p.getByText('已将校正装置并入').count() > 0, '系数输入方式下并入校正装置')
await p.getByLabel('切换到深色主题').click(); log(await p.evaluate(() => document.documentElement.dataset.theme) === 'dark', '深色主题')
await p.keyboard.press('Alt+1'); await p.waitForTimeout(400); await p.getByRole('radio', { name: '数学表达式' }).click(); await expr.fill('K/[(s+1)(s+2)(s+3)]'); await p.waitForTimeout(900)
await p.keyboard.press('Alt+3'); await p.waitForTimeout(900); await p.getByLabel('期望阻尼比').fill('0.5'); await p.keyboard.press('Enter'); await p.waitForTimeout(900)
log(await p.locator('aside').getByText('K=8.005').count() === 1, '按阻尼比求增益')
await p.getByRole('button', { name: '应用', exact: true }).click(); await p.waitForTimeout(900)
log((await p.locator('aside').getByLabel('K', { exact: true }).first().inputValue()).startsWith('8.0046'), '应用所求增益')
await p.keyboard.press('Alt+4'); await p.waitForTimeout(900); await p.getByLabel('期望相位裕度').fill('45'); await p.keyboard.press('Enter'); await p.waitForTimeout(900)
await p.getByRole('button', { name: /应用 K=/ }).click(); await p.waitForTimeout(1000)
log(await p.getByRole('button', { name: '当前增益已满足' }).count() === 1, '按相位裕度求增益并应用')
const nav = async (t) => { await p.locator('nav').getByRole('button', { name: t, exact: true }).click(); await p.waitForTimeout(1500) }
const side = (t) => p.locator('aside').getByText(t).count()
await nav('PID 控制器'); await p.getByRole('button', { name: '响应曲线法' }).click(); await p.waitForTimeout(1500)
log(await side(/等效滞后 L=/) === 1 && await p.getByText('拐点切线').count() > 0, '响应曲线法整定并显示图解')
await nav('状态空间'); await p.getByRole('button', { name: /由 G\(s\) 生成/ }).click(); await p.waitForTimeout(1200)
log(await side(/状态反馈/) > 0 && await p.locator('aside .text-bad').count() === 0, '由传递函数生成状态空间')
await nav('离散系统'); log(await p.getByText(/根轨迹（K：/).count() > 0 && await side(/稳定范围/) > 0, '离散系统的根轨迹与稳定范围')
await nav('信号流图'); log(await p.getByText('信号流图').count() > 1 && await p.locator('.katex-error').count() === 0, '信号流图')
await nav('非线性系统'); log(await side(/描述函数法/) > 0, '非线性系统')
log(!p.errs.length, '主流程无控制台错误', p.errs.join(' | '))
await b.close()
console.log(bad ? `共 ${bad} 项失败` : '全部通过')
process.exit(bad ? 1 : 0)
