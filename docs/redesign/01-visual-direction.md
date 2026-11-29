# 视觉重设计方向规范 · 01 视觉方向（openGauss/DSH 闯关学习平台）

> 约束：**不改变任何功能逻辑与组件结构**。落地路径 = 改主题层 CSS 变量 + 主题层补齐组件规则 + 少量 view 内样式微调。
> 适用：`theme-book.css`（学生端书页主题）、`theme-studio-book.css`（教师端工作台主题）、`theme-journey.css`（西游主题，仅换变量不换规则）。

---

## 1. 设计理念与关键词

**一句话定位：把每个页面做成「一本能做题的印刷讲义」——纸有层次、墨有浓淡、印章只盖在最重要的一处。**

关键词：**纸感（Paper）、墨阶（Ink）、印章（Seal）、界栏（Double Rule）、克制（Restraint）**

当前问题诊断（为什么显得"平淡"）：

| 问题 | 现状 | 根因 |
| --- | --- | --- |
| 平 | 大面积同色纸底，卡片与背景只差一层细线 | 缺少阴影阶与"悬浮层"概念，全部元素同一海拔 |
| 糊 | 标题/正文/辅助文字字号接近（12~15px），字重差异小 | 缺字号阶梯，层级靠颜色硬撑 |
| 乱 | 每页各自为政：圆角 2/3/4/10/12/14/16/18px 混用 | 无圆角阶梯，scoped 样式各写各的 |
| 脏 | `rgba(16,185,129)` 等字面量散落，主题层用大量 `!important` 逐个救 | 语义色未走变量，主题层在"擦地"而非"铺路" |

重设计不引入新装饰，而是给现有书页气质补上**海拔系统（阴影阶）、字号阶梯、统一的印章强调**三件事。

---

## 2. 设计 Token（完整版）

### 2.1 色彩系统

#### 书页主题（theme-book / theme-studio-book 默认值）

**纸阶（中性底色，由浅到深）**

| 变量 | HEX | 用途 |
| --- | --- | --- |
| `--paper-50` | `#fffdf7` | 卡片面、输入框底（现状 `--paper-card`，保留） |
| `--paper-100` | `#fbf5e9` | 悬停面、次级面板、斑马纹 |
| `--paper-200` | `#f7f2e8` | 页面底（现状 `--paper`，保留） |
| `--paper-300` | `#f0e7d6` | 凹陷区：进度条轨道、代码块、表格头 |
| `--paper-400` | `#e6dbc9` | 常规描线（现状 `--paper-line`，保留） |
| `--paper-500` | `#d6c5a8` | 强描线：卡片 hover 边、分隔强线、滚动条 |

**墨阶（文字，由浓到淡）**

| 变量 | HEX | 用途 |
| --- | --- | --- |
| `--ink-900` | `#2b2115` | 大标题、题干、关键数字（比现状 `#3d2f22` 浓半档） |
| `--ink-700` | `#4a3928` | 正文、按钮文字（对应现状 `--paper-ink-2`） |
| `--ink-500` | `#7a654c` | 次要说明、表头 |
| `--ink-400` | `#9a8565` | 辅助文字、占位符、禁用文字（对应现状 `--paper-ink-3` 提亮半档） |
| `--ink-300` | `#bfae92` | 水印、装饰性序号、禁用边框 |

**品牌色：赭褐（Brand，用于链接/选中/知识性强调）**

| 变量 | HEX | 用途 |
| --- | --- | --- |
| `--brand` | `#8b5e34` | 现状主色，保留：链接、tab 下划线、选中描边 |
| `--brand-soft` | `#f5ead6` | 选中淡底（比现状 `#fdf6e8` 深半档，更"落笔"） |
| `--brand-deep` | `#6b4522` | 品牌色 hover/按下 |

**印章色：朱褐红（Seal，行动色，全站唯一的高饱和色）**

| 变量 | HEX | 用途 |
| --- | --- | --- |
| `--seal` | `#a8452c` | primary 按钮底、提交/确认、关键 CTA、当前项编号印 |
| `--seal-deep` | `#8a3620` | primary hover/active |
| `--seal-soft` | `#f6e4dc` | primary 淡底、错误提示淡底前色 |
| `--seal-rgb` | `168, 69, 44` | 供 rgba() 场景（focus ring、印章描边） |

> 与现状的关系：现状 `--paper-accent: #8b5e34` 一色承担"选中+行动"两种职责，导致行动按钮不够醒目。规范将其拆开：**赭褐管"知识/选中"，朱砂管"行动/提交"**。西游主题只需把 `--seal` 换成它的朱砂 `#b5382c`，其余规则全部复用。

**语义色（全部降饱和以贴合纸面，禁止使用 emerald/sky 等高饱和现代色）**

| 变量 | HEX | 用途 |
| --- | --- | --- |
| `--ok` | `#5f7a2e` | 答对、完成、通过 |
| `--ok-soft` | `#eef2dd` | 答对淡底 |
| `--warn` | `#b07a1d` | 警告、待审、进行中 |
| `--warn-soft` | `#f8eed8` | 警告淡底 |
| `--danger` | `#a32d2d` | 答错、错误、删除（沿用现状值） |
| `--danger-soft` | `#f7e5e2` | 错误淡底 |
| `--info` | `#4f6d8c` | 提示、AI 助学、说明性标签 |
| `--info-soft` | `#e8eef3` | 提示淡底 |

**Rgba 通道变量**（沿用现有 `--pp-*-rgb` 机制，补齐）：`--brand-rgb: 139,94,34`、`--ok-rgb: 95,122,46`、`--warn-rgb: 176,122,29`、`--danger-rgb: 163,45,45`、`--ink-rgb: 43,33,21`。

**对比度核验**：`--ink-900 #2b2115` on `--paper-200 #f7f2e8` ≈ 13.5:1；`--ink-700 #4a3928` ≈ 8.9:1；`--ink-400 #9a8565` ≈ 3.6:1（仅用于 ≥12px 辅助文字与占位符，不用于正文）；`#fffdf7` on `--seal #a8452c` ≈ 5.1:1（AA 通过）。

#### 西游主题差异（theme-journey 只改这组变量，其余规则全部继承）

```css
body[data-theme='journey'] {
  --paper-50: #fffaf0;  --paper-100: #fdf4e3;  --paper-200: #f7f1e1;
  --paper-300: #f0e2c6; --paper-400: #e2d3b4;  --paper-500: #d9c297;
  --ink-900: #2e2418;   --ink-700: #55432c;    --ink-500: #7a6440;
  --ink-400: #8a6f4a;   --ink-300: #bfa77e;
  --brand: #a5752e;     --brand-soft: #f6ecd2; --brand-deep: #7a4a2a;
  --seal: #b5382c;      --seal-deep: #962a20;  --seal-soft: #f8e8e2;
  --ok: #8a9435;        --warn: #c9a227;       /* 泥金升格为语义警示，正好呼应"金线" */
}
```

### 2.2 字体与字号阶梯

字体栈沿用现状（不引入 webfont，避免加载成本）：

```css
--font-sans: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", "Hiragino Sans GB", "Noto Sans SC", sans-serif; /* UI/正文 */
--font-serif: Georgia, "Songti SC", "STSong", "SimSun", serif; /* 展示层：页面主标题、大数字、印章文字、题号 */
```

分工铁律：**衬线只出现在"看的"位置（标题、大数字、徽记），无衬线出现在"用的"位置（按钮、表单、选项、正文说明）**。现状部分按钮用了衬线（`.th-btn`、`.qt-btn-ghost`），应收敛为无衬线，衬线留给主标题与 KPI 数字。

| 层级 | 字号/行高 | 字重 | 字体 | 用途 |
| --- | --- | --- | --- | --- |
| display | 22px / 1.35 | 700 | serif | 门户主标题、页面级大标题 |
| h1 | 17px / 1.4 | 700 | sans | 各页顶栏标题（现状 17~19px 收敛到 17） |
| h2 | 14.5px / 1.45 | 700 | sans | 卡片标题、区块标题 |
| h3 | 13px / 1.5 | 600 | sans | 小节标题、表单分组标题 |
| body | 13.5px / 1.7 | 400 | sans | 正文、题干、选项 |
| small | 12px / 1.6 | 400 | sans | 辅助说明、meta、副标题 |
| tiny | 11px / 1.5 | 400 | sans | 徽章、时间戳、水印角注（下限，不再更小） |
| numeral | 18~24px / 1 | 700 | serif + `font-variant-numeric: tabular-nums` | KPI、分数、进度数字 |

附加规则：
- 中文标题 `letter-spacing: 0.5px`，徽章/按钮内 `0.5~1.2px`，正文不加。
- 题干保持现状 15px/1.72（这是全站阅读密度最高的文字，允许成为唯一例外）。
- 禁止 `font-weight: 750/800/650` 这类可变字重写法（Windows 渲染不稳定），只用 400/600/700。

### 2.3 间距系统

4px 基数：`--sp-1: 4px; --sp-2: 8px; --sp-3: 12px; --sp-4: 16px; --sp-5: 20px; --sp-6: 24px; --sp-8: 32px; --sp-12: 48px;`

用法约定：
- 卡片内边距 `--sp-4`（16px），卡片间距 `--sp-4`，区块间距 `--sp-6`（现状教师端 26px 页边距收敛为 `--sp-6`）。
- 相关元素间 `--sp-2`，表单 label 与输入框间 `--sp-2`，表单字段间 `--sp-4`。
- 现状大量 `margin: 3px 0`、`padding: 9px 4px` 这类奇数值，落地时就近取整到阶梯值，不要求一次清完。

### 2.4 圆角阶梯

书页气质 = 小圆角。阶梯收敛为 5 档：

| 变量 | 值 | 用途 |
| --- | --- | --- |
| `--r-seal` | 2px | 印章徽记、题号印、图谱节点 |
| `--r-sm` | 4px | 按钮、输入框、标签 |
| `--r-md` | 6px | 卡片、面板（现状 3px 卡片升到 6，视觉稍"松"） |
| `--r-lg` | 10px | 模态框、浮层 |
| `--r-pill` | 999px | 圆点、进度条轨道、状态胶囊 |

> 注意：现状 PackPlayView/CapabilityView 基础 scoped 样式里是 10~18px 大圆角（玻璃拟态遗风），主题层已有 `border-radius` 覆盖，落地时统一压到上表值。

### 2.5 阴影阶梯（海拔系统——解决"平"的核心）

纸面上的阴影必须**暖色、低透明度、短扩散**，禁止冷灰 `rgba(0,0,0,x)`：

```css
--shadow-1: 0 1px 2px rgba(61, 47, 34, 0.07);                 /* 静置卡片、节点 */
--shadow-2: 0 2px 8px rgba(61, 47, 34, 0.10);                 /* hover 卡片、粘性顶栏 */
--shadow-3: 0 6px 20px rgba(61, 47, 34, 0.14);                /* 下拉、浮出面板 */
--shadow-modal: 0 20px 50px rgba(61, 47, 34, 0.22);           /* 模态框（沿用现状） */
--ring-focus: 0 0 0 2px rgba(var(--brand-rgb), 0.16);          /* 焦点环 */
--ring-seal: 0 0 0 2px rgba(var(--seal-rgb), 0.28);            /* primary hover 焦点环 */
```

使用规则：
- 静置卡片用 `--shadow-1` + 双界栏（现状 inset 描线是签名特征，保留）；hover 升到 `--shadow-2` 且 `translateY(-1px)`。
- 主题层现状大量 `box-shadow: none !important` 是为了压掉旧玻璃拟态发光，落地时应改为"负值清除 + 赋 --shadow-1"，而不是一律抹平。
- 顶栏不做阴影，用 1px 界栏 + 可选的 3px 书口双线（journey 已有 `0 3px 0 -2px` 手法，book 主题建议也启用，作为全站签名）。

### 2.6 动效时长与缓动

```css
--dur-1: 120ms;   /* hover、按下等即时反馈 */
--dur-2: 180ms;   /* 展开、淡入、边框/底色过渡（现状 0.18s 统一到这里） */
--dur-3: 300ms;   /* 模态框、抽屉 */
--dur-4: 600ms;   /* 进度条增长、数字滚动（沿用现状 0.6s） */
--ease-out: cubic-bezier(0.22, 1, 0.36, 1);   /* 进入 */
--ease-std: ease;                              /* 常规过渡 */
```

书页主题的动效纪律：**位移克制（hover 位移 ≤2px 或为 0）、不发光、不弹跳、不旋转**。现状主题层到处 `transform: none !important` 是对的，保留；动画只落在 `background / border-color / box-shadow / opacity` 四个属性上。

---

## 3. 关键组件视觉规则

> 落地方式：在 theme 层用「选择器组 + 变量」写一次，各页既有 class（`.pp-btn/.st-btn/.lv-btn/.rv-btn/.db-btn/.th-btn/.cp-btn/.cap-btn`）全部并列进选择器组，见 §5。

### 3.1 卡片

- 底 `--paper-50`，边 1px `--paper-400`，圆角 `--r-md`，阴影 `--shadow-1`。
- 签名双界栏保留：`box-shadow: inset 0 0 0 4px var(--paper-50), inset 0 0 0 5px var(--paper-line-soft), var(--shadow-1)`。
- hover（可点卡片）：`--shadow-2` + `border-color: var(--paper-500)` + `translateY(-1px)`；**不可点卡片禁止 hover 效果**。
- 卡头（有标题区的卡片）：底 `--brand-soft`、下边 1px `--paper-400`、padding `--sp-3 --sp-4`，标题 h2。

### 3.2 按钮

| 变体 | 视觉 | hover | active | disabled |
| --- | --- | --- | --- | --- |
| primary | 底 `--seal`、字 `#fffdf7`、边 `--seal`、`--r-sm`、字重 600、`letter-spacing: 0.5px` | 底 `--seal-deep` | 底 `--seal-deep` + `inset 0 1px 2px rgba(var(--seal-rgb),0.35)`（盖章下压感） | 底 `--paper-300`、边 `--paper-400`、字 `--ink-400` |
| secondary | 底 `--paper-100`、边 `--paper-400`、字 `--ink-700` | 边 `--brand`、字 `--ink-900`、底 `--paper-100` | 底 `--brand-soft` | 同上 |
| ghost | 透明底、边 `--paper-400`、字 `--ink-500` | 底 `--brand-soft`、边 `--brand`、字 `--brand-deep` | 同 hover | 字 `--ink-300`、边 `--paper-300` |
| danger | 底 `--danger-soft`、边 `--danger`、字 `--danger` | 底 `--danger`、字 `#fffdf7` | — | 透明度 0.5 |

通用：高度 32px（紧凑场景 28px）、padding `6px 14px`、全站按钮**统一无衬线字体**（现状教师端按钮用衬线，收敛掉）；hover 位移统一 `translateY(-1px)` 或 0，禁 `translateX/ scale`。

### 3.3 输入框

- 底 `--paper-50`、边 1px `--paper-400`、圆角 `--r-sm`、padding `7px 10px`、字 13px sans、`color: var(--ink-900)`。
- hover：边 `--paper-500`。
- focus：边 `--brand` + `box-shadow: var(--ring-focus)`（现状只有 border 变色，补焦点环，这是"质感"最廉价的来源）。
- placeholder：`--ink-400`。
- textarea 行高 1.7。错误态：边 `--danger` + `--ring-focus` 换 `rgba(var(--danger-rgb),0.18)`，下方 tiny 字 `--danger`。

### 3.4 标签 / 徽章

- 形状：`--r-seal`（2px，书页签名，**不用胶囊**——胶囊是现状 `.pp-badge` 等的玻璃拟态遗留）、边 1px `--paper-400`、底 `--paper-100`、字 tiny、`letter-spacing: 0.5px`、字色 `--ink-500`。
- 语义徽章：淡底 + 同色系边（`--ok-soft`/`--warn-soft`/`--danger-soft`/`--info-soft` + 对应描线色 40% 透明），字色用语义深色。
- 印章徽记（题号、L1 序号、top1~3 名次）：底 `--seal`、字 `#fffdf7`、`--r-seal`、衬线字体、`letter-spacing: 1px`。

### 3.5 进度条

- 高 6px（紧凑 4px）、圆角 `--r-pill`、轨道 `--paper-300`、无内阴影。
- 填充：`linear-gradient(90deg, var(--paper-500), var(--brand))`（现状已是沙→赭渐变，保留但起点改 `--paper-500`）；完成态可整条 `--ok`。
- 动效 `width var(--dur-4) var(--ease-out)`。
- 配套数字用 numeral 层（衬线 tabular-nums），如 `12 / 18`。

### 3.6 模态框

- 遮罩：`rgba(43,33,21,0.4)` + `backdrop-filter: blur(3px)`（沿用）。
- 本体：`--paper-50`、边 `--paper-400`、圆角 `--r-lg`、`--shadow-modal`、宽 `min(460px, 94vw)`。
- 头部：padding `--sp-3 --sp-4`、下边 1px 界栏、标题 h2；底部操作区右对齐，按钮顺序"次要左、主要右"。
- 入场：`opacity 0→1 + translateY(6px)→0`，`--dur-3 var(--ease-out)`。

### 3.7 导航头（各页顶栏）

- 底 `--paper-50`（或透明压在纸底上，二选一，全站统一为 `--paper-50`），下边 **双界栏**：`border-bottom: 1px solid var(--paper-400); box-shadow: 0 3px 0 -2px var(--paper-500), 0 4px 0 -3px var(--paper-400)`（journey 已实现，提升为全站签名）。
- 高 56px、padding `0 --sp-6`；主标题 h1 sans、副标题 small `--ink-400`。
- 页面切换链接/标签：当前项 2px `--brand` 下划线（书签式，不是胶囊底）。

### 3.8 空状态

- 结构不变（icon + 文案 + 行动按钮），视觉上：图标 34px `--ink-300`（现状 ◈ 保留，外包一圈 1px `--paper-400` 的 `--r-seal` 小方框，做成"空白藏书章"）；文案 small `--ink-500`；下方 primary 或 ghost 按钮。
- 容器上下 padding `--sp-12`，禁止撑出滚动条。

---

## 4. 逐页视觉要点

### 4.1 PortalView（登录门户）
1. 背景层把 `bg-glow` 光斑换成极淡纸纹：保留 `bg-grid` 但线色压到 `rgba(var(--ink-rgb), 0.04)`，光斑透明度降到 0.25 以下——门户是书页世界的"封面"，要静。
2. 两侧面板做成**封面纸板**：`--paper-50` 底 + 双界栏 + `--shadow-1`；`side-accent-bar`（书脊）学生端 `--brand`、教师端 `--seal`，形成左右气质区分。
3. `side-watermark`（01/02）改衬线 96px `--ink-300` 透明度 0.35，作为封面印花。
4. `side-en`（STUDENT CONSOLE）改 tiny + `letter-spacing: 2px` + `--ink-400`，做铅字小标。
5. 登录表单区对齐 §3.3 输入框规范；"进入课程 →" primary 按钮是全站第一枚印章，务必用 `--seal` 实底。

### 4.2 CoursePickerView（选课中心）
1. 课程卡：§3.1 规范 + hover 升起；卡内"难度/进度"条改 §3.5 进度条规范。
2. 卡片分类标签（竞赛/证书/科研/岗位）改语义徽章形制（2px 圆角），去掉彩色胶囊。
3. 区块标题（`cp-block-head`）加衬线 + 左侧 3px `--brand` 竖线，建立"章"的节奏。
4. "开始闯关"类 CTA 统一 primary 印章钮；"查看详情"用 ghost。
5. 空结果状态套 §3.8。

### 4.3 PackPlayView（闯关答题，核心页）
1. HUD 芯片（`pp-chip-stat`）：底 `--paper-100`、边 `--paper-400`、数字用 numeral 衬线，"通关 3/5"这种数字是页面情绪来源，让它像铅字。
2. 阶段页签保持书签式（2px 下划线），当前页签的 `pp-stage-dot` 换成小方印 `--seal`。
3. 题卡保留双界栏；题型徽章/分值改 2px 徽章形制；选项行虚线下划线保留（这是全站最有个性的细节），但 hover 底色改 `rgba(var(--brand-rgb), 0.05)`。
4. 对/错反馈：`ok` 行底 `--ok-soft` + 左缘 3px `--ok`；`bad` 行底 `--danger-soft` + 左缘 3px `--danger`——反馈要"批改红笔"的力度，现状只是淡底不够。
5. 提交按钮 = 印章 primary（`--seal` 实底 + 衬线字 + 1.4px 字距，active 时 inset 下压），禁用态 `--paper-300` 底。
6. 清理残留字面量：scoped 里仍存的 `rgba(16,185,129)` 系（如 `.pp-node` 渐变、`.pp-task:hover` 的薄荷色）替换为 `rgba(var(--pp-green-rgb), x)` 通道变量，让主题层不必再逐条 `!important`。

### 4.4 CapabilityView（我的能力）
1. 雷达图：shape 填充 `rgba(var(--brand-rgb), 0.16)`、描边 `--brand` 2px；网格线 `rgba(var(--ink-rgb), 0.08)`；顶点小方点 `--seal`（呼应印章）。
2. 闯关阶梯（`cap-stair`）：台阶底改 `--paper-100→--brand-soft` 渐变，已完成台阶的勋章用 §3.4 印章徽记，当前台阶加 `--ring-seal` 外环。
3. 维度进度行：名称 sans、分数 numeral 衬线，进度条走 §3.5。
4. 知识图谱节点：纸卡化（`--paper-50` 底 + `--r-seal` + 1px 界线），mastered 节点边 `--ok`、learning 边 `--brand`、blocked 保持金色虚线。
5. 顶部 KPI 数字统一 numeral 衬线，标签 tiny 大写间距。

### 4.5 LeaderboardView（排行榜）
1. 前三名：名次徽记用印章制——1 名 `--seal`、2/3 名 `--brand`/`--paper-500`，衬线数字。
2. 行分隔改虚线（`1px dotted --paper-400`），"我"的行：`--brand-soft` 底 + 左缘 3px `--brand`。
3. 分数列 numeral 衬线 tabular-nums，防止跳动。
4. 头部说明区加双界栏顶栏（§3.7），让榜单像"金榜"页。
5. 空榜状态套 §3.8。

### 4.6 TeacherHome（我的课程）
1. 课程卡 hover 从 `translateY(-2px)` 调为 §3.1 标准（-1px + `--shadow-2` + 边加深）；`th-card-go` 箭头 hover 时右移 2px（用 padding 过渡而非 transform，保持纸面克制）。
2. 卡片 meta 行的上下点线保留；关卡/任务/学生数改 numeral 衬线。
3. 新建课程模态框套 §3.6；radio 选中态改 `--brand-soft` 底 + 2px `--brand` 边（现状已接近，统一变量）。
4. 搜索框 focus 补 `--ring-focus`。
5. 空状态："还没有课程"的 ◈ 换 §3.8 藏书章形制。

### 4.7 StudioView（课程工作台，图谱）
1. 画布点阵网格保留（`radial-gradient` 22px），点色统一 `--paper-400`。
2. 节点：`--paper-50` 底、1px `--paper-400`、`--r-seal`、`--shadow-1`；选中节点 `--ring-seal` + 边 `--seal`；能力节点（cap）左缘 3px `--seal`（journey 已有此手法，book 主题对齐）。
3. 连线一级 `--paper-500`、二级 `--paper-400`，hover 相关节点时邻边加深为 `--brand`。
4. 顶部工具栏按钮组套 §3.2；主操作"保存/生成"为 primary 印章钮。
5. 页头双界栏（§3.7）。

### 4.8 LevelStudio（关卡编排，左右双栏）
1. 左栏关卡 chip：未选中 ghost 形制，选中 `--brand-soft` 底 + 边 `--brand`；已发布/草稿用语义徽章（`--ok`/`--warn`）。
2. 右栏任务行选中态：`--brand-soft` 底 + 左缘 3px `--brand`（对齐 journey 的 `inset 3px 0 0` 手法）。
3. 题型按钮（`lv-type-btn`）改 ghost 统一；主流程按钮（上一步/下一步/保存）明确 secondary/primary 层级。
4. 表单区（题目编辑）字段间距 `--sp-4`，label h3；输入框套 §3.3。
5. 预览报告卡（`lv-report-row`）套卡片规范，分隔线改虚线。

### 4.9 StatsStudio（学情看板）
1. KPI 卡：数字 numeral 衬线 22px、标签 tiny，底 `--paper-50` + 双界栏；关键指标（平均分）数字可用 `--seal`。
2. 雷达图班级/学生双色：班级 `--brand`、学生 `--seal`，图例同步；网格线压到 0.08 透明度墨色。
3. 正确率条形图：`>=80%` 用 `--ok`、`60~80%` 用 `--brand`、`<60%` 用 `--danger`，阈值色就是语义色，不再另造。
4. 排行列表前三名套 §4.5 印章制。
5. "AI 分析 5C"按钮是本页唯一 primary，其余工具按钮全部 secondary/ghost，避免按钮海。

### 4.10 ReviewStudio（审核中心）
1. 待审卡头部 `--warn-soft` 底（对应"待审"语义）+ 下界栏；通过后卡头变 `--ok-soft`。
2. "通过"按钮 `--ok` 系（语义色按钮：底 `--ok-soft` 边 `--ok` 字 `--ok`，hover 反白）；"驳回"按钮 danger 系——审核页是唯一允许语义色实底 hover 的页面。
3. 题干/解析引用区：`--paper-300` 底 + 左缘 3px `--paper-500`，字 body sans。
4. 空队列状态："全部审核完毕"用 §3.8 + 一枚 `--ok` 色藏书章，给完成感。
5. 页头加待审数徽章（2px 徽章形制，`--warn` 系）。

---

## 5. 与现有主题系统的衔接方式

### 5.1 架构判断

现有机制是对的：`document.body.dataset.theme` + 主题 css 用双类选择器（0,3,0）压过 scoped（0,2,0）。问题在于**主题层在"逐元素救火"**——每个页面类名抄一遍、每条规则 `!important`。本次重设计保持机制不变，但把主题层升级为**"变量层 + 组件规则层"两段式**：

```
第 1 段（变量层）：token 全集（§2）挂在 .theme-book.theme-book / body[data-theme='book'] 上
第 2 段（组件规则层）：按 §3 写一次组件规则，选择器组罗列各页既有 class
第 3 段（journey）：只覆写变量层（§2.1 的差异组），不新增选择器规则
```

### 5.2 theme-book.css 的具体改法

1. **头部变量区扩容**：在 `.pack-play.theme-book.theme-book` 与 `body[data-theme='book']` 两个挂载点写入 §2 全部 token（现在只有 9 个 `--paper-*`，扩到 ~35 个）。`--paper-*`/`--paper-ink-*` 旧名保留为别名指向新 token，避免存量引用断掉：
   ```css
   --paper-accent: var(--brand);
   --paper-line: var(--paper-400);
   ```
2. **补教师端同源**：`theme-studio-book.css` 的 `.theme-book.theme-book` 挂同一组 token（当前两文件各抄一份，收敛为同一段变量块，允许两个文件各自声明但值必须一致）。
3. **组件规则下沉清单**（这些目前散在各 view 或主题层各处，统一进主题层组件段）：
   - 按钮四态：`.pp-btn, .pp-submit, .pp-pager-btn, .st-btn, .lv-btn, .rv-btn, .db-btn, .th-btn, .cp-btn, .cap-btn, .qt-btn` 及其 `.on/.primary/:hover/:disabled` 变体。
   - 输入框三态：`input/textarea/select` 与 `.st-input, .lv-input, .rv-input, .th-input, .th-search, .cp-search` 等——focus 焦点环只在这里写一次。
   - 徽章/印章、进度条、模态框/遮罩（`.th-mask/.lv-mask/.st-mask` 等）、滚动条、空状态。
4. **语义色通道变量补齐**：把 `--pp-green-rgb/--pp-gold-rgb/--pp-red-rgb` 扩为 `--brand-rgb/--ok-rgb/--warn-rgb/--danger-rgb/--ink-rgb`，journey 同步覆写。PackPlayView/CapabilityView scoped 里剩余的字面量 rgba 逐个替换为通道变量（这是唯一需要动 view 文件的部分，属样式微调，不碰逻辑）。
5. **`!important` 纪律**：新增组件规则尽量不加 `!important`（变量层先到位后，scoped 引用变量的元素自动生效）；仅在与旧字面量对抗时保留。目标是新增代码 `!important` 数量不增，存量逐步消化。

### 5.3 theme-journey.css 的改法

1. §2.1 差异变量组替换 book 主题的对应值——**journey 的规则数可以净减少**（现在 400 行逐元素覆写，多数只是换色，变量化后可删）。
2. 保留 journey 独有的"签名件"：书口双线顶栏、泥金连线、朱砂任务印、三档学情（赭石/泥金/朱砂）——这些是主题个性，不是噪音。
3. `--warn: #c9a227`（泥金升格为警示色）后，`.m-watch`、`fs-line.lit`、金线等自动归入语义通道。

### 5.4 view 内允许的微调范围（不碰结构/逻辑）

- class 名不动、DOM 不动、事件不动。
- 允许：替换字面量颜色为变量、把 scoped 中已被主题层接管的冗余规则删除或注释、字号/圆角/间距就近对齐 token。
- App.vue loading 屏的 `#FFFFFF/#0891b2` 建议改为 `--paper-200`/`--brand`（挂 body[data-theme] 前用兜底值）。
- 优先级排序（性价比从高到低）：① 阴影阶+焦点环（全局质感立现）→ ② 印章色拆分（行动力）→ ③ 徽章/圆角统一（去乱）→ ④ 字号阶梯与 numeral（去糊）→ ⑤ 逐页微调。

---

## 6. 明确避免（负面清单）

1. 禁止冷灰阴影 `rgba(0,0,0,x)`、禁止 glow（`0 0 20px` 类发光）——书页不发光。
2. 禁止胶囊圆角用于标签/徽章（999px 只给圆点/进度条）。
3. 禁止引入第四种强调色；`--seal` 每屏最多 2~3 处（primary 按钮 + 当前项印 + 关键数字）。
4. 禁止可变字重 650/750/800；禁止衬线用于按钮/表单文字。
5. 禁止 hover 位移超过 2px、禁止 scale 弹跳动画。
6. 禁止新增 `#hex` 字面量到 view 文件——一律走变量。
