# AGENTS.md — 智能体复原与运行指令

> 本文件供 AI 智能体（CodeArts / Claude Code / Cursor 等）读取并执行项目环境复原。
> 智能体收到"复原环境""启动项目""初始化"等指令时，应按下方流程逐步执行。

## 项目简介

openGauss 数据库实训平台 — **3D 元宇宙独立版**。从原 `open2` 仓库分离出的 3D 版本，包含 3D 前端（Three.js 太阳系知识图谱）、完整 FastAPI 后端、数据库脚本与 3D 静态资源，可独立运行。

## 技术栈

| 层 | 技术 | 端口 |
|----|------|------|
| 前端 | Vue 3 + Vite + TypeScript + TailwindCSS + Three.js 0.185 + @tresjs/core + @tresjs/cientos | 5174 |
| 后端 | Python + FastAPI 0.109 + uvicorn + SQLAlchemy 2.0 (async) + asyncpg | 8000 |
| 数据库 | PostgreSQL（库名 `opengauss_training`） | 5432 |
| AI | qwen3-32b（LLM）+ bge-m3（Embedding），通过 ModelArts MaaS | — |

## 目录结构

```
open2_3d/
├── frontend/              # 3D 前端
│   ├── package.json       # three@0.185.1, @tresjs/core@5.8.3
│   ├── vite.config.ts     # 端口 5174，代理 /api /static /gx → localhost:8000
│   └── src/
│       ├── views/         # MetaverseView(3D主页), KnowledgeGraphView, ChallengeView, KnowledgeView, LeaderboardView
│       ├── components/    # KnowledgeGraph3D.vue(核心3D渲染), game/, challenge/, common/
│       ├── api/           # 9 个 API 封装（axios，baseURL=/api/v1）
│       ├── stores/        # Pinia: knowledge, task, user
│       └── data/          # 知识图谱、能力、成就等静态数据
├── backend/               # FastAPI 后端
│   ├── run_server.py      # 入口: uvicorn.run("app.main:app", host="0.0.0.0", port=8000)
│   ├── requirements.txt   # 13 个依赖
│   ├── .env               # 数据库连接 + LLM/Embedding API Key（已配置真实密钥）
│   └── app/
│       ├── main.py        # FastAPI 入口，11 个路由 + /static + /gx 挂载
│       ├── core/          # config.py(配置), database.py(异步引擎), security.py(JWT)
│       ├── models/base.py # 15 个 ORM 模型（SQLAlchemy）
│       ├── schemas/       # Pydantic 模型: ai, task, user
│       ├── services/      # ability.py
│       └── api/v1/        # 11 个路由: auth, user, task, knowledge, leaderboard, textbook, ai, sql, classes, egg, report
├── competition/           # 3D 静态资源（后端通过 /gx 路径提供）
│   ├── wholePlanets.glb   # 行星模型
│   ├── showroom.glb       # 展厅模型
│   ├── personModel.glb    # 人物模型
│   └── galaxy.html, scene_nav.js, ...
├── database/
│   ├── init.sql           # 建表脚本（7 张原始表 + 索引 + leaderboard 视图）
│   └── seed.sql           # 种子数据（14 个任务 + 默认用户）
├── start.bat              # Windows 一键启动
├── README.md              # 项目说明
└── AGENTS.md              # 本文件
```

## 环境前置要求

智能体复原前，必须确认以下环境已安装：

| 依赖 | 最低版本 | 验证命令 |
|------|---------|---------|
| Node.js | 18（推荐 20+） | `node -v` |
| Python | 3.10+ | `python --version` |
| PostgreSQL | 14+ | `psql --version` |
| npm | 随 Node.js | `npm -v` |

若任一缺失，应先提示用户安装，不可跳过。

## 复原流程（智能体执行）

> 智能体应按顺序执行以下步骤，每步完成后做存在性检查再进入下一步。
> 工作目录默认为本项目根（即本文件所在目录）。

### 步骤 1：复原后端 Python 环境

```powershell
# 进入后端目录
cd backend

# 创建虚拟环境（若不存在）
if (-not (Test-Path "venv")) { python -m venv venv }

# 激活虚拟环境
.\venv\Scripts\Activate.ps1

# 安装依赖
pip install -r requirements.txt

# 验证关键依赖
python -c "import fastapi, uvicorn, sqlalchemy, asyncpg, bcrypt, jwt; print('backend deps OK')"
```

**检查点**：上述 `import` 语句无报错即通过。若 `asyncpg` 安装失败，需确认 Python 版本 ≥ 3.10 且有 C 编译器（Windows 一般自带）。

### 步骤 2：复原前端 Node.js 环境

```powershell
cd frontend

# 安装依赖（若 node_modules 不存在或 package-lock.json 有变更）
npm install

# 验证关键依赖
node -e "require('three'); require('@tresjs/core'); require('vite'); console.log('frontend deps OK')"
```

**检查点**：`node_modules/three` 目录存在且上述 `require` 无报错即通过。

### 步骤 3：初始化数据库

数据库连接配置在 `backend/.env`：
```
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/opengauss_training
```
默认用户名/密码：`postgres` / `postgres`。若不同，需先修改 `backend/.env`。

```powershell
# 1) 创建数据库（若不存在）
psql -U postgres -c "CREATE DATABASE opengauss_training;"

# 2) 执行建表脚本
psql -U postgres -d opengauss_training -f database/init.sql

# 3) 导入种子数据
psql -U postgres -d opengauss_training -f database/seed.sql
```

**检查点**：
```powershell
# 验证表已创建
psql -U postgres -d opengauss_training -c "\dt"
# 应看到 users, tasks, user_tasks, knowledge_nodes 等表

# 验证种子数据
psql -U postgres -d opengauss_training -c "SELECT count(*) FROM tasks;"
# 应返回 14（14 个任务）
```

> **说明**：即使不执行 `init.sql`，后端启动时也会通过 `Base.metadata.create_all` 自动建表，但 **种子数据（14 个任务、默认用户）必须手动导入** `seed.sql`，否则前端无内容可显示。

### 步骤 4：验证 3D 静态资源

```powershell
# 确认 .glb 模型文件存在
Test-Path "competition\wholePlanets.glb"   # 应为 True
Test-Path "competition\showroom.glb"       # 应为 True
Test-Path "competition\personModel.glb"    # 应为 True
```

若缺失，3D 场景的行星/展厅/人物将无法加载。

## 启动项目

### 方式 A：一键启动（Windows）

```powershell
.\start.bat
```
会分别开两个窗口运行后端和前端。

### 方式 B：手动启动（推荐智能体使用，便于捕获日志）

**启动后端**（在 backend 目录，虚拟环境已激活）：
```powershell
cd backend
.\venv\Scripts\Activate.ps1
python run_server.py
# 或: uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

**启动前端**（在 frontend 目录，新开终端）：
```powershell
cd frontend
npm run dev
```

### 启动后验证

| 检查项 | URL | 期望结果 |
|--------|-----|---------|
| 后端健康 | http://localhost:8000/health | `{"status":"ok"}` |
| 后端 API 文档 | http://localhost:8000/docs | Swagger UI 页面 |
| 后端根路由 | http://localhost:8000/ | `{"message":"数据库闯关智能体 API",...}` |
| 前端 3D 主页 | http://localhost:5174 | 3D 太阳系知识图谱页面 |
| 3D 静态资源 | http://localhost:8000/gx/wholePlanets.glb | 返回二进制模型文件 |

智能体启动后应逐一验证上述 URL，确认服务正常。

## 关键配置说明

### 后端 `.env`（已配置真实密钥，一般无需修改）

| 变量 | 值 | 说明 |
|------|-----|------|
| `DATABASE_URL` | `postgresql+asyncpg://postgres:postgres@localhost:5432/opengauss_training` | 数据库连接，按实际环境修改 |
| `LLM_API_KEY` | 已配置 | qwen3-32b 模型密钥 |
| `EMBEDDING_API_KEY` | 已配置 | bge-m3 嵌入模型密钥 |
| `JWT_SECRET` | `change-me-in-production...` | 生产环境务必更换 |
| `CORS_ORIGINS` | 包含 5173/5174/3000 | 跨域白名单 |

### 前端 `vite.config.ts`

- 端口 `5174`
- 代理：`/api`、`/static`、`/gx` → `http://localhost:8000`
- **无需修改**，只要后端在 8000 端口运行即可。

### 后端 `/gx` 挂载（`backend/app/main.py:39`）

```python
gx_dir = os.path.join(os.path.dirname(__file__), "..", "..", "competition")
```
指向项目根的 `competition/` 目录，提供 3D 模型文件。**已为本独立项目修正**，无需改动。

## 常见问题

### Q1: 后端启动报 `asyncpg` 连接失败
- 确认 PostgreSQL 服务已启动：`Get-Service postgresql*`
- 确认数据库 `opengauss_training` 已创建
- 确认 `backend/.env` 中 `DATABASE_URL` 的用户名密码与实际一致

### Q2: 前端 3D 场景空白 / 控制台报 404 加载 .glb 失败
- 确认后端已启动（`/gx` 路径由后端提供）
- 确认 `competition/` 目录下 `.glb` 文件存在
- 访问 http://localhost:8000/gx/wholePlanets.glb 验证后端是否正常返回文件

### Q3: 前端页面打开但无任务数据
- 种子数据未导入。执行 `psql -U postgres -d opengauss_training -f database/seed.sql`

### Q4: `npm install` 很慢
- 可切换淘宝镜像：`npm config set registry https://registry.npmmirror.com`

### Q5: `pip install` 很慢
- 可切换清华镜像：`pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple`

### Q6: 端口被占用
- 后端 8000 被占：修改 `backend/run_server.py` 中 `port=8000`，同时修改 `frontend/vite.config.ts` 中代理 target
- 前端 5174 被占：修改 `frontend/vite.config.ts` 中 `port: 5174`，同时把新端口加入 `backend/.env` 的 `CORS_ORIGINS`

## 智能体执行备忘

- **不要**修改 `backend/.env` 中的 `LLM_API_KEY` 和 `EMBEDDING_API_KEY`，除非用户明确要求更换。
- **不要**删除 `competition/` 下的任何文件，3D 渲染依赖这些模型。
- **不要**改动 `backend/app/main.py:39` 的 `/gx` 挂载路径，已为本项目结构正确配置。
- 复原完成后，优先用 `http://localhost:8000/health` 和 `http://localhost:5174` 验证，再向用户报告完成。
- 若用户只说"启动项目"而未要求复原，先检查 `backend/venv` 和 `frontend/node_modules` 是否存在；不存在则先执行复原流程。