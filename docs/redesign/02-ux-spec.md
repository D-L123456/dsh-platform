# 体验重设计规范 · 02 逐页体验与布局改造（openGauss/DSH 闯关学习平台）

> 上游文档：`01-visual-direction.md`（下称「视觉规范」）。本规范所有 token（`--paper-* / --ink-* / --brand* / --seal* / --ok* / --warn* / --danger* / --info* / --sp-* / --r-* / --shadow-* / --ring-* / --dur-*`）均以视觉规范 §2 为准，本文不重复定义取值。
> 硬约束：**只动样式与展示层**。不改 DOM 结构、class 名、事件、数据流、路由。所有改造项写成「对既有选择器应用哪些新规则 / 换成哪些 token」。
> 落地顺序遵循视觉规范 §5.4：① 阴影阶+焦点环 → ② 印章色拆分 → ③ 徽章/圆角统一 → ④ 字号阶梯与 numeral → ⑤ 逐页微调。

---

## 一、全局体验规则（P0，写进主题层一次生效）

### 1.1 页面头部（导航头）规范

全站页面头分两种形制，统一规则如下（对应视觉规范 §3.7）：

| 形制 | 页面 | 现状选择器 | 统一规则 |
| --- | --- | --- | --- |
| A. 全屏应用头 | PackPlay（`.pp-head`） | 白色半透明 + blur | 底改 `--paper-50`、去 `backdrop-filter`、高 56px（`padding: 0 var(--sp-6)`，去掉 12px 上下内边距）、下边双界栏 `border-bottom: 1px solid var(--paper-400); box-shadow: 0 3px 0 -2px var(--paper-500), 0 4px 0 -3px var(--paper-400)` |
| B. 工作台头 | TeacherHome（`.th-head`）/ Studio（`.st-head`）/ Level（`.lv-head`）/ Stats（`.db-head`）/ Review（`.rv-head`）/ CoursePicker（`.cp-head`）/ Leaderboard（`.topbar`）/ Capability（`.cap-head`） | 各自为政（白底或透明、8~26px 内边距） | 同上：`--paper-50` 底 + 双界栏 + 高 56px；标题统一 h1 17px/700 sans（`.pp-title/.cp-title/.th-title/.st-course/.lv-course/.db-course/.rv-course/.topbar-title/.cap-title h1` 逐一收敛），副标题 small 12px `--ink-400` |
| C. 门户封面头 | Portal（`.portal-head`） | 极光渐变风 | 例外：按 §4.1 门户规范处理，不套 56px 顶栏 |

页面头内按钮统一进 §3.2 按钮选择器组；`st-lv-db-rv` 四页头部右侧「主操作」（保存/放行/AI 分析）必须是唯一 primary 印章钮。

### 1.2 容器宽度与留白

- 学生阅读类页（Leaderboard、CoursePicker）：内容区 `max-width: 1200px; margin: 0 auto`，页边距 `padding: var(--sp-6)`（现状 Leaderboard 24px、CP `26px clamp(...)` 收敛到此）。
- 教师工作台：`th-body` 保留 `max-width: 1320px`，页边距 `26px` → `var(--sp-6)`（24px）。
- 全屏应用（PackPlay / Studio / Level / Stats / Review）：不设 max-width，双栏/网格内边距统一 `var(--sp-4) var(--sp-6)`。
- 区块间距统一 `--sp-6`，卡片间距 `--sp-4`，卡片内边距 `--sp-4`。现状奇数值（3px/9px/15px/18px/22px/26px）就近取整，不要求一次清完。

### 1.3 卡片栅格与间距节奏

- 所有卡片容器（`.cp-card/.th-card/.db-card/.rv-card/.pp-glass/.cap-card/.lv-q/.lv-match-card/.pp-match-card`）统一：底 `--paper-50`、边 1px `--paper-400`、圆角 `--r-md`(6px)、`--shadow-1`，可点卡片 hover `--shadow-2 + border-color: --paper-500 + translateY(-1px)`，**不可点卡片禁止 hover**。
- 签名双界栏（inset 4px/5px 描线）保留在 `.th-card`（已有）并补到 `.pp-glass`、`.cap-card`、`.db-card`。
- 栅格：`cp-grid` 列宽 `minmax(340px,1fr)` 保留；`th-grid` `minmax(310px,1fr)` 保留；`db-grid` 三列保留。间距全部 `gap: var(--sp-4)`（现状 16~20px 已接近，收敛为 16）。

### 1.4 响应式断点行为（全站约定）

| 断点 | 行为 |
| --- | --- |
| ≥1280px | 标准布局，全部照规范 |
| 1080~1279px | `pp-body` 维持双栏但左栏收窄至 300px（改 `grid-template-columns: 300px minmax(0,1fr)`）；`db-grid` 降为 2 列（`.db-card-wide` 改 `span 2` 不变） |
| ≤1080px | PackPlay 现有断点保留（单栏、整页滚动）；`st-main` 右侧编辑栏改随页流式（`grid-template-columns: 1fr`，编辑区移到画布下方）；`db-grid` 单列 |
| ≤768px | 顶栏按钮组允许换行（`flex-wrap: wrap` 已有，补 `row-gap: var(--sp-2)`）；`cp-grid`、`th-grid` 单列；Leaderboard `table-wrap` 横向滚动保留（首列 sticky 已有） |
| ≤480px | 页面头改为两行（标题行 + 操作行）；KPI 组 `flex-wrap: wrap` |

触控差异：≤768px 时按钮最小命中区 36px（`.pp-btn-ghost/.cp-btn/.th-btn` 等在媒体查询里补 `min-height: 36px`）。

### 1.5 加载 / 空 / 错误状态（全站统一形制）

现状各页状态样式各自为政（`.cp-state/.cp-error/.pp-loading/.pp-error/.th-state/.st-state/.lv-state/.db-state/.rv-state/.cap-loading/.cap-error`、空态 `.cp-state/.th-empty/.rv-empty/.pp-empty/.lv-empty/.lv-q-empty/.db-empty`）。统一规则写进主题层：

- **加载态**：底 `--paper-100`、边 1px `--paper-400`、圆角 `--r-md`、`padding: var(--sp-12) var(--sp-4)`、文字 small `--ink-500` 居中。可在文字前加一枚 2px `--r-seal` 小方印（`--paper-500` 底）作纸面「排字中」记号，不加 spinner 动画（书页纪律）。
- **错误态**：底 `--danger-soft`、边 1px `--danger`、文字 `--danger`、内含重试按钮用 secondary 形制；圆角 `--r-md`。
- **空状态**：图标行外包 1px `--paper-400` 的 `--r-seal` 小方框（34px、`--ink-300`），文案 small `--ink-500`，容器 `padding: var(--sp-12) var(--sp-4)`，下方行动按钮 primary 或 ghost（视觉规范 §3.8）。ReviewStudio 空队列印章用 `--ok` 色。
- 各页 scoped 里旧的彩色错误框（`#dc2626/#b91c1c/#c2410c` 字面量）由主题层规则覆盖，scoped 侧注释或删除即可。

### 1.6 焦点与键盘可达性

- **焦点环**：主题层一次性写 `input:focus-visible, textarea:focus-visible, select:focus-visible, button:focus-visible, a:focus-visible { box-shadow: var(--ring-focus); outline: none; border-color: var(--brand); }`（primary 按钮 focus 用 `--ring-seal`）。现状多数输入框只有 border 变色，这是全局质感最廉价的补强。
- 键盘可达：本规范不改 DOM，Tab 顺序已由 DOM 决定，基本健康。需补的点：
  - `.pp-task`（闯关路径节点按钮）、`.c5-card`、`.cmap-node`、`.st-node` 是 div/button 混合，凡 button 已有焦点；`.st-node` 是 div——不改结构，仅在主题层给 `.st-node:focus-visible` 补 `--ring-seal`（div 加 `tabindex` 属逻辑改动，不做，P2 备忘）。
  - 模态框（`.cp-mask/.th-mask/.lv-mask/.pp-guide`）：主题层统一入场动画 `opacity+translateY(6px)→0`、`--dur-3 var(--ease-out)`；焦点圈定不做（需 JS，超出样式范围），但关闭按钮 `.cp-x/.lv-modal-head button` 保证 ≥32px 命中区。
- **动效纪律**：全站 hover 位移 ≤2px 或 0，动画只落 `background/border-color/box-shadow/opacity`；PackPlay 现有 `prefers-reduced-motion` 块保留并提升为主题层规则（`@media (prefers-reduced-motion: reduce)` 关闭 `.pp-aurora/.pp-confetti/.logo-pulse` 等装饰动画）。

### 1.7 字号阶梯落地（对齐视觉规范 §2.2）

主题层对以下现状字号做映射（不改 scoped，用组件规则覆盖或引导 scoped 修改时对齐）：

- 页面主标题 28~32px（`.cp-title/.side-title/.pp-task-title`）→ display 22px serif（Portal 的 `.side-title` 可保留 28px 作为封面例外）或 h1 17px，按 §4 逐页标注。
- 卡片标题 18~20px（`.cp-card-head h3/.pp-task-title/.rv-course`）→ h2 14.5px/700。
- `font-weight: 650/750/800/620` 全站禁用 → 600/700（`.pp-title/.pp-chip-stat b/.pp-task-title/.rank-badge/.pp-metric b` 等逐处替换）。
- 数字（KPI、分数、进度数字）→ `font-family: var(--font-serif); font-variant-numeric: tabular-nums;`，18~24px。
- 按钮统一无衬线：`.th-btn/.th-input/.th-search/.th-radio` 现在用 `var(--serif)`，改 sans。

---

## 二、逐页改造清单

> 每项格式：**选择器 → 改什么（token）**。标 ★ 的是该页必做（P1），其余可随全局规则自动生效。

### 2.1 PortalView（登录门户）—— 7 项

1. `.portal-root`：根变量 `--c-bg/--c-primary/--c-secondary/--c-accent/--c-text/--c-text-dim/--c-border` ★ 全部重定义为 token 别名：`--c-bg: var(--paper-200)`、`--c-primary: var(--seal)`、`--c-secondary: var(--brand)`、`--c-accent: var(--warn)`、`--c-text: var(--ink-900)`、`--c-text-dim: var(--ink-400)`、`--c-border: var(--paper-400)`；`font-family` 去掉 "Inter/Geist Sans" 改 `var(--font-sans)`。这一步能让全页 80% 的字面量自动归位。
2. `.bg-glow-l/r/c` ★：透明度降到 0.25 以下（0.10/0.07/0.05 已达标，保留），色相改墨色/赭色：`rgba(var(--ink-rgb),0.05)` / `rgba(var(--brand-rgb),0.06)` / `rgba(var(--seal-rgb),0.04)`；`.bg-grid-fine/.bg-grid-bold` 点色改 `rgba(var(--ink-rgb),0.04)`。`bg-line-top/bottom` 渐变改 `rgba(var(--brand-rgb),0.3)`。
3. `.portal-side` ★（封面纸板）：圆角 `22px → var(--r-lg)`；`box-shadow: var(--shadow-1) + inset 双界栏（inset 0 0 0 4px var(--paper-50), inset 0 0 0 5px var(--paper-400)）`；hover/active `translateY(-6px) → -1px`、阴影改 `--shadow-3`；边框 hover 色 `rgba(14,159,110,0.32) → var(--paper-500)`。
4. `.side-accent-bar`（书脊）★：学生端 `linear-gradient(90deg,#0E9F6E,#14B8A6)` → 实色 `var(--brand)`；教师端 → `var(--seal)`；高度 3px、hover 不再加高（去 `height 0.3s` 过渡）。
5. `.side-watermark` ★：`font-family` 改 `var(--font-serif)`、`font-size: 200px → 96px`、色 `#0E9F6E/#155E75` → `var(--ink-300)`、opacity 0.04→0.35；去掉 hover 位移。`.side-index` 改 tiny + `letter-spacing: 2px` + `--ink-400`。
6. `.side-en` ★：去 monospace 字体，改 tiny 11px + `letter-spacing: 2px` + `--ink-400`。`.side-title` 保留 28px 但去渐变文字（`background-clip: text` 删除）改实色 `--ink-900` + serif；`.portal-name` 去渐变 shimmer 改 `--ink-900` serif + `letter-spacing: 1px`，删除 `nameShimmer/logoPulse/logoOrbit/iconBreathe/sparkBlink` 装饰动画（书页不发光不旋转）。
7. `.side-feats li` ★：底 `rgba(244,251,248,.7)` → `--paper-100`、圆角 `11px → var(--r-sm)`、hover `translateX(4px)` 删除（改 `background: var(--paper-50)`）；`.feat-bar` 渐变改实色 `var(--brand)`/教师端 `var(--seal)`；`.feat-no` 改 serif。`.btn-primary` ★：渐变 → 实底 `var(--seal)`、字 `#fffdf7`、圆角 `--r-sm`、hover `--seal-deep` + `--ring-seal`、去 translateY(-2px)（active 用 `inset 0 1px 2px rgba(var(--seal-rgb),0.35)` 下压）。`.portal-chip` 圆角 `999px → var(--r-sm)`（登录态徽章不是胶囊）。`.status-dot` 呼吸光晕改 `--ok` 色。`.portal-logo-ring` 圆角 14px→`--r-md`、去 rotate hover。
8. （P2）`cardIn/headIn` 入场动画保留但时长改 `--dur-3`、缓动 `var(--ease-out)`。

### 2.2 CoursePickerView（选课中心）—— 8 项

1. `.cp-head` ★：套全局头部规范（形制 B）；`.cp-logo` 🧭 放进 1px `--paper-400` 的 `--r-seal` 方框（36px，像藏书章）；`.cp-title` 28px→display 22px serif；`.cp-sub` 13px→small 12px `--ink-400`。
2. `.cp-btn / .cp-btn-ghost` ★：圆角 `999px → var(--r-sm)`；`.cp-btn`（选课 CTA）是本页 primary：底 `rgba(16,185,129,.16)` → `var(--seal)`、字 `#fffdf7`、边 `var(--seal)`、hover `--seal-deep`；`.cp-btn-ghost` 套 ghost 形制（透明底/`--paper-400` 边/`--ink-500` 字/hover `--brand-soft`）。
3. `.cp-card` ★：圆角 14px→`--r-md`、底 `#fff`→`--paper-50`、边 `rgba(16,185,129,.18)`→`--paper-400`、阴影→`--shadow-1`；`.cp-card-mine:hover` `-2px → -1px` + `--shadow-2` + 边 `--paper-500`；`.cp-card-mine` 静置边可用 `--brand` 1px 表「已选」。内边距 20px→`var(--sp-4)`。
4. `.cp-tag`（已选）与 `.cp-stats span` ★：圆角 `999px → var(--r-seal)`（2px 徽章形制）、底 `--paper-100`、边 `--paper-400`、字 tiny + `letter-spacing: 0.5px` + `--ink-500`；`#059669` 字面量 → `var(--ok)`。
5. `.cp-prog-bar/.cp-prog-fill` ★：高 7px→6px、轨道 `rgba(16,185,129,.12)`→`var(--paper-300)`、填充→`linear-gradient(90deg, var(--paper-500), var(--brand))`；`.cp-prog-text` 数字部分建议 serif numeral（纯 CSS 无法拆字，整行改 12px `--ink-500` 即可，P2）。
6. `.cp-block-head h2` ★：20px/650 → h2 14.5px/700 sans + 左侧 3px `--brand` 竖线（`border-left: 3px solid var(--brand); padding-left: var(--sp-3)`，建立「章」节奏）。
7. 选课弹窗 `.cp-mask/.cp-modal` ★：遮罩 `rgba(17,24,39,.42)` → `rgba(var(--ink-rgb),0.4)`；本体圆角 14px→`--r-lg`、边 `--paper-400`、阴影 `--shadow-modal`；`.cp-mode.on` 底 `var(--brand-soft)` + 边 `var(--brand)`；`.cp-input` focus 补 `box-shadow: var(--ring-focus)`；`.cp-class-msg.bad` 底 `var(--danger-soft)` 边 `var(--danger)` 字 `var(--danger)`；`.cp-modal-foot` 顺序已是「次要左主要右」，符合规范。
8. `.cp-state/.cp-error`：套全局状态形制（§1.5）。

### 2.3 PackPlayView（闯关答题，核心页）—— 12 项

> 本页 scoped 最多残留玻璃拟态，主题层已有覆盖；本节是「清根」清单。★ 优先。

1. `.pack-play` 根变量区 ★：`--pp-cyan: var(--meta-cyan,#111827)` → 挂到 `var(--brand)`；`--pp-green` → `var(--ok)`；`--pp-gold` → `var(--warn)`；`--pp-line` → `var(--paper-400)`；`--pp-panel: rgba(255,255,255,.72)` → `var(--paper-50)`（去掉半透明拟态）；`--pp-shadow` → `var(--shadow-1)`；页面背景三个 `radial-gradient` 光斑 → 一个极淡 `rgba(var(--brand-rgb),0.05)` 或直接 `background: var(--paper-200)`。
2. `.pp-aurora span` ★：三个光斑 opacity 0.5→0.15、色改墨/赭通道变量；或最彻底：`display: none`（背景静下来）。保留 `prefers-reduced-motion` 覆盖。
3. `.pp-head` ★：套全局形制 A（`--paper-50` 实底、去 blur、双界栏、56px）；`.pp-logo` 圆角 14px→`--r-md`、去 glow `box-shadow: 0 0 24px`；`.pp-title` 18px/750 → h1 17px/700。
4. `.pp-chip-stat` ★：圆角 12px→`--r-sm`、底 `rgba(...green...)` → `--paper-100`、边 `--paper-400`；`b` 数字改 serif numeral 18px（"通关 3/5" 是页面情绪来源）、`750→700`；span 标签 tiny `--ink-500`。`.pp-ring` 去 glow、数字 serif；conic-gradient 起色 `var(--pp-cyan)` → `var(--brand)`、轨道 `rgba(var(--pp-green-rgb)...)` → `var(--paper-300)`（JS 拼的 ringStyle 引用了 `--pp-cyan`/`--pp-green-rgb` 变量，改 CSS 变量定义即可，不动 JS ★）。
5. `.pp-level-chip` ★：圆角 12px→`--r-sm`、`.on` 态底 `--brand-soft`、边 `--brand`、去渐变；`.all span` 色 `--pp-gold` → `--ok`。`.pp-task`：圆角 14px→`--r-sm`、hover 底 `rgba(236,253,245,.95)` → `rgba(var(--brand-rgb),0.05)`、去 `translateX(3px)`（纸面纪律）、`.active` 底 `--brand-soft` + 左缘 `inset 3px 0 0 var(--brand)`。`todo` 态 `filter: saturate/brightness` 保留。
6. `.pp-node`（任务圆点）★：圆角 `50%` → `--r-seal` 小方印（38px 方形、边 1px `--paper-400`、底 `--paper-50`、字 serif）；`done` 态去金色渐变 glow，改底 `--ok-soft` + 边 `--ok` + 字 `--ok`；`current` 态边 `--seal` + `box-shadow: var(--ring-seal)`，删除 `pp-breath` 呼吸动画（或降为纯 opacity 0.5↔1，无 scale）。
7. `.pp-stage-tab` ★：书签式改造——容器 `.pp-stages` 保留通栏，tab 改无底透明、当前项 `box-shadow: inset 0 -2px 0 var(--brand)`（已是 inset 下划线手法，色改 `--brand`）；`.pp-stage-dot` 圆形→`--r-seal` 方印，当前项底 `--seal` 字 `#fffdf7`，done 态底 `--ok-soft` 字 `--ok`；去 `.active` 渐变底。
8. `.pp-badge/.pp-task-id/.pp-now/.pp-done-tag/.pp-blocked-tag/.pp-prereq-chip/.pp-btn-sm/.pp-pager-btn/.pp-rr-tag` ★：全部胶囊 `999px` → `var(--r-seal)` 2px 徽章形制；语义色字面量（`rgba(52,211,153,*#34d399`、`#fca5a5`）→ `--ok/--ok-soft/--danger/--danger-soft/--warn/--warn-soft` 通道。
9. 对/错反馈 ★（StageRunner 内样式属组件层，此处只列页面级）：`.pp-result.ok` 底 `--ok-soft` + 左缘 `inset 3px 0 0 var(--ok)`；`.pp-result.warn` 底 `--warn-soft` + 左缘 `--warn`；`.pp-chip.bad` 字 `#fca5a5` → `var(--danger)`（浅底上灰红字不可读，顺手修）。
10. 弹窗三件套 `.pp-guide-card` ★：边 `2px rgba(green)` → 1px `--paper-400` + 双界栏 inset、圆角 18px→`--r-lg`、阴影 `--shadow-modal`；`.pp-guide-mask` 底 `rgba(9,30,24,.42)` → `rgba(var(--ink-rgb),0.4)`；`.pp-guide-go`（主 CTA）渐变 → 实底 `var(--seal)`、字 `#fffdf7`、衬线字 + `letter-spacing: 1.4px`、active 下压——这是页面提交印章；`.pp-guide-chip` → secondary 形制。`.pp-metric b` 数字 serif 18px、`hi` 态边 `--seal`。
11. `.pp-empty/.pp-empty-icon/.pp-empty-go` ★：套 §3.8 空状态（icon 包 `--r-seal` 方框）；`.pp-empty-go` 胶囊渐变 → primary 印章钮 `--r-sm`。
12. 清理字面量 ★：scoped 内 `rgba(16,185,129,*)/#0E9F6E/#14B8A6/#34d399/#FCD34D/#D97706/#0B3B2E/#6B7280(当绿用)/#0891b2` 全部替换为通道变量（`--brand-rgb/--ok-rgb/--warn-rgb/--danger-rgb/--ink-rgb` 及语义 token），让主题层不再逐条 `!important`。（`.pp-match-card` 的 `--m` 内联色来自数据，保留 `--m` 机制但 fallback `#0891b2` → `var(--brand)`。）
13. （P2）`.pp-confetti` 彩带保留（通关仪式感），色 span 用 `--seal/--brand/--warn` 三色轮换即可。

### 2.4 CapabilityView（我的能力）—— 8 项

1. `.cap-head` ★：套形制 B；`.cap-kpi b` ★ 改 serif numeral 22px + `tabular-nums`，`.cap-kpi span` tiny 大写 `letter-spacing: 1px` `--ink-500`；KPI 关键数字（能力均值）可 `--seal`。`.cap-back` → ghost 钮形制。
2. `.cap-card` ★：底 `--paper-50` + 双界栏 inset + `--r-md` + `--shadow-1`（scoped 现状若是玻璃拟态圆角 10~18px，统一压到 6）。
3. 雷达图 ★：`.cap-shape` fill `rgba(var(--brand-rgb),0.16)`、stroke `var(--brand)` 2px；`.cap-ring/.cap-axis` stroke `rgba(var(--ink-rgb),0.08)`；`.cap-radar-dot`（顶点）fill `var(--seal)`——印章呼应；`.cap-axis-label` 11px `--ink-500`。
4. 闯关阶梯 `.cap-stair/.cap-step` ★：台阶底 `--paper-100 → --brand-soft` 渐变（90deg）；`.cap-step.on`（当前关）加 `box-shadow: var(--ring-seal)`；`.cap-step-medal`（已完成勋章）改 §3.4 印章徽记：底 `--seal`、字 `#fffdf7`、`--r-seal`、衬线、`letter-spacing: 1px`；`.cap-step-stage` L 序号 serif。
5. `.cap-rank-row` ★：分隔改 `border-bottom: 1px dotted var(--paper-400)`；`.me` 行底 `--brand-soft` + 左缘 3px `--brand`；`.cap-rank-no` top1~3 印章制（1 名 `--seal`、2/3 名 `--brand`/`--paper-500`，衬线数字）；`.cap-rank-score` serif tabular。
6. `.cap-dim-row` ★：`.cap-dim-bar` 高 6px、轨道 `--paper-300`、填充 `linear-gradient(90deg,var(--paper-500),var(--brand))`；`.cap-dim-val` serif numeral；`.cap-dim-dot` 调色板改降饱和语义色轮换（`--brand/--seal/--info/--ok/--warn`）。
7. 5C 卡 `.c5-card/.c5-core` ★：`--c5` 数据色保留机制，fallback `#0891b2/#047857` → `var(--brand)`；`.on` 选中态边 `--brand` + 底 `--brand-soft`；`.c5-bar` 套进度条规范；`.c5-list li` 分隔虚线。
8. 全屏图谱弹窗 `.cap-gmodal-panel` ★：套模态规范（`--r-lg`/`--shadow-modal`/双界栏）；`.cmap-node/.cap-node` 纸卡化（`--paper-50` 底 + `--r-seal` + 1px 界线），mastered 边 `--ok`、learning 边 `--brand`、blocked 金色虚线保留（色 `var(--warn)`）；`.cap-chip` 筛选钮 → `--r-seal` 徽章形制。

### 2.5 LeaderboardView（排行榜）—— 8 项

> 本页 scoped 是最「素」的现代风（`#f8fafc` 冷灰底、青色系），主题层接管收益最大。

1. `.leaderboard-root` ★：底 `#f8fafc` → `var(--paper-200)`、去 Inter 字体栈、色 `#0f172a/#475569/#64748b` 系 → 墨阶。
2. `.topbar` ★：套形制 B 双界栏顶栏（让榜单像「金榜」页）；`.topbar-title` 20px → h1 17px serif（页面主标题允许 serif）+ `letter-spacing: 1px`；`.back-btn/.home-btn/.course-select` → secondary/ghost 钮形制（`--r-sm`、`--paper-50` 底、`--paper-400` 边）。
3. `.tabs button` ★：胶囊分段 → 书签式：透明底、无边、当前项 `box-shadow: inset 0 -2px 0 var(--brand)` + 字 `--ink-900` 700；非当前字 `--ink-500`。（如想保留分段感，至少圆角 9px→`--r-sm`、active 底 `--brand-soft`。）
4. `.table-wrap` ★：边 `--paper-400`、圆角 `--r-md`、阴影 `--shadow-1`、底 `--paper-50`；表头 `th` 底 `--paper-300`、字 `--ink-500` 600。
5. `.rank-badge` ★：top1~3 印章制——`.rank-badge.top` 拆三档做不到（模板只给一个 `.top` 类，不改结构），统一做法：`.top` 底 `--seal`、字 `#fffdf7`、`--r-seal`、衬线；非 top 字 `--ink-500`。`.avatar` 保留圆形但调色板 `colorPool`（JS 数组）中的高饱和色属数据层——P2 备忘，CSS 侧给 `.avatar` 加 `filter: saturate(0.55)` 压饱和（纯样式可行）。
6. `.user-row.me` ★：底 `--brand-soft` + 左缘 3px `--brand`（`box-shadow: inset 3px 0 0 var(--brand)`）；行分隔 `border-bottom: 1px dotted var(--paper-400)`。
7. `.score-cell/.total-cell` ★：数字 serif tabular；分数语义色 `score-high/mid/low` → `--ink-900/--ink-700/--ink-400`（表格数字不需要三色，用墨阶区分即可）；`total-cell` 字 `--seal` 700（关键数字唯一用印处）。`levelColor/taskColor`（JS 内联浅色）保留——已是低饱和，P2 再统一走纸阶。
8. `.page-btn/.page-input` ★：套按钮/输入框三态规范，`.page-input:focus` 现有 `#06b6d4` → `--brand` + `var(--ring-focus)`。`.empty-cell` 套空状态形制。

### 2.6 TeacherHome（我的课程）—— 6 项

1. `.th-page` ★：局部变量区对齐全局 token——`--paper→var(--paper-200)`、`--card→var(--paper-50)`、`--line→var(--paper-400)`、`--ink→var(--ink-900)`、`--ink2→var(--ink-700)`、`--ink3→var(--ink-500)`、`--accent→var(--brand)`；`font-family: var(--serif)` → `var(--font-sans)`（页面底色和正文用无衬线，衬线只留给标题/数字）。
2. `.th-head` ★：套形制 B（56px、双界栏、底 `--paper-50`）；`.th-title` 17px 保留但改 sans；`.th-logo` ◈ 已是方框徽记，边/色改 `var(--brand)`。
3. `.th-btn/.th-primary` ★：去衬线字体；`.th-primary` 从 `--accent` 底 → `var(--seal)` 实底（行动印章）、hover `--seal-deep`；普通 `.th-btn` → secondary 形制。`.th-search/.th-input` focus 补 `box-shadow: var(--ring-focus)`。
4. `.th-card` ★：hover `translateY(-2px)` → `-1px` + `box-shadow: var(--shadow-2)` + 边 `--paper-500`（签名双界栏已有，保留）；`.th-card-meta` 数字改 serif numeral；`.th-card-go` hover 右移 2px 用 `padding-left: 2px` 过渡而非 transform。
5. 新建弹窗 `.th-mask/.th-modal` ★：遮罩补 `backdrop-filter: blur(3px)`、底 `rgba(var(--ink-rgb),0.4)`；`.th-radio.on` 底统一 `var(--brand-soft)`（现为 `#fdf6e8`，语义相同，换 token）；`.th-err-msg/.th-err` → `var(--danger)`。
6. `.th-empty/.th-empty-icon` ★：套 §3.8 藏书章形制（方框 + `--ink-300`）；`.th-state` 套加载态形制。

### 2.7 StudioView（课程工作台，图谱）—— 7 项

1. `.st-page` ★：scoped 蓝青变量（`--ink:#12232e/--line:#d7e3ea/--brand:#1e4e8c/--brand2:#14b8a6`、底 `#f6fafc`）→ 全局 token（`--ink-900/--paper-400/--brand/--seal/--paper-200`）。
2. `.st-head` ★：套形制 B；`.st-primary`（保存图谱）→ primary 印章钮 `--seal` 实底（本页唯一 primary）；`.st-btn/.st-link-btn` → secondary；`.st-btn-on`（学情模式开）→ `--brand-soft` 底 + `--brand` 边。`.st-dirty`（未保存）→ `--warn` 徽章（`--r-seal`、`--warn-soft` 底）。
3. `.st-canvas` ★：点阵网格 `radial-gradient` 22px 保留，点色统一 `var(--paper-400)`。
4. `.st-node` ★：纸卡化——`--paper-50` 底、1px `--paper-400`、`--r-seal`、`--shadow-1`；`.on`（选中）边 `--seal` + `box-shadow: var(--ring-seal)`；`.cap`（一级能力节点）左缘 3px `--seal`（journey 已有手法，book 对齐）；`.st-node-tag`（能力）→ 2px 徽章 `--seal-soft` 底。学情档 `.m-good/.m-watch/.m-weak` 三档色 → `--ok/--warn/--danger` 语义通道。
5. 连线 `.st-link.d1/.st-link.d2` ★：一级 `var(--paper-500)`、二级 `var(--paper-400)`；prereq 虚线色 `--warn`；箭头 marker 的 `#c08a4a` 字面量在 template 的 defs 里——属展示属性，改为 `var(--brand)`（SVG 属性内不能用 var 的话，改用 `context-stroke` 或保留现值并记 P2）。
6. `.st-side` 编辑面板 ★：套卡片规范；`.st-field > span` label 改 h3 13px/600；`.st-input` 套输入框三态 + focus 环；`.st-res-list li` 分隔虚线；`.st-kid` → `--r-sm` + `--paper-100` 底。
7. `.st-toast` ★：底 `rgba(18,35,46,.92)` → `rgba(var(--ink-rgb),0.92)`、圆角 `--r-sm`。`.st-empty/.st-state/.st-side-empty` 套空/加载态形制。

### 2.8 LevelStudio（关卡编排）—— 8 项

1. `.lv-page` ★：同 StudioView，scoped 变量换全局 token、底 `--paper-200`。
2. `.lv-head` ★：套形制 B；`.lv-primary`（保存改动）→ `--seal` 印章钮；`.lv-link` 三个页面切换 → 书签式文字链（当前页 2px `--brand` 下划线——需 :router-link-active 选择器，样式可行）；`.lv-btn` → secondary。
3. 左栏 `.lv-level-chip` ★：未选中 ghost 形制（透明底/`--paper-400` 边/`--ink-500`），选中 `--brand-soft` 底 + 边 `--brand`；圆角统一 `--r-sm`。`.lv-level-tag`（L1）→ 印章徽记 `--seal`。
4. `.lv-task` ★：选中态 `--brand-soft` 底 + 左缘 `inset 3px 0 0 var(--brand)`；`.lv-task-count` 数字 serif；`.lv-task-move button/.lv-task-del/.lv-plus` → ghost 小钮 `--r-sm` 28px 高。
5. `.lv-tab`（阶段页签）★：书签式（当前项 `inset 0 -2px 0 var(--brand)`），`.lv-tab-n` 计数 → `--r-seal` 徽章。
6. 题卡 `.lv-q` ★：套卡片规范（`--r-md`/双界栏）；`.lv-q-no` → 印章编号（`--seal` 底、衬线、`--r-seal`）；`.lv-q-draft`（草稿）→ `--warn-soft` 徽章；`.lv-q-ops button` 文字钮 → ghost 形制，`.danger` → danger 形制（底 `--danger-soft` 边/字 `--danger`，hover 反白）。
7. 表单弹窗 `.lv-mask/.lv-modal` ★ + 表单区 `.lv-field`：遮罩/本体套模态规范；字段间距 `--sp-4`、label h3；`.lv-input` 三态 + focus 环；`.lv-opt-mark.on` → `--seal` 方印；`.lv-variant-*` 预览区底 `--paper-300`、左缘 3px `--paper-500`（引用区形制）。
8. `.lv-metric b`（报告指标）★ serif numeral、`.lv-metric-hi` 边 `--seal`；`.lv-report-row` 分隔虚线、`.has` 态分数 `--ok`；`.lv-q-empty/.lv-empty/.lv-state` 套空/加载态。

### 2.9 StatsStudio（学情看板）—— 9 项

1. `.db-page` ★：scoped 蓝青变量 → 全局 token、底 `--paper-200`。
2. `.db-head` ★：套形制 B；「AI 分析 5C」按钮 ★ 是本页唯一 primary（去 🤖 emoji 或保留、底 `--seal`、字 `#fffdf7`、衬线字 + 1.4px 字距）；「刷新/回到编辑」→ secondary/ghost，避免按钮海。
3. `.db-card` ★：`--r-md` + `--paper-50` + 双界栏 + `--shadow-1`；`.db-card-title` 色 `#1e4e8c` → `--ink-900` 700 + 左侧 3px `--brand` 竖线（与 CP 区块头同节奏）。
4. KPI 类数字 ★：`.db-out-avg/.db-rank-score/.db-vs-mine/.db-prog-val` 数字统一 serif tabular；看板若无独立 KPI 卡，排行第一行的分数可 `--seal`。
5. 雷达 ★：`.db-shape`（班级）fill `rgba(var(--brand-rgb),0.16)` + stroke `var(--brand)`；`.db-shape-student` fill `rgba(var(--seal-rgb),0.16)` + stroke `var(--seal)`（班级赭、学生朱，图例语义一致）；`.db-grid-line/.db-axis` stroke `rgba(var(--ink-rgb),0.08)`；`.db-label` fill `--ink-500`。
6. 进度/正确率条 ★：阈值色即语义色——`.db-prog-bar i/.db-item-bar i` 常规 `linear-gradient(90deg,var(--paper-500),var(--brand))`；`.low`（<40/60）→ `--danger` 系渐变（`rgba(var(--danger-rgb),0.5) → var(--danger)`）；`.db-out-bar i.hi → --ok`、`.mid → --warn`、默认 → `--brand`；轨道统一 `--paper-300`、圆角 `--r-pill`。删除 scoped 里 `#9fd8ff/#2f80ed/#f59e0b/#14b8a6/#ea580c` 等字面量。
7. `.db-rank` ★：`.db-rank-no` top3 印章制（1 名 `--seal`、2/3 `--brand`/`--paper-500`、衬线数字）；`li` 分隔 `1px dotted --paper-400`；`.top` 底 `--brand-soft`。
8. `.db-vs` ★：`.db-vs-diff.up → var(--ok)`、`.down → var(--danger)`（已是绿/红，换 token）；`.db-trait-bar` 沙色渐变保留但起色 `--paper-500`；`.db-trait-na` 斜纹底保留（很纸感）。
9. `.db-select` ★：套输入框三态；`.db-empty/.db-state/.db-err` 套状态形制。

### 2.10 ReviewStudio（审核中心）—— 7 项

1. `.rv-page` ★：scoped 蓝青变量 → 全局 token、底 `--paper-200`。
2. `.rv-head` ★：套形制 B；`.rv-sub`「N 道待审」旁补 `--warn` 系 2px 徽章（纯 CSS：给 `.rv-sub` 加不了徽章结构——改为把 `.rv-sub` 整体着 `--warn` 700 即可，徽章形制留给 `.rv-count`）。
3. `.rv-primary`（放行选中）★：审核页是唯一允许语义色实底按钮的页面——「放行」用 `--ok` 系：底 `var(--ok)`、字 `#fffdf7`（或底 `--ok-soft` 边 `--ok` 字 `--ok`、hover 反白，二选一，全页统一）；「驳回」`.rv-danger` → danger 形制，`.arming`（二次确认）底 `var(--danger)` 反白，补 `transition: background var(--dur-1)`。
4. `.rv-card` ★：套卡片规范；`.rv-card.picked` 选中 → 边 `--brand` + `box-shadow: var(--ring-focus)`；`.rv-card-head` ★ 底 `--warn-soft`（待审语义）+ 下边 1px `--paper-400`；`.rv-type` tiny 徽章形制、`.rv-pts/.rv-stage` tiny `--ink-400`。
5. 题目预览区 `.rv-card-body` 与 `.rv-raw` ★：`--paper-300` 底 + 左缘 3px `--paper-500`、字 body sans——「批注引用区」形制。
6. `.rv-empty` ★：「没有待审的题目」用 §3.8 + 一枚 `--ok` 色藏书章（icon 行外包方框、边 `var(--ok)`），给完成感；`.rv-empty-hint` small `--ink-500`。
7. `.rv-toast` ★：底 `rgba(var(--ink-rgb),0.92)`、圆角 `--r-sm`；`.rv-state/.rv-err` 套状态形制；`.rv-check input` 自定义对勾可选（P2）。

---

## 三、落地优先级与文件级改动点估计

### P0 —— 全局主题层（一次改动，全站受益）

| # | 改动 | 文件 | 估计规模 |
| --- | --- | --- | --- |
| P0-1 | 变量层扩容：§2 全部 token 挂到 `.theme-book.theme-book` 与 `body[data-theme='book']`，旧名（`--paper-accent/--paper-line/--paper-ink-*`）设别名 | `theme-book.css` | 变量块 ~40 行 |
| P0-2 | 教师端同源 token（与 P0-1 值一致） | `theme-studio-book.css` | 变量块 ~40 行 |
| P0-3 | 组件规则层下沉：按钮四态（选择器组含 `.pp-btn/.pp-btn-ghost/.pp-submit/.st-btn/.lv-btn/.rv-btn/.db-btn/.th-btn/.cp-btn/.cap-btn` 及变体）、输入框三态 + focus 环、徽章/印章、进度条、模态框（`.cp-mask/.th-mask/.lv-mask/.pp-guide-mask`）、滚动条、加载/空/错误状态、页面头双界栏（`.pp-head/.cp-head/.th-head/.st-head/.lv-head/.db-head/.rv-head/.topbar/.cap-head`） | `theme-book.css`（新增组件段） | ~300 行，`!important` 不增 |
| P0-4 | 语义色通道变量补齐：`--brand-rgb/--ok-rgb/--warn-rgb/--danger-rgb/--ink-rgb`（+ `--seal-rgb`） | `theme-book.css`、`theme-studio-book.css` | ~10 行 |
| P0-5 | journey 差异变量组覆写（§2.1 差异块），删除 journey 中仅换色的逐元素规则 | `theme-journey.css` | 净减 ~200 行 |
| P0-6 | App.vue loading 屏 `#FFFFFF/#0891b2` → `--paper-200/--brand` 兜底值 | `App.vue`（style） | 2 行 |
| P0-7 | 根变量别名重定义（Portal 7 个 `--c-*`、PackPlay `--pp-*`、th/st/lv/rv/db 各自 scoped 变量改指全局 token） | 各 view 的 `:root 级变量块`（每个 5~12 行） | ~60 行 |

### P1 —— 逐页样式微调（每页 0.5~2 小时）

按收益排序：

1. **PackPlayView**（12 项）：`--pp-*` 别名化 + 芯片/页签/节点/徽章/弹窗/CTA 逐条换 token，清理 emerald 字面量。改动集中在 `<style scoped>`，~150 行修改。
2. **PortalView**（8 项）：`--c-*` 别名化 + 封面纸板/书脊/水印/CTA。~120 行修改。
3. **LeaderboardView**（8 项）：本页无主题层覆盖历史，几乎整段 scoped 重着色。~80 行。
4. **StatsStudio / ReviewStudio / StudioView / LevelStudio**（教师端四页，9+7+7+8 项）：scoped 变量换 token 后，多数规则自动归位，剩余逐条换色/换圆角。每页 ~60 行。
5. **CoursePickerView**（8 项）：按钮/卡片/徽章/弹窗换 token。~70 行。
6. **CapabilityView**（8 项）：雷达/阶梯/排名/5C 卡。~80 行（SVG 类在 scoped，可直接改）。
7. **TeacherHome**（6 项）：基础最好，主要是按钮去衬线 + primary 换 seal + hover 克制。~30 行。

### P2 —— 锦上添花（可选，不阻塞验收）

- Portal 装饰动画收敛到 `--dur-*`；`.side-title` display 级排版微调。
- Leaderboard `avatarColor` 调色板数据侧降饱和（需动 JS 数组，超出本次范围时用 `filter: saturate(.55)` 代替）。
- StudioView SVG 箭头 marker 的 stroke 改 `var(--brand)`（若 `context-stroke` 兼容性不满足则保留现值）。
- PackPlay 彩带三色对齐 `--seal/--brand/--warn`。
- Progress 数字拆 serif（需改模板结构，暂以整行 12px 过渡）。
- `.st-node` 加 `tabindex`（键盘可达，需动模板属性，与「不改结构」约束冲突，单独立项评审）。

---

## 四、验收清单（对照本规范逐页自查）

- [ ] 全站按钮无衬线、无 650/750/800 字重、无胶囊标签（999px 只在进度条/圆点）。
- [ ] 每屏 `--seal` 出现 ≤3 处（primary 钮 + 当前项印 + 关键数字）。
- [ ] 所有输入框 focus 有焦点环；所有可点卡片 hover 是 `-1px + --shadow-2`；不可点卡片无 hover。
- [ ] 阴影全部暖色（`rgba(61,47,34,*)` 系），无 `rgba(0,0,0,*)`、无 glow（`0 0 20px` 类）。
- [ ] view 文件无新增 `#hex` 字面量（替换或删除）。
- [ ] 页面头：底 `--paper-50` + 双界栏 + 56px（Portal 除外）。
- [ ] 空/加载/错误三态形制统一；`prefers-reduced-motion` 下装饰动画全部关闭。
- [ ] 功能回归：闯关答题、选课/退课、建课保存、出题/审核/放行全流程行为与改版前一致（样式改动不触达 script）。
