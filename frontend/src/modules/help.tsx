import { useState, type ReactNode } from 'react'
import { Rich } from '../components/Tex'
import { cx } from '../components/ui'
import { KEYS } from '../shell/keys'

const P = ({ children }: { children: string }) => <p className="my-2"><Rich text={children} /></p>
const L = ({ items }: { items: string[] }) => <ul className="my-2 list-disc space-y-1 pl-5">{items.map((x) => <li key={x}><Rich text={x} /></li>)}</ul>
const T = ({ head, rows }: { head: string[]; rows: string[][] }) => (
  <div className="my-3 overflow-x-auto">
    <table className="w-full border-collapse text-left">
      <thead><tr>{head.map((h) => <th key={h} className="border-b border-line2 py-1.5 pr-4 font-semibold">{h}</th>)}</tr></thead>
      <tbody>{rows.map((r) => <tr key={r.join()} className="border-b border-line">{r.map((c, i) => <td key={i} className="py-1.5 pr-4 align-top">{i === 0 && head[0] === '写法' ? <code className="font-[Consolas,Menlo,monospace]">{c}</code> : <Rich text={c} />}</td>)}</tr>)}</tbody>
    </table>
  </div>
)

const DOCS: [string, ReactNode][] = [
  ['快速上手', <>
    <L items={[
      '在左侧选择“传递函数”，输入开环传递函数，例如 K/[s(s+30)]。表达式中的 K 会自动变成右侧的滑块。',
      '切换到“时域分析”“根轨迹”“伯德图”等模块，同一个系统会自动带过去，无需重复输入。',
      '拖动参数滑块，曲线、指标和稳定性会实时更新。',
      '点击标题右侧的“教学解题”，查看当前问题的完整中文解题过程，用“下一步”逐行展开。',
      '在“例题库”中选择题目，点击“载入并仿真”可直接得到配置好的系统。',
    ]} />
    <P>{String.raw`每个模块都有两种工作方式。**工程仿真**以图形和指标为主，适合调参。**教学解题**按“已知条件、公式、推导、代入、结果、易错点”的顺序书写，适合备考和写报告。`}</P>
  </>],
  ['传递函数的写法', <>
    <T head={['写法', '含义']} rows={[
      ['K/[s(s+30)]', '允许省略乘号，允许使用圆括号、方括号和花括号'],
      ['10(s+2)/(s^2+2s+5)', '^ 表示乘方，也可以写成 **'],
      ['wn^2/(s^2+2*zeta*wn*s+wn^2)', 'wn 显示为 $\\omega_n$，zeta 显示为 $\\zeta$'],
      ['K/((T1*s+1)(T2*s+1))', '参数名可以带数字下标，每个参数都会生成滑块'],
      ['0.5/(s(0.1s+1))', '支持小数和科学计数法，例如 1e-3'],
    ]} />
    <P>{String.raw`注意运算顺序。K/s(s+30) 会按从左到右理解为 $\frac{K}{s}(s+30)$，软件会给出提示。分母有多个因子时请加一层括号。`}</P>
    <P>{String.raw`系数方式按降幂填写，用逗号或空格分隔，例如 1, 30, 0 表示 $s^2+30s$。零极点方式可填写复数，例如 -1+2j, -1-2j。复数必须成对出现。`}</P>
    <P>{String.raw`H(s) 为反馈通道传递函数，填 1 表示单位负反馈。表达式只由软件自带的解析器处理，不会作为程序代码执行。`}</P>
  </>],
  ['时域分析', <>
    <P>{String.raw`支持单位阶跃、脉冲、斜坡、抛物线、正弦和自定义输入。自定义输入以 t 为变量，可使用 u(t) 表示单位阶跃函数，例如 u(t)-u(t-2)。`}</P>
    <P>{String.raw`性能指标分为两列。**理论公式**只在公式适用时给出：$\sigma\%$、$t_p$ 公式只适用于欠阻尼的典型二阶系统。**数值仿真**由精确响应曲线直接求得，对任何稳定系统都有效。`}</P>
    <P>{String.raw`例如 $G(s)=\frac{100}{s(s+30)}$ 的 $\zeta=1.5$，属于过阻尼系统。软件显示超调量为 0，不会套用 $3/(\zeta\omega_n)$。`}</P>
    <P>{String.raw`调节时间的近似公式（$\pm2\%$ 取 $4/(\zeta\omega_n)$，$\pm5\%$ 取 $3/(\zeta\omega_n)$）来自包络线，与数值结果会有差别，这是正常现象。`}</P>
  </>],
  ['根轨迹', <>
    <L items={['在图上单击轨迹，可反求该点对应的增益，并同步更新阶跃响应。', '拖动增益滑块，闭环极点沿轨迹移动。', '在“按阻尼比求增益”中填写期望的阻尼比或超调量，可求出对应的增益，并在图上标出等阻尼比线与交点。', '点击“分步绘制”，按教材的七条规则依次画出根轨迹。', '系统含多个参数时，可在面板中选择以哪个参数为变量，软件会自动构造等效开环传递函数。']} />
  </>],
  ['伯德图与奈奎斯特图', <>
    <P>{String.raw`伯德图同时给出精确曲线和渐近线。勾选“典型环节”可单独查看比例、积分、惯性、振荡等环节的贡献，“分步叠加绘图”会逐个环节相加。`}</P>
    <P>{String.raw`在“按相位裕度求增益”中填写期望的 $\gamma$，会求出所需的增益倍数，图上同时标出幅频特性要平移的分贝数。`}</P>
    <P>{String.raw`相角采用连续曲线，不会在 $\pm180°$ 处跳变，便于读取相位裕度。`}</P>
    <P>{String.raw`奈奎斯特图中，开环在原点或虚轴上有极点时，软件会自动补画无穷大圆弧，再计算包围圈数。“压缩全貌”把无穷远映射到单位圆上，可以一眼看清包围关系。`}</P>
  </>],
  ['劳斯判据', <>
    <P>{String.raw`输入特征多项式即可生成劳斯表，系数中可以含参数。点击表中任意元素，会显示该元素的计算公式。首列为零时用 $\varepsilon$ 代替，整行为零时用辅助方程求导，两种特殊情况都会自动处理。`}</P>
    <P>{String.raw`保留一个参数符号时给出稳定范围，保留两个参数符号时画出稳定域。`}</P>
  </>],
  ['PID 控制器', <>
    <P>{String.raw`微分环节带一阶滤波：$K_d\frac{Ns}{s+N}$。纯微分在物理上不可实现，也会放大噪声。`}</P>
    <P>{String.raw`打开“执行器饱和”后，可比较不处理、反算法、条件积分三种抗积分饱和方式。测量噪声由固定编号的序列产生，同一编号每次相同，因此不同参数之间的对比是公平的。`}</P>
    <P>{String.raw`四种自动整定方式适用的对象不同，选用后“教学解题”会写出完整的整定过程。`}</P>
    <T head={['方法', '适用对象', '依据']} rows={[
      ['临界比例度法', '存在临界增益的对象', '等幅振荡时的 $K_u$、$T_u$'],
      ['响应曲线法', '阶跃响应为 S 形，或含一个积分环节', '拐点切线得到的 $K$、$T$、$L$'],
      ['Cohen-Coon', '阶跃响应为 S 形，滞后较大时更合适', '同上，公式不同'],
      ['ITAE 寻优', '大多数能被稳定的对象', '误差积分指标数值搜索'],
    ]} />
    <P>{String.raw`前三种是经验公式，超调量通常偏大，得到的参数应再用滑块微调。`}</P>
  </>],
  ['串联校正', <>
    <P>{String.raw`填写相位裕度、截止频率、幅值裕度和稳态误差要求，选择超前、滞后或滞后-超前。软件按教材的频率法步骤设计，并重新计算校正后的全部指标。单级超前不够时自动改用两级；给出截止频率要求而开环增益偏低时，会同时确定附加增益。`}</P>
    <P>{String.raw`指标不能满足时，会说明是哪一步出了问题以及可以怎样调整，不会给出不合格的“结果”。`}</P>
  </>],
  ['状态空间', <>
    <P>{String.raw`直接填写 $A$、$B$、$C$、$D$ 矩阵，或点击“由 G(s) 生成”得到能控标准型。软件给出特征值、能控性与能观性判别、传递函数和时间响应。`}</P>
    <P>{String.raw`填写期望极点可求状态反馈增益 $K$ 和前置增益，填写观测器极点可求观测器增益 $L$。系统不能控或不能观时会说明原因，不会给出错误的增益。`}</P>
  </>],
  ['离散系统', <>
    <P>{String.raw`把当前的连续对象按采样周期 $T$ 离散化，或直接输入 $G(z)$。直接输入时以 z 为变量，写法与传递函数相同。`}</P>
    <P>{String.raw`可查看采样点上的阶跃响应、z 平面零极点与单位圆、z 平面根轨迹。稳定性用朱利判据和双线性变换后的劳斯判据两种方法给出。采样周期变大会使稳定范围变小，拖动 $T$ 可以直接看到这一点。`}</P>
  </>],
  ['信号流图', <>
    <P>{String.raw`在表格中填写支路的起点、终点和增益，软件会画出流图，找出全部前向通路、回路和互不接触的回路组，并用梅森公式求总传递函数。`}</P>
    <P>{String.raw`支路增益可以是数字、含 s 的表达式，也可以是 G1、H1 这样的符号。使用符号时，可在下方给出每个符号对应的传递函数，以便继续仿真。`}</P>
  </>],
  ['非线性系统', <>
    <P>{String.raw`选择饱和、死区、继电器、滞环等典型非线性环节，与当前的线性部分组成闭环。描述函数法给出 $G(j\omega)$ 与 $-1/N(A)$ 的交点，即自激振荡的振幅和频率，并判断振荡是否稳定。`}</P>
    <P>{String.raw`描述函数法是近似方法，只计基波。软件同时对原系统做时域仿真，把实测的振幅和频率列在旁边对照。二阶系统还可以查看相平面图。`}</P>
  </>],
  ['3D 物理实验室', <>
    <P>{String.raw`五个实验都在实时求解非线性微分方程，步长 0.5 ms，动画只读取计算出的状态。鼠标左键旋转，滚轮缩放，右键平移。触屏上单指旋转，双指缩放。`}</P>
    <L items={['倒立摆的控制力限制在 ±40 N，导轨长度有限。推力过大时会倒下，这是真实的物理结果。', '水箱过程较慢，默认以 10 倍速度运行。', '把弹簧实验的激励频率设为固有频率，可以观察共振。', '修改物理参数后，原来的 LQR 增益不会自动改变。可以点击“重新设计”，或勾选自动设计。']} />
  </>],
  ['保存、导出与报告', <>
    <L items={['所有修改都会自动保存，下次打开时恢复到上次的状态。', '“保存”把项目存入本机数据库，“导出项目文件”生成可以发给他人的 JSON 文件。', '“历史版本”每隔几分钟留存一份，误操作后可以找回。', '图像可导出为 PNG、SVG、PDF，曲线数据可导出为 CSV，用 Excel 直接打开。', '“实验报告”可生成 Word 文档，公式是 Word 原生公式，可以继续编辑。也可以打印或另存为 PDF。']} />
    <P>{String.raw`数据保存在软件目录下的 data 文件夹。备份或换电脑时，复制这个文件夹即可。`}</P>
  </>],
  ['快捷键', <T head={['按键', '功能']} rows={KEYS.map(([a, b]) => [a, b])} />],
  ['常见问题', <>
    <P>{String.raw`**提示“无法连接计算服务”。** 启动窗口被关闭了，请重新双击start.bat。`}</P>
    <P>{String.raw`**理论值与仿真值不同。** 调节时间公式是包络线近似；高阶系统或带零点的系统不满足二阶公式的条件。以数值仿真为准。`}</P>
    <P>{String.raw`**三维画面空白。** 请在浏览器设置中打开硬件加速，或更新显卡驱动。物理仿真和曲线不受影响。`}</P>
    <P>{String.raw`**图形看不清。** 在“设置”中调整界面缩放，或使用演示模式。`}</P>
  </>],
]

export default function HelpModule() {
  const [i, setI] = useState(0)
  return (
    <div className="flex h-full min-w-0 flex-1 flex-col bg-panel sm:flex-row">
      <nav aria-label="帮助目录" className="flex shrink-0 gap-1 overflow-x-auto border-b border-line p-2 sm:w-52 sm:flex-col sm:border-r sm:border-b-0">
        {DOCS.map(([t], k) => <button key={t} type="button" onClick={() => setI(k)} aria-current={k === i} className={cx('h-8 shrink-0 rounded-md px-3 text-left text-base whitespace-nowrap', k === i ? 'bg-accent-soft font-medium text-accent' : 'text-ink2 hover:bg-hover')}>{t}</button>)}
      </nav>
      <article className="min-h-0 min-w-0 flex-1 overflow-auto px-5 py-5 sm:px-10">
        <div className="max-w-[46rem] text-md leading-relaxed">
          <h1 className="mb-3 text-xl font-semibold">{DOCS[i][0]}</h1>
          {DOCS[i][1]}
        </div>
      </article>
    </div>
  )
}
