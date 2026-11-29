# 裸机部署（不用 Docker）

同一套代码，直接用 `nginx + uvicorn + PostgreSQL` 跑。比 Docker 版省 300~500MB 内存、少一层网络转发，代价是系统依赖由脚本帮你装。

```
             ┌─────────────────────────────────────────┐
  浏览器 80/443│  nginx                                   │
  ────────────▶│  /            → /opt/dsh/frontend/dist   │
             │  /api/ /static/ → 127.0.0.1:8000         │
             └──────────────┬──────────────────────────┘
                            │ 回环
             ┌──────────────▼───────────┐   ┌────────────────┐
             │ uvicorn（systemd 托管）   │──▶│ PostgreSQL 16   │
             │ 单进程 · 127.0.0.1:8000   │   │ + pgvector      │
             └──────────────────────────┘   └────────────────┘
```

## 一、两种方式怎么选

| | Docker | 裸机 |
|---|---|---|
| 上手 | `docker compose up` 一条 | `bash install.sh` 一条（脚本做的事一样） |
| 内存占用 | +300~500MB（容器层 + 独立 PG 实例） | 直跑，实测后端 ~150MB |
| 环境隔离 | 强，换机器不挑系统 | 依赖系统 apt 包 |
| 服务器要求 | 需装 Docker（要能起 daemon） | 只要 Ubuntu/Debian |
| 升级 | `docker compose up -d --build` | 传代码 + `pip install` + `restart` |
| 适用 | 服务器已用容器编排、要跑多套 | 单机单套、服务器资源紧张 |

**两者共用同一个部署包**，`deploy/` 里的 dump 和课程数据完全一致，数据随时可互迁。

## 二、前提

| 项 | 要求 |
|---|---|
| 系统 | Ubuntu 22.04 / 24.04、Debian 12（能 `apt`） |
| 权限 | root（脚本要装包、建服务） |
| 内存 | ≥1.5G（后端 ~150MB + PG ~200MB + nginx ~20MB） |
| 磁盘 | ≥8G |
| 出网 | 能访问 `api.modelarts-maas.com`，否则 AI 功能不可用 |

## 三、三步

```bash
# 1) 上传并解压（包内已含构建好的前端，服务器不用装 Node）
scp dsh-deploy-*.tar.gz root@<server>:/opt/
mkdir -p /opt/dsh && tar -xzf /opt/dsh-deploy-*.tar.gz -C /opt/dsh

# 2) 一键部署（装包 → 建库 → 灌数据 → venv → systemd → nginx）
cd /opt/dsh && sudo bash deploy/bare/install.sh

# 3) 填模型 key
sudo vi /opt/dsh/backend/.env     # LLM_API_KEY / EMBEDDING_API_KEY
sudo systemctl restart dsh-backend
```

脚本结束时打印自检结果，四项全是 200/ok 就通了：

```
后端健康   : {"status":"ok"}
前端首页   : HTTP 200
SPA 深链   : HTTP 200
API 反代   : HTTP 200
```

**幂等**：重复跑不会重建库、不覆盖已有 `.env`、不重复灌数据。库已存在时只更新代码和配置。

## 四、脚本做了什么

1. `apt` 装 Python3 / nginx；从 PGDG 官方源装 `postgresql-16` + `postgresql-16-pgvector`（库里 3 张表有 `vector(1024)` 列，缺 pgvector 恢复直接失败）
2. 生成 `backend/.env`：数据库密码和 `JWT_SECRET` 都是随机值，`GATEWAY_API_KEY` 留空
3. 建库 `opengauss_training`，灌 `deploy/db/01-dump.sql`（1030 表 / 1291 用户 / 10729 提交）
4. 建 `venv` 装 `requirements.txt`
5. 建系统用户 `dsh`，把 `packs/`、`backend/data/`、`backend/static/` 交给它（老师在工作台改课程要写 `packs/*.yaml`）
6. 注册 `dsh-backend.service`（**单 worker**，原因见下）
7. 配 nginx 站点，关 `proxy_buffering`（SSE 必需），`client_max_body_size 300m`（教材 PDF 上传）

## 五、日常运维

```bash
# 服务
systemctl status dsh-backend
systemctl restart dsh-backend
journalctl -u dsh-backend -f --lines=200

# 改配置后
sudo vi /opt/dsh/backend/.env && sudo systemctl restart dsh-backend

# 只改了前端（换 dist 后 nginx 无需重启）
sudo rm -rf /opt/dsh/frontend/dist && sudo cp -r /opt/dsh/frontend/dist-release /opt/dsh/frontend/dist
sudo chmod -R a+rX /opt/dsh/frontend/dist

# 备份
sudo -u postgres pg_dump opengauss_training | gzip > /opt/backup/db-$(date +%F).sql.gz
tar -czf /opt/backup/data-$(date +%F).tar.gz -C /opt/dsh packs backend/data backend/static

# 恢复
gunzip -c /opt/backup/db-2026-11-16.sql.gz | sudo -u postgres psql -d opengauss_training

# 升级代码（课程包与教材不在代码里，不会丢）
sudo rsync -a --delete backend/app/ /opt/dsh/backend/app/
sudo rsync -a frontend/dist-release/ /opt/dsh/frontend/dist/
sudo /opt/dsh/venv/bin/pip install -q -r /opt/dsh/backend/requirements.txt
sudo systemctl restart dsh-backend
```

## 六、域名与 HTTPS

```bash
sudo vi /etc/nginx/sites-available/dsh     # server_name 改成你的域名
sudo nginx -t && sudo systemctl reload nginx
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d your.domain        # 自动改写配置并配续期
```

后端只监听 `127.0.0.1:8000`（systemd 里写死的），公网只能经 nginx 进来，不需要额外防火墙规则。只开 80/443 即可。

## 七、Windows Server 怎么办

pgvector 在 Windows 上要自己编译，不建议。三条路，按推荐排序：

1. **换 Linux**（最省事，云厂商都能重装镜像）
2. **WSL2 + 本 README**：服务器装 WSL2，在发行版里照上面跑，Windows 侧用 `netsh interface portproxy` 转发 80
3. **Windows 原生**（折腾）：PostgreSQL 官方 installer + 自行编译 pgvector → `python -m venv` → 用 [NSSM](https://nssm.cc/) 把 `uvicorn` 注册成服务：
   ```
   nssm install DSHBackend D:\dsh\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
   nssm set DSHBackend AppDirectory D:\dsh\backend
   ```
   nginx 用 [nginx for Windows](http://nginx.org/en/download.html)，配置同 `deploy/bare/nginx-dsh.conf`（把 `/opt/dsh` 换成 `D:/dsh`，`upstream` 改 `127.0.0.1:8000`）

## 八、踩坑备注

- **`--workers` 只能是 1**。`kb.py` 的知识库索引是进程内内存缓存，swarm 会话和 SSE 也有内存状态。多 worker 会让各进程索引不一致，症状是「学生查教材时有时有、有时无」。
- **`packs/` 必须对服务用户可写**。老师在工作台保存课程会写 `packs/*.yaml`；只读的话保存会静默失败（界面上看着成功了，刷新就没了）。
- **pgvector 必须先于 dump 恢复装好**。缺扩展时 `CREATE EXTENSION vector` 报错，整个 dump 会中断在半路，库里只剩一堆空表。
- **别把 `RUNTIME_BACKEND` 改成 `local`**。那等于允许学生提交的任意 Python 代码在服务器上执行，没有沙箱。
- **SSE 卡住/一次性蹦字** = nginx 没关 `proxy_buffering`。模板里已在 server 级关了，自己改配置时别丢。
- **上传 413** = `client_max_body_size` 太小，改完 `nginx -t && systemctl reload nginx`。
- **dump 里的默认账号密码**要在上线后立刻改，尤其管理员。
- 教材 OCR 导入需要校内网关，公网连不上会提示不可用；已有四门课的教材数据随包部署，不需重跑。
