# 部署到公网服务器（Docker Compose）

三件套：`web`（nginx + 前端静态文件）→ `backend`（FastAPI/uvicorn）→ `db`（pgvector/PG17）。

```
                ┌──────────────────────────────────────┐
  浏览器 :80/443 │  web (nginx)                         │
  ──────────────▶│  /          → dist 静态文件（SPA）    │
                │  /api/ /static/ → backend:8000        │
                └───────────────┬──────────────────────┘
                                │ 内网
                ┌───────────────▼──────────┐   ┌──────────────┐
                │  backend (uvicorn x1)     │──▶│ db (pgvector)│
                │  挂载 packs/ data/ static/│   │  dump 自动恢复│
                └──────────────────────────┘   └──────────────┘
```

## 一、服务器要求

| 项 | 最低 | 建议 |
|---|---|---|
| CPU / 内存 | 2 核 2G | 2 核 4G（uvicorn 单进程 + PG，实测峰值 <1G） |
| 磁盘 | 10G | 20G（数据 ~400MB，镜像 ~1.2G，留日志与备份余量） |
| 系统 | 任意能跑 Docker 的 Linux | Ubuntu 22.04 / Debian 12 |
| 出网 | **必须能访问 `api.modelarts-maas.com`** | 否则所有 AI 功能不可用 |
| GPU | 不需要 | LLM 与 embedding 都走远端 API |

> 装 Docker：`curl -fsSL https://get.docker.com | sh`（国内可先配镜像加速）。

## 二、上传

在本地项目根执行：

```bash
bash deploy/pack.sh              # 生成 dsh-deploy-<日期>.tar.gz，约 350MB
scp dsh-deploy-*.tar.gz root@your-server:/opt/
```

服务器上：

```bash
mkdir -p /opt/dsh && tar -xzf /opt/dsh-deploy-*.tar.gz -C /opt/dsh
cd /opt/dsh
```

目录结构必须是（路径硬编码在代码里，别改名）：

```
/opt/dsh/
├── backend/{app,data,static}/
├── packs/
├── frontend/
└── deploy/{Dockerfile.*, docker-compose.yml, nginx.conf, .env, db/}
```

## 三、配置

```bash
cd /opt/dsh/deploy
cp .env.example .env
vi .env
```

三处**必须**改：

1. `POSTGRES_PASSWORD` — 随机强密码，`openssl rand -base64 24` 生成
2. `JWT_SECRET` — 换掉，泄露等于任何人可伪造老师账号
3. `LLM_API_KEY` / `EMBEDDING_API_KEY` — 填你那套 MaaS 的 key

`WEB_PORT` 默认 8080。有域名且用宿主 nginx 转发时保持 `127.0.0.1:8080`。

## 四、启动

```bash
cd /opt/dsh/deploy
docker compose up -d --build     # 首次 5~10 分钟（装依赖 + 构建前端）
docker compose ps
docker compose logs -f backend
```

数据库**首次启动**会自动执行 `deploy/db/01-dump.sql`（1030 张表 + 1291 用户 + 10729 条提交 + 4 门课的教材切块）。之后重启不会再跑，数据卷 `dsh_dbdata` 里持久化。

## 五、验收

```bash
curl -s localhost:8080/api/v1/health          # {"status":"ok"} 或类似
curl -sI localhost:8080/ | head -1            # HTTP/1.1 200
curl -s localhost:8080/classes | head -c 100  # 返回 index.html（SPA 深链不能 404）
```

浏览器过一遍这 5 条（覆盖前后端 + 数据库 + 文件 + AI）：

1. 打开首页，学生账号能登录
2. `/classes` 班级列表有数据，进班级看学情
3. `/studio/asa/graph` 知识图谱能画出来（读 `packs/asa.yaml`）
4. `/play/asa` 闯关页能出题（读 DB + 教室策略）
5. `/5c/asa` 5C 专家团能开场（**这条验证 SSE 与 LLM 都通**）

## 六、公网环境的功能差异 ⚠️

`backend/.env` 里的 `GATEWAY_BASE_URL=http://aigw.dlut.edu.cn/v1` 是**校内白名单网关**，公网服务器连不上。所以 `deploy/.env` 里把 `GATEWAY_API_KEY` 留空，代码里 `gateway.enabled()` 直接返回 False：

| 功能 | 公网可用 | 说明 |
|---|---|---|
| 登录、建班、投放内容、学情看板 | ✅ | 纯平台逻辑 |
| 闯关答题、判分、能力引擎、成绩单 | ✅ | 纯平台逻辑 |
| 老师建课（知识图谱/能力/关卡编辑） | ✅ | 手工编辑不调模型 |
| AI 挂接能力、AI 出题、AI 报告、5C 专家团、RAG 问答 | ✅ | 走 MaaS 公网 API |
| **教材 PDF 导入（OCR 分章/版面理解）** | ❌ | 需要校内网关，会提示不可用 |

四门成品课的教材数据已经随 `data/materials` 和 dump 一起部署，**不需要重新 OCR**，所以这个限制基本不影响使用。

若确实要恢复教材导入：在服务器上配内网穿透/VPN 到 `aigw.dlut.edu.cn`，或把 `GATEWAY_BASE_URL` 换成一套公网可访问的 OCR/VL 服务地址。

## 七、域名与 HTTPS

compose 里的 nginx 只监听 80，TLS 交给宿主机 nginx（互不影响）：

```nginx
# /etc/nginx/sites-available/dsh.conf
server {
    listen 80;
    server_name dsh.example.com;
    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_buffering off;        # SSE 必须关，否则 5C 专家团会卡在最后一帧
        proxy_read_timeout 900s;
    }
}
```

```bash
ln -s /etc/nginx/sites-available/dsh.conf /etc/nginx/sites-enabled/
nginx -t && systemctl reload nginx
apt install -y certbot python3-certbot-nginx && certbot --nginx -d dsh.example.com
```

把 `WEB_PORT` 改成 `127.0.0.1:8080`，公网就不能绕过 nginx 直连应用端口了。

## 八、日常运维

```bash
# 备份（数据库 + 课程包 + 教材）
docker compose exec -T db pg_dump -U postgres opengauss_training | gzip > /opt/backup/db-$(date +%F).sql.gz
tar -czf /opt/backup/data-$(date +%F).tar.gz -C /opt/dsh packs backend/data backend/static

# 恢复
gunzip -c /opt/backup/db-2026-11-16.sql.gz | docker compose exec -T db psql -U postgres -d opengauss_training

# 更新代码后重建（课程包和教材在 volume 里，不会丢）
git pull && docker compose up -d --build

# 看日志
docker compose logs -f --tail=200 backend

# 进数据库
docker compose exec db psql -U postgres -d opengauss_training
```

## 九、踩坑备注

- **`--workers` 只能是 1**。知识库索引（`kb.py`）是进程内内存缓存，swarm 会话与 SSE 也有内存状态；多 worker 会导致内存翻倍且各进程索引不一致（学生查教材时有时有、有时无）。
- **别把 `RUNTIME_BACKEND` 改成 `local`**。公网服务器上等于允许学生提交的任意 Python 代码在宿主机执行，没有沙箱。
- **SSE 相关接口必须关 `proxy_buffering`**。症状是页面一直转圈、文字一次性全蹦出来、或超时 504。`deploy/nginx.conf` 已在 server 级关掉。
- **`client_max_body_size 300m`** 是给教材 PDF 上传用的；如果上传还是 413，检查宿主 nginx 是否也有默认 1m 限制。
- **`packs/` 必须可写**。老师在工作台保存知识图谱会写 yaml，只读挂载会让保存静默失败。
- **dump 里的 `CREATE EXTENSION vector`** 决定了镜像必须是 `pgvector/pgvector:pg17`，用官方 `postgres:17` 会恢复失败。
- **数据卷 `dsh_dbdata` 只初始化一次**。改了 `deploy/db/*.sql` 想重新灌，要先 `docker compose down -v`（会删库，先备份）。
- 默认账号密码都在 dump 里，**上线后立刻改管理员密码**。
