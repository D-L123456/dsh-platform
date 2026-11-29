# openGauss 数据库实训平台 — 3D 元宇宙版（独立版）

本项目是从原 `open2` 仓库中分离出的 **3D 版本独立项目**，包含 3D 前端、完整后端、数据库脚本与 3D 静态资源，可单独运行。

> ## 🔭 本仓库已在其上叠加了「学科通用闯关式能力图谱平台」层
>
> 从"数据库单学科写死"重构为**学科无关**：教学内容全部外置为学科包 YAML（`packs/*.yaml`），
> 判题走题型插件注册表，能力维度/任务权重/5C 目标/题目由内置智能体生成、老师审核。
> 数据库课与离散数学课跑在**完全相同的代码**上。
>
> - 教学设计与使用说明：[平台架构与使用说明.md](平台架构与使用说明.md)
> - 学生端 `/play/:courseId?`、老师后台 `/admin`、选课中心 `/courses`
> - 测试：`python backend/tests/test_all_packs.py`（学科无关性）、
>   `python backend/tests/test_e2e_live.py http://127.0.0.1:8012 discrete-math`（真实端到端）
>
> 下面这份 README 描述的是原始 3D 项目本身（仍可独立运行）。

## 技术栈

- **前端**：Vue 3 + Vue Router + Vite + TypeScript + TailwindCSS + **Three.js 0.185** + **@tresjs/core** + **@tresjs/cientos**
- **后端**：Python + FastAPI + uvicorn + SQLAlchemy 2.0 (async) + asyncpg
- **数据库**：PostgreSQL（库名 `opengauss_training`）
- **AI**：qwen3-32b（LLM）+ bge-m3（Embedding）

## 目录结构

```
open2_3d/
├── frontend/          # 3D 前端（Vue3 + Three.js + TresJS），端口 5174
├── backend/           # FastAPI 后端，端口 8000
├── competition/       # 3D 静态资源（.glb 行星/展厅/人物模型、场景脚本）
├── database/          # 数据库初始化脚本（init.sql + seed.sql）
├── AGENT.md           # 项目上下文文档
├── DATABASE_SETUP.md  # 数据库配置说明
├── README.md
└── start.bat          # 一键启动脚本
```

## 前置要求

1. **Node.js** ≥ 18（推荐 20+）
2. **Python** ≥ 3.10
3. **PostgreSQL** ≥ 14，并创建数据库：
   ```sql
   CREATE DATABASE opengauss_training;
   ```
4. 数据库连接信息默认：`postgres:postgres@localhost:5432/opengauss_training`，如不同请修改 `backend/.env`。

## 启动方式

### 一键启动（Windows）

```bat
start.bat
```

### 手动启动

**1. 初始化数据库（首次）**

```powershell
# 用 psql 执行 init.sql 和 seed.sql
psql -U postgres -d opengauss_training -f database/init.sql
psql -U postgres -d opengauss_training -f database/seed.sql
```

> 注：后端启动时也会通过 `Base.metadata.create_all` 自动建表，但种子数据需手动导入。

**2. 启动后端**

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run_server.py          # 监听 0.0.0.0:8000
```

**3. 启动前端**

```powershell
cd frontend
npm install
npm run dev                   # 监听 5174，自动打开 http://localhost:5174
```

## 访问地址

- 前端（3D 元宇宙主页）：http://localhost:5174
- 后端 API 文档（Swagger）：http://localhost:8000/docs
- 后端健康检查：http://localhost:8000/health

## 3D 静态资源说明

`competition/` 目录包含 3D 场景所需的 `.glb` 模型文件（行星、展厅、人物等），后端通过 `/gx` 路径提供，前端通过 Vite 代理 `/gx → localhost:8000` 访问。挂载逻辑见 `backend/app/main.py`。

## 与原项目的关系

原 `open2` 仓库包含 2D 和 3D 两套前端共用一套后端。本项目提取了：
- 3D 前端（原 `metaverse/frontend`）
- 完整后端（原 `backend`，3D 无独立后端）
- 3D 静态资源（原 `metaverse/competition`）
- 数据库脚本（原 `database`）

并修正了后端 `/gx` 挂载路径，使其指向本项目内的 `competition/` 目录，实现完全独立运行。