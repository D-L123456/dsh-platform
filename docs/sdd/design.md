# design.md — openGauss 数据库实训平台（3D 元宇宙独立版）技术设计

| 项目 | 内容 |
|------|------|
| 文档名称 | openGauss 数据库实训平台（3D 元宇宙独立版）技术设计文档 |
| 文档类型 | design.md（Spec-Driven Development 技术设计） |
| 版本 | v1.0 |
| 日期 | 2026-09-03 |
| 适用项目 | open2_3d（项目根：`D:\codearts\codearts_projects\open2_3d`） |
| 上游输入 | `docs/sdd/spec.md`、`AGENTS.md`、`output/HLD-OpenGauss-Training-Platform-3D-202609031209.md`、真实源码 |
| 设计范围 | 在 spec.md 描述的能力范围内，将"建什么"翻译为"怎么建"；不展开逐行实现 |

> 本文档面向后续 tasks.md 拆解与编码落地。所有结论均以真实源码位置为锚点；如与 spec.md 存在偏差，统一汇总至文末"设计澄清"章节。

---

# 一、需求与存量功能关系分析

## 1.1 需求功能与存量功能对比

> 匹配度判定依据：100% = 接口签名/业务规则/数据模型三者均与需求一致；75% = 主链路一致但边界/约束缺失；50% = 主链路存在但需扩展；25% = 仅有占位实现。

### 1.1.1 已实现功能

| 需求功能（spec.md §） | 存量功能 | 代码位置 | 匹配度 |
|---------|---------|---------|--------|
| §6.1 闯关体系 5 关卡 × 15 任务 × 3 阶段 | `TASK_NAMES` 15 条 + `TASK_BASE_TIMES` 15 条 + 15 个 `Task*Stages.vue` | `backend/app/api/v1/report.py:32-38`、`frontend/src/components/challenge/Task{11..52}Stages.vue` | 100% |
| §6.1.1 阶段断点续答 | `user_stage_answers` 表 + `(user_id, task_id, stage)` 唯一约束 + GET/POST/DELETE 端点 | `backend/app/models/base.py:67-78`、`backend/app/api/v1/task.py:226-277` | 100% |
| §6.1.3 完成标记与提交解耦固定 taskId | 路由参数 `task_id` 直接来自 URL 路径，`STAGE_COMPLETE_MARKER` 兜底 | `backend/app/api/v1/task.py:75-98` | 100% |
| §6.2.1 每用户独立 schema `user_{user_id}` | `user_schema_name()` + `ensure_user_schema()` 初始化 5 表 + 种子 | `backend/app/api/v1/sql.py:97-143` | 100% |
| §6.2.2 危险语句黑名单 | `DANGEROUS_PATTERNS` 9 条正则 + `check_sql_safety()` | `backend/app/api/v1/sql.py:10-20,119-132` | 100% |
| §6.2.3 系统库保护 | `PROTECTED_DATABASES` 4 库 + DROP DATABASE 拦截 | `backend/app/api/v1/sql.py:22,121-125` | 100% |
| §6.2.4 多语句拦截 | `sqlparse.split()` 检测分号多语句 | `backend/app/api/v1/sql.py:101-102,129-131` | 100% |
| §6.2.5 只读白名单 | `READ_ONLY_KEYWORDS` 5 关键字 + `_first_keyword()` | `backend/app/api/v1/sql.py:24,105-116,239-245` | 100% |
| §6.2.6 执行计数 | 成功执行后 `UPDATE users SET sql_exec_count = sql_exec_count + 1` | `backend/app/api/v1/sql.py:250-261` | 100% |
| §6.2.7 教学性错误透传 | `execute_sql_raw()` 异常分类前缀（语法错误/对象不存在/权限不足） | `backend/app/api/v1/sql.py:203-223` | 100% |
| §6.3 AI 闯关报告得分公式 | `compute_score()` 完整实现 time_bonus 分段 + accuracy_bonus | `backend/app/api/v1/report.py:49-62` | 100% |
| §6.3.1 报告幂等去重 | 先 `select(ChallengeReport)` 查重，已存在返回 `already_exists=true` | `backend/app/api/v1/report.py:143-162` | 75% |
| §6.3.2 LLM 失败降级 | `generate_report_text()` 重试 2 次 + 规则化降级文案 | `backend/app/api/v1/report.py:102-132` | 100% |
| §6.4 能力画像五维公式 | `calc_ability()` 关卡权重 {1:1.0, 2:1.5, 3:2.0, 4:2.5, 5:3.0} | `backend/app/services/ability.py:6-28` | 75% |
| §6.5.1 AI 上下文注入 | `get_user_learning_context()` 拼接进度/已完成/未完成/进阶分布 | `backend/app/api/v1/ai.py:47-109` | 100% |
| §6.5.2 AI 流式 SSE | `_stream_llm()` + `event_stream()` + `StreamingResponse(media_type="text/event-stream")` | `backend/app/api/v1/ai.py:152-214,440-454` | 100% |
| §6.6 教材 RAG 向量检索 | `search_textbook()` bge-m3 嵌入 + `<=>` 向量距离 top-k | `backend/app/api/v1/ai.py:112-149` | 75% |
| §6.7.1 班级邀请码 | `generate_class_code()` 6 位大写字母数字 + `classes.code` 唯一约束 | `backend/app/api/v1/classes.py:18-20`、`backend/app/models/base.py:219` | 100% |
| §6.7.3 排行榜分页 + 高亮当前用户 | `get_leaderboard()` 内存排序分页 + `is_me` 标记 | `backend/app/api/v1/leaderboard.py:14-117` | 75% |
| §2.5 JWT + bcrypt | `create_access_token()` HS256 + `hash_password()` bcrypt + 旧 MD5 兼容迁移 | `backend/app/core/security.py:17-44` | 100% |
| §5.1 前端 401 拦截跳登录 | axios response interceptor 401 → 清 token → 跳 `/` | `frontend/src/api/http.ts:16-29` | 100% |
| §3.6 /health 健康检查 | `@app.get("/health")` 返回 `{"status":"ok"}` | `backend/app/main.py:54-56` | 100% |
| §3.6 /gx 3D 静态资源挂载 | `app.mount("/gx", StaticFiles(directory=gx_dir))` 指向 `competition/` | `backend/app/main.py:39-42` | 100% |

### 1.1.2 需要扩展的功能

| 需求功能（spec.md §） | 存量功能 | 差异说明 | 扩展方向 |
|---------|---------|---------|---------|
| §6.3.1 报告 `(user_id, task_id)` 唯一约束去重 | 仅有应用层 `select` 查重，`challenge_reports` 表无数据库级唯一约束 | 并发请求可能绕过应用查重，重复调用 LLM、写入两份报告 | 在 `ChallengeReport` 上新增 `UniqueConstraint("user_id", "task_id", name="uq_user_task_report")`，配合 `INSERT ... ON CONFLICT DO NOTHING` 或保留应用查重 + DB 约束兜底 |
| §6.4 能力画像"五维能力雷达"（基础操作/查询优化/事务控制/安全防护/性能调优） | `ability.py` 仅产出标量 `progress`，未产出五维向量 | spec.md §6.4.1 要求五维雷达数据，存量只算总进度 | 在 `services/ability.py` 新增 `calc_ability_radar()`，按任务所属关卡映射到五维（关卡1→基础操作、关卡3→事务控制、关卡4→安全防护、关卡5→性能调优、关卡2→查询优化），返回 `{dimensions: [{name, value}], progress, stars, study_time, consecutive_days}` |
| §6.6 教材 RAG `document_chunks.embedding` 向量列 | `DocumentChunk` 模型无 `embedding` 列，但 `search_textbook()` SQL 引用 `dc.embedding <=> CAST(:emb AS vector)` | 查询会运行时报列不存在；需 pgvector 扩展 + embedding 列 + 入库时写入向量 | 在 `DocumentChunk` 增加 `embedding = Column(Vector(1024))`（bge-m3 输出 1024 维），`textbook.py` 导入时同步生成嵌入；安装 pgvector 扩展 `CREATE EXTENSION vector` |
| §6.7.3 排行榜使用数据库视图 `leaderboard` 预聚合 | `init.sql:100-112` 定义了 `leaderboard` 视图，但 `leaderboard.py` 实际走应用层内存排序，未用视图 | 视图字段（score/max_level/stars）与接口返回字段（task_scores/level_scores/completed_levels）不匹配，视图未被引用 | 二选一：(A) 扩展视图字段对齐接口契约；(B) 明确弃用视图，统一走应用层聚合并在文档/SQL 注释中标注。推荐 (B)，因接口需细粒度 task_scores，视图难表达 |
| §6.7.4 成就徽章弹窗 | `achievements`/`user_achievements` 表 + `BadgeAwardModal.vue` 存在，但解锁触发逻辑分散在前端各 `Task*Stages.vue` | 无集中式"条件达成→解锁→弹窗"服务，spec.md 要求"首个任务完成→弹窗"等规则化触发 | 抽取 `services/achievement.py` 集中判定（`condition_type` + `condition_value`），任务提交成功后调用，返回新解锁成就列表由前端弹窗 |
| §8.3 CORS 默认未含 5174 | `config.py:12` 默认 `["http://localhost:5173", "http://localhost:3000", "http://127.0.0.1:5173"]` | 实际前端跑 5174，依赖 `.env` 覆盖 | 将 `http://localhost:5174` 纳入默认白名单 |
| §8.4 alembic 已引入但无迁移脚本 | `requirements.txt` 含 alembic 1.13.1，但项目无 `alembic/` 目录 | 表结构变更靠 `Base.metadata.create_all`，无版本化迁移，`create_all` 不会 ALTER 已存在表 | 初始化 `alembic init alembic`，生成 baseline revision，后续表结构变更走 `alembic revision --autogenerate` |
| §6.1.4 关卡综合报告流式生成 | `report.py` 仅有单任务报告，无关卡级综合报告端点 | spec.md §6.1.4 要求全关卡完成时触发关卡综合报告（流式） | 新增 `POST /api/v1/reports/level/{level}/generate` 流式端点，聚合该关卡所有子任务报告摘要 → LLM 流式生成关卡综合评语 |
| §6.5.3 错误 SQL 点评 | `ai.py` 有通用 chat，无专用"错误 SQL 点评"端点 | spec.md §6.5.3 要求 SQL 报错后触发 AI 点评返回修改建议 | 复用 `ai.py` 的 `call_llm_stream`，新增 `POST /api/v1/ai/sql-review` 端点，入参 `{sql, error, task_id?}`，system prompt 限定为"SQL 错误点评导师" |

### 1.1.3 需要新增的功能或接口

按业务模块分组：

**A. 数据模型层（无存量）**
- A1 `ChallengeReport` 表级唯一约束 `uq_user_task_report(user_id, task_id)` — 保障 §6.3.1 幂等去重的数据库级兜底。
- A2 `DocumentChunk.embedding` 列（pgvector 1024 维）— 保障 §6.6 向量检索可执行。
- A3 `User.ability_radar` 缓存列（JSON）— 可选，缓存五维雷达避免每次重算。

**B. 服务层（无存量）**
- B1 `services/ability.py::calc_ability_radar()` — 输入用户已完成任务 + 报告得分，输出五维雷达 + 聚合指标。
- B2 `services/achievement.py::check_and_unlock()` — 输入 user_id + 触发事件（task_complete/level_complete），输出新解锁成就列表。
- B3 `services/level_report.py::generate_level_report_stream()` — 输入 user_id + level，聚合子任务报告，流式调 LLM 生成关卡综合报告。

**C. 路由层（无存量）**
- C1 `POST /api/v1/reports/level/{level}/generate` — 关卡综合报告流式端点（SSE）。
- C2 `POST /api/v1/ai/sql-review` — 错误 SQL 点评端点（SSE 或非流式）。
- C3 `GET /api/v1/user/{user_id}/ability` — 能力画像端点，返回五维雷达 + 进度/星数/学习时长/连续天数。

**D. 前端组件（无存量）**
- D1 关卡综合报告弹窗组件 — 复用 `ExperimentReportModal.vue` 模式，接收 SSE 流式内容。
- D2 五维雷达图组件 — 存量 `RadarChart.vue` 可复用渲染，但需对接新 `GET /user/{id}/ability` 数据源。

## 1.2 存量功能详细分析

### 1.2.1 SQL 沙盒（`backend/app/api/v1/sql.py`）

**接口契约**
- `POST /api/v1/sql/execute`：入参 `SqlExecuteRequest{sql, read_only, schema_name, user_id}`，出参 `SqlExecuteResponse{success, columns, rows, row_count, message, error, execution_time_ms}`。鉴权 `get_current_user_id`。
- `POST /api/v1/sql/execute-batch`：入参 `List[str]`，逐条安全检查 + 执行，返回 `{results: [...]}`。
- `POST /api/v1/sql/init-schema`：强制初始化当前用户沙盒 schema。

**业务规则**
1. 安全检查顺序：空语句 → `check_sql_safety`（DROP DATABASE 系统库 → 黑名单正则 → 多语句）→ 只读白名单 → `ensure_user_schema` → 执行。
2. schema 隔离：每用户 `user_{user_id}`，执行前 `SET search_path TO {schema}, public`。
3. AUTOCOMMIT 关键字（CREATE/DROP/ALTER DATABASE、TABLESPACE）走 `asyncpg.connect()` 裸连接，绕过 SQLAlchemy 事务。
4. 错误分类：`already exists` → 转成功提示；`syntax error`/`does not exist`/`permission denied` → 加中文前缀透传。

**约束**
- `schema_name` 入参默认 `bank_schema` 但实际未使用（执行时强制 `user_{user_id}`），存在入参误导，建议移除或对齐。
- 无执行超时控制（spec.md §8.3 提及"执行超时控制"但代码未实现），长查询会阻塞事件循环。
- `user_id` 入参与 JWT 中 `current_user_id` 冗余且未校验一致性，存在越权风险（应以 JWT 为准）。

### 1.2.2 AI 报告生成（`backend/app/api/v1/report.py`）

**接口契约**
- `POST /api/v1/reports/generate`：入参 `ReportGenerateRequest{task_id, time_cost, stage_times, mistakes, stage_mistakes}`，出参报告对象 + `already_exists` 标记。鉴权 `get_current_user_id`。
- `GET /api/v1/reports/user/{user_id}`：列表查询，无鉴权（潜在越权，建议加鉴权或仅限本人/教师）。
- `GET /api/v1/reports/user/{user_id}/task/{task_id}`：单任务报告查询。

**业务规则**
1. 幂等：先 `select(ChallengeReport).where(user_id, task_id)`，命中则直接返回 `already_exists=true`，不调 LLM。
2. 得分：`compute_score(task_id, time_cost, mistakes)` → `min(100, 60 + time_bonus + accuracy_bonus)`。
3. LLM 调用：`generate_report_text()` 重试 2 次（`httpx.AsyncClient(timeout=120)`），失败返回规则化降级文案。
4. prompt 约束：80-120 字、亲切鼓励、零失误且 score≥80 以鼓励为主、有错误给 1-2 条建议。

**约束**
- 应用层查重无数据库唯一约束兜底，并发请求可能重复写入（见 §1.1.2）。
- `time_cost`/`mistakes` 由前端上报，无服务端校验/防篡改，学生可伪造低用时高得分。
- `GET /reports/user/{user_id}` 无鉴权，任何登录用户可查任何人报告。

### 1.2.3 AI 助手流式对话（`backend/app/api/v1/ai.py`）

**接口契约**
- `POST /api/v1/ai/chat`：入参 `ChatRequest{messages, stream}`，`stream=true` 返回 `StreamingResponse(media_type="text/event-stream")`，SSE 格式 `data: {"content": "..."}\n\n`，结束 `data: [DONE]\n\n`。鉴权 `get_optional_user_id`（可选，未登录返回 user_id=1）。

**业务规则**
1. 上下文注入：`get_user_learning_context()` 拼接用户基本信息 + 各进阶完成情况 + 已完成/未完成任务清单。
2. 教材 RAG：`search_textbook(last_user_msg, db, limit=5)` → bge-m3 嵌入 → `<=>` 向量距离 top-5 chunk。
3. 网络搜索：消息含 `[网络搜索]` 标记时调 `search_web()`。
4. system prompt 模板：`SYSTEM_PROMPT_TEMPLATE` 含项目架构/数据库结构/闯关体系/7 种游戏组件/SQL 验证机制/职责/工具策略/页面跳转规则/回答要求。
5. 流式重试 3 次，失败 yield 降级文案"AI服务暂时不可用"。

**约束**
- thinking 过程过滤：检测 `Thinking Process:` 跳过思考段，仅输出正文。
- 工具调用禁用：system prompt 明确禁止声称调用 web_search/sql_execute 等工具，禁止输出 tool_calls JSON。
- 页面跳转：回复末尾可插入 `{"action": "nav", "label": "...", "url": "..."}` JSON 块引导前端路由。

### 1.2.4 任务提交与进度聚合（`backend/app/api/v1/task.py` + `services/ability.py`）

**接口契约**
- `GET /api/v1/tasks/`：返回 `List[TaskGroup]`，按 level 分组。
- `POST /api/v1/tasks/{task_id}/submit`：入参 `TaskSubmit{sql_code, ...}`，鉴权 `get_current_user_id`。
- `GET/POST/DELETE /api/v1/tasks/user/{user_id}/stage-answers`：阶段答题 CRUD。

**业务规则**
1. 提交判定：`sql_code == "stages-complete"` → 直接视为正确（前端三阶段全绿兜底）；否则 `validate_sql()` 关键字匹配。
2. 幂等：已存在 `UserTask` 且 `is_correct=True` → 直接返回"任务已完成"。
3. 进度聚合：`update_user_progress()` → `calc_ability()` 按关卡权重加权 → 写 `user.progress`。
4. 星数累加：`user.stars += TASK_REWARDS[task_id]['total']`。
5. 学习时长：固定 `+1800` 秒（30 分钟/任务），非真实用时。
6. 连续学习天数：`last_study_date` 间隔 1 天 → `consecutive_days++`；间隔 >1 天 → 重置为 1。

**约束**
- `validate_sql()` 仅做关键字前缀匹配，不真实执行 SQL 验证（如 `CREATE DATABASE` 开头即判对），易绕过；真实执行验证在 SQL 沙盒端点完成。
- `stage-answers` 端点无鉴权，`user_id` 由路径参数提供，任何登录用户可写他人阶段答题（越权风险）。
- `total_study_time` 固定 +1800 与真实用时脱钩，排行榜"学习时长"维度失真。

### 1.2.5 认证与安全（`backend/app/core/security.py` + `auth.py`）

**接口契约**
- `POST /api/v1/auth/login`：入参 `LoginRequest{username, password}`，出参 `AuthResponse{success, user_id, name, username, role, token}`。
- `POST /api/v1/auth/register`：入参 `RegisterRequest{username, password, name, role}`。
- `GET /api/v1/auth/me`：鉴权 `get_current_user`，返回当前用户信息。

**业务规则**
1. 密码哈希：`bcrypt.hashpw()`；旧 MD5（32 位十六进制）兼容验证 + 登录时自动迁移为 bcrypt。
2. JWT：HS256，payload `{sub, role, exp, iat}`，有效期 `ACCESS_TOKEN_EXPIRE_HOURS=24`。
3. 鉴权依赖：`get_current_user`（返回 User 对象）、`get_current_user_id`（返回 int）、`get_optional_user_id`（未登录返回 1）。

**约束**
- `JWT_SECRET` 默认为开发占位值 `change-me-in-production-...`，生产必须更换。
- `get_optional_user_id` 未登录返回 user_id=1，若 id=1 为管理员/教师则 AI 助手可被匿名用户越权调用。
- 无 refresh token 机制，24 小时后强制重新登录。

---

# 二、增量设计方案

## 2.1 实现模型

### 2.1.1 上下文视图

```plantuml
@startuml context
skinparam rectangle {BackgroundColor #F8F9FA BorderColor #6C757D}
skinparam interface {BackgroundColor #FFF3CD BorderColor #FFC107}

actor "学生/教师" as User
rectangle "浏览器 (桌面端)\nVue3 + Three.js" as Browser {
  interface "/  3D 主页" as Home
  interface "/challenge/:lv/:idx" as Challenge
  interface "/knowledge-graph" as KG
  interface "/leaderboard" as LB
}

rectangle "FastAPI 后端\n0.0.0.0:8001" as Backend {
  interface "/api/v1/*" as API
  interface "/gx/* (3D 静态)" as GX
  interface "/static/*" as Static
  interface "/health" as Health
}

database "PostgreSQL 17\nopengauss_training:5432" as DB {
  rectangle "public schema\n15 业务表 + leaderboard 视图" as PublicSchema
  rectangle "user_{id} schema\n5 银行表 + 种子" as UserSchema
}

cloud "ModelArts MaaS" as MaaS {
  interface "qwen3-32b LLM\nchat/completions" as LLM
  interface "bge-m3 Embedding\nembeddings" as Embed
}

User --> Browser
Browser --> API : axios + JWT Bearer\nbaseURL=/api/v1
Browser --> GX : .glb 模型加载\nVite 代理 → 8001
Backend --> DB : asyncpg\nsearch_path=user_{id},public
Backend --> MaaS : httpx async\nSSE 流式 / 非流式
Backend --> LLM : 报告生成 + AI 助手 + 错误点评
Backend --> Embed : 教材 RAG 入库 + 检索

@enduml
```

**交互说明**
- 浏览器 ↔ 后端：所有业务 API 走 `/api/v1` 前缀，JWT Bearer 鉴权；3D 模型走 `/gx` 静态挂载；开发环境 Vite 代理 5174→8001。
- 后端 ↔ 数据库：业务表在 `public` schema，SQL 沙盒在 `user_{id}` schema，连接级 `search_path=bank_schema,public` + 执行前 `SET search_path TO user_{id},public`。
- 后端 ↔ MaaS：LLM 走 `https://api.modelarts-maas.com/v2/chat/completions`（流式 SSE / 非流式），Embedding 走 `/v1/embeddings`；httpx async + 重试 + 降级。
- 调用频率：3D 模型一次性加载 + 浏览器缓存；业务 API 按用户操作触发；LLM 调用受报告幂等去重 + 重试上限约束。

### 2.1.2 服务/组件总体架构

```plantuml
@startuml architecture
skinparam component {BackgroundColor #E3F2FD BorderColor #1976D2}
skinparam package {BackgroundColor #FAFAFA BorderColor #BDBDBD}

package "前端 (frontend/, 5174)" as FE {
  component [MetaverseView\n登录注册 + 3D 入口] as MV
  component [ChallengeView\n闯关容器] as CV
  component [KnowledgeGraphView\n3D 太阳系图谱] as KGV
  component [KnowledgeView\n知识详情] as KV
  component [LeaderboardView\n排行榜] as LV

  package "challenge 组件 (15)" as CH {
    component [Task11Stages..Task52Stages\n阶段导航/判定/上报三段式] as Tasks
  }
  package "game 组件 (7)" as GM {
    component [SqlPlayground] as GP1
    component [SecurityScanner] as GP2
    component [BusinessFlow] as GP3
    component [DataDetective] as GP4
    component [QueryBuilder] as GP5
    component [EventChain] as GP6
    component [ConceptExplorer] as GP7
  }
  package "common 组件 (12)" as CM {
    component [ChallengeReportModal\n报告弹窗] as CRM
    component [AIAssistant\nAI 助手] as AIA
    component [StreamMarkdown\n流式 Markdown] as SMD
    component [BadgeAwardModal\n徽章弹窗] as BAM
  }
  component [KnowledgeGraph3D\n3D 渲染核心] as KG3D
  component [Pinia stores\nuser/task/knowledge] as Stores
  component [api/http.ts\naxios + 401 拦截] as Http
}

package "后端 (backend/, 8001)" as BE {
  component [main.py\nFastAPI 入口 + CORS + 挂载] as Main
  package "core" as Core {
    component [config.py\npydantic-settings] as Cfg
    component [database.py\nasync engine] as DBE
    component [security.py\nJWT + bcrypt] as Sec
  }
  package "api/v1 (11 路由)" as API {
    component [auth] as R1
    component [user] as R2
    component [task] as R3
    component [knowledge] as R4
    component [leaderboard] as R5
    component [textbook] as R6
    component [ai] as R7
    component [sql] as R8
    component [classes] as R9
    component [egg] as R10
    component [report] as R11
  }
  package "services" as Svc {
    component [ability.py\n能力聚合] as AbS
  }
  package "models" as Mdl {
    component [base.py\n15 ORM 模型] as ORM
  }
  package "schemas" as Sch {
    component [Pydantic v2\nai/task/user] as Pyd
  }
}

database "PostgreSQL\nopengauss_training" as PG
cloud "ModelArts MaaS" as MAAS

MV --> Http
CV --> Tasks
Tasks --> GP1
Tasks --> GP2
Tasks --> GP3
Tasks --> GP4
Tasks --> GP5
Tasks --> GP6
Tasks --> GP7
CV --> CRM
CV --> AIA
AIA --> SMD
KGV --> KG3D
KG3D --> Http : /gx .glb
Stores --> Http

Main --> API
API --> Core
API --> Svc
API --> ORM
API --> Pyd
API --> PG
R7 --> MAAS
R6 --> MAAS
R8 --> PG : user_{id} schema
AbS --> ORM

@enduml
```

**模块职责**
- **前端 5 视图**：`MetaverseView`（登录注册 + 3D 跳转）、`ChallengeView`（闯关容器，挂载 `Task*Stages`）、`KnowledgeGraphView`（3D 太阳系）、`KnowledgeView`（知识详情）、`LeaderboardView`（排行榜）。
- **前端 3 类组件**：`challenge/`（15 个 `Task*Stages.vue`，阶段导航/判定/上报三段式统一模板）、`game/`（7 种游戏化交互：SQL 终端、漏洞扫描、业务流程、数据侦探、查询反推、事件链、概念探索）、`common/`（12 个通用：报告弹窗、AI 助手、流式 Markdown、徽章弹窗、模态等）。
- **后端 11 路由**：按资源拆分，统一前缀 `/api/v1`，鉴权依赖注入（`get_current_user` / `get_current_user_id` / `get_optional_user_id`）。
- **后端 services**：`ability.py` 能力聚合（标量进度 + 待扩展五维雷达），`achievement.py`（待新增）、`level_report.py`（待新增）。
- **后端 models**：15 个 ORM 模型集中定义于 `models/base.py`，SQLAlchemy 2.0 async 风格。
- **后端 schemas**：Pydantic v2 入出参校验，按资源拆分（ai/task/user）。

### 2.1.3 实现设计文档

#### 2.1.3.1 闯关主链路状态机

```plantuml
@startuml challenge_state
skinparam state {BackgroundColor #E8F5E9 BorderColor #4CAF50}

[*] --> 未开始
未开始 --> 阶段1作答中 : 进入任务
阶段1作答中 --> 阶段1通过 : 判定正确 + POST stage-answers
阶段1作答中 --> 阶段1作答中 : 判定失败 (重试)
阶段1通过 --> 阶段2作答中 : 自动进入
阶段2作答中 --> 阶段2通过 : 判定正确 + POST stage-answers
阶段2通过 --> 阶段3作答中 : 自动进入
阶段3作答中 --> 阶段3通过 : 判定正确 + POST stage-answers
阶段3通过 --> 任务提交中 : 三阶段全绿
任务提交中 --> 任务完成 : POST /tasks/{id}/submit\n(sql_code="stages-complete")
任务完成 --> 报告生成中 : POST /reports/generate
报告生成中 --> 报告已生成 : LLM 成功 / 降级文案
报告已生成 --> 关卡判定 : 检查同关卡任务是否全完成
关卡判定 --> 关卡综合报告 : 全完成 → 流式生成
关卡判定 --> [*] : 未全完成
关卡综合报告 --> [*] : 徽章弹窗

note right of 阶段1作答中
  断点续答：刷新页面
  GET stage-answers 恢复
end note

note right of 任务提交中
  固定 taskId 参数
  杜绝响应式漂移
end note

note right of 报告生成中
  幂等：(user_id, task_id) 去重
  已存在 → already_exists=true
end note

@enduml
```

**触发条件与处理策略**
- 阶段判定正确 → `POST /tasks/user/{uid}/stage-answers`（UPSERT 语义，`(user_id, task_id, stage)` 唯一约束）。
- 三阶段全绿 → 前端触发 `POST /tasks/{task_id}/submit`，`sql_code="stages-complete"` 兜底标记。
- 任务完成 → 前端触发 `POST /reports/generate`，服务端查重 → LLM/降级 → 落库。
- 关卡全完成 → 前端触发 `POST /reports/level/{level}/generate`（待新增），流式生成关卡综合报告 + 徽章弹窗。

#### 2.1.3.2 SQL 沙盒执行流程

```plantuml
@startuml sql_flow
start
:接收 SQL + read_only + JWT user_id;
:空语句检查;
if (空?) then (是)
  :返回 400;
  stop
else (否)
endif
:check_sql_safety();
if (DROP DATABASE 系统库?) then (是)
  :返回 "禁止删除系统数据库";
  stop
elseif (命中黑名单正则?) then (是)
  :返回 "危险操作被拦截";
  stop
elseif (多语句?) then (是)
  :返回 "禁止执行多条SQL语句";
  stop
else (否)
endif
if (read_only?) then (是)
  :_first_keyword();
  if (∈ {SELECT,EXPLAIN,SHOW,DESCRIBE,WITH}?) then (否)
    :返回 "只读模式仅允许...";
    stop
  else (是)
  endif
else (否)
endif
:ensure_user_schema(user_id);
:SET search_path TO user_{id}, public;
if (AUTOCOMMIT 关键字?) then (是)
  :asyncpg 裸连接执行;
else (否)
  :SQLAlchemy text() 执行;
endif
if (成功?) then (是)
  :UPDATE users SET sql_exec_count++;
  :返回 columns/rows/message;
else (否)
  :错误分类前缀 (语法/对象不存在/权限);
  :返回 error;
endif
stop
@enduml
```

#### 2.1.3.3 AI 助手流式 + RAG 流程

```plantuml
@startuml ai_flow
start
:接收 ChatRequest + JWT (可选);
:get_user_learning_context(user_id);
:提取 last_user_msg;
:search_textbook(last_user_msg) via bge-m3;
if (含 [网络搜索]?) then (是)
  :search_web(query);
else (否)
endif
:拼装 system_prompt\n(项目架构+闯关体系+用户数据+教材+网络);
if (stream?) then (是)
  :StreamingResponse SSE;
  :_stream_llm() 逐块 yield;
  :过滤 Thinking Process;
  :data: {"content": chunk};
  :data: [DONE];
else (否)
  :聚合 chunks → {content: "..."};
endif
stop
@enduml
```

#### 2.1.3.4 报告生成幂等去重事务设计

```plantuml
@startuml report_tx
start
:BEGIN;
:SELECT * FROM challenge_reports\nWHERE user_id=? AND task_id=?;
if (存在?) then (是)
  :COMMIT;
  :返回 already_exists=true;
  stop
else (否)
endif
:score = compute_score(task_id, time_cost, mistakes);
:report_text = generate_report_text()\n(LLM 重试 2 次 / 降级);
:INSERT INTO challenge_reports\n(user_id, task_id, score, report_text, ...);
note right
  数据库级唯一约束
  uq_user_task_report(user_id, task_id)
  兜底并发去重
end note
:COMMIT;
:返回报告对象;
stop
@enduml
```

## 2.2 接口设计

### 2.2.1 总体设计

**统一约定**
- 前缀：`/api/v1`
- 鉴权：`Authorization: Bearer <JWT>`（HS256，24h 有效期）；未鉴权端点标注"无"；可选鉴权标注"可选"。
- 错误格式：FastAPI 默认 `{detail: "..."}`
- SSE 格式：`data: {json}\n\n`，结束 `data: [DONE]\n\n`
- 编码：UTF-8 全链路

**接口分类与稳定性**

| 路由分组 | 前缀 | 鉴权 | 稳定性 | 说明 |
|---------|------|------|--------|------|
| auth | `/api/v1/auth` | 无/必选 | 稳定 | 登录/注册/当前用户 |
| user | `/api/v1/user` | 路径 user_id | 稳定 | 用户信息/统计/重置 |
| task | `/api/v1/tasks` | 必选/无 | 稳定 | 任务列表/提交/阶段答题 |
| knowledge | `/api/v1/knowledge` | 无 | 稳定 | 知识图谱/节点详情 |
| leaderboard | `/api/v1/leaderboard` | 无 | 稳定 | 排行榜分页 |
| textbook | `/api/v1/textbook` | 无 | 实验 | 教材章节/搜索 |
| ai | `/api/v1/ai` | 可选 | 稳定 | AI 助手流式对话 |
| sql | `/api/v1/sql` | 必选 | 稳定 | SQL 沙盒执行 |
| classes | `/api/v1/classes` | 必选 | 稳定 | 班级管理/学情分析 |
| egg | `/api/v1/egg` | 可选 | 实验 | 课程/竞赛/职业推荐 |
| report | `/api/v1/reports` | 必选/无 | 稳定 | 闯关报告生成/查询 |
| **reports/level**（新增） | `/api/v1/reports/level` | 必选 | 实验 | 关卡综合报告流式 |
| **ai/sql-review**（新增） | `/api/v1/ai/sql-review` | 必选 | 实验 | 错误 SQL 点评 |
| **user/{id}/ability**（新增） | `/api/v1/user/{id}/ability` | 必选 | 稳定 | 五维能力画像 |

### 2.2.2 接口清单

#### 2.2.2.1 auth 认证

```python
POST /api/v1/auth/login
  入参: {username: str, password: str}
  出参: {success: bool, user_id: int, name: str, username: str, role: str, token: str, error: str}
  前置: 用户存在且密码正确
  后置: 返回 JWT；旧 MD5 密码自动迁移为 bcrypt
  异常: 用户名不存在 / 密码错误 → success=false

POST /api/v1/auth/register
  入参: {username: str, password: str, name: str, role: str = "student"}
  出参: 同 login
  前置: username 未被占用
  后置: 创建用户 + 返回 JWT
  异常: 用户名已存在 → success=false

GET /api/v1/auth/me  [鉴权]
  出参: {id, username, name, role, class_name, direction, progress, stars, total_study_time, consecutive_days}
```

#### 2.2.2.2 sql SQL 沙盒

```python
POST /api/v1/sql/execute  [鉴权]
  入参: {sql: str, read_only: bool = False, schema_name: str = "bank_schema", user_id: int = 0}
  出参: {success, columns: List[str], rows: List[List[Any]], row_count, message, error, execution_time_ms}
  前置: JWT 有效；SQL 通过安全检查
  后置: 成功则 sql_exec_count++；首次执行自动初始化 user_{id} schema
  异常: 危险操作/多语句/系统库/只读越权 → success=false + error 分类前缀
  注: schema_name/user_id 入参冗余，实际以 JWT user_id 为准（待清理）

POST /api/v1/sql/execute-batch  [鉴权]
  入参: List[str]
  出参: {results: List[SqlExecuteResponse]}
  注: 逐条安全检查 + 执行，跳过空行/注释行

POST /api/v1/sql/init-schema  [鉴权]
  出参: {success, message: "您的工作区初始化完成（Schema: user_{id}）"}
```

#### 2.2.2.3 task 任务与阶段答题

```python
GET /api/v1/tasks/
  出参: List[{level: int, title: str, stars: int, tasks: List[TaskResponse]}]

GET /api/v1/tasks/{task_id}
  出参: TaskResponse {id, name, level, description, hint, knowledge_points, template, stars}

POST /api/v1/tasks/{task_id}/submit  [鉴权]
  入参: {sql_code: str, ...}
  出参: {message, is_correct: bool, reward: {base, bonus, total} | null}
  特殊: sql_code="stages-complete" → 三阶段全绿兜底，直接判正确
  后置: 正确则 update_user_progress + stars += reward.total + total_study_time += 1800 + 连续天数更新

GET /api/v1/tasks/user/{user_id}/completed
  出参: {completed_tasks: List[str]}

GET /api/v1/tasks/user/{user_id}/stage-answers?task_id=
  出参: {answers: List[{task_id, stage, sql_code, is_correct}]}

POST /api/v1/tasks/user/{user_id}/stage-answers
  入参: {user_id, task_id, stage: int, sql_code, is_correct: bool = True}
  后置: UPSERT（(user_id, task_id, stage) 唯一约束）
  注: 待加鉴权校验 user_id == JWT user_id

DELETE /api/v1/tasks/user/{user_id}/stage-answers?task_id=&stage=
  后置: 删除指定阶段答题（可批量删某 task 全阶段）
```

#### 2.2.2.4 report 闯关报告

```python
POST /api/v1/reports/generate  [鉴权]
  入参: {task_id: str, time_cost: int, stage_times: dict, mistakes: int, stage_mistakes: dict}
  出参: {id, task_id, time_cost, score, mistakes, report_text, stage_times, stage_mistakes, created_at, already_exists?: bool}
  幂等: (user_id, task_id) 已存在 → 返回已有 + already_exists=true，不调 LLM
  降级: LLM 重试 2 次失败 → report_text 为规则化文案，score 仍按公式计算

GET /api/v1/reports/user/{user_id}?limit=20
  出参: {reports: List[报告对象 + task_name]}

GET /api/v1/reports/user/{user_id}/task/{task_id}
  出参: {report: 报告对象 | null}

POST /api/v1/reports/level/{level}/generate  [鉴权, 新增, SSE]
  入参: {user_id: int}
  出参: StreamingResponse (text/event-stream)
  前置: 该关卡所有子任务已完成
  逻辑: 聚合该关卡所有子任务报告摘要 → LLM 流式生成关卡综合评语
```

#### 2.2.2.5 ai AI 助手

```python
POST /api/v1/ai/chat  [可选鉴权]
  入参: {messages: List[{role, content}], stream: bool}
  出参(stream=true): StreamingResponse SSE
       data: {"status": "connected"}
       data: {"content": "chunk"}
       data: [DONE]
  出参(stream=false): {content: str}
  上下文: 注入用户学习画像 + 教材 RAG top-5 + 网络搜索(若标记)
  降级: 流式重试 3 次失败 → yield "AI服务暂时不可用"

POST /api/v1/ai/sql-review  [鉴权, 新增, SSE]
  入参: {sql: str, error: str, task_id?: str}
  出参: StreamingResponse SSE
  逻辑: system prompt 限定为"SQL 错误点评导师"，针对 error 给修改建议
```

#### 2.2.2.6 user 用户与能力画像

```python
GET /api/v1/user/{user_id}
  出参: UserResponse {id, username, name, class_name, direction, role, progress, stars, ...}

PUT /api/v1/user/{user_id}
  入参: UserUpdate (部分字段)
  后置: 更新用户信息

POST /api/v1/user/{user_id}/reset
  后置: 删除 UserTask + progress/stars/study_time/consecutive_days 归零

GET /api/v1/user/{user_id}/stats
  出参: UserStats {completed_count, total_score, ability_radar, ...}

GET /api/v1/user/{user_id}/ability  [新增]
  出参: {
    dimensions: [{name: "基础操作", value: int}, ...5 项],
    progress: int, stars: int, total_study_time: int, consecutive_days: int
  }
  逻辑: services/ability.py::calc_ability_radar()
```

#### 2.2.2.7 其余路由（简表）

| 路由 | 主要端点 | 说明 |
|------|---------|------|
| knowledge | `GET /` 知识图谱、`GET /{node_id}` 节点详情 | 无鉴权 |
| leaderboard | `GET /?page=&size=&user_id=&scope=` | 分页 + 高亮 is_me |
| textbook | `GET /chapter/{node_id}`、`GET /search?q=` | 教材 RAG 检索 |
| classes | `POST /` 创建、`POST /join` 加入、`GET /{id}/members`、`GET /{id}/analysis` 学情 | 教师鉴权 |
| egg | `POST /course`、`POST /competition`、`POST /career` | 流式推荐 |

## 2.3 数据模型

### 2.3.1 设计目标

1. **支持的业务场景**：闯关体系（5 关卡 × 15 任务 × 3 阶段）、SQL 沙盒（每用户独立 schema）、AI 报告（幂等去重）、能力画像（五维雷达）、教材 RAG（章节/小节/图片/向量分块）、班级管理、排行榜、成就徽章。
2. **性能/容量**：业务表预估 <10 万行/表；`document_chunks` 向量检索走 pgvector ANN 索引；排行榜应用层聚合（避免复杂视图）。
3. **兼容策略**：`Base.metadata.create_all` 自动建表 + `seed.sql` 种子；alembic 待补版本化迁移；旧 MD5 密码登录时自动迁移为 bcrypt。

### 2.3.2 模型实现

```plantuml
@startuml erd
skinparam class {BackgroundColor #FFFDE7 BorderColor #FBC02D}
hide circle

class User {
  id: Integer PK
  username: String(50) UNIQUE
  name: String(50)
  password_hash: String(255)
  class_name: String(100)
  direction: String(50)
  role: String(10)
  progress: Integer
  stars: Integer
  total_study_time: Integer
  consecutive_days: Integer
  last_study_date: Date
  sql_exec_count: Integer
  growth_data: Text (JSON)
  ai_recommend_cache: Text
  ai_name / ai_avatar
  guide_done: Boolean
  created_at / updated_at: DateTime
}

class Task {
  id: String(10) PK
  name: String(100)
  level: Integer
  description / hint / template: Text
  knowledge_points: Text[]
  stars: Integer
}

class UserTask {
  id: Integer PK
  user_id: Integer FK
  task_id: String(10) FK
  sql_code: Text
  is_correct: Boolean
  completed_at: DateTime
  --
  UNIQUE(user_id, task_id)
}

class UserStageAnswer {
  id: Integer PK
  user_id: Integer FK
  task_id: String(10)
  stage: Integer
  sql_code: Text
  is_correct: Boolean
  attempt_count: Integer
  completed_at: DateTime
  --
  UNIQUE(user_id, task_id, stage)
}

class ChallengeReport {
  id: Integer PK
  user_id: Integer FK
  task_id: String(10)
  time_cost: Integer
  stage_times: JSON
  mistakes: Integer
  stage_mistakes: JSON
  score: Integer
  report_text: Text
  created_at: DateTime
  --
  待新增: UNIQUE(user_id, task_id)
}

class KnowledgeNode {
  id: String(10) PK
  name: String(100)
  level / stars: Integer
  prerequisite: String(200)
  description / content / goal: Text
  parent_id: String(10)
  branch_id: Integer
}

class Achievement {
  id: Integer PK
  name: String(100)
  description: Text
  icon: String(10)
  condition_type: String(50)
  condition_value: Integer
}

class UserAchievement {
  id: Integer PK
  user_id: Integer FK
  achievement_id: Integer FK
  unlocked_at: DateTime
  --
  UNIQUE(user_id, achievement_id)
}

class LearningResource {
  id: Integer PK
  knowledge_id: String(10) FK
  resource_type: String(20)
  title: String(200)
  url / description: Text
}

class TextbookChapter {
  id: Integer PK
  chapter_number: Integer
  title: Text
  content_md: Text
  node_ids: Text[]
  source_file: Text
}

class TextbookSection {
  id: Integer PK
  chapter_id: Integer FK
  section_number: Text
  title: Text
  content_md: Text
  node_ids: Text[]
  position_index: Integer
}

class TextbookImage {
  id: Integer PK
  chapter_id: Integer FK
  image_key: Text
  caption: Text
  position_index: Integer
}

class DocumentChunk {
  id: Integer PK
  chapter_id: Integer FK
  node_id: Text
  chunk_text: Text
  chunk_index: Integer
  --
  待新增: embedding: Vector(1024)
}

class Class {
  id: Integer PK
  name: String(100)
  code: String(6) UNIQUE
  teacher_id: Integer FK
}

class ClassMember {
  id: Integer PK
  class_id: Integer FK
  user_id: Integer FK
  joined_at: DateTime
  --
  UNIQUE(class_id, user_id)
}

User "1" --> "*" UserTask : tasks
User "1" --> "*" UserAchievement : achievements
User "1" --> "*" ChallengeReport : reports
Task "1" --> "*" UserTask : user_tasks
Achievement "1" --> "*" UserAchievement : user_achievements
KnowledgeNode "1" --> "*" LearningResource : resources
TextbookChapter "1" --> "*" TextbookSection : sections
TextbookChapter "1" --> "*" TextbookImage : images
TextbookChapter "1" --> "*" DocumentChunk : chunks
Class "1" --> "*" ClassMember : members
User "1" --> "*" Class : teacher

@enduml
```

**对象关系与约束**
- **User ↔ Task**：通过 `UserTask` 多对多，`(user_id, task_id)` 唯一约束保证一用户一任务一记录。
- **User ↔ UserStageAnswer**：`(user_id, task_id, stage)` 唯一约束支持断点续答 UPSERT。
- **User ↔ ChallengeReport**：当前无 DB 级唯一约束，**待新增 `(user_id, task_id)` 唯一约束** 兜底幂等。
- **TextbookChapter ↔ DocumentChunk**：一对多，chunk 经 bge-m3 生成 1024 维向量存 `embedding` 列（**待新增**），pgvector `<=>` 距离检索。
- **Class ↔ User**：通过 `ClassMember` 多对多，`code` 6 位邀请码唯一。
- **级联删除**：`UserTask`/`UserAchievement`/`ChallengeReport`/`ClassMember` 均 `ondelete="CASCADE"`，删用户/任务/班级时自动清理。
- **SQL 沙盒 schema**：`user_{user_id}` 独立 schema，含 customers/accounts/transactions/password_log/freeze_log 5 表 + 种子，不在 ORM 中定义（运行时 DDL 创建）。

**持久化策略**
- 业务表：ORM 集中定义于 `models/base.py`，`Base.metadata.create_all` 自动建表 + `init.sql` 索引 + `seed.sql` 种子。
- 沙盒表：`sql.py::INIT_TABLES_SQL` 运行时 DDL，`CREATE SCHEMA IF NOT EXISTS` + `CREATE TABLE IF NOT EXISTS` 幂等。
- 向量列：pgvector 扩展 `CREATE EXTENSION vector` + `DocumentChunk.embedding Vector(1024)` + ANN 索引（待落地）。
- 迁移：alembic 已引入但无脚本，**待补 baseline revision**。

## 2.4 核心数据流/调用链

### 2.4.1 闯关主链路

```
学生登录 → MetaverseView 选关 → ChallengeView/:lv/:idx
  → Task{XX}Stages.vue 加载阶段答题 (GET stage-answers)
  → 阶段1 作答 → game 组件判定 → POST stage-answers (UPSERT)
  → 阶段2/3 同上
  → 三阶段全绿 → POST /tasks/{id}/submit (sql_code="stages-complete")
    → validate_sql / STAGE_COMPLETE_MARKER → is_correct=true
    → update_user_progress (calc_ability 加权)
    → user.stars += reward.total / total_study_time += 1800
  → POST /reports/generate
    → 查重 (user_id, task_id) → 已存在返回 already_exists=true
    → compute_score (time_bonus 分段 + accuracy_bonus)
    → generate_report_text (LLM 重试 2 次 / 降级文案)
    → INSERT challenge_reports
  → ChallengeReportModal 弹窗 (评分/用时/能力增益/AI 评语)
  → 检查同关卡任务是否全完成 → 全完成 → POST /reports/level/{lv}/generate (SSE)
    → 流式关卡综合报告 + BadgeAwardModal 徽章弹窗
```

### 2.4.2 SQL 沙盒执行链

```
SqlPlayground.vue 提交 SQL → POST /api/v1/sql/execute
  → JWT 解析 current_user_id
  → check_sql_safety (DROP DATABASE 系统库 → 黑名单正则 → 多语句)
  → read_only 白名单校验
  → ensure_user_schema(user_id) (CREATE SCHEMA IF NOT EXISTS user_{id} + 5 表 + 种子)
  → SET search_path TO user_{id}, public
  → AUTOCOMMIT 关键字? → asyncpg 裸连接 / SQLAlchemy text()
  → 成功: UPDATE users SET sql_exec_count++ → 返回 columns/rows
  → 失败: 错误分类前缀 (语法/对象不存在/权限) → 返回 error
  → 前端 SqlPlayground 渲染结果表 / 错误提示 + "AI 点评"按钮
```

### 2.4.3 AI 助手流式链

```
AIAssistant.vue 输入消息 → POST /api/v1/ai/chat (stream=true)
  → get_optional_user_id (JWT 可选，未登录 user_id=1)
  → get_user_learning_context (用户信息 + 进阶分布 + 已/未完成任务)
  → search_textbook (bge-m3 嵌入 → pgvector <=> top-5 chunk)
  → [网络搜索] 标记? → search_web
  → 拼装 SYSTEM_PROMPT_TEMPLATE (项目架构 + 闯关体系 + 用户数据 + 教材 + 网络)
  → StreamingResponse SSE
    → _stream_llm (httpx stream + 重试 3 次)
    → 过滤 Thinking Process
    → data: {"content": chunk}
    → data: [DONE]
  → 前端 StreamMarkdown 实时渲染 (markdown-it + 换行/标题格式)
  → 检测末尾 {"action": "nav", "url": "..."} → 触发路由跳转
```

### 2.4.4 教材 RAG 链

```
教材导入 (textbook.py)
  → 解析章节 → textbook_chapters
  → 解析小节 → textbook_sections
  → 提取图片 → textbook_images
  → 文本分块 → document_chunks
  → bge-m3 生成嵌入 → document_chunks.embedding (待落地)

学生提问 → search_textbook(query)
  → bge-m3 embed(query)
  → SELECT chunk_text, node_id, embedding <=> query_emb AS distance
    FROM document_chunks ORDER BY distance LIMIT 5
  → 拼接 top-5 chunk 注入 LLM system prompt
```

### 2.4.5 报告生成幂等去重链

```
POST /reports/generate (user_id, task_id)
  → BEGIN
  → SELECT * FROM challenge_reports WHERE user_id=? AND task_id=?
  → 存在? → COMMIT → 返回 already_exists=true (LLM 未被调用)
  → 不存在?
    → compute_score (60 + time_bonus + accuracy_bonus, min 100)
    → generate_report_text (LLM 重试 2 次 / 降级文案 80-120 字)
    → INSERT challenge_reports (user_id, task_id, score, report_text, ...)
      → DB 级 UNIQUE(user_id, task_id) 兜底并发 (待新增)
    → COMMIT
  → 返回报告对象
```

## 2.5 前端组件设计

### 2.5.1 3D 知识图谱（`KnowledgeGraph3D.vue` + `KnowledgeGraphView.vue`）

**职责**：以太阳系隐喻渲染 5 关卡（行星）× 15 任务（卫星），浏览即学习。

**技术栈**：Three.js 0.185 + @tresjs/core（声明式 Vue 组件）+ @tresjs/cientos（辅助）+ .glb 模型（`wholePlanets.glb` 经 `/gx` 加载）。

**交互**：
- 行星即关卡，点击行星 → 相机聚焦（`CameraFocus.vue`）→ 展开任务卫星。
- 卫星即任务，点击 → 路由跳转 `/challenge/:lv/:idx`。
- 已完成任务行星/卫星高亮（读 Pinia task store 的 completed_tasks）。
- WebGL 不可用时降级提示。

**关键决策**：声明式 @tresjs/core 而非手写渲染循环，降低维护成本；模型走后端 `/gx` 静态挂载 + Vite 代理，避免前端打包二进制。

### 2.5.2 闯关 Stages（`Task{11..52}Stages.vue`，15 个统一模板）

**职责**：单任务的 3 阶段（基础/进阶/挑战）作答容器。

**三段式统一模板**：
1. **阶段导航**：顶部 tab 切换 3 阶段，显示通过/未通过状态。
2. **阶段判定**：每阶段挂载一个 `game/` 组件（SqlPlayground/SecurityScanner/BusinessFlow/DataDetective/QueryBuilder/EventChain/ConceptExplorer），组件内部判定正确性。
3. **阶段上报**：判定正确 → `POST /tasks/user/{uid}/stage-answers`（UPSERT 断点续答）→ 三阶段全绿 → `POST /tasks/{id}/submit`（固定 taskId 参数）→ 触发报告弹窗。

**断点续答**：进入页面 `GET stage-answers` 恢复已答状态，刷新不丢失。

**完成标记解耦**：完成事件携带固定 taskId 参数，杜绝"响应式漂移"误标下一题。

### 2.5.3 报告弹窗（`ChallengeReportModal.vue` + `ExperimentReportModal.vue`）

**职责**：展示 AI 闯关报告（评分/用时/能力增益/AI 评语）+ 关卡综合报告。

**三态**：
- `idle`：未生成，显示"生成报告"按钮。
- `generate`：生成中，显示"智能体思考中"加载指示（模态阻塞交互）。
- `view`：已生成，展示报告内容（评分环 + 用时 + 能力增益 + Markdown 评语）。

**幂等**：重复点击"生成报告" → 后端返回 `already_exists=true` → 直接切 `view` 态，不重复调 LLM。

**关卡综合报告**：全关卡完成时触发，复用 `ExperimentReportModal.vue` 接收 SSE 流式内容，实时 Markdown 渲染。

### 2.5.4 AI 助手（`AIAssistant.vue` + `AIAssistantPanel.vue` + `StreamMarkdown.vue`）

**职责**：学习助手对话，注入用户画像 + 教材 RAG 上下文，流式输出。

**交互**：
- 输入框 + 发送按钮 → `POST /ai/chat`（stream=true）。
- 流式渲染：`StreamMarkdown.vue` 接收 SSE chunk → markdown-it 实时渲染（含换行/标题格式，类 Doubao/DeepSeek 风格）。
- "智能体思考中"加载指示（首 chunk 到达前）。
- 检测回复末尾 `{"action": "nav", "url": "..."}` → 渲染跳转按钮 → 点击触发 `router.push`。
- 错误 SQL 点评：SqlPlayground 报错时显示"AI 点评"按钮 → `POST /ai/sql-review`（待新增）。

### 2.5.5 能力画像（`AbilityPanel.vue` + `RadarChart.vue` + `Pentagram.vue` + `StairProgress.vue`）

**职责**：五维能力雷达 + 进度/星数/学习时长/连续天数。

**数据源**：`GET /user/{id}/ability`（待新增）→ `{dimensions: [{name, value}×5], progress, stars, total_study_time, consecutive_days}`。

**渲染**：
- `RadarChart.vue`：五维雷达图（基础操作/查询优化/事务控制/安全防护/性能调优）。
- `Pentagram.vue`：五角星可视化（备用）。
- `StairProgress.vue`：阶梯进度条。
- `AbilityPanel.vue`：组合容器。

### 2.5.6 7 种游戏化交互组件（`game/`）

| 组件 | 用途 | 关卡映射 |
|------|------|---------|
| SqlPlayground | SQL 终端 + 数据面板，连接后端真实执行 | 1.3/1.4/2.x/3.x/5.1 |
| SecurityScanner | 漏洞扫描器，发现并修复 SQL 注入 | 2.2 |
| BusinessFlow | 业务流程闯关，模拟银行真实场景 | 2.3 |
| DataDetective | 数据侦探解谜，排查数据异常 | 2.1 |
| QueryBuilder | 结果反推查询，根据结果反推 SQL | 3.1 |
| EventChain | 触发器事件链，可视化触发器执行链路 | 3.3 |
| ConceptExplorer | 概念探索器，交互式学习抽象概念 | 4.1/4.2 |

## 2.6 非功能设计

### 2.6.1 安全

| 维度 | 设计 | 代码位置 |
|------|------|---------|
| 密码存储 | bcrypt 哈希；旧 MD5 登录时自动迁移 | `security.py:17-33` |
| JWT | HS256，24h 有效期，`JWT_SECRET` 生产必换 | `security.py:36-44`、`config.py:14` |
| SQL 沙盒隔离 | 每用户独立 schema `user_{user_id}` + `SET search_path` | `sql.py:97-143` |
| SQL 危险拦截 | 9 条黑名单正则 + 系统库保护 + 多语句拦截 + 只读白名单 | `sql.py:10-24,119-132` |
| CORS | 白名单仅放行开发端口；**待纳入 5174** | `config.py:12`、`main.py:15-21` |
| 敏感配置 | LLM/Embedding API Key、DATABASE_URL、JWT_SECRET 仅存 `.env` | `config.py`、`backend/.env` |
| 越权风险（待修） | `stage-answers`/`reports/user/{id}` 等端点未校验 JWT user_id 一致性 | `task.py:241`、`report.py:199` |

### 2.6.2 性能

| 维度 | 设计 | 代码位置 |
|------|------|---------|
| 全链路 async | FastAPI + asyncpg + httpx，避免阻塞事件循环 | 全后端 |
| LLM 流式 SSE | 降低感知延迟，前端实时 Markdown 渲染 | `ai.py:152-214` |
| 报告幂等去重 | `(user_id, task_id)` 去重，避免重复调 LLM 浪费配额 | `report.py:143-162` |
| 排行榜应用层聚合 | 避免复杂视图，内存排序分页 | `leaderboard.py:14-117` |
| 3D 模型缓存 | .glb 经 `/gx` 静态挂载 + 浏览器缓存 + Vite 代理 | `main.py:39-42`、`vite.config.ts` |
| 前端代码分割 | 路由懒加载，每 View 独立 chunk | `router/index.ts` |
| 向量检索（待落地） | pgvector ANN 索引加速 RAG top-k | `ai.py:128-134` |

### 2.6.3 可靠性与数据一致性

| 维度 | 设计 | 代码位置 |
|------|------|---------|
| 报告 UPSERT 语义 | 应用查重 + **待加 DB 级唯一约束** 兜底并发 | `report.py:143-162` |
| 阶段断点续答 | `(user_id, task_id, stage)` 唯一约束 + UPSERT | `task.py:241-267`、`models/base.py:69` |
| 完成标记解耦 | 固定 taskId 参数 + `STAGE_COMPLETE_MARKER` 兜底 | `task.py:75-98` |
| LLM 失败降级 | 报告重试 2 次 + 规则化文案；AI 助手重试 3 次 + 降级提示 | `report.py:102-132`、`ai.py:152-214` |
| 旧密码迁移 | MD5 → bcrypt 登录时自动升级 | `security.py:21-33`、`auth.py:48-50` |
| 沙盒幂等初始化 | `CREATE SCHEMA/TABLE IF NOT EXISTS` + 种子 `WHERE NOT EXISTS` | `sql.py:49-94` |

### 2.6.4 可维护性

| 维度 | 设计 | 代码位置 |
|------|------|---------|
| UTF-8 统一编码 | 前端源码/后端/数据库/psql 导入均声明 UTF-8 | 全项目 |
| ORM 集中定义 | 15 模型单文件 `models/base.py` | `models/base.py` |
| Pydantic 校验 | 入出参按资源拆分 schemas | `schemas/` |
| 关卡模板统一 | 15 个 `Task*Stages.vue` 三段式模板，新增关卡复制改造 | `components/challenge/` |
| 配置集中 | pydantic-settings 读 `.env` | `config.py` |
| 迁移（待补） | alembic 已引入但无脚本，**待补 baseline** | `requirements.txt` |

## 2.7 技术选型理由

| 选型 | 替代方案 | 选择理由 |
|------|---------|---------|
| **FastAPI** | Flask/Django | 全链路 async + 自动 OpenAPI（/docs）+ Pydantic 校验，适合 LLM 流式 + asyncpg |
| **SQLAlchemy 2.0 async** | Tortoise ORM / 原 SQL | 异步原生 + 生态成熟 + 集中定义模型 + alembic 迁移支持 |
| **asyncpg** | psycopg3 async | PostgreSQL 异步驱动性能最优，SQLAlchemy async 兼容 |
| **Vue 3 + @tresjs/core** | React Three Fiber / 原生 Three.js | 组合式 API + 声明式 Three.js 融入 Vue 树，避免手写渲染循环；团队 Vue 栈 |
| **Three.js 0.185** | Babylon.js | 生态最广 + @tresjs/core 适配 + 太阳系/展厅场景足够 |
| **Pinia** | Vuex | Vue 3 官方推荐 + TS 支持优 + API 简洁 |
| **TailwindCSS** | UnoCSS / 纯 scoped CSS | 通用布局原子类提速 + 与 scoped 玻璃拟态样式互补 |
| **JWT HS256** | Session/Cookie | 无状态 + 前后端分离友好 + 移动端兼容（虽不做移动端） |
| **bcrypt** | argon2 | 生态成熟 + Python bcrypt 4.2 稳定；旧 MD5 兼容迁移 |
| **pgvector + bge-m3** | Elasticsearch / Faiss | PostgreSQL 原生扩展 + 单库管理 + bge-m3 中文嵌入质量优 |
| **httpx** | requests/aiohttp | async 原生 + 流式支持 + FastAPI 生态一致 |
| **sqlparse** | 正则切分 | SQL 语义切分更准 + 关键字识别 |
| **应用层排行榜聚合** | SQL 视图 | 接口需细粒度 task_scores/level_scores，视图难表达；数据量小内存排序可接受 |
| **每用户独立 schema** | 单 schema + RLS | PostgreSQL schema 隔离简单直观 + 真实 DDL/DML 执行 + 教学语义清晰 |

## 2.8 部署与运行设计

### 2.8.1 开发环境

| 项 | 值 | 说明 |
|----|-----|------|
| 前端端口 | 5174 | `vite.config.ts` server.port |
| 后端端口 | 8001 | `run_server.py` port=8001 |
| 数据库端口 | 5432 | PostgreSQL 17 |
| 前端代理 | /api /static /gx → localhost:8001 | `vite.config.ts` server.proxy |
| CORS | localhost:5174/5173/3000 | **待将 5174 纳入默认白名单** |
| 启动 | `.\start.bat` 或分终端 `python run_server.py` + `npm run dev` | |
| 验证 | `/health` + `/docs` + `localhost:5174` + `/gx/wholePlanets.glb` | |

### 2.8.2 生产环境

| 项 | 设计 |
|----|------|
| 前端 | `npm run build` → 静态产物由 Nginx/CDN 托管，反代 /api /static /gx → 后端 |
| 后端 | `uvicorn app.main:app --host 0.0.0.0 --port 8001 --workers N`（或多进程 gunicorn+uvicorn worker） |
| 数据库 | 独立 PostgreSQL 17 实例 + pgvector 扩展 + 定期备份 |
| JWT_SECRET | 强随机串，禁用开发占位值 |
| CORS | 仅放行正式域名 |
| 静态资源 | `competition/*.glb` 经后端 `/gx` 或独立 CDN |
| 环境变量 | `backend/.env`：DATABASE_URL / LLM_API_KEY / EMBEDDING_API_KEY / JWT_SECRET / CORS_ORIGINS |
| 日志 | uvicorn access log + 应用 logging（ai/report logger） |
| 监控 | `/health` 健康检查 + LLM 调用失败率 + DB 连接池 |

### 2.8.3 环境变量清单

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `DATABASE_URL` | `postgresql+asyncpg://postgres:postgres@localhost:5432/opengauss_training` | 数据库连接 |
| `JWT_SECRET` | `change-me-in-production-...` | **生产必换** |
| `ACCESS_TOKEN_EXPIRE_HOURS` | 24 | JWT 有效期 |
| `LLM_API_URL` | `https://api.modelarts-maas.com/v2/chat/completions` | LLM 端点 |
| `LLM_API_KEY` | （.env 配置） | LLM 密钥 |
| `LLM_MODEL` | `qwen3-32b` | LLM 模型 |
| `EMBEDDING_API_URL` | `https://api.modelarts-maas.com/v1/embeddings` | Embedding 端点 |
| `EMBEDDING_API_KEY` | （.env 配置） | Embedding 密钥 |
| `EMBEDDING_MODEL` | `bge-m3` | Embedding 模型 |
| `CORS_ORIGINS` | `["http://localhost:5173", "http://localhost:3000", "http://127.0.0.1:5173"]` | **待加 5174** |

## 2.9 风险与缓解措施

| 风险 | 影响 | 缓解措施 |
|------|------|---------|
| **R1 报告并发去重失效** | 并发请求绕过应用查重，重复调 LLM + 写两份报告 | 新增 DB 级 `UNIQUE(user_id, task_id)` 约束 + `INSERT ... ON CONFLICT DO NOTHING` |
| **R2 向量列缺失致 RAG 报错** | `search_textbook` 引用 `dc.embedding` 但列不存在，运行时报错 | 落地 pgvector 扩展 + `DocumentChunk.embedding Vector(1024)` + 导入时写入嵌入 |
| **R3 越权访问** | `stage-answers`/`reports/user/{id}` 等端点未校验 JWT user_id 一致性，可写/读他人数据 | 路径 user_id 校验 `== JWT user_id`（或教师角色放行） |
| **R4 JWT_SECRET 占位值** | 令牌可被伪造 | 上线前强制更换为强随机串 + 启动时校验非占位值 |
| **R5 SQL 沙盒与业务库同实例** | 恶意语句消耗资源/影响业务表 | 黑名单 + 多语句拦截 + 独立 schema + **待加执行超时**；生产建议独立演示库实例 |
| **R6 无执行超时控制** | 长查询阻塞事件循环 | `asyncpg.connect(timeout=)` 或 `SET statement_timeout` |
| **R7 LLM 不可用** | 报告/AI 助手失败 | 报告降级文案 + AI 助手重试 3 次 + 降级提示 |
| **R8 任务数量不一致** | `TASK_NAMES` 15 条 vs `seed.sql` 14 条，任务 5.2 可能无种子 | 核对 `seed.sql` 补齐 5.2 或明确标注"无种子" |
| **R9 端口文档不一致** | `AGENTS.md` 记 8000 vs 实际 8001 | 统一更新文档为 8001 |
| **R10 无自动化测试** | 公式/安全拦截易回归 | 引入 pytest + Vitest，优先覆盖 `compute_score` / SQL 沙盒安全 / 报告幂等 |
| **R11 alembic 无迁移脚本** | 表结构变更靠 `create_all`，无版本化 | 补 alembic baseline + autogenerate 流程 |
| **R12 关卡扩展非配置驱动** | 新增关卡需复制 `Task*Stages.vue` 改造 | 后续抽象为配置驱动的关卡定义（长期） |
| **R13 教材 RAG 检索质量未评估** | 问答准确性未知 | 待积累语料后评估 chunk 策略与 top-k 调优 |
| **R14 `total_study_time` 固定 +1800** | 排行榜"学习时长"维度失真 | 改为前端上报真实用时（带防篡改校验）或后端按 stage_times 聚合 |

---

# 三、设计澄清

> 以下为设计过程中发现的 spec.md 与真实源码不一致或需澄清之处，提请审查。

| 编号 | 问题 | 涉及 | 倾向 |
|------|------|------|------|
| C1 | spec.md §6.3.1 称"按 `(user_id, task_id)` 唯一约束去重"，但 `challenge_reports` 表无 DB 级唯一约束，仅有应用层 `select` 查重 | `models/base.py:81-95` | 新增 `UniqueConstraint("user_id", "task_id")`，与应用查重双保险 |
| C2 | spec.md §6.4.1 称"五维能力雷达（基础操作/查询优化/事务控制/安全防护/性能调优）"，但 `ability.py` 仅产出标量 `progress`，无五维向量 | `services/ability.py` | 新增 `calc_ability_radar()`，按关卡→维度映射 |
| C3 | spec.md §6.6 称 `document_chunks` 含向量分块，但 `DocumentChunk` 模型无 `embedding` 列；`ai.py:128-134` SQL 引用 `dc.embedding` 会运行时报错 | `models/base.py:201-211`、`ai.py:112-149` | 落地 pgvector + `embedding Vector(1024)` + 导入时写入 |
| C4 | spec.md §6.7.3 称"使用数据库视图 `leaderboard` 预聚合"，但 `leaderboard.py` 实际走应用层内存排序，未引用视图；视图字段与接口契约不匹配 | `database/init.sql:100-112`、`leaderboard.py` | 明确弃用视图，统一应用层聚合（接口需细粒度 task_scores） |
| C5 | spec.md §6.1.4 称"关卡综合报告流式生成"，但 `report.py` 仅有单任务报告，无关卡级端点 | `api/v1/report.py` | 新增 `POST /reports/level/{level}/generate` SSE 端点 |
| C6 | spec.md §6.5.3 称"错误 SQL 点评"，但 `ai.py` 仅有通用 chat，无专用端点 | `api/v1/ai.py` | 新增 `POST /ai/sql-review` 端点 |
| C7 | spec.md §6.2 称"执行超时控制"，但 `sql.py` 无超时设置 | `api/v1/sql.py` | 加 `statement_timeout` 或 asyncpg timeout |
| C8 | spec.md §8.3 CORS 默认未含 5174，实际前端跑 5174 | `config.py:12` | 将 5174 纳入默认白名单 |
| C9 | spec.md §6.2.1 称沙盒 schema 为 `user_{user_id}`，但 `SqlExecuteRequest.schema_name` 默认 `bank_schema` 且未使用，存在入参误导 | `api/v1/sql.py:35` | 移除 `schema_name` 入参或对齐为 `user_{user_id}` |
| C10 | spec.md §6.2.1 称沙盒隔离于业务表，但 `database.py:10` 连接级 `search_path=bank_schema,public`，`bank_schema` 在代码中未见创建 | `core/database.py:10` | 确认 `bank_schema` 是否遗留，移除或改为 `public` |
| C11 | `SqlExecuteRequest.user_id` 入参与 JWT `current_user_id` 冗余且未校验一致性 | `api/v1/sql.py:36` | 移除入参 `user_id`，统一以 JWT 为准 |
| C12 | `stage-answers` / `reports/user/{id}` 等端点无鉴权校验 user_id 一致性，存在越权 | `task.py:241`、`report.py:199` | 加 `user_id == JWT user_id` 校验 |
| C13 | spec.md §6.3.2 称"LLM 失败重试 2 次"，代码 `report.py:102` 为 `range(2)` 即 2 次尝试（1 次重试）；`ai.py:153` 为 `range(3)` 即 3 次尝试（2 次重试） | `report.py:102`、`ai.py:153` | 对齐术语：报告 2 次尝试 / AI 助手 3 次尝试 |
| C14 | spec.md §6.1.2 称"三阶段全绿才算完成"，但 `validate_sql()` 仅关键字前缀匹配，不真实执行验证；真实执行在 SQL 沙盒端点 | `task.py:176-215` | 明确 `validate_sql` 为弱校验，真实验证依赖沙盒；或提交时联动沙盒执行 |
| C15 | `total_study_time` 固定 +1800 秒/任务，非真实用时 | `task.py:148` | 改为前端上报真实用时或按 stage_times 聚合 |

---

> 本文档完成于 2026-09-03，覆盖 spec.md 全部需求与项目真实源码。后续 `tasks.md` 拆解应基于本文 §1.1.2（待扩展）+ §1.1.3（待新增）+ §三（设计澄清）展开。