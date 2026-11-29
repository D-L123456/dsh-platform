# 数据库闯关智能体 — 项目上下文

## 项目概述

将原有的单文件 HTML 项目（openGauss 数据库实训平台，2385行）重构为 Vue3 + FastAPI + PostgreSQL 的全栈应用，页面和功能与原 index.html 一比一还原。项目已改名为"数据库闯关智能体"。电子教材（DOCX）已切割导入，按知识节点对应，支持向量化语义搜索和 LLM 增强节点信息。闯关任务采用三阶段递进系统，引入7种游戏化交互组件，14个任务关卡全部设计完成。**所有 Stage 组件的 SQL 验证逻辑已统一接入后端真实验证（PostgreSQL 真执行）。** 已添加用户登录/注册系统。

## 技术栈

- **前端**：Vue3 + Pinia + Vue Router + Vite + TypeScript
- **后端**：FastAPI + SQLAlchemy 2.0 (async) + asyncpg + uvicorn
- **数据库**：PostgreSQL 17（`opengauss_training`，端口5432，pgvector 已启用）
- **LLM**：openpangu-2.0-flash（`https://api.modelarts-maas.com/v2/chat/completions`）
- **Embedding**：bge-m3 1024维（`https://api.modelarts-maas.com/v1/embeddings`）
- **Image**：qwen-image-edit-2509（`https://api.modelarts-maas.com/v1/images/generations`）

## 关键经验与踩坑记录

- Vue `<style scoped>` 无法应用到 JS 动态创建的 SVG 元素，必须用非 scoped `<style>` 块
- SVG 渐变 ID 需要唯一前缀避免作用域冲突
- 遮罩层用 `<Teleport to="body">`
- Vue `ref<Set>` 无法追踪 `Set.add()` 变更，必须替换整个 Set 引用触发响应式更新
- `loadProgress()` 是 async 的，更新 `completedNodeIds` 后必须调用 `refreshNodeColors()` 才能刷新节点颜色
- CSS `.flow-block.done` 需要 `!important` 确保已完成方块始终为绿色
- LLM API 连接不稳定，需要重试逻辑（3次重试，间隔5秒）
- Image API 返回的 b64_json 包含 `data:image/png;base64,` 前缀，需要去掉前缀再解码
- **SQLAlchemy `conn.execute()` 不能直接传字符串**，必须用 `text()` 包装，且 DDL/DML 后需要 `conn.commit()`
- openGauss 兼容 PostgreSQL 协议，asyncpg 驱动可直连，只有全密态(4.1)和 DB4AI(4.2) 需要真正的 openGauss 实例
- **SqlPlayground 默认 `useBackend=true`，已内部执行SQL，`@execute` 回调不应再次执行同一条SQL**，应改用验证查询
- **`unlockedStage.value = N` 必须用 `Math.max(unlockedStage.value, N)` 防止回退锁死**
- **随手清理临时脚本**

## 数据库状态

### public schema（系统表）
- users（含username/password_hash）, tasks, user_tasks, achievements, user_achievements
- knowledge_nodes, learning_resources
- textbook_chapters, textbook_sections（46行）, textbook_images（333行）, document_chunks（769行+1024维embedding）

### bank_schema（银行业务表）✅ 已初始化
- customers（5行）、accounts（5行）、transactions（10行）、password_log（0行）、freeze_log（0行）

## 架构设计

### 闯关设计原则
- 每关3阶段递进，围绕任务要求融入游戏元素
- 游戏元素必须围绕学习目标服务（拒绝纯游戏方案如黄金矿工）
- 交互形式多样化（7种组件），不能千篇一律的SQL编辑
- 难度要达到培养合格数据库工程师的目标
- 多考一些SQL，不要只考核一两句

### 后端真实验证架构
- SqlPlayground 组件默认 `useBackend=true`，自动调用 `POST /api/v1/sql/execute` 在 PostgreSQL 中真实执行
- `@execute` 回调不再做前端字符串匹配，而是通过后端查询验证结果
- Task31（VIEW）→ 查询视图是否存在；Task32（PROC）→ 查询 `pg_proc`；Task33（TRIGGER）→ 查询 `pg_trigger`
- Task34（事务）→ 后端真实执行事务脚本
- Task21（INSERT）→ 执行后查询 count 验证行数
- Task41/42（全密态/DB4AI）→ PostgreSQL 不支持，保留前端关键字判断
- SqlPlayground 执行SQL后自动调用 `refreshDataPanel()` 刷新数据面板

### 用户认证系统
- 后端：users表含username/password_hash，auth.py提供login/register/me API，MD5密码哈希
- 前端：LoginView.vue（左栏60%动态终端打字动画+右栏登录注册表单），user store含login/register/logout/isLoggedIn
- 路由守卫：未登录自动跳转/login
- 演示账号：zhangsan/123456

### 知识图谱节点颜色规则
- 进度：灰色=未完成，红色=正在学习，绿色=已完成；子节点全绿时父节点也要变绿
- 层级：根节点深蓝，父节点紫色，子节点绿色，孙节点琥珀色

## 已完成清单

1. ✅ 数据库初始化（7张原始表 + 种子数据）
2. ✅ 后端框架完整搭建（FastAPI + SQLAlchemy + asyncpg）
3. ✅ 前端框架完整搭建（Vue3 + Pinia + Vue Router + Vite）
4. ✅ 所有 API 接口已实现
5. ✅ MindMap 组件迁移完成（含进度着色+层级颜色+子节点点击弹窗跳转KnowledgeView）
6. ✅ TaskList/ChallengeView/Achievement/UserInfo/Leaderboard/KnowledgeView/ProfileView/TextbookView 全部迁移
7. ✅ 电子教材 DOCX 解析（11章，331KB文本，333张图片）
8. ✅ pgvector 扩展 + 769个文本分块向量化 + 49个知识节点 LLM 增强 + 46个教材小节精确映射
9. ✅ nodeInfo.ts 补充14个父节点信息
10. ✅ KnowledgeView 层级颜色区分（蓝/紫/绿）+ 粒子流动效果
11. ✅ ChallengeView Set响应式修复 + 任务方块常绿 + loadProgress后refreshNodeColors
12. ✅ AI学习助手：全局悬浮气泡+对话面板（SSE流式输出+marked实时Markdown渲染）
13. ✅ AI助手：可拖动+可缩放+关闭按钮+自定义头像和名称（localStorage持久化）
14. ✅ AI助手头像用 qwen-image-edit 生成（保存在 public/ai-avatar.png）
15. ✅ 楼梯折叠：document点击监听+遮罩层虚化效果双重机制
16. ✅ 项目名改为"数据库闯关智能体"
17. ✅ 流式输出双头像bug修复
18. ✅ 7个游戏化组件创建：SqlPlayground、SecurityScanner、BusinessFlow、DataDetective、QueryBuilder、EventChain、ConceptExplorer
19. ✅ 14个任务关卡全部设计完成（实验1-5，每个任务3阶段，形式组合各不相同）
20. ✅ 全部集成到 ChallengeView 并构建验证通过
21. ✅ 后端SQL执行API：`POST /api/v1/sql/execute`（真执行+安全拦截+只读模式）
22. ✅ 前端sql.ts API封装 + SqlPlayground接入后端真执行（useBackend=true默认）
23. ✅ Task11Stages阶段切换过渡动画修复
24. ✅ bank_schema 初始化（5张业务表 + 种子数据：5客户/5账户/10交易）
25. ✅ 后端 sql.py 修复：text()包装 + conn.commit()
26. ✅ 后端 venv 创建 + 依赖安装
27. ✅ 后端+前端联调测试通过（SQL真执行 + 代理正常）
28. ✅ 全部14个Stage组件验证逻辑改为后端真执行
29. ✅ AI助手系统提示词扩充（项目架构+闯关体系+bank_schema表结构+7种组件+验证机制）
30. ✅ AI助手欢迎语和快捷按钮更新（闯关进度/学习建议/业务表结构/知识问答）
31. ✅ 14个Bug审查并修复（QueryBuilder导入/SQL双重执行/空结果校验/unlockedStage回锁/checkImport静默/alterAccounts标志冲突/事务分类逻辑/未使用import/命名不一致）
32. ✅ 用户登录/注册系统（后端auth.py + 前端LoginView.vue + user store + 路由守卫）
33. ✅ 登录页左侧终端动画扩展（25行完整数据库操作演示）
34. ✅ nodeInfo.ts 重复key "1.1" 修复（构建零warning）
35. ✅ SqlPlayground 数据面板自动刷新（refreshDataPanel后端查询）

## 待完成/可优化

1. 🔧 Task41/42 的全密态和DB4AI特性在PostgreSQL中无法真正执行，目前保留前端关键字判断，如有openGauss实例可改为真实验证
2. 🔧 更多错误处理和用户友好提示（如后端未启动时的引导）
3. 🔧 E2E 测试覆盖

## 目录结构

```
open2/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI 入口（含 auth + sql 路由）
│   │   ├── core/
│   │   │   ├── config.py        # 配置（PROJECT_NAME="数据库闯关智能体"）
│   │   │   └── database.py      # 数据库连接
│   │   ├── models/base.py       # ORM 模型（User含username/password_hash）
│   │   └── api/v1/
│   │       ├── auth.py          # 登录/注册/获取当前用户 API
│   │       ├── ai.py            # AI chat（SSE流式，系统提示词已扩充项目上下文）
│   │       ├── sql.py           # SQL执行（text()包装+conn.commit()）
│   │       ├── task.py          # 任务API
│   │       ├── textbook.py      # 教材API
│   │       ├── knowledge.py     # 知识节点API
│   │       ├── leaderboard.py   # 排行榜API
│   │       └── user.py          # 用户API
│   ├── .env                     # 环境配置
│   └── .venv/                   # Python虚拟环境
├── frontend/
│   ├── src/
│   │   ├── main.ts / App.vue / router/index.ts（含/login + 路由守卫）
│   │   ├── views/
│   │   │   ├── LoginView.vue    # 登录/注册页（左栏动态终端+右栏表单）
│   │   │   ├── HomeView.vue / ChallengeView.vue / KnowledgeView.vue
│   │   │   ├── ProfileView.vue / TextbookView.vue
│   │   ├── components/
│   │   │   ├── game/            # 7个游戏化组件（SqlPlayground含refreshDataPanel）
│   │   │   ├── challenge/       # 14个TaskStages组件（全部已修复bug）
│   │   │   ├── common/          # AIAssistant（欢迎语+快捷按钮已更新）
│   │   │   └── home/            # MindMap, TaskList, Achievement, UserInfo（含退出按钮）, Leaderboard
│   │   ├── stores/user.ts       # 用户store（含login/register/logout/isLoggedIn，localStorage持久化）
│   │   ├── api/                 # sql.ts, ai.ts, task.ts, textbook.ts, user.ts（含login/register）
│   │   └── data/                # nodeInfo.ts, mindmap.ts, expData.ts, taskDetail.ts, badges.ts
│   └── public/ai-avatar.png     # AI助手头像
└── database/
    ├── init.sql                 # 原始7张表
    └── seed.sql                 # 种子数据
```

## 启动方式

```bash
# 后端
cd backend && .venv/Scripts/python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# 前端
cd frontend && npm run dev
```

前端 Vite 代理：`/api` → `http://localhost:8000/api`，`/static` → `http://localhost:8000/static`
