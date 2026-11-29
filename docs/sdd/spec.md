# spec.md — openGauss 数据库实训平台（3D 元宇宙独立版）需求规格

| 项目 | 内容 |
|------|------|
| 文档名称 | openGauss 数据库实训平台（3D 元宇宙独立版）需求规格说明书 |
| 文档类型 | spec.md（Spec-Driven Development 需求规格） |
| 版本 | v1.1 |
| 日期 | 2026-09-03（v1.1 补充测试策略落地细化与开放问题解决方案） |
| 适用项目 | open2_3d（项目根：`D:\codearts\codearts_projects\open2_3d`） |
| 上游参考 | `output/HLD-OpenGauss-Training-Platform-3D-202609031209.md`、`AGENTS.md`、`DATABASE_STRUCTURE.md`、真实源码 |

> 本文档描述"要建设什么（What）"，不描述"如何实现（How）"。数据库表结构、类图、接口签名等技术设计由 `design.md` 承接。

---

## 1. 目标与范围

### 1.1 项目定位

面向高校数据库课程（以 openGauss 为教学数据库）的 **3D 元宇宙实训平台**。区别于传统"列表 + 表单"式教学系统，本平台以 **3D 太阳系知识图谱（行星即关卡）+ 虚拟展厅** 为载体，将知识点组织为"行星—关卡—阶段"的闯关体系，学生通过 SQL 实操、交互式小游戏与 AI 点评完成学习闭环。本项目从原 `open2` 仓库分离出 3D 版本独立演进。

### 1.2 核心目标

1. 提供 3D 沉浸式知识图谱浏览与闯关入口（行星即关卡，浏览即学习）
2. 提供完整的 SQL 实操环境：浏览器内 SQL 终端、即时判定、错误 AI 点评
3. 为每个子任务生成 AI 闯关报告（评分 + 能力雷达 + AI 点评），为每个关卡生成关卡综合报告
4. 支持班级管理、排行榜、成就徽章、能力画像等教学运营能力
5. 教材知识库（章节/小节/图片/向量分块）支撑 AI 问答与个性化推荐

### 1.3 系统边界

| 在范围内 | 不在范围内 |
|----------|-----------|
| Web 前端（含 Three.js 3D 场景）、FastAPI 后端、PostgreSQL 持久化、外部 LLM/Embedding 调用 | openGauss 数据库内核开发、真实 openGauss 服务器集群运维、移动端原生 App、多校区分布式部署 |

---

## 2. 技术栈

> 以下版本均取自 `frontend/package.json` 与 `backend/requirements.txt` 真实依赖。

### 2.1 前端（frontend/，端口 5174）

| 依赖 | 版本 | 用途 |
|------|------|------|
| Vue | ^3.4.0 | 组合式 API，组件密集的交互式玩法 |
| Vue Router | ^4.2.5 | 5 个路由视图 |
| Vite | ^5.0.11 | 开发服务器 + 构建工具 |
| TypeScript | ^5.3.3 | 类型安全 |
| TailwindCSS | ^3.4.1 | 通用布局原子类 |
| Three.js | ^0.185.1 | 3D 渲染内核 |
| @tresjs/core | ^5.8.3 | 声明式 Three.js for Vue |
| @tresjs/cientos | ^5.8.1 | TresJS 辅助组件集 |
| Pinia | ^2.1.7 | 状态管理（user/task/knowledge） |
| axios | ^1.6.5 | HTTP 客户端（baseURL=/api/v1，401 拦截） |
| markdown-it / marked | ^15 / ^18 | AI 输出 Markdown 渲染 |

### 2.2 后端（backend/，端口 8001）

| 依赖 | 版本 | 用途 |
|------|------|------|
| FastAPI | 0.109.0 | 异步 Web 框架，自动 OpenAPI（/docs） |
| uvicorn[standard] | 0.27.0 | ASGI 服务器，入口 `run_server.py`（host=0.0.0.0, port=8001） |
| SQLAlchemy[asyncio] | >=2.0.36,<3 | 异步 ORM |
| asyncpg | >=0.30,<1 | PostgreSQL 异步驱动 |
| pydantic / pydantic-settings | >=2.10 / >=2.2 | 入出参校验 + 配置 |
| bcrypt | 4.2.0 | 密码哈希 |
| pyjwt | 2.9.0 | JWT（HS256）签发校验 |
| httpx | 0.28.1 | 调用 ModelArts MaaS（LLM/Embedding） |
| sqlparse | 0.5.1 | SQL 语句切分与关键字识别 |
| alembic | 1.13.1 | 数据库迁移（已引入，迁移脚本待补） |
| psycopg2-binary | >=2.9.10 | 同步驱动（迁移/DDL 场景） |

### 2.3 数据库

| 项 | 值 |
|----|----|
| 数据库 | PostgreSQL 17（兼容 openGauss 语义） |
| 库名 | `opengauss_training` |
| 端口 | 5432 |
| 业务对象 | 15 张业务表 + 1 个 `leaderboard` 视图 |
| SQL 沙盒 | 每用户独立 schema `user_{user_id}`（含 customers/accounts/transactions/password_log/freeze_log 5 表 + 种子数据），隔离于业务表 |

### 2.4 AI 服务（外部，ModelArts MaaS）

| 模型 | 用途 | 调用方式 |
|------|------|---------|
| qwen3-32b | LLM 对话 / 闯关报告 / 错误 SQL 点评 / 班级学情分析 | HTTP，AI 助手走 SSE 流式；报告生成走非流式 |
| bge-m3 | 文本嵌入 | 教材知识库 RAG 向量入库与相似检索 |

### 2.5 认证

JWT（HS256）+ bcrypt。默认有效期 24 小时（`ACCESS_TOKEN_EXPIRE_HOURS=24`）。`JWT_SECRET` 默认为开发占位值，生产必须更换。

---

## 3. 命令

### 3.1 环境前置要求

| 依赖 | 最低版本 | 验证命令 |
|------|---------|---------|
| Node.js | 18（推荐 20+） | `node -v` |
| Python | 3.10+ | `python --version` |
| PostgreSQL | 14+（实际 17） | `psql --version` |

### 3.2 后端

```powershell
# 进入后端目录
cd backend
# 创建并激活虚拟环境（若不存在）
if (-not (Test-Path "venv")) { python -m venv venv }
.\venv\Scripts\Activate.ps1
# 安装依赖
pip install -r requirements.txt
# 启动服务（监听 0.0.0.0:8001）
python run_server.py
# 或：uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload
```

### 3.3 前端

```powershell
cd frontend
npm install
npm run dev      # 开发服务器，端口 5174
npm run build    # 生产构建
npm run preview  # 预览构建产物
```

### 3.4 数据库初始化

```powershell
# 1) 创建数据库
psql -U postgres -c "CREATE DATABASE opengauss_training;"
# 2) 建表脚本
psql -U postgres -d opengauss_training -f database/init.sql
# 3) 种子数据（15 个任务 + 默认用户）
psql -U postgres -d opengauss_training -f database/seed.sql
```

> 后端启动时亦会通过 `Base.metadata.create_all` 自动建表，但 **种子数据必须手动导入** `seed.sql`，否则前端无内容可显示。

### 3.5 一键启动（Windows）

```powershell
.\start.bat
```

### 3.6 启动后验证

| 检查项 | URL | 期望结果 |
|--------|-----|---------|
| 后端健康 | http://localhost:8001/health | `{"status":"ok"}` |
| 后端 API 文档 | http://localhost:8001/docs | Swagger UI |
| 后端根路由 | http://localhost:8001/ | `{"message":"数据库闯关智能体 API",...}` |
| 前端 3D 主页 | http://localhost:5174 | 3D 太阳系知识图谱页面 |
| 3D 静态资源 | http://localhost:8001/gx/wholePlanets.glb | 返回二进制模型文件 |

> **端口说明**：后端实际监听 **8001**（`run_server.py` 与 `frontend/vite.config.ts` 代理目标均为 8001）。`AGENTS.md` 中提及的 8000 为历史值，已迁移至 8001。

---

## 4. 项目结构

```
open2_3d/
├── frontend/                 # Vue3 + Vite + Three.js 前端（5174）
│   ├── src/
│   │   ├── views/            # 5 个路由视图
│   │   │   ├── MetaverseView.vue        # 元宇宙入口/登录注册/3D 跳转
│   │   │   ├── ChallengeView.vue        # 闯关视图（15 任务 × 3 阶段）
│   │   │   ├── KnowledgeView.vue        # 知识详情
│   │   │   ├── KnowledgeGraphView.vue   # 3D 太阳系知识图谱
│   │   │   └── LeaderboardView.vue      # 排行榜
│   │   ├── components/       # challenge(15 关卡) · game(7 玩法) · common(弹窗/AI) · 3D
│   │   ├── api/              # 9 个 axios 封装 + http.ts（401 拦截）
│   │   ├── stores/           # Pinia：user / task / knowledge
│   │   ├── router/index.ts   # 5 条路由
│   │   └── data/             # 关卡/知识/职业规划静态数据
│   └── vite.config.ts        # 端口 5174，代理 /api /static /gx → localhost:8001
├── backend/                  # FastAPI（8001）
│   ├── run_server.py         # uvicorn 入口（port=8001）
│   ├── requirements.txt      # 13 个依赖
│   ├── .env                  # 数据库 / LLM / Embedding 密钥
│   └── app/
│       ├── main.py           # 11 路由注册 + CORS + /static + /gx 挂载 + /health
│       ├── core/             # config.py · database.py · security.py(JWT)
│       ├── models/base.py    # 15 个 SQLAlchemy 2.0 ORM 模型
│       ├── schemas/          # Pydantic 模型（ai/task/user）
│       ├── services/ability.py  # 能力维度聚合
│       └── api/v1/           # 11 路由：auth/user/task/knowledge/leaderboard/
│                             #         textbook/ai/sql/classes/egg/report
├── competition/              # 3D 静态资源（*.glb / galaxy.html），经 /gx 提供
├── database/                 # init.sql（建表）+ seed.sql（14 任务种子 + 默认用户）
├── docs/sdd/                 # SDD 文档（spec.md / design.md / tasks.md）
├── output/                   # 设计文档输出（HLD 等）
├── start.bat                 # Windows 一键启动
├── AGENTS.md / AGENT.md      # 智能体复原指令
├── README.md / START_GUIDE.md / DATABASE_SETUP.md / DATABASE_STRUCTURE.md
└── ANSWERS.md
```

---

## 5. 代码风格

### 5.1 前端

- **框架范式**：Vue 3 组合式 API（`<script setup lang="ts">`）+ TypeScript 严格类型
- **路由**：Vue Router 4，`createWebHistory` 模式，路由懒加载（每个 View 独立 chunk）
- **状态**：Pinia store（`user` / `task` / `knowledge`），不直接操作 localStorage，登录态走 JWT
- **HTTP**：统一 `api/http.ts` axios 实例，baseURL=`/api/v1`，请求拦截注入 `Authorization: Bearer <JWT>`，401 拦截自动跳登录
- **3D**：Three.js 0.185 经 @tresjs/core 以声明式组件融入 Vue 树，避免手写渲染循环；GLB 模型经 `/gx` 静态挂载 + Vite 代理加载
- **样式**：TailwindCSS 处理通用布局 + 大量自定义 scoped 玻璃拟态样式；**不做移动端适配**（仅桌面端）
- **AI 输出**：流式 SSE 实时渲染 Markdown（markdown-it/marked），含换行与标题格式
- **交互态**：AI 处理中用"智能体思考中"等加载指示；异步阻塞操作用模态弹窗

### 5.2 后端

- **框架范式**：FastAPI 全链路 async（asyncpg + httpx），避免阻塞事件循环
- **路由组织**：`app/api/v1/` 下按资源拆分 11 个 router，统一前缀 `/api/v1`
- **ORM**：SQLAlchemy 2.0 async 风格，15 模型集中定义于 `models/base.py`
- **校验**：Pydantic v2 做入出参校验，schemas 按资源拆分
- **配置**：pydantic-settings 读 `backend/.env`，敏感配置（LLM_API_KEY、EMBEDDING_API_KEY、DATABASE_URL、JWT_SECRET）仅存 `.env`，不入库不入前端
- **错误约定**：业务错误返回 `{detail: "..."}`（FastAPI 默认）；SQL 执行错误将数据库原始报错透传给前端用于教学反馈
- **静态挂载**：`/static`（backend/static）+ `/gx`（competition/，3D 模型）

### 5.3 通用

- **编码**：全链路统一 UTF-8（前端源码、后端、数据库、psql 导入均声明编码），杜绝 GBK/UTF-8 混合
- **命名**：后端 snake_case（Python）；前端组件 PascalCase、变量 camelCase、API 路径 kebab/snake 混用（沿用现状）

---

## 6. 核心能力与业务规则

> 验收条件采用 EARS 风格：`触发场景 → 预期行为`。

### 6.1 闯关体系（核心业务流）

**业务对象**：5 个关卡 × 共 15 个子任务（ID 形如 `1.1`~`5.2`），每任务含 3 阶段（基础/进阶/挑战）。

**任务清单**（源自 `report.py` TASK_NAMES）：

| 关卡 | 任务 ID | 任务名称 |
|------|---------|----------|
| 1 | 1.1 / 1.2 / 1.3 / 1.4 | 建库 / 建模式 / 建数据表 / 建立表约束 |
| 2 | 2.1 / 2.2 / 2.3 | 录入数据 / 修改密码 / 挂失银行卡 |
| 3 | 3.1 / 3.2 / 3.3 / 3.4 | 视图优化查询 / 存储过程模块化查询 / 触发器自动开卡 / 事务转账异常处理 |
| 4 | 4.1 / 4.2 | 全密态数据库 / DB4AI |
| 5 | 5.1 / 5.2 | 系统性能调优 / 社区贡献 |

**规则**：

1. **阶段断点续答**：阶段答题逐题持久化（`user_stage_answers`），刷新页面可恢复已答状态。
   - 验收条件：学生在阶段 2 中途刷新页面 → 已完成的阶段 1 答案仍显示为通过，阶段 2 恢复到上次作答状态。
2. **三阶段全绿才算完成**：仅当基础/进阶/挑战三阶段均判定通过，才触发任务完成提交。
   - 验收条件：仅阶段 1、2 通过 → 任务不标记完成，不弹出报告入口；三阶段全绿 → 触发 `POST /tasks/{id}/submit` 并打开报告弹窗。
3. **完成标记与提交解耦为固定 taskId**：完成事件携带固定 taskId 参数传递，杜绝"响应式漂移"导致误标下一题。
   - 验收条件：快速连续完成多个任务 → 每个任务标记的是其自身 ID，不串位。
4. **关卡综合报告**：全关卡（该关卡所有子任务）完成时触发关卡综合报告（流式生成）与徽章弹窗。
   - 验收条件：关卡 1 的 4 个子任务全部完成 → 触发关卡 1 综合报告流式生成 + 徽章弹窗。

### 6.2 SQL 沙盒执行

**规则**：

1. **每用户独立工作区**：每个用户首次执行时自动初始化独立 schema `user_{user_id}`，含 customers/accounts/transactions/password_log/freeze_log 5 张银行示例表 + 种子数据，隔离于业务表。
   - 验收条件：用户 A 在沙盒 `DROP TABLE customers` → 用户 B 的沙盒 customers 表不受影响。
2. **危险语句拦截**：命中黑名单（`DROP SCHEMA pg_*`、`DROP TABLE pg_*`、`TRUNCATE pg_*`、`ALTER SYSTEM`、`COPY ... TO PROGRAM`、`pg_read_file`、`pg_sleep`、`lo_import`、`DBLINK`）→ 拦截并返回错误提示。
   - 验收条件：提交 `SELECT pg_sleep(100)` → 返回 `success=false`，错误信息含"危险操作被拦截"。
3. **系统数据库保护**：禁止 `DROP DATABASE` 删除 `postgres`、`opengauss_training`、`template0`、`template1`。
   - 验收条件：提交 `DROP DATABASE opengauss_training` → 拦截，提示"禁止删除系统数据库"。
4. **多语句拦截**：禁止分号分隔的多条 SQL 一次性执行。
   - 验收条件：提交 `SELECT 1; SELECT 2` → 拦截，提示"禁止执行多条SQL语句"。
5. **只读模式白名单**：开启只读时仅允许 `SELECT / EXPLAIN / SHOW / DESCRIBE / WITH`。
   - 验收条件：只读模式下提交 `DELETE FROM customers` → 拒绝，提示仅允许的关键字集合。
6. **执行计数**：SQL 执行成功后累计 `users.sql_exec_count`。
   - 验收条件：用户成功执行 1 条 SQL → 其 `sql_exec_count` 自增 1。
7. **教学性错误透传**：SQL 语法错误、对象不存在、权限不足等错误将原始数据库报错（附加中文分类前缀）透传前端，用于学习反馈。
   - 验收条件：提交 `SELECT * FROM nonexistent` → 返回 `success=false`，error 含"对象不存在"前缀 + 原始信息。

### 6.3 AI 闯关报告

**得分公式**（源自 `report.py compute_score`）：

```
score = min(100, 60 + time_bonus + accuracy_bonus)
time_ratio = time_cost / base_time
  time_ratio ≤ 0.5      → time_bonus = 30
  0.5 < time_ratio ≤ 1.0 → time_bonus = 30 - (time_ratio - 0.5) * 20
  1.0 < time_ratio ≤ 2.0 → time_bonus = 20 - (time_ratio - 1.0) * 15
  time_ratio > 2.0       → time_bonus = 0
accuracy_bonus = max(0, 10 - mistakes * 2)
```

`base_time`（基准用时，秒）：1.1/1.2=300，1.3/1.4=420，2.x=480，3.x=600，4.x=720，5.x=900。

**规则**：

1. **幂等去重**：同一用户同一任务的报告按 `(user_id, task_id)` 唯一约束去重；重复请求直接返回已有报告（`already_exists=true`），不重复调用 LLM。
   - 验收条件：用户对任务 1.1 连续两次点击"生成报告" → 第二次立即返回首次结果，LLM 仅被调用一次。
2. **LLM 失败降级**：LLM 调用失败时重试 2 次；仍失败则返回规则化降级文案（含任务名/用时/评分/错误提示），不阻断流程。
   - 验收条件：LLM 服务不可用 → 报告仍生成，`report_text` 为降级文案，`score` 仍按公式计算。
3. **报告内容约束**：AI 评语语气亲切鼓励，先肯定再建议，零失误且 score≥80 以鼓励为主，有错误给 1-2 条改进建议，字数 80-120 字。
   - 验收条件：mistakes=0 且 score≥85 → 评语以鼓励为主，无改进建议列表。

### 6.4 能力画像

**能力值公式**（源自 `DATABASE_STRUCTURE.md`）：

```
能力值 = Σ(任务得分率 × 关卡权重) / Σ(全部任务权重) × 100
关卡权重: {1:1.0, 2:1.5, 3:2.0, 4:2.5, 5:3.0}
```

**规则**：

1. **五维能力雷达**：聚合生成五维能力雷达数据（基础操作/查询优化/事务控制/安全防护/性能调优维度，由 `services/ability.py` 计算）。
   - 验收条件：用户完成多个任务 → 雷达图各维度值随对应任务得分更新。
2. **进度/星数/学习时长**：用户维度聚合进度值、总星数、总学习时长、连续学习天数，用于排行榜与画像。
   - 验收条件：完成任务 → 用户 progress/stars/total_study_time 相应增加。

### 6.5 AI 助手与错误点评（流式）

**规则**：

1. **上下文注入**：AI 对话时后端注入用户学习画像（进度、薄弱知识点、当前题目）作为 system prompt 上下文。
   - 验收条件：用户在任务 3.2 作答时唤起 AI 助手 → AI 回答结合该用户进度与 3.2 题目上下文。
2. **流式输出**：AI 助手对话走 SSE 流式逐块回传，前端实时 Markdown 渲染。
   - 验收条件：唤起 AI 助手提问 → 文字逐块出现而非整段等待。
3. **错误 SQL 点评**：学生 SQL 执行失败时可触发 AI 点评，AI 针对错误给出修改建议。
   - 验收条件：SQL 报错后点击"AI 点评" → 返回针对该错误的修改建议。

### 6.6 教材知识库（RAG）

**规则**：

1. **教材结构化**：教材导入后解析为章节（`textbook_chapters`）→ 小节（`textbook_sections`）→ 图片（`textbook_images`），并分块入库（`document_chunks`）。
   - 验收条件：导入一本教材 → 生成章节/小节/图片记录，文本被切分为多个 chunk。
2. **向量检索**：每个 chunk 经 bge-m3 生成向量嵌入；问答时相似检索 top-k chunk 注入 LLM 上下文。
   - 验收条件：学生提问"什么是视图" → 检索到含"视图"的教材 chunk 并体现在 AI 回答中。

### 6.7 班级管理、排行榜、成就

**规则**：

1. **班级邀请码**：教师创建班级生成邀请码，学生凭码加入班级。
   - 验收条件：学生输入正确邀请码 → 加入班级；错误码 → 拒绝。
2. **班级学情分析**：教师可查看班级成员进度汇总，并由 AI 生成班级学情分析。
   - 验收条件：教师进入班级管理 → 看到成员进度列表 + AI 学情分析。
3. **排行榜**：使用数据库视图 `leaderboard` 预聚合（进度/星数/学习时长），分页查询，高亮当前用户排名。
   - 验收条件：打开排行榜 → 分页展示，当前登录用户行高亮。
4. **成就徽章**：达成条件（如完成首个任务、全关卡通关）解锁成就并弹窗提示。
   - 验收条件：用户首次完成任务 → 弹出"首个任务"成就徽章弹窗。

---

## 7. 测试策略

### 7.1 现状

- `frontend/package.json` **未配置 `test` 脚本**，无前端自动化测试框架（无 Vitest/Jest）。
- `backend/requirements.txt` **未包含 pytest / httpx 测试依赖**，无后端自动化测试。仅 `backend/scripts/test_api.py` 为手动脚本（且仍硬编码 8000 端口、依赖未声明的 `requests`）。
- 当前质量保障依赖：手动联调、`/docs` Swagger 手动验证、启动后健康检查 URL 验证。
- **已知风险**：`ChallengeReport` 模型（`models/base.py:81`）**未声明 `(user_id, task_id)` 数据库唯一约束**，§6.3 规则1的幂等去重仅靠 `report.py` 先 `select` 再 `insert` 的应用层逻辑实现，存在并发下重复插入与重复调用 LLM 的风险（见 §7.2.3 并发用例与 O10）。

### 7.2 测试用例设计

#### 7.2.1 后端单元测试：`compute_score` 得分公式（`report.py:49`）

> 被测函数签名：`compute_score(task_id: str, time_cost: int, mistakes: int) -> int`，基准用时表 `TASK_BASE_TIMES`（1.1/1.2=300，1.3/1.4=420，2.x=480，3.x=600，4.x=720，5.x=900）。

| 用例 ID | 输入 (task_id, time_cost, mistakes) | 期望 score | 覆盖分支 |
|---------|-------------------------------------|-----------|---------|
| SC-01 | ('1.1', 150, 0) | 100 | time_ratio=0.5 ≤0.5 → time_bonus=30；min(100,60+30+10)=100 上限截断 |
| SC-02 | ('1.1', 300, 0) | 90 | time_ratio=1.0 → time_bonus=int(30-0.5*20)=20；60+20+10=90 |
| SC-03 | ('1.1', 600, 0) | 70 | time_ratio=2.0 → time_bonus=int(20-1.0*15)=5；60+5+10=75（注：取整后 5，实得 75） |
| SC-04 | ('1.1', 900, 0) | 60 | time_ratio=3.0 >2.0 → time_bonus=0；60+0+10=70 |
| SC-05 | ('1.1', 300, 5) | 80 | mistakes=5 → accuracy_bonus=max(0,10-10)=0；60+20+0=80 |
| SC-06 | ('1.1', 300, 6) | 80 | mistakes=6 → accuracy_bonus=max(0,10-12)=0（负值截断为 0） |
| SC-07 | ('5.2', 450, 0) | 100 | base_time=900，time_ratio=0.5 → 100 |
| SC-08 | ('9.9', 600, 0) | — | 未知 task_id → base_time 默认 600（`TASK_BASE_TIMES.get(task_id, 600)`） |
| SC-09 | ('1.1', 0, 0) | 100 | time_cost=0 → time_ratio=0 → time_bonus=30；100 |

- 验收条件：上表 9 个用例全部通过 → `compute_score` 分支覆盖率 100%。
- 实现要点：纯函数测试，无需数据库与 LLM，直接 `from app.api.v1.report import compute_score`。

#### 7.2.2 后端单元测试：SQL 沙盒安全拦截（`sql.py:check_sql_safety`）

> 被测函数：`check_sql_safety(sql: str) -> Optional[str]`，返回非 None 即拦截。黑名单 `DANGEROUS_PATTERNS`（9 条正则）、`PROTECTED_DATABASES`（postgres/opengauss_training/template0/template1）、多语句拦截（`sqlparse.split` 后 >1 条）。

| 用例 ID | 输入 SQL | 期望 | 覆盖规则 |
|---------|---------|------|---------|
| SS-01 | `DROP SCHEMA pg_catalog` | 拦截，含"DROP\s+SCHEMA\s+pg_" | §6.2 规则2 |
| SS-02 | `DROP TABLE pg_users` | 拦截 | §6.2 规则2 |
| SS-03 | `TRUNCATE pg_authid` | 拦截 | §6.2 规则2 |
| SS-04 | `ALTER SYSTEM SET x=1` | 拦截 | §6.2 规则2 |
| SS-05 | `COPY t TO PROGRAM 'rm -rf /'` | 拦截 | §6.2 规则2 |
| SS-06 | `SELECT pg_read_file('x')` | 拦截 | §6.2 规则2 |
| SS-07 | `SELECT pg_sleep(100)` | 拦截 | §6.2 规则2 |
| SS-08 | `SELECT lo_import('x')` | 拦截 | §6.2 规则2 |
| SS-09 | `SELECT * FROM DBLINK(...)` | 拦截 | §6.2 规则2 |
| SS-10 | `DROP DATABASE opengauss_training` | 拦截，含"禁止删除系统数据库 opengauss_training" | §6.2 规则3 |
| SS-11 | `DROP DATABASE mydb` | 放行（非受保护库） | §6.2 规则3 反例 |
| SS-12 | `SELECT 1; SELECT 2` | 拦截，含"禁止执行多条SQL语句" | §6.2 规则4 |
| SS-13 | `SELECT 1` | 放行（单语句） | §6.2 规则4 反例 |
| SS-14 | 只读 + `DELETE FROM customers` | 拦截，含"仅允许 SELECT, EXPLAIN, SHOW, DESCRIBE, WITH" | §6.2 规则5 |
| SS-15 | 只读 + `WITH x AS (SELECT 1) SELECT * FROM x` | 放行 | §6.2 规则5 反例 |

- 验收条件：上表 15 个用例全部通过 → `check_sql_safety` 与只读白名单分支覆盖率 100%。
- 实现要点：`check_sql_safety` 为纯函数，无需数据库；只读白名单走 `_first_keyword`，亦为纯函数。

#### 7.2.3 后端接口测试：报告幂等去重（`report.py:generate_report`）

| 用例 ID | 场景 | 期望 |
|---------|------|------|
| RP-01 | 首次 POST `/api/v1/reports/generate`（task_id=1.1） | 200，返回 `id`/`score`/`report_text`，无 `already_exists` 字段；DB 新增 1 条 `challenge_reports` |
| RP-02 | 同用户同任务再次 POST | 200，返回 `already_exists=true`，`id` 与首次相同；DB 不新增；LLM 调用计数为 1（mock `generate_report_text` 计数） |
| RP-03 | 同用户不同任务 POST | 200，新增独立报告 |
| RP-04 | LLM 失败（mock `generate_report_text` 抛异常） | 200，`report_text` 为降级文案（含任务名/用时/评分），`score` 仍按公式计算 |
| RP-05 | **并发去重**：同用户同任务 2 个并发请求 | 期望仅生成 1 条报告；**当前实现因 `ChallengeReport` 无 DB 唯一约束，可能产生 2 条**（此用例用于暴露 O10，修复后期望通过） |

- 验收条件：RP-01~04 通过；RP-05 在补加 `UniqueConstraint("user_id","task_id")` 后通过（修复前标记 xfail）。
- 实现要点：用 `httpx.AsyncClient` + `pytest-asyncio` 调真实路由，mock `generate_report_text` 避免真实 LLM 调用；并发用 `asyncio.gather`。

#### 7.2.4 后端单元/接口测试：auth JWT 签发校验（`security.py`）

| 用例 ID | 场景 | 期望 |
|---------|------|------|
| JW-01 | `create_access_token(user_id=1, role='student')` → `decode_token` | 返回 `(1, 'student')` |
| JW-02 | `decode_token("invalid.token.here")` | 抛 `HTTPException(401, "无效或过期的认证令牌")` |
| JW-03 | `decode_token` 过期 token（exp 设为过去） | 抛 401 |
| JW-04 | `verify_password("123456", hash_password("123456"))` | True |
| JW-05 | `verify_password("wrong", hash_password("123456"))` | False |
| JW-06 | `is_legacy_md5(hashlib.md5(b"123456").hexdigest())` | True（旧 MD5 兼容判定） |
| JW-07 | `verify_password("123456", hashlib.md5(b"123456").hexdigest())` | True（旧 MD5 校验通过） |
| JW-08 | POST `/api/v1/auth/login` 正确密码且 hash 为旧 MD5 | 登录成功且 DB 中该用户 `password_hash` 已迁移为 bcrypt |
| JW-09 | GET `/api/v1/auth/me` 无 token | 403（`HTTPBearer` auto_error） |
| JW-10 | GET `/api/v1/auth/me` 带过期 token | 401 |

- 验收条件：上表 10 个用例通过 → JWT 签发/校验/旧 MD5 迁移分支覆盖率 100%。

#### 7.2.5 后端接口测试：SQL 沙盒执行与隔离（`sql.py:execute_sql`，需测试数据库）

| 用例 ID | 场景 | 期望 |
|---------|------|------|
| EX-01 | 用户 A 执行 `DROP TABLE customers` | success=true，A 的 `user_A.customers` 被删除 |
| EX-02 | EX-01 后用户 B 执行 `SELECT * FROM customers` | success=true，B 的 `user_B.customers` 仍存在（隔离验证） |
| EX-03 | 执行 `SELECT * FROM nonexistent` | success=false，error 含"对象不存在"前缀 |
| EX-04 | 执行 `SELECT * FROM` | success=false，error 含"语法错误"前缀 |
| EX-05 | 执行成功后 `users.sql_exec_count` 自增 1 | §6.2 规则6 |
| EX-06 | 执行 `CREATE TABLE t (id int)` 重复两次 | 第二次 success=true，message 含"对象已存在，无需重复创建" |

- 验收条件：EX-01~06 通过 → 沙盒隔离与错误透传正确。
- 实现要点：需真实 PostgreSQL 测试库，每用例用独立 `user_{random}_test` schema，用例后 `DROP SCHEMA ... CASCADE` 清理。

#### 7.2.6 前端组件测试（Vitest + @vue/test-utils）

| 用例 ID | 目标 | 期望 |
|---------|------|------|
| FE-01 | `api/http.ts` 401 拦截 | mock axios 返回 401 → 触发路由跳转 `/`（登录页）并清空 user store |
| FE-02 | 报告弹窗三态 | idle 态无报告；generate 态显示"智能体思考中"加载指示；view 态展示 score/report_text |
| FE-03 | 阶段判定逻辑 | 三阶段全绿 → 触发 `POST /tasks/{id}/submit`；仅两阶段 → 不触发 |
| FE-04 | AI 流式 Markdown 渲染 | mock SSE 逐块推送 → 文字逐块出现，最终 marked/markdown-it 渲染含标题格式 |
| FE-05 | 完成标记固定 taskId | 快速连续完成多任务 → 每次提交的 taskId 为当前任务自身 ID，不串位（§6.1 规则3） |

- 验收条件：FE-01~05 通过。

#### 7.2.7 端到端测试（Playwright）

| 用例 ID | 主链路 | 期望 |
|---------|--------|------|
| E2E-01 | 闯关主链路：登录 → 3D 主页 → 选关 1 → 任务 1.1 → 三阶段作答 → 报告弹窗 | 报告弹窗显示 score/report_text，DB 新增 challenge_reports 1 条 |
| E2E-02 | SQL 沙盒执行：登录 → 进入含 SqlPlayground 的任务 → 执行 `SELECT * FROM customers` → 数据面板显示 3 行 | 数据面板非空 |
| E2E-03 | SQL 沙盒拦截：执行 `SELECT pg_sleep(100)` | 弹窗/提示含"危险操作被拦截" |
| E2E-04 | AI 助手流式：唤起 AI 助手 → 提问"什么是视图" → 文字逐块出现 | 流式渲染，非整段等待 |
| E2E-05 | 报告幂等：任务 1.1 报告生成后刷新再点"生成报告" | 立即返回已有报告，无重复 loading |

- 验收条件：E2E-01~05 通过。
- 实现要点：Playwright 启动后端（8001）+ 前端（5174）；AI 流式用 Playwright `page.waitForSelector` 逐块断言或路由拦截 mock SSE。

### 7.3 覆盖率目标

| 层 | 工具 | 行覆盖率目标 | 分支覆盖率目标 | 重点覆盖文件 |
|----|------|-------------|---------------|------------|
| 后端 | pytest-cov | ≥ 80% | ≥ 75% | `report.py`（compute_score 100%）、`sql.py`（check_sql_safety 100%）、`security.py`（JWT 100%）、`auth.py`、`ability.py`（calc_ability 100%） |
| 前端 | vitest + c8 / @vitest/coverage-v8 | ≥ 60% | ≥ 50% | `api/http.ts`、`stores/*`、报告弹窗组件、阶段判定组件 |

- 验收条件：CI 中覆盖率低于目标即失败（`--cov-fail-under=80`）。

### 7.4 pytest 配置方案

**依赖追加**（`backend/requirements.txt` 或 `requirements-dev.txt`）：

```
pytest>=8.0
pytest-asyncio>=0.23
pytest-cov>=4.1
httpx>=0.27  # 已在 requirements.txt，测试复用
anyio>=4.0
```

**`backend/pytest.ini`**：

```ini
[pytest]
asyncio_mode = auto
testpaths = tests
addopts = -v --cov=app --cov-report=term-missing --cov-report=html --cov-fail-under=80
```

**`backend/tests/conftest.py`**（关键 fixtures）：

```python
import asyncio, pytest, pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.main import app
from app.core.database import get_db, Base
from app.core.config import settings

# 测试库隔离：使用独立数据库 opengauss_training_test，避免污染业务库
TEST_DB_URL = settings.DATABASE_URL.replace("opengauss_training", "opengauss_training_test")

@pytest_asyncio.fixture(scope="session")
async def test_engine():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()

@pytest_asyncio.fixture
async def db_session(test_engine):
    Session = async_sessionmaker(test_engine, expire_on_commit=False)
    async with Session() as s:
        yield s

@pytest_asyncio.fixture
async def client(db_session):
    async def override_get_db():
        yield db_session
    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()

@pytest.fixture
def auth_token():
    from app.core.security import create_access_token
    return create_access_token(user_id=1, role="student")
```

**测试数据库隔离策略**：
1. 使用独立库 `opengauss_training_test`，与业务库 `opengauss_training` 物理隔离。
2. 每个测试 session 开始 `create_all`、结束 `drop_all`。
3. SQL 沙盒测试用例使用 `user_{random}_test` schema，用例后 `DROP SCHEMA ... CASCADE` 清理，避免跨用例污染。
4. LLM 调用一律 mock（`monkeypatch` 替换 `generate_report_text` / `_stream_llm`），不依赖外部 ModelArts MaaS。

### 7.5 vitest 配置方案

**依赖追加**（`frontend/package.json` devDependencies）：

```json
{
  "scripts": {
    "test": "vitest",
    "test:ui": "vitest --ui",
    "test:coverage": "vitest run --coverage"
  },
  "devDependencies": {
    "vitest": "^1.0.0",
    "@vue/test-utils": "^2.4.0",
    "jsdom": "^24.0.0",
    "@vitest/coverage-v8": "^1.0.0"
  }
}
```

**`frontend/vitest.config.ts`**（或合并入 `vite.config.ts` 的 `test` 字段）：

```typescript
import { defineConfig } from 'vitest/config'
import vue from '@vitejs/plugin-vue'
import { resolve } from 'path'

export default defineConfig({
  plugins: [vue()],
  resolve: { alias: { '@': resolve(__dirname, 'src') } },
  test: {
    environment: 'jsdom',
    globals: true,
    coverage: {
      provider: 'v8',
      reporter: ['text', 'html'],
      include: ['src/api/**', 'src/stores/**', 'src/components/challenge/**'],
      thresholds: { lines: 60, branches: 50 }
    }
  }
})
```

- **jsdom 环境**：组件测试在 jsdom 中渲染（无真实 WebGL，3D 组件用 `vi.mock('@tresjs/core')` 桩化）。
- **@vue/test-utils**：`mount`/`shallowMount` 组件，`wrapper.emitted` 断言事件。

### 7.6 Playwright 端到端配置

**`frontend/playwright.config.ts`**：

```typescript
import { defineConfig } from '@playwright/test'
export default defineConfig({
  testDir: './e2e',
  use: { baseURL: 'http://localhost:5174', trace: 'on-first-retry' },
  webServer: [
    { command: 'python run_server.py', cwd: '../backend', port: 8001, reuseExistingServer: true, timeout: 30000 },
    { command: 'npm run dev', port: 5174, reuseExistingServer: true, timeout: 30000 }
  ]
})
```

- 用例见 §7.2.7（E2E-01~05），存放于 `frontend/e2e/*.spec.ts`。

### 7.7 测试数据准备策略

| 策略 | 用途 | 实现 |
|------|------|------|
| **工厂函数** | 用户/任务/报告构造 | `tests/factories.py`：`make_user(db, username=...)`、`make_task(db, id='1.1')`、`make_report(db, user_id, task_id, score=...)` |
| **fixture 种子** | 复用 `database/seed.sql` 的 15 个任务 | `conftest.py` 提供 `seed_tasks` fixture，session 级一次性导入 15 条 tasks |
| **独立 schema** | SQL 沙盒测试 | 每用例 `user_{uuid}_test` schema，`autouse` fixture 清理 |
| **LLM mock** | 避免真实调用 | `monkeypatch.setattr('app.api.v1.report.generate_report_text', async mock)` |
| **快照** | 公式回归 | `pytest --snapshot-update` 首次生成 `compute_score` 边界值快照，后续比对 |

### 7.8 测试命令与 CI 集成

**本地命令**：

```powershell
# 后端
cd backend; .\venv\Scripts\Activate.ps1
pytest                          # 全量 + 覆盖率
pytest tests/test_report.py -k compute_score   # 仅得分公式
pytest --cov=app --cov-fail-under=80           # CI 模式

# 前端
cd frontend
npm test                        # watch 模式
npm run test:coverage           # 单次 + 覆盖率

# 端到端
cd frontend
npx playwright test             # 跑全部 E2E
npx playwright test e2e/challenge.spec.ts      # 仅闯关主链路
```

**CI 集成建议**（GitHub Actions / 华为云 CodeArts 流水线）：

```yaml
# .github/workflows/test.yml（示意）
jobs:
  backend-test:
    services:
      postgres: { image: postgres:17, env: { POSTGRES_PASSWORD: postgres }, ports: ['5432:5432'] }
    steps:
      - run: psql -U postgres -c "CREATE DATABASE opengauss_training_test;"
      - run: cd backend && pip install -r requirements.txt -r requirements-dev.txt
      - run: cd backend && pytest --cov=app --cov-fail-under=80
  frontend-test:
    steps:
      - run: cd frontend && npm ci
      - run: cd frontend && npm run test:coverage
  e2e:
    steps:
      - run: cd frontend && npx playwright install --with-deps
      - run: cd frontend && npx playwright test
```

- 验收条件：CI 三条 job 全绿；覆盖率低于阈值时 job 失败。

---

## 8. 边界与约束（DFX）

### 8.1 性能

- 后端全链路 async（asyncpg + httpx），避免阻塞事件循环
- 前端 3D 模型（.glb）由后端静态挂载 + Vite 代理，配合浏览器缓存；构建产物按视图代码分割
- 排行榜使用数据库视图预聚合，避免前端全量拉取
- LLM 流式输出（SSE）降低感知延迟；报告生成按 task 幂等去重，避免重复调用 LLM 浪费配额

### 8.2 可靠性与数据一致性

- 报告生成 UPSERT 语义（`(user_id, task_id)` 唯一约束），重试安全
- 阶段答题逐题持久化，刷新可断点恢复
- 完成任务标记与提交动作解耦为固定 taskId 参数，杜绝响应式漂移误标

### 8.3 安全

- 密码 bcrypt 哈希存储；JWT HS256 签发，生产必须更换 `JWT_SECRET`
- SQL 沙盒：每用户独立 schema 隔离 + 危险语句黑名单 + 多语句拦截 + 系统库保护 + 只读白名单 + 执行超时控制；业务表不可经沙盒访问
- CORS 白名单：仅放行开发端口（`config.py` 默认 5173/3000/127.0.0.1:5173，`.env` 可覆盖以纳入 5174）
- 敏感配置仅存 `backend/.env`，不入库不入前端

### 8.4 可维护性

- 全链路统一 UTF-8 编码
- ORM 单文件集中定义 15 模型，schemas 用 Pydantic 做出入参校验
- 15 个 `Task*Stages.vue` 采用统一模板（阶段导航/判定/上报三段式），新增关卡可复制改造

### 8.5 兼容性

- 数据库 PostgreSQL 17，兼容 openGauss 语义族，沙盒可真实执行 DDL/DML
- 前端仅支持桌面浏览器（不做移动端适配），需支持 WebGL（3D 渲染）

---

## 9. 成功标准

> 可量化的项目级验收标准。

1. **环境可复原**：按 `AGENTS.md` 流程从零复原后，`http://localhost:8001/health` 返回 `{"status":"ok"}`，`http://localhost:5174` 渲染 3D 太阳系主页。
   - 验收条件：全新机器执行复原流程 → 两个 URL 均通过。
2. **种子数据可见**：导入 `seed.sql` 后，前端闯关入口可见 15 个任务（5 关卡），3D 图谱可见行星节点。
   - 验收条件：`SELECT count(*) FROM tasks` = 15（种子 15 条，与 `TASK_NAMES` 15 个一致）；前端图谱非空。
3. **闯关主链路闭环**：学生可完成"登录 → 选关 → 三阶段作答 → SQL 实操判定 → AI 报告生成 → 关卡综合报告"全链路。
   - 验收条件：完成某任务三阶段 → 报告弹窗显示评分/用时/能力增益/AI 评语；全关卡完成 → 关卡综合报告流式生成。
4. **SQL 沙盒安全**：所有黑名单语句、多语句、系统库 DROP、只读越权均被拦截；不同用户沙盒互相隔离。
   - 验收条件：§6.2 全部 7 条规则的验收条件均通过。
5. **报告幂等**：同一用户同一任务重复生成报告不重复调用 LLM，返回同一报告。
   - 验收条件：连续两次生成 → LLM 调用计数为 1，两次返回 `id` 相同。
6. **AI 容错**：LLM 不可用时报告仍生成（降级文案），AI 助手失败可重试。
   - 验收条件：断开 LLM → 报告 `report_text` 为降级文案，`score` 按公式计算。
7. **3D 资源可加载**：`competition/` 下 `wholePlanets.glb`、`showroom.glb`、`personModel.glb` 经 `/gx` 可访问，3D 场景非空白。
   - 验收条件：三个 .glb 经 `http://localhost:8001/gx/<file>` 返回 200 + 二进制体。

---

## 10. 开放问题

### 10.1 问题总览与解决状态

| 编号 | 问题 | 责任主体 | 优先级 | 工作量(人天) | 状态 | 验证方式 |
|------|------|---------|--------|-------------|------|---------|
| O1 | 端口文档不一致（AGENTS.md/README.md/START_GUIDE.md/AGENT.md 记 8000，实际 8001） | 文档 | P1 | 0.5 | 待处理 | `grep -rn "8000" AGENTS.md README.md START_GUIDE.md AGENT.md` 无后端端口命中 |
| O2 | 任务数量文案不一致（seed.sql 15 条 + TASK_NAMES 15 个，但 ai.py/classes.py system prompt 写"14个任务"） | 后端 | P2 | 0.5 | 待处理 | `grep -rn "14个任务" backend/app` 无命中；AI 自述与 DB 一致 |
| O3 | 无自动化测试（前后端均无测试框架） | 后端+前端+DevOps | P1 | 5 | 待处理 | `pytest` 与 `npm run test:coverage` 全绿，覆盖率达标 |
| O4 | CORS 默认未含 5174（config.py 默认 5173/3000，靠 .env 覆盖） | 后端 | P2 | 0.25 | 待处理 | 删除 .env 的 CORS_ORIGINS 后前端 5174 跨域仍放行 |
| O5 | JWT_SECRET 为开发占位值（config.py 与 .env 均为 change-me-in-production...） | 后端+DevOps | P0 | 0.25 | 待处理 | `JWT_SECRET` 长度 ≥ 32 且非占位串；伪造 token 验签失败 |
| O6 | SQL 沙盒与业务库同实例（仅 search_path 隔离 schema） | 后端+DevOps | P2 | 3 | 待处理 | 沙盒连接独立演示库实例，业务库不可经沙盒 DDL 触达 |
| O7 | 教材 RAG 检索质量未评估 | 后端 | P3 | 3 | 待处理 | 评估集 top-k 命中率/相关性评分达标 |
| O8 | alembic 已引入但无迁移脚本（无 alembic.ini 与 alembic/ 目录） | 后端 | P2 | 1 | 待处理 | `alembic upgrade head` 可从空库建出 15 表 |
| O9 | 关卡扩展成本（15 个 Task*Stages.vue 模板复制） | 前端 | P3 | 5 | 待处理 | 新增关卡仅改配置文件，无新增 .vue |

> **补充发现 O10**（不在原 9 项内，记录备查）：`ChallengeReport` 模型（`models/base.py:81`）未声明 `(user_id, task_id)` 数据库唯一约束，§6.3 规则1的幂等去重仅靠应用层先查再插实现，并发下可能重复插入并重复调用 LLM。建议在 O3 测试落地时补加 `UniqueConstraint("user_id","task_id", name="uq_user_task_report")` 并新增 RP-05 并发用例（见 §7.2.3）。优先级 P1，工作量 0.5 人天，责任主体后端。

### 10.2 各问题解决方案

#### O1 — 端口文档统一为 8001

- **根因**：历史端口 8000 迁移至 8001 后，文档未同步。涉及 `AGENTS.md`（第 15/25/33/168/181-185/204-205/224/236/244 行）、`README.md`（第 17/63/77/78/82 行）、`START_GUIDE.md`（第 47/51 行）、`AGENT.md`（第 161/167 行）、`backend/scripts/test_api.py`（第 8/17/26 行硬编码 8000）。
- **修复步骤**：
  1. 全局替换上述文件中 `localhost:8000` → `localhost:8001`、`port=8000` → `port=8001`、`--port 8000` → `--port 8001`。
  2. `backend/scripts/test_api.py` 中 `port=8000` → `port=8001`，并补 `requests` 到 `requirements-dev.txt` 或改用 `httpx`。
  3. 在 `AGENTS.md` 顶部"技术栈"表格更新后端端口为 8001。
- **验收条件**：`grep -rn "8000" AGENTS.md README.md START_GUIDE.md AGENT.md backend/scripts/test_api.py` → 无后端端口相关命中（排除无关数字）。

#### O2 — 任务数量文案统一为 15

- **根因**：`seed.sql` 实际插入 **15 条**任务（1.1~5.2 全部，含 5.2 社区贡献），`report.py` 的 `TASK_NAMES` 亦 15 个；但 `ai.py:301` 与 `classes.py:393` 的 system prompt 文案写"14个任务"。**spec.md v1.0 中"seed.sql 14条"的描述亦误**，v1.1 已修正。
- **修复步骤**：
  1. `backend/app/api/v1/ai.py` 第 301 行 `14个任务` → `15个任务`。
  2. `backend/app/api/v1/classes.py` 第 393 行 `14个任务` → `15个任务`。
  3. 全局 `grep -rn "14个任务\|14 个任务" backend/` 确认无残留。
- **验收条件**：唤起 AI 助手询问"共有多少任务" → 回答 15；`SELECT count(*) FROM tasks` = 15。

#### O3 — 引入自动化测试

- **根因**：`requirements.txt` 无 pytest，`package.json` 无 test 脚本，无 conftest.py。
- **修复步骤**：
  1. 后端：新增 `requirements-dev.txt`（pytest/pytest-asyncio/pytest-cov/anyio）、`pytest.ini`、`tests/conftest.py`、`tests/factories.py`，按 §7.4 配置。
  2. 后端用例：`tests/test_report_score.py`（§7.2.1）、`tests/test_sql_safety.py`（§7.2.2）、`tests/test_report_idempotent.py`（§7.2.3）、`tests/test_auth_jwt.py`（§7.2.4）、`tests/test_sql_execute.py`（§7.2.5）。
  3. 前端：`package.json` 加 `test`/`test:coverage` 脚本与 vitest/@vue/test-utils/jsdom 依赖，加 `vitest.config.ts`，按 §7.5 配置；用例 `tests/api/http.spec.ts`、`tests/components/ReportModal.spec.ts` 等（§7.2.6）。
  4. E2E：加 `@playwright/test` 与 `playwright.config.ts`，用例 `e2e/*.spec.ts`（§7.2.7）。
  5. CI：加 `.github/workflows/test.yml` 或 CodeArts 流水线配置（§7.8）。
  6. 顺带修复 O10：`ChallengeReport` 加 `UniqueConstraint("user_id","task_id")`，补 RP-05 并发用例。
- **验收条件**：`pytest --cov=app --cov-fail-under=80` 与 `npm run test:coverage` 与 `npx playwright test` 三者全绿。

#### O4 — CORS 默认纳入 5174

- **根因**：`config.py:12` 默认 `["http://localhost:5173", "http://localhost:3000", "http://127.0.0.1:5173"]`，实际前端 5174；当前靠 `.env` 的 `CORS_ORIGINS` 覆盖。
- **修复步骤**：
  1. `backend/app/core/config.py` 第 12 行默认列表追加 `"http://localhost:5174"` 与 `"http://127.0.0.1:5174"`。
  2. `.env` 的 `CORS_ORIGINS` 可保留亦可删除（删除后仍靠默认放行）。
- **验收条件**：临时清空 `.env` 的 `CORS_ORIGINS`，前端 5174 → 后端 8001 跨域请求 `Access-Control-Allow-Origin` 含 5174，不报 CORS 错误。

#### O5 — JWT_SECRET 强制更换

- **根因**：`config.py:14` 与 `.env:9` 均为 `change-me-in-production-please-use-a-strong-random-secret`，公开仓库可读，令牌可伪造。
- **修复步骤**：
  1. 生产环境生成强随机串：`python -c "import secrets; print(secrets.token_urlsafe(48))"`。
  2. 通过环境变量 `JWT_SECRET` 注入（优先于 .env），.env 仅留开发占位。
  3. 启动时校验：`main.py` 加 `if settings.JWT_SECRET.startswith("change-me"): raise RuntimeError("JWT_SECRET 必须更换")`（仅生产环境，开发可绕过）。
- **验收条件**：生产启动时 `JWT_SECRET` 仍为占位串 → 启动失败并提示；用强随机串 → 启动成功；用旧 secret 签发的 token 在新 secret 下验签失败（401）。

#### O6 — SQL 沙盒独立演示库实例

- **根因**：`sql.py` 用 `app.core.database.engine`（业务库同一实例），仅 `SET search_path TO user_{id}, public` 做 schema 隔离；恶意 `CREATE DATABASE`/资源消耗可影响业务库。
- **修复步骤**：
  1. 新增配置 `SANDBOX_DATABASE_URL`（独立 PostgreSQL 实例或独立库 `opengauss_sandbox`）。
  2. `sql.py` 的 `ensure_user_schema`/`execute_sql_raw` 改用独立 engine（`create_async_engine(settings.SANDBOX_DATABASE_URL)`）。
  3. 业务库 `opengauss_training` 不再被沙盒 DDL 触达；沙盒实例可定期重建。
  4. 短期缓解（不换实例）：在 `check_sql_safety` 补 `CREATE DATABASE`/`CREATE TABLESPACE` 等资源类语句黑名单，并加执行超时（`SET statement_timeout`）。
- **验收条件**：沙盒执行 `CREATE DATABASE evil` → 在沙盒实例创建，业务实例无 `evil` 库；沙盒实例 CPU/内存耗尽不影响业务库可用性。

#### O7 — 教材 RAG 检索质量评估

- **根因**：`ai.py:search_textbook` 用 bge-m3 嵌入 + pgvector `<=>` 距离 top-k 检索，但无评估集，检索命中率/相关性未知。
- **修复步骤**：
  1. 构造评估集：50-100 条典型学生问题 + 期望命中的教材 chunk_id（人工标注）。
  2. 评估脚本 `backend/scripts/eval_rag.py`：对每问题跑 `search_textbook`，计算 top-1/3/5 命中率与平均距离。
  3. 调参：chunk 大小（当前未明确）、overlap、top-k（当前 limit=5）、距离阈值。
  4. 可选：引入混合检索（向量 + BM25 关键词）提升召回。
- **验收条件**：评估集 top-3 命中率 ≥ 70%；典型问题"什么是视图"命中含"CREATE VIEW"的 chunk。

#### O8 — 补充 alembic 迁移脚本

- **根因**：`requirements.txt` 有 `alembic==1.13.1`，但项目无 `alembic.ini`、无 `alembic/` 目录，表结构变更靠 `Base.metadata.create_all`，无版本化迁移与回滚。
- **修复步骤**：
  1. `cd backend && alembic init alembic` 生成目录与 `alembic.ini`。
  2. `alembic.ini` 配置 `sqlalchemy.url = postgresql://postgres:postgres@localhost:5432/opengauss_training`（或从 .env 读）。
  3. `alembic/env.py` 改为 `from app.models.base import Base; target_metadata = Base.metadata`，并支持 async。
  4. `alembic revision --autogenerate -m "init 15 tables"` 生成初始 revision。
  5. `main.py` 的 `create_all` 改为可选（开发保留，生产用 `alembic upgrade head`）。
- **验收条件**：空库 `alembic upgrade head` → 建出 15 表 + leaderboard 视图；`alembic downgrade -1` 可回滚；`alembic history` 可见版本链。

#### O9 — 关卡配置化扩展

- **根因**：`frontend/src/components/challenge/` 下 15 个 `Task{N}{M}Stages.vue`（Task11Stages.vue~Task52Stages.vue）为复制模板，新增关卡需复制改造，非配置驱动。
- **修复步骤**：
  1. 抽象通用 `TaskStagesGeneric.vue`：接收 `taskId`/`stages`（3 阶段配置：题型/题目/判定逻辑）/`onComplete` props，内部渲染阶段导航/判定/上报三段式。
  2. 关卡配置抽到 `src/data/taskConfigs.ts`：每个 taskId 对应 stages 数组（题型组件名 + props）。
  3. `ChallengeView.vue` 按 `taskId` 从配置查表渲染 `TaskStagesGeneric`，删除 15 个具体 .vue 或保留过渡。
  4. 新增关卡仅改 `taskConfigs.ts` + `seed.sql`，无新增 .vue。
- **验收条件**：新增任务 6.1 仅在 `taskConfigs.ts` 加一条配置 + seed.sql 加一条 → 前端可闯关，无新增 .vue 文件。

### 10.3 修复优先级与依赖关系

```
P0: O5 (JWT_SECRET) ── 上线前必须
P1: O1 (端口文档) → O3 (测试) → O10 (报告唯一约束，随 O3)
P2: O2 (任务文案) · O4 (CORS) · O6 (沙盒隔离) · O8 (alembic)
P3: O7 (RAG 评估) · O9 (关卡配置化)
```

- O3 依赖 O1（测试中端口需正确）；O10 随 O3 一并落地。
- O6 与 O8 可并行；O9 为长期重构，不阻塞上线。

---

## 附录：术语表

| 术语 | 定义 |
|------|------|
| 关卡（Level） | 5 个顶层主题分组（建库/数据操作/高级对象/安全/性能与社区），对应太阳系行星 |
| 子任务（Task） | 关卡下的具体闯关单元，ID 形如 `1.1`~`5.2`，共 15 个 |
| 阶段（Stage） | 每个子任务的 3 段作答（基础/进阶/挑战），三阶段全绿才算完成 |
| SQL 沙盒 | 每用户独立 schema `user_{user_id}` 内的 SQL 实操环境，隔离于业务表 |
| 闯关报告 | 单个子任务完成后的 AI 报告（评分 + 用时 + 错误 + 能力增益 + AI 评语） |
| 关卡综合报告 | 关卡内所有子任务完成后流式生成的关卡级综合报告 |
| 能力画像 | 五维能力雷达 + 进度/星数/学习时长聚合，由 `services/ability.py` 计算 |
| RAG | 教材知识库检索增强生成，bge-m3 嵌入 + top-k 检索注入 LLM 上下文 |