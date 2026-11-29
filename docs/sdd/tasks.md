# tasks.md — openGauss 数据库实训平台（3D 元宇宙独立版）编码任务清单

| 项目 | 内容 |
|------|------|
| 文档名称 | openGauss 数据库实训平台（3D 元宇宙独立版）编码任务清单 |
| 文档类型 | tasks.md（Spec-Driven Development 编码任务规划） |
| 版本 | v1.0 |
| 日期 | 2026-09-03 |
| 适用项目 | open2_3d（项目根：`D:\codearts\codearts_projects\open2_3d`） |
| 上游输入 | `docs/sdd/spec.md`（需求规格）、`docs/sdd/design.md`（技术设计） |
| 拆解范围 | design.md §1.1.2（待扩展 9 项）+ §1.1.3（待新增 A/B/C/D 四类）+ §三（设计澄清 C1-C15）+ spec.md §7/§10（测试与开放问题） |

> 本文档将技术设计翻译为离散、可独立实现的编码任务。每个任务可在一次专注会话内完成，涉及文件不超过 5 个。

---

## 0. 任务总览表

| 编号 | 标题 | 分组 | 优先级 | 复杂度 | 依赖 |
|------|------|------|--------|--------|------|
| T1 | ChallengeReport 新增 (user_id, task_id) 唯一约束 | 数据模型扩展 | P0 | S | — |
| T2 | DocumentChunk 新增 embedding 向量列 + pgvector 扩展 | 数据模型扩展 | P0 | M | — |
| T3 | User 新增 ability_radar 缓存列 | 数据模型扩展 | P2 | S | — |
| T4 | 初始化 alembic 迁移目录与 baseline | 数据模型扩展 | P1 | M | — |
| T5 | 实现 calc_ability_radar() 五维能力雷达服务 | 后端服务扩展 | P0 | M | — |
| T6 | 实现 achievement.py 集中式成就解锁服务 | 后端服务扩展 | P1 | M | — |
| T7 | 实现 level_report.py 关卡综合报告流式生成服务 | 后端服务扩展 | P0 | L | — |
| T8 | 报告生成端点接入 DB 唯一约束兜底（ON CONFLICT） | 后端路由扩展 | P0 | S | T1 |
| T9 | 新增 GET /user/{id}/ability 五维能力画像端点 | 后端路由扩展 | P0 | S | T5 |
| T10 | 新增 POST /reports/level/{level}/generate 关卡综合报告 SSE 端点 | 后端路由扩展 | P0 | M | T7 |
| T11 | 新增 POST /ai/sql-review 错误 SQL 点评端点 | 后端路由扩展 | P0 | M | — |
| T12 | 教材导入写入 embedding 向量 + RAG 检索对接 | 后端路由扩展 | P0 | M | T2 |
| T13 | 排行榜视图弃用标注 + 应用层聚合确认 | 后端路由扩展 | P2 | S | — |
| T14 | 五维雷达图组件对接 GET /user/{id}/ability | 前端组件扩展 | P0 | M | T9 |
| T15 | 能力画像面板 AbilityPanel 对接新数据源 | 前端组件扩展 | P0 | S | T9, T14 |
| T16 | 错误 SQL 点评按钮接入 SqlPlayground | 前端组件扩展 | P0 | S | T11 |
| T17 | 关卡综合报告弹窗组件 | 前端组件扩展 | P0 | M | T10 |
| T18 | 关卡全完成触发关卡综合报告 + 徽章弹窗 | 前端组件扩展 | P0 | M | T6, T10, T17 |
| T19 | CORS 默认白名单纳入 5174 | 安全加固 | P0 | S | — |
| T20 | 越权访问修复：stage-answers/reports 校验 JWT user_id | 安全加固 | P0 | M | — |
| T21 | SQL 沙盒执行超时控制 | 安全加固 | P1 | S | — |
| T22 | 移除 sql.py 入参误导（schema_name/user_id 冗余） | 安全加固 | P1 | S | — |
| T23 | bank_schema 遗留确认与清理 | 安全加固 | P1 | S | — |
| T24 | JWT_SECRET 启动校验非占位值 | 安全加固 | P1 | S | — |
| T25 | 端口文档统一为 8001 | 部署与配置 | P1 | S | — |
| T26 | 核对并补齐 seed.sql 任务 5.2 种子 | 部署与配置 | P1 | S | — |
| T27 | 引入 pytest 后端测试框架 + 核心用例 | 部署与配置 | P1 | L | T1, T5, T8 |
| T28 | 引入 Vitest 前端测试框架 + 核心用例 | 部署与配置 | P2 | L | T14 |
| T29 | total_study_time 改为真实用时聚合 | 部署与配置 | P2 | S | — |

**统计**：共 29 个任务，6 个分组。优先级分布：P0×15、P1×10、P2×4。复杂度分布：S×14、M×11、L×4。

---

## 1. 数据模型扩展

> 对应 design.md §1.1.3-A（数据模型层）+ §三 C1/C3。本组任务均可并行启动，无相互依赖。

### T1 — ChallengeReport 新增 (user_id, task_id) 唯一约束

- **任务描述**：在 `ChallengeReport` ORM 模型上新增数据库级唯一约束 `uq_user_task_report(user_id, task_id)`，作为应用层查重的兜底，防止并发请求绕过查重重复调用 LLM、写入两份报告。
- **验收标准**（对应 spec.md §6.3.1、§9.5）：
  - 同一用户同一任务并发提交两次报告生成 → 数据库仅写入一条记录，不抛未捕获异常。
  - 重复请求返回 `already_exists=true` 且 `id` 相同，LLM 仅被调用一次。
- **验证步骤**：
  1. 重启后端，确认表结构含唯一约束：`psql -U postgres -d opengauss_training -c "\d challenge_reports"`，应见 `uq_user_task_report` 索引。
  2. 用 `httpx` 并发两次 `POST /api/v1/reports/generate`（同 user_id+task_id）→ 两次响应 `id` 相同，其一 `already_exists=true`。
- **涉及文件**：
  - `backend/app/models/base.py`（ChallengeReport 增加 `__table_args__` UniqueConstraint）
  - `database/init.sql`（同步增加 `CREATE UNIQUE INDEX uq_user_task_report`）
- **依赖任务**：无
- **优先级**：P0
- **预估复杂度**：S

### T2 — DocumentChunk 新增 embedding 向量列 + pgvector 扩展

- **任务描述**：为 `DocumentChunk` 模型新增 `embedding` 列（pgvector 1024 维，对应 bge-m3 输出），并在数据库初始化脚本中安装 `CREATE EXTENSION IF NOT EXISTS vector`，使 `ai.py::search_textbook()` 中 `dc.embedding <=> CAST(:emb AS vector)` 查询不再运行时报列不存在。
- **验收标准**（对应 spec.md §6.6、§9）：
  - 后端启动后 `document_chunks` 表含 `embedding` 列，类型为 `vector(1024)`。
  - `SELECT * FROM document_chunks WHERE embedding IS NOT NULL` 可执行（无列不存在错误）。
  - 教材 RAG 检索 `search_textbook()` 不再抛 `column "embedding" does not exist`。
- **验证步骤**：
  1. `psql -U postgres -d opengauss_training -c "SELECT extname FROM pg_extension WHERE extname='vector';"` → 返回 `vector`。
  2. `psql -U postgres -d opengauss_training -c "\d document_chunks"` → 含 `embedding` 列，类型 `vector(1024)`。
  3. 后端启动无报错；调用 `GET /api/v1/textbook/search?q=视图` 不抛列不存在异常。
- **涉及文件**：
  - `backend/app/models/base.py`（DocumentChunk 增加 `embedding = Column(Vector(1024))`，引入 `pgvector.sqlalchemy.Vector`）
  - `database/init.sql`（增加 `CREATE EXTENSION IF NOT EXISTS vector;`）
  - `backend/requirements.txt`（增加 `pgvector` 依赖）
- **依赖任务**：无
- **优先级**：P0
- **预估复杂度**：M

### T3 — User 新增 ability_radar 缓存列

- **任务描述**：在 `User` 模型新增 `ability_radar` 列（Text/JSON），用于缓存五维能力雷达计算结果，避免每次请求重算。任务提交成功后刷新缓存。
- **验收标准**（对应 spec.md §6.4.1）：
  - `users` 表含 `ability_radar` 列。
  - 任务提交后该列被更新为五维 JSON；未提交任务的用户该列为 `null`。
- **验证步骤**：
  1. `psql -U postgres -d opengauss_training -c "\d users"` → 含 `ability_radar` 列。
  2. 完成一次任务提交后 `SELECT ability_radar FROM users WHERE id=<uid>` → 返回非空 JSON。
- **涉及文件**：
  - `backend/app/models/base.py`（User 增加 `ability_radar` 列）
  - `database/init.sql`（同步增加列定义）
- **依赖任务**：无
- **优先级**：P2
- **预估复杂度**：S

### T4 — 初始化 alembic 迁移目录与 baseline

- **任务描述**：在 `backend/` 下执行 `alembic init alembic`，配置 `alembic.ini` 与 `env.py` 连接 `DATABASE_URL`、引入 `Base.metadata`，生成初始 baseline revision（对应当前 15 张表结构），使后续表结构变更走版本化迁移而非 `create_all`。
- **验收标准**（对应 spec.md §8.4、§10 O8）：
  - `backend/alembic/` 目录存在，含 `env.py`、`script.py.mako`、`versions/`。
  - `alembic current` 显示 baseline revision；`alembic heads` 单一 head。
  - `alembic upgrade head` 在空库可重建全部表。
- **验证步骤**：
  1. `cd backend; .\venv\Scripts\Activate.ps1; alembic current` → 显示 baseline revision id。
  2. 在临时空库执行 `alembic upgrade head` → `\dt` 列出 15 张业务表。
- **涉及文件**：
  - `backend/alembic.ini`（新建）
  - `backend/alembic/env.py`（新建，配置 target_metadata）
  - `backend/alembic/script.py.mako`（新建，模板）
  - `backend/alembic/versions/<baseline>.py`（新建，初始 revision）
- **依赖任务**：无
- **优先级**：P1
- **预估复杂度**：M

---

## 2. 后端服务扩展

> 对应 design.md §1.1.3-B（服务层）+ §三 C2/C5。本组任务均可并行启动。

### T5 — 实现 calc_ability_radar() 五维能力雷达服务

- **任务描述**：在 `backend/app/services/ability.py` 新增 `calc_ability_radar(user_id, db)` 函数，输入用户已完成任务及报告得分，按关卡→维度映射（关卡1→基础操作、关卡2→查询优化、关卡3→事务控制、关卡4→安全防护、关卡5→性能调优）聚合五维向量，返回 `{dimensions: [{name, value}×5], progress, stars, study_time, consecutive_days}`。复用现有关卡权重 `{1:1.0, 2:1.5, 3:2.0, 4:2.5, 5:3.0}`。
- **验收标准**（对应 spec.md §6.4.1）：
  - 用户完成多个任务 → 雷达图各维度值随对应任务得分更新。
  - 五维名称固定为"基础操作/查询优化/事务控制/安全防护/性能调优"，值域 0-100。
  - 未完成任何任务的用户 → 五维值全为 0。
- **验证步骤**：
  1. 单元测试：构造已完成关卡 1 全部任务的用户 → `dimensions[0].name == "基础操作"` 且 `value > 0`，其余维度为 0。
  2. 调用 `GET /api/v1/user/{id}/ability`（T9 完成后）→ 返回五维结构。
- **涉及文件**：
  - `backend/app/services/ability.py`（新增 `calc_ability_radar()`）
  - `backend/app/services/__init__.py`（如需导出）
- **依赖任务**：无
- **优先级**：P0
- **预估复杂度**：M

### T6 — 实现 achievement.py 集中式成就解锁服务

- **任务描述**：新建 `backend/app/services/achievement.py`，实现 `check_and_unlock(user_id, event_type, event_payload, db)`，集中判定成就解锁条件（`condition_type` + `condition_value`，如 `first_task_complete`/`level_all_complete`/`task_count>=N`），写入 `user_achievements`（`(user_id, achievement_id)` 唯一约束去重），返回新解锁成就列表。任务/关卡完成时由路由调用。
- **验收标准**（对应 spec.md §6.7.4）：
  - 用户首次完成任务 → `check_and_unlock(uid, "task_complete", {task_id})` 返回含"首个任务"成就。
  - 重复触发同一条件 → 不重复写入 `user_achievements`，返回空列表。
  - 全关卡通关 → 返回对应关卡成就。
- **验证步骤**：
  1. 构造首次完成任务场景 → 返回列表含 `first_task_complete` 成就。
  2. 再次调用同条件 → 返回空列表，`SELECT count(*) FROM user_achievements WHERE user_id=<uid>` 不变。
- **涉及文件**：
  - `backend/app/services/achievement.py`（新建）
  - `backend/app/models/base.py`（确认 Achievement/UserAchievement 模型字段）
- **依赖任务**：无
- **优先级**：P1
- **预估复杂度**：M

### T7 — 实现 level_report.py 关卡综合报告流式生成服务

- **任务描述**：新建 `backend/app/services/level_report.py`，实现 `generate_level_report_stream(user_id, level, db)`，聚合该关卡所有子任务的报告摘要（得分/用时/错误/评语），拼装 system prompt（"关卡综合评语导师"），复用 `ai.py` 的 `call_llm_stream` 流式调 LLM 生成关卡综合评语，逐块 yield SSE chunk；LLM 失败重试 3 次后 yield 降级文案。
- **验收标准**（对应 spec.md §6.1.4、§9.3）：
  - 关卡所有子任务完成 → 流式生成关卡综合报告，内容含该关卡各子任务得分汇总。
  - LLM 不可用 → yield 降级文案，不抛异常中断流。
  - 流式格式为 `data: {"content": "..."}\n\n` + 结束 `data: [DONE]\n\n`。
- **验证步骤**：
  1. 构造关卡 1 四个子任务全完成的用户 → 调用 `POST /api/v1/reports/level/1/generate`（T10 完成后）→ SSE 流逐块返回，最终内容含"关卡 1"字样。
  2. 断开 LLM（改无效 API Key）→ 流仍返回降级文案，不中断。
- **涉及文件**：
  - `backend/app/services/level_report.py`（新建）
  - `backend/app/api/v1/ai.py`（复用 `call_llm_stream`，可能需抽取为公共函数）
- **依赖任务**：无
- **优先级**：P0
- **预估复杂度**：L

---

## 3. 后端路由扩展

> 对应 design.md §1.1.3-C（路由层）+ §三 C4/C5/C6。部分任务依赖数据模型或服务层就绪。

### T8 — 报告生成端点接入 DB 唯一约束兜底（ON CONFLICT）

- **任务描述**：改造 `backend/app/api/v1/report.py::generate_report()`，在应用层查重之外，将 `INSERT` 改为 `INSERT ... ON CONFLICT (user_id, task_id) DO NOTHING`（或捕获 `IntegrityError` 回退为查重返回），确保并发请求即使绕过应用查重也不会重复写入/重复调 LLM。
- **验收标准**（对应 spec.md §6.3.1、§9.5）：
  - 并发两次同 (user_id, task_id) 请求 → 仅一条记录，LLM 调用计数为 1。
  - 第二次请求返回 `already_exists=true` 且 `id` 与首次相同。
- **验证步骤**：
  1. `httpx` 并发两次同请求 → 两次 `id` 相同，其一 `already_exists=true`。
  2. 后端日志 LLM 调用计数为 1。
- **涉及文件**：
  - `backend/app/api/v1/report.py`（`generate_report()` 改造 INSERT 语句）
- **依赖任务**：T1
- **优先级**：P0
- **预估复杂度**：S

### T9 — 新增 GET /user/{id}/ability 五维能力画像端点

- **任务描述**：在 `backend/app/api/v1/user.py` 新增 `GET /user/{user_id}/ability` 端点，鉴权 `get_current_user_id` 并校验 `user_id == JWT user_id`（或教师角色放行），调用 `services/ability.py::calc_ability_radar()` 返回五维雷达 + 进度/星数/学习时长/连续天数。新增对应 Pydantic 出参 schema。
- **验收标准**（对应 spec.md §6.4.1）：
  - `GET /api/v1/user/{id}/ability` 返回 `{dimensions: [{name, value}×5], progress, stars, total_study_time, consecutive_days}`。
  - 越权访问（user_id ≠ JWT user_id 且非教师）→ 403。
- **验证步骤**：
  1. 登录后 `curl -H "Authorization: Bearer <token>" http://localhost:8001/api/v1/user/<uid>/ability` → 返回五维结构。
  2. 用 A 用户 token 访问 B 用户端点 → 403。
- **涉及文件**：
  - `backend/app/api/v1/user.py`（新增端点）
  - `backend/app/schemas/user.py`（新增 AbilityRadarResponse schema）
- **依赖任务**：T5
- **优先级**：P0
- **预估复杂度**：S

### T10 — 新增 POST /reports/level/{level}/generate 关卡综合报告 SSE 端点

- **任务描述**：在 `backend/app/api/v1/report.py` 新增 `POST /api/v1/reports/level/{level}/generate` 端点，鉴权 `get_current_user_id`，入参 `{user_id}`，前置校验该关卡所有子任务已完成（未完成返回 400），调用 `services/level_report.py::generate_level_report_stream()` 返回 `StreamingResponse(media_type="text/event-stream")`。在 `main.py` 路由注册（如 report router 已注册则无需改 main）。
- **验收标准**（对应 spec.md §6.1.4、§9.3）：
  - 关卡全完成 → SSE 流式返回关卡综合报告。
  - 关卡未全完成 → 400 + 错误提示"该关卡尚未全部完成"。
  - Swagger `/docs` 可见该端点。
- **验证步骤**：
  1. 构造关卡 1 全完成的用户 → `curl -N -X POST http://localhost:8001/api/v1/reports/level/1/generate -H "Authorization: Bearer <token>" -d '{"user_id":<uid>}'` → 逐块 SSE 输出。
  2. 未全完成 → 400。
  3. 访问 `http://localhost:8001/docs` → 可见新端点。
- **涉及文件**：
  - `backend/app/api/v1/report.py`（新增端点）
  - `backend/app/schemas/task.py`（如需入参 schema）
- **依赖任务**：T7
- **优先级**：P0
- **预估复杂度**：M

### T11 — 新增 POST /ai/sql-review 错误 SQL 点评端点

- **任务描述**：在 `backend/app/api/v1/ai.py` 新增 `POST /api/v1/ai/sql-review` 端点，鉴权 `get_current_user_id`，入参 `{sql: str, error: str, task_id?: str}`，system prompt 限定为"SQL 错误点评导师"，复用 `call_llm_stream` 流式返回针对 error 的修改建议（SSE）。失败重试 3 次后 yield 降级文案。
- **验收标准**（对应 spec.md §6.5.3）：
  - SQL 报错后调用该端点 → 返回针对该错误的修改建议（非通用对话）。
  - 流式输出，前端可实时 Markdown 渲染。
  - LLM 不可用 → yield 降级文案"AI 点评暂时不可用"。
- **验证步骤**：
  1. `curl -N -X POST http://localhost:8001/api/v1/ai/sql-review -H "Authorization: Bearer <token>" -d '{"sql":"SELECT * FROM nonexistent","error":"relation does not exist"}'` → 流式返回含修改建议。
  2. `/docs` 可见该端点。
- **涉及文件**：
  - `backend/app/api/v1/ai.py`（新增端点 + system prompt 常量）
  - `backend/app/schemas/ai.py`（新增 SqlReviewRequest schema）
- **依赖任务**：无
- **优先级**：P0
- **预估复杂度**：M

### T12 — 教材导入写入 embedding 向量 + RAG 检索对接

- **任务描述**：改造 `backend/app/api/v1/textbook.py` 教材导入流程，文本分块后调用 bge-m3 生成 1024 维嵌入写入 `document_chunks.embedding`；确认 `ai.py::search_textbook()` 的 `<=>` 向量距离 top-k 查询可正常执行。若教材导入无独立端点，则在分块落库环节同步生成嵌入。
- **验收标准**（对应 spec.md §6.6）：
  - 导入教材后 `SELECT count(*) FROM document_chunks WHERE embedding IS NOT NULL` > 0。
  - 学生提问"什么是视图" → `search_textbook` 检索到含"视图"的 chunk 并体现在 AI 回答中。
- **验证步骤**：
  1. 导入一本教材 → `SELECT count(*) FROM document_chunks WHERE embedding IS NOT NULL` 与 chunk 总数一致。
  2. `GET /api/v1/textbook/search?q=视图` → 返回相关 chunk。
  3. AI 助手提问"什么是视图" → 回答含教材内容。
- **涉及文件**：
  - `backend/app/api/v1/textbook.py`（导入流程增加嵌入生成）
  - `backend/app/api/v1/ai.py`（确认 `search_textbook` 查询兼容）
- **依赖任务**：T2
- **优先级**：P0
- **预估复杂度**：M

### T13 — 排行榜视图弃用标注 + 应用层聚合确认

- **任务描述**：明确弃用 `database/init.sql` 中的 `leaderboard` 视图（字段与接口契约不匹配，接口需细粒度 task_scores/level_scores，视图难表达），在 `init.sql` 视图定义处增加注释标注"已弃用，统一走应用层聚合"，确认 `leaderboard.py` 走应用层内存排序分页（现状即此），文档同步标注。
- **验收标准**（对应 design.md §三 C4）：
  - `init.sql` 中 `leaderboard` 视图定义含"已弃用"注释。
  - `leaderboard.py` 不引用该视图，走应用层聚合。
  - 排行榜接口返回字段（task_scores/level_scores/completed_levels）正确。
- **验证步骤**：
  1. `grep -n "已弃用" database/init.sql` → 命中 leaderboard 视图注释。
  2. `GET /api/v1/leaderboard?page=1&size=10&user_id=<uid>` → 返回分页 + `is_me` 高亮。
- **涉及文件**：
  - `database/init.sql`（视图增加弃用注释）
  - `backend/app/api/v1/leaderboard.py`（确认无视图引用，补注释）
- **依赖任务**：无
- **优先级**：P2
- **预估复杂度**：S

---

## 4. 前端组件扩展

> 对应 design.md §1.1.3-D（前端组件）+ §2.5。依赖后端端点就绪。

### T14 — 五维雷达图组件对接 GET /user/{id}/ability

- **任务描述**：改造 `frontend/src/components/RadarChart.vue` 与 `AbilityPanel.vue`，数据源从存量标量进度切换为 `GET /api/v1/user/{id}/ability` 返回的五维结构 `{dimensions: [{name, value}×5], ...}`。新增 `frontend/src/api/user.ts` 中 `getAbility()` 封装。雷达图渲染五维（基础操作/查询优化/事务控制/安全防护/性能调优）。
- **验收标准**（对应 spec.md §6.4.1）：
  - 用户完成多个任务 → 雷达图各维度值随对应任务得分更新。
  - 五维名称与后端返回一致，值域 0-100。
  - 未完成任务的用户 → 雷达图全 0 或空。
- **验证步骤**：
  1. 登录后访问能力画像页面 → 雷达图显示五维，已完成关卡对应维度非 0。
  2. 完成新任务后刷新 → 对应维度值增长。
  3. 浏览器 Network 面板见 `/api/v1/user/<uid>/ability` 请求。
- **涉及文件**：
  - `frontend/src/components/RadarChart.vue`（对接新数据结构）
  - `frontend/src/components/AbilityPanel.vue`（组合容器数据源）
  - `frontend/src/api/user.ts`（新增 `getAbility()`）
- **依赖任务**：T9
- **优先级**：P0
- **预估复杂度**：M

### T15 — 能力画像面板 AbilityPanel 对接新数据源

- **任务描述**：整合 `AbilityPanel.vue` 容器，组合 `RadarChart.vue`（五维雷达）+ `StairProgress.vue`（阶梯进度）+ 学习时长/连续天数展示，统一从 `GET /user/{id}/ability` 拉取数据，Pinia user store 缓存能力数据。处理加载态（"智能体思考中"指示）与错误态。
- **验收标准**（对应 spec.md §6.4.2）：
  - 能力画像面板展示五维雷达 + 进度/星数/学习时长/连续天数。
  - 加载中显示加载指示，错误时显示错误提示。
  - 数据源单一为 `/user/{id}/ability`。
- **验证步骤**：
  1. 访问画像面板 → 五维雷达 + 进度/星数/时长/连续天数齐全。
  2. 断开后端 → 显示错误提示而非空白。
- **涉及文件**：
  - `frontend/src/components/AbilityPanel.vue`（组合逻辑）
  - `frontend/src/stores/user.ts`（缓存 ability 数据）
- **依赖任务**：T9, T14
- **优先级**：P0
- **预估复杂度**：S

### T16 — 错误 SQL 点评按钮接入 SqlPlayground

- **任务描述**：在 `frontend/src/components/game/SqlPlayground.vue` 中，SQL 执行失败（`success=false`）时显示"AI 点评"按钮，点击调用 `POST /api/v1/ai/sql-review`（SSE 流式），用 `StreamMarkdown.vue` 实时渲染修改建议。新增 `frontend/src/api/ai.ts` 中 `sqlReview()` 封装（SSE fetch）。
- **验收标准**（对应 spec.md §6.5.3）：
  - SQL 报错后点击"AI 点评" → 返回针对该错误的修改建议，流式渲染。
  - 点评中显示"智能体思考中"加载指示。
  - 无错误时不显示"AI 点评"按钮。
- **验证步骤**：
  1. 在 SQL 沙盒提交 `SELECT * FROM nonexistent` → 出错后显示"AI 点评"按钮。
  2. 点击 → 流式渲染修改建议（Markdown 格式）。
  3. 提交正确 SQL → 不显示按钮。
- **涉及文件**：
  - `frontend/src/components/game/SqlPlayground.vue`（增加按钮 + 流式渲染）
  - `frontend/src/api/ai.ts`（新增 `sqlReview()` SSE 封装）
- **依赖任务**：T11
- **优先级**：P0
- **预估复杂度**：S

### T17 — 关卡综合报告弹窗组件

- **任务描述**：新建或改造 `frontend/src/components/common/ExperimentReportModal.vue` 作为关卡综合报告弹窗，接收 `POST /reports/level/{level}/generate` 的 SSE 流式内容，实时 Markdown 渲染。三态：`idle`（生成按钮）/ `generate`（"智能体思考中"模态阻塞）/ `view`（流式内容展示）。复用 `StreamMarkdown.vue`。
- **验收标准**（对应 spec.md §6.1.4、§9.3）：
  - 关卡全完成 → 弹窗流式展示关卡综合报告。
  - 生成中模态阻塞交互，显示加载指示。
  - 流式内容实时 Markdown 渲染（含换行/标题格式）。
- **验证步骤**：
  1. 触发关卡综合报告 → 弹窗打开，文字逐块出现。
  2. 生成中点击背景 → 不关闭（模态阻塞）。
  3. 内容含 Markdown 标题/列表正确渲染。
- **涉及文件**：
  - `frontend/src/components/common/ExperimentReportModal.vue`（三态 + SSE 接收）
  - `frontend/src/api/task.ts`（新增 `generateLevelReport()` SSE 封装）
- **依赖任务**：T10
- **优先级**：P0
- **预估复杂度**：M

### T18 — 关卡全完成触发关卡综合报告 + 徽章弹窗

- **任务描述**：在 `frontend/src/views/ChallengeView.vue`（或任务完成回调处），单任务报告生成后检查同关卡任务是否全完成，全完成时触发 `POST /reports/level/{level}/generate`（SSE）打开 `ExperimentReportModal.vue`，并调用成就服务（T6 对应的后端端点或前端检查）弹出 `BadgeAwardModal.vue` 徽章弹窗。完成标记携带固定 taskId/level 参数，杜绝响应式漂移。
- **验收标准**（对应 spec.md §6.1.4、§6.7.4）：
  - 关卡 1 的 4 个子任务全部完成 → 触发关卡 1 综合报告流式生成 + 徽章弹窗。
  - 快速连续完成多任务 → 每个任务标记自身 ID，不串位。
  - 未全完成 → 不触发关卡报告。
- **验证步骤**：
  1. 完成关卡 1 全部 4 个子任务 → 关卡综合报告弹窗 + 徽章弹窗依次出现。
  2. 仅完成 3 个 → 不触发关卡报告。
  3. 快速连续完成多任务 → 各任务标记正确。
- **涉及文件**：
  - `frontend/src/views/ChallengeView.vue`（完成回调 + 关卡判定）
  - `frontend/src/components/common/BadgeAwardModal.vue`（徽章弹窗，可能需对接成就服务返回）
  - `frontend/src/stores/task.ts`（完成状态管理）
- **依赖任务**：T6, T10, T17
- **优先级**：P0
- **预估复杂度**：M

---

## 5. 安全加固

> 对应 design.md §三 C7-C12 + §2.6.1 + spec.md §8.3。本组任务大多无依赖，可并行。

### T19 — CORS 默认白名单纳入 5174

- **任务描述**：将 `http://localhost:5174` 与 `http://127.0.0.1:5174` 纳入 `backend/app/core/config.py` 的 `CORS_ORIGINS` 默认白名单，使前端 5174 端口无需依赖 `.env` 覆盖即可跨域访问后端。
- **验收标准**（对应 spec.md §8.3、§10 O4）：
  - 不配置 `.env` 的 `CORS_ORIGINS` 时，前端 5174 → 后端 8001 跨域请求不被拦截。
  - 响应头 `Access-Control-Allow-Origin` 含 `http://localhost:5174`。
- **验证步骤**：
  1. 删除 `.env` 中 `CORS_ORIGINS` 配置，重启后端。
  2. 前端 5174 发起 API 请求 → 不报 CORS 错误，响应头含 `Access-Control-Allow-Origin: http://localhost:5174`。
- **涉及文件**：
  - `backend/app/core/config.py`（默认 CORS_ORIGINS 增加 5174）
- **依赖任务**：无
- **优先级**：P0
- **预估复杂度**：S

### T20 — 越权访问修复：stage-answers/reports 校验 JWT user_id

- **任务描述**：在 `backend/app/api/v1/task.py` 的 `stage-answers` 端点（GET/POST/DELETE）与 `report.py` 的 `GET /reports/user/{user_id}` 端点增加鉴权校验：路径 `user_id` 必须等于 JWT `current_user_id`，或当前用户角色为教师（`role == "teacher"`）放行，否则返回 403。杜绝任何登录用户读写他人阶段答题/报告。
- **验收标准**（对应 design.md §三 C12、R3）：
  - A 用户 token 访问 B 用户的 `stage-answers`/`reports/user/{B}` → 403。
  - 教师角色访问任意用户 → 放行。
  - 用户访问自身资源 → 正常。
- **验证步骤**：
  1. 用 A token `GET /api/v1/tasks/user/<B>/stage-answers` → 403。
  2. 用 A token `GET /api/v1/reports/user/<B>` → 403。
  3. 用 A token 访问自身 → 200。
  4. 教师 token 访问任意 → 200。
- **涉及文件**：
  - `backend/app/api/v1/task.py`（stage-answers 端点加校验）
  - `backend/app/api/v1/report.py`（`GET /reports/user/{user_id}` 加鉴权 + 校验）
- **依赖任务**：无
- **优先级**：P0
- **预估复杂度**：M

### T21 — SQL 沙盒执行超时控制

- **任务描述**：在 `backend/app/api/v1/sql.py` 的 SQL 执行环节增加超时控制，通过 `SET statement_timeout` 或 `asyncpg.connect(timeout=)` 限制单次执行时长（如 30 秒），超时返回 `success=false` + error 含"执行超时"，避免长查询阻塞事件循环。
- **验收标准**（对应 design.md §三 C7、R6）：
  - 提交 `SELECT pg_sleep(100)`（假设未被黑名单拦截的场景）或长查询 → 超时返回 `success=false`，error 含"执行超时"。
  - 正常短查询不受影响。
- **验证步骤**：
  1. 提交 `SELECT count(*) FROM generate_series(1, 100000000)` → 超时返回 `success=false` + "执行超时"。
  2. 提交 `SELECT 1` → 正常返回。
- **涉及文件**：
  - `backend/app/api/v1/sql.py`（执行前 `SET statement_timeout` 或 asyncpg timeout）
  - `backend/app/core/config.py`（新增 `SQL_EXEC_TIMEOUT` 配置项，默认 30）
- **依赖任务**：无
- **优先级**：P1
- **预估复杂度**：S

### T22 — 移除 sql.py 入参误导（schema_name/user_id 冗余）

- **任务描述**：清理 `backend/app/api/v1/sql.py::SqlExecuteRequest` 中冗余且未校验一致性的入参：移除 `schema_name`（默认 `bank_schema` 但实际未使用，强制 `user_{user_id}`）与 `user_id`（与 JWT `current_user_id` 冗余），统一以 JWT 为准。同步调整前端 `sql.ts` 调用入参。
- **验收标准**（对应 design.md §三 C9/C11）：
  - `SqlExecuteRequest` 仅含 `{sql, read_only}`，`user_id`/`schema_name` 不再作为入参。
  - 执行时 user_id 取自 JWT，schema 取 `user_{jwt_user_id}`。
  - 前端调用不再传 `user_id`/`schema_name`。
- **验证步骤**：
  1. `/docs` 中 `SqlExecuteRequest` schema 仅含 `sql`/`read_only`。
  2. 前端 SQL 沙盒执行正常，schema 隔离仍按 `user_{jwt_user_id}`。
- **涉及文件**：
  - `backend/app/api/v1/sql.py`（移除入参，user_id 取自 JWT）
  - `frontend/src/api/sql.ts`（调用入参清理）
- **依赖任务**：无
- **优先级**：P1
- **预估复杂度**：S

### T23 — bank_schema 遗留确认与清理

- **任务描述**：确认 `backend/app/core/database.py` 连接级 `search_path=bank_schema,public` 中 `bank_schema` 是否为遗留（代码中未见创建该 schema），若确认遗留则改为 `search_path=public`，或在 `init.sql` 中补建 `bank_schema`（视确认结果而定）。倾向移除遗留，统一 `public` + 沙盒 `user_{id}`。
- **验收标准**（对应 design.md §三 C10）：
  - 数据库连接 `search_path` 不含未创建的 `bank_schema`，或 `bank_schema` 已显式创建。
  - 业务表查询与沙盒执行均正常。
- **验证步骤**：
  1. 后端启动无 `schema "bank_schema" does not exist` 警告。
  2. 业务 API 与 SQL 沙盒执行均正常。
- **涉及文件**：
  - `backend/app/core/database.py`（search_path 调整）
  - `database/init.sql`（视情况补建或注释）
- **依赖任务**：无
- **优先级**：P1
- **预估复杂度**：S

### T24 — JWT_SECRET 启动校验非占位值

- **任务描述**：在 `backend/app/main.py` 启动时（或 `config.py` 校验）检测 `JWT_SECRET` 是否为开发占位值 `change-me-in-production-...`，若是则打印警告（开发环境）或拒绝启动（生产环境，通过 `ENVIRONMENT` 环境变量区分），强制生产更换强随机串。
- **验收标准**（对应 design.md §三 R4、spec.md §10 O5）：
  - 生产环境（`ENVIRONMENT=production`）下 `JWT_SECRET` 为占位值 → 拒绝启动 + 明确错误。
  - 开发环境 → 打印警告但正常启动。
- **验证步骤**：
  1. 设置 `ENVIRONMENT=production` 且 `JWT_SECRET` 为占位值 → 后端启动失败，错误含"JWT_SECRET 必须更换"。
  2. 开发环境 → 启动日志含警告，服务正常。
- **涉及文件**：
  - `backend/app/main.py`（启动校验逻辑）
  - `backend/app/core/config.py`（新增 `ENVIRONMENT` 配置项）
- **依赖任务**：无
- **优先级**：P1
- **预估复杂度**：S

---

## 6. 部署与配置

> 对应 spec.md §7（测试策略）+ §10（开放问题）+ design.md §三 C15。含测试框架引入与文档同步。

### T25 — 端口文档统一为 8001

- **任务描述**：将 `AGENTS.md`、`README.md`、`START_GUIDE.md` 等文档中后端端口从历史值 8000 统一更新为实际值 8001，含验证 URL、启动命令、代理配置说明，消除新环境部署误导。
- **验收标准**（对应 spec.md §10 O1、design.md R9）：
  - 项目文档中后端端口统一为 8001，无 8000 残留。
  - 验证 URL（`http://localhost:8001/health` 等）正确。
- **验证步骤**：
  1. `grep -rn "8000" AGENTS.md README.md START_GUIDE.md` → 无后端端口相关命中（排除无关）。
  2. 文档中验证 URL 均为 8001。
- **涉及文件**：
  - `AGENTS.md`
  - `README.md`
  - `START_GUIDE.md`
- **依赖任务**：无
- **优先级**：P1
- **预估复杂度**：S

### T26 — 核对并补齐 seed.sql 任务 5.2 种子

- **任务描述**：核对 `database/seed.sql` 是否遗漏任务 5.2（社区贡献）的种子数据（`TASK_NAMES` 定义 15 个任务，seed.sql 仅 14 条），补齐 5.2 种子或明确标注为"无种子（开放任务）"，消除前端任务 5.2 空白。
- **验收标准**（对应 spec.md §10 O2、design.md R8）：
  - `SELECT count(*) FROM tasks` ≥ 15，或 5.2 明确标注"无种子"。
  - 前端任务 5.2 入口可见且可进入。
- **验证步骤**：
  1. `psql -U postgres -d opengauss_training -c "SELECT count(*) FROM tasks;"` → ≥ 15 或 5.2 有明确标注。
  2. 前端闯关入口可见 15 个任务。
- **涉及文件**：
  - `database/seed.sql`（补齐 5.2 或增加注释标注）
- **依赖任务**：无
- **优先级**：P1
- **预估复杂度**：S

### T27 — 引入 pytest 后端测试框架 + 核心用例

- **任务描述**：在 `backend/` 引入 pytest + httpx.AsyncClient + pytest-asyncio 测试依赖，新建 `backend/tests/` 目录，编写核心用例覆盖：`compute_score` 得分公式边界值、SQL 沙盒安全拦截（黑名单/多语句/只读/受保护库）、报告幂等去重（含 DB 唯一约束）、auth JWT 签发校验、`calc_ability_radar` 五维映射。配置 `pytest.ini`/`conftest.py`（测试数据库 fixture）。
- **验收标准**（对应 spec.md §7.2、§10 O3、design.md R10）：
  - `cd backend; pytest` 全部通过。
  - 覆盖 `compute_score` 边界值（time_ratio 各分段、mistakes=0/5）、SQL 沙盒 7 条安全规则、报告幂等（并发去重）、JWT 签发校验、五维雷达映射。
- **验证步骤**：
  1. `cd backend; .\venv\Scripts\Activate.ps1; pip install pytest httpx pytest-asyncio; pytest -v` → 全绿。
  2. 覆盖率报告显示核心公式与安全拦截被覆盖。
- **涉及文件**：
  - `backend/requirements.txt`（增加 pytest/httpx/pytest-asyncio）
  - `backend/tests/conftest.py`（新建，fixture）
  - `backend/tests/test_report.py`（新建，得分公式 + 幂等）
  - `backend/tests/test_sql.py`（新建，安全拦截）
  - `backend/tests/test_ability.py`（新建，五维雷达）
- **依赖任务**：T1, T5, T8
- **优先级**：P1
- **预估复杂度**：L

### T28 — 引入 Vitest 前端测试框架 + 核心用例

- **任务描述**：在 `frontend/` 引入 Vitest + @vue/test-utils 测试依赖，配置 `package.json` 的 `test` 脚本与 `vitest.config.ts`，编写核心用例覆盖：阶段判定逻辑、报告弹窗三态（idle/generate/view）、401 拦截跳转、五维雷达图渲染。
- **验收标准**（对应 spec.md §7.2、§10 O3）：
  - `cd frontend; npm test` 全部通过。
  - 覆盖报告弹窗三态切换、401 拦截跳登录、雷达图五维渲染。
- **验证步骤**：
  1. `cd frontend; npm install -D vitest @vue/test-utils; npm test` → 全绿。
- **涉及文件**：
  - `frontend/package.json`（增加 test 脚本 + 依赖）
  - `frontend/vitest.config.ts`（新建）
  - `frontend/src/components/common/__tests__/ChallengeReportModal.test.ts`（新建）
  - `frontend/src/api/__tests__/http.test.ts`（新建）
- **依赖任务**：T14
- **优先级**：P2
- **预估复杂度**：L

### T29 — total_study_time 改为真实用时聚合

- **任务描述**：改造 `backend/app/api/v1/task.py` 任务提交逻辑，将固定 `total_study_time += 1800` 改为按前端上报的 `stage_times` 聚合真实用时（或按 `time_cost` 入参），增加服务端合理性校验（如单任务用时上限 7200 秒，防篡改），使排行榜"学习时长"维度真实。
- **验收标准**（对应 design.md §三 C15、R14）：
  - 完成任务后 `users.total_study_time` 增量为真实用时（来自 stage_times 聚合），非固定 1800。
  - 上报用时超过上限 → 截断为上限并记录警告。
- **验证步骤**：
  1. 提交任务时上报 `stage_times` 合计 600 秒 → `total_study_time` 增 600。
  2. 上报 99999 秒 → 截断为 7200，日志含警告。
- **涉及文件**：
  - `backend/app/api/v1/task.py`（`update_user_progress` 用时聚合）
  - `backend/app/schemas/task.py`（TaskSubmit 入参增加 stage_times 校验）
- **依赖任务**：无
- **优先级**：P2
- **预估复杂度**：S

---

## 7. 关键路径与并行执行建议

### 7.1 关键路径

依赖链最长的路径（决定项目最短工期）：

```
路径 A（关卡综合报告主链路，最长）：
  T7 (L) → T10 (M) → T17 (M) → T18 (M)
  服务层关卡报告 → 端点 → 弹窗组件 → 触发逻辑
  总复杂度：L+M+M+M

路径 B（能力画像链路）：
  T5 (M) → T9 (S) → T14 (M) → T15 (S)
  五维雷达服务 → 端点 → 雷达图组件 → 画像面板

路径 C（教材 RAG 链路）：
  T2 (M) → T12 (M)
  embedding 列 → 教材导入写入向量

路径 D（报告幂等链路）：
  T1 (S) → T8 (S)
  唯一约束 → 端点兜底

路径 E（SQL 点评链路）：
  T11 (M) → T16 (S)
  点评端点 → 前端按钮

路径 F（测试链路）：
  T1 (S) + T5 (M) + T8 (S) → T27 (L)
  被测对象就绪 → 后端测试
```

**关键路径**：路径 A（T7→T10→T17→T18），4 个任务串行，含 1 个 L，建议优先启动 T7。

### 7.2 并行执行建议

**第一批（无依赖，可全部并行，共 22 个）**：
- 数据模型：T1, T2, T3, T4
- 后端服务：T5, T6, T7
- 后端路由：T11, T13
- 安全加固：T19, T20, T21, T22, T23, T24
- 部署配置：T25, T26, T29
- 说明：T8/T9/T10/T12/T14-T18/T27/T28 有依赖，留待后续批次

**第二批（依赖第一批，可并行）**：
- T8（依赖 T1）— 报告端点兜底
- T9（依赖 T5）— 能力画像端点
- T10（依赖 T7）— 关卡报告端点
- T12（依赖 T2）— 教材嵌入写入
- T16（依赖 T11）— SQL 点评按钮

**第三批（依赖第二批）**：
- T14（依赖 T9）— 雷达图组件
- T17（依赖 T10）— 关卡报告弹窗

**第四批（依赖第三批）**：
- T15（依赖 T9, T14）— 画像面板
- T18（依赖 T6, T10, T17）— 关卡触发逻辑

**第五批（测试，依赖前序）**：
- T27（依赖 T1, T5, T8）— 后端测试
- T28（依赖 T14）— 前端测试

### 7.3 优先级执行顺序建议

1. **P0 必做（15 个）**：优先完成 T1/T2/T5/T7/T8/T9/T10/T11/T12/T14/T15/T16/T17/T18/T19/T20，构成核心能力闭环（报告幂等 + RAG + 能力画像 + 关卡综合报告 + SQL 点评 + 越权修复 + CORS）。
2. **P1 重要（10 个）**：T4/T6/T21/T22/T23/T24/T25/T26/T27 紧随其后，补齐迁移、成就、超时、文档、测试。
3. **P2 可选（4 个）**：T3/T13/T28/T29 视资源情况推进，缓存列/视图标注/前端测试/真实用时为增强项。

### 7.4 风险提示

- **T2（pgvector）**：需确认 PostgreSQL 17 支持 pgvector 扩展，若环境无扩展需先安装。
- **T7（关卡报告流式）**：依赖 `ai.py` 的 `call_llm_stream`，若该函数紧耦合 chat 端点，需先抽取为公共函数。
- **T27（后端测试）**：需测试数据库隔离，避免污染开发库；建议 `conftest.py` 使用独立测试库或事务回滚 fixture。
- **T18（关卡触发）**：依赖 T6/T10/T17 三者就绪，是集成点，建议最后整合验证。