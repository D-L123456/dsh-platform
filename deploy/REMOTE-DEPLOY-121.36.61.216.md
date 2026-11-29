# 121.36.61.216 部署记录

> 2026-11-16 部署。**这台机器上已有原项目（open2 / bank_system 等）在跑**，
> 本次部署全程只写 `/opt/dsh`，未改 nginx、未动既有数据库与服务。

## 一、访问方式

| 项 | 值 |
|---|---|
| 地址 | `http://121.36.61.216:4399` |
| 端口 | **4399**（uvicorn 直连，未走 nginx） |
| 健康检查 | `GET /health` |
| 接口文档 | `/docs`（FastAPI 自带） |

### 为什么是 4399 而不是 3333

原计划用 3333，安全组也加过 `TCP:3333 / 0.0.0.0/0 / 入方向`，但**从公网连不上，
服务器 `tcpdump` 抓包 0 个 SYN**——包在云上就被丢了。

对照实验（同一次抓包、同一安全组）：

| 端口 | 在安全组列表里 | 实测 |
|---|---|---|
| 9091 / 5050 / 4399 / 8888 | ✅ | 全部通（0.02~0.06s）|
| **3333** | ✅ | **不通**，0 个包 |
| 3334 / 8000 | ❌ | 不通（符合预期）|

安全组严格按白名单生效，唯独 3333 这条没落到实例上。判断是规则加在了**另一个名字相近的
安全组**（截图里同时出现 `Sys-WebServer` 和被截断的 `Sys-WebS...`），而实例绑定的不是它。

> 结论：**加规则要从「实例 → 安全组」进去加**，不要从「安全组」总列表里挑名字像的组。

现用 4399（已在白名单、原机无占用）。切回 3333 只需两步：

```bash
cp /root/dsh-backend.service.bak.3333 /etc/systemd/system/dsh-backend.service
cp /root/dsh-env.bak.3333 /opt/dsh/backend/.env
systemctl daemon-reload && systemctl restart dsh-backend
```

（但前提是 3333 那条安全组规则真的生效了，先用 `nc -vz 121.36.61.216 3333` 从外部验一下。）

## 二、服务器环境（实测）

| 项 | 值 |
|---|---|
| 系统 | Ubuntu 22.04.5 LTS / 内核 5.15 |
| CPU / 内存 | 2 核 / 3.7 GB（应用占用约 835 MB，可用 2.5 GB） |
| 磁盘 | 40G，已用 22G，剩 17G |
| Python | 3.10.12（venv 隔离在 `/opt/dsh/.venv`） |
| PostgreSQL | 14.24（系统自带，`127.0.0.1:5432`） |
| pgvector | **未安装**（见第六节，不影响功能） |
| Docker | 未安装（本次不用） |
| Web 服务 | 系统 nginx 1.18 占 80/443，属原项目，**未改动** |

## 三、部署结构

```
/opt/dsh/
├── .venv/                  Python 虚拟环境（独立，不影响系统 python）
├── backend/
│   ├── app/                代码
│   ├── data/materials/     教材与向量缓存（96 MB）
│   ├── static/             上传文件与图片
│   └── .env                配置（600 权限，含密钥）
├── frontend/
│   ├── dist/               运行中的前端产物（由 dist-release 复制）
│   └── dist-release/       原始产物（6.8 MB）
├── packs/                  四门课课程包
├── deploy/db/01-dump.sql   数据库初始化脚本
└── logs/backend.log        应用日志（logrotate 每日轮转，保留 7 天）
```

**路径全部是相对 `__file__` 解析**，所以目录结构不能随意挪动：
`packs` 在 `app/services/packs.py` 往上 3 层，`data/materials` 往上 2 层，
`frontend/dist` 在 `main.py` 里是 `../../frontend/dist`。

## 四、服务管理

```bash
systemctl status dsh-backend     # 状态
systemctl restart dsh-backend    # 重启（改代码后必须）
systemctl stop dsh-backend       # 停止
journalctl -u dsh-backend -f     # 实时日志（systemd 层）
tail -f /opt/dsh/logs/backend.log # 应用日志（uvicorn 输出）
```

- `Restart=always`：进程崩了 5 秒后自动拉起
- `enabled`：开机自启
- **必须单 worker**：知识库索引是进程内内存缓存，多 worker 会各持一份、检索结果不一致

## 五、数据库

| 项 | 值 |
|---|---|
| 库名 | `dsh` |
| 用户 | `dsh`（密码在 `/opt/dsh/backend/.env` 的 `DATABASE_URL` 里） |
| 连接 | `127.0.0.1:5432`，走 `scram-sha-256`（Ubuntu 默认 pg_hba 已允许） |
| 体积 | 19 MB |
| 数据 | 1291 用户（295 教师 / 996 学生）、10729 条提交、4 门课 |

与原项目共存：同实例下另有 `bank_system`、`opengauss_training` 两个库，**互不相干**。

```bash
# 进库
su postgres -c "psql -d dsh"
# 备份
su postgres -c "pg_dump -d dsh -Fc" > /root/dsh-$(date +%F).dump
```

## 六、为什么没装 pgvector

数据库里有 3 张表（`document_chunks` / `knowledge_chunks` / `position_embeddings`）
带 `vector(1024)` 列，是早期用 pgvector 的遗留。现在：

- `kb.py` 的向量检索是**纯 numpy 内存计算**（`np.asarray` + `np.linalg.norm`），
  数据来自 `data/materials/<cid>/chunks.json` 与 `kb_vectors.json`，**根本不查这些表**
- `models/base.py` 里的 `document_chunks` 模型**没有 embedding 列**

恢复时这 3 张表建表失败（预期，共 22 条 ERROR），随后应用启动时 `create_all`
按模型把 `document_chunks` 补建了（64 列结构正确、无 vector 列）。

**收益**：完全不用装 `postgresql-server-dev`（那会顺带升级 libc6 等 8 个系统包），
零系统改动。**代价**：只有 `document_chunks` 这张表的历史数据为空，功能不受影响。

若将来确实需要 pgvector：`apt install postgresql-server-dev-14 build-essential`
后从源码编译，编译产物只往 PG 目录加 `.so` 和 `.control`，不重启 PG 也能装。

## 七、与原项目共存的边界（重要）

以下是**本次没有碰**的东西，以后维护也别碰：

| 资源 | 归属 |
|---|---|
| `/etc/nginx/` 及 `sites-enabled/open2` | 原项目（80/443） |
| `bank_system`、`opengauss_training` 库 | 原项目 |
| `/opt/open2`、`/opt/123.tar.gz`、`open2-backend.service` | 原项目（8000 端口） |
| `deepseek-qq-bot*.service`、`tinyproxy`(8888)、`user-status-api` | 原项目 |
| `postgresql@14-main` 实例本身 | 共用（只新建了 `dsh` 库和角色） |

我们只新增了：`/opt/dsh`、`dsh` 库、`dsh` 角色、`dsh-backend.service`、`/etc/logrotate.d/dsh`。

## 八、常见维护

**重启后服务自己起不来？**
```bash
systemctl status dsh-backend
journalctl -u dsh-backend -n 50 --no-pager
```

**改了代码怎么生效？**
上传覆盖对应文件后 `systemctl restart dsh-backend`（没有 --reload）。

**换教材 / 加课程？**
覆盖 `/opt/dsh/packs/<cid>.yaml` 与 `/opt/dsh/backend/data/materials/<cid>/`，
然后重启。知识库索引在启动时重建，首次检索会慢几秒。

**日志满了？**
已配 logrotate（每日、保留 7 天、压缩），不用手动清。

**专家团说"本次未联网"？先查模型，别先查网络**
这个部署里"未联网"最常见的真因不是搜索挂了，而是**模型不可用**导致简报/回答降级：
- `LLM_API_URL` 指向 modelarts 的 `qwen3-32b`，该模型已下线（`404 Invalid model`）；
- 服务器 `.env` 里 `GATEWAY_API_KEY` 若是空的，`llm._targets()` 就没有备用端点，
  于是每次调用都 404，前端只看到"降级 / 未联网"。
- 校内网关 `http://aigw.dlut.edu.cn/v1` 在公网**可达**（202.118.76.27，未带 key 返回 401），
  所以服务器上必须配 `GATEWAY_API_KEY`，不要留空。

一条命令自查（在 `/opt/dsh/backend` 下）：
```bash
/opt/dsh/.venv/bin/python -c "
import asyncio, sys; sys.path.insert(0,'.')
from app.services.llm import get_llm
from app.services.search import search_status
print('search', search_status()); print('targets', [t[2] for t in get_llm()._targets()])
print(asyncio.run(get_llm().chat([{'role':'user','content':'回复：在线'}], max_tokens=16)))"
```
Tavily 单独测：`curl -s https://api.tavily.com/search -H 'Content-Type: application/json' -d '{"api_key":"<TAVILY_API_KEY>","query":"测试"}'`。

**2026-11-20 补充：网关该用哪个模型**
同一把 `GATEWAY_API_KEY` 下，`/v1/models` 能列出 25 个模型，但**不是每个都能出字**：

| 模型 | 结果 |
|---|---|
| `DeepSeek-V3.1-W8A8`（原配置） | 持续 `500 upstream error: do request failed` |
| `Qwen3-32B` | ✅ 可用，但**必须** `chat_template_kwargs.enable_thinking=false` |
| 其余 20+ 个 | 多为 `500 upstream error`（通道不可用） |

不关思考的后果很具体：`Qwen3-32B` 会把 638 个字写进 `reasoning_content`、
正文为空、耗时 12.8s；关掉之后 1.5s 正常出字。`llm.py` 的 `chat_stream()`
已经默认带这个参数（`enable_thinking=False` 时才加），所以只需把模型名换掉：

```bash
# /opt/dsh/backend/.env
GATEWAY_TEXT_MODEL=Qwen3-32B
```

另外**网关有并发上限**：连续快发 25 个请求会全部 `500 do request failed`，
间隔 10s 再发就恢复 200。`llm.py` 已对 429/500/502/503 做退避重试
（仅在还没吐出首字时），但批量跑专家团/组卷仍不要并发太高。

模型侧完全挂掉时想验证前端：`tools/mock_llm_server.py` 起一个 OpenAI 兼容的
mock（默认 8899），再把 `LLM_API_URL` 指过去即可，不用改前端一行。

**端口想改成 80/443？**
不要动系统 nginx。要么改 `dsh-backend.service` 的 `--port`，
要么单独起一个 nginx 实例挂 4399 反代——但当前直连已够用（SPA 兜底、
静态资源、SSE 都由 FastAPI 直接处理，不需要 `proxy_buffering off`）。

## 九、部署验证结果（2026-11-16）

| 项 | 结果 |
|---|---|
| `/health` | 200，四门课齐全，`search.ready=true`、`runtime.backend=off` |
| 认证（注册/登录/me） | 通过 |
| 四门课 manifest | 118 / 61 / 109 / 219 个知识点，10/9/15/10 关卡 |
| 知识库 stats | asa 156 块、220 向量，`ready=true` |
| **知识库检索** | 真实返回，score 0.658 / 0.634（证明 numpy + 教材 + 公网 embedding 全通） |
| **5C 专家团入场** | SSE 5.9 秒，stage 8 / thought 10 / tool 6 / delegate / opinion / merge / handoff，5 席位就位 |
| 原项目 nginx 80/443 | 200，未受影响 |
| 原项目后端 8000 | 200，未受影响 |
| 全部系统服务 | nginx / postgresql@14 / open2-backend / dsh-backend / tinyproxy / deepseek-qq-bot 均 active |

## 十、2026-11-16 追加修复与功能（同一天下午）

| 项 | 结果 |
|---|---|
| **专家团联网** | 真因是模型：`qwen3-32b` 404 + `GATEWAY_API_KEY` 空 → 全套降级。补上网关 key 后：Tavily 三式各 5 条、去重 12 条来源、4 条可核对结论、`online=true / degraded=false`，追问回答带来源编号 |
| 班级名单导入 | `POST /classes/{id}/roster/parse` + `/roster/import`（账号=学号、随机密码、入班即选课） |
| 单人补录 | 成员页「单独添加」一行，复用同一套 `import_students`；重复添加提示"已在本班" |
| 学生自助改密 | `POST /api/v1/auth/password`（校验旧密码、`token_version +1` 踢掉其他设备、返回新 token） |
| 学生账号浮标 | 能力页/闯关页/5C 页右下角「账号」胶囊：改密码 + 退出登录（课程页原本没有任何退出口） |
| 探针 | `tools/account_add_probe.mjs` 14 项断言，本地与 4399 各跑一遍全过；`tools/swarm_remote_check.py` 复核联网+模型 |

## 十一、变式题改为「备选 + 答错换题」（2026-11-16 傍晚）

### 产品语义变了

以前：变式题生成后直接 append 进 `stage.items`，和原题并列摆在阶段里
（老师端占一个题号、学生端靠 `hidden` 挡住不进闯关序列），只在「同类再练」里出现。

现在：变式题是**某道原题的备选**，不占题序。

- 老师端：题目列表只列原题，变式折叠在卡片下方「备选 N」，可展开看题干、可删；
  任务卡题数 / 阶段页签数字 / 题号都不再把它算进去。
- 学生端：某道题**最近一次作答错误** → 重进本关时，这道题被换成一道变式题
  （同考点、换情境），题量不变、题号不变；答对后再进关恢复原题。

### 为什么必须这样

学生做错后系统已经把答案与解析摊开给他看了。允许原地重答，等于允许"看答案抄一遍"。
换成同考点的另一道题，第二次作答才有意义。

### 实现要点（零表迁移）

| 位置 | 做了什么 |
|---|---|
| `app/services/variants.py`（新） | 变式↔原题索引（`tags` 里的 `variant` + `from:<id>`）、按已作答次数轮换选题、一次查询出「错题」与「用变式答对的原题」 |
| `app/api/v1/courses.py` | manifest 对学生做替换：命中的原题整条换成变式题并带 `retry_of` / `retry_reason`；老师视角不替换（老师看的是要编的题库） |
| `app/api/v1/submission.py` | ① 放行变式题提交（它对 `hidden` 是 True），判分用**变式题 payload**；② 写库 `item_id` **归一到原题**，`detail` 记 `variant_item_id`；③ 返回 `item_id`=变式 id（前端要匹配渲染的题）、`stored_item_id`=原题 id、`has_variant`=这道题还有没有备选；④ `state` 增加 `shown_item_id` |
| 前端 `PackPlayView` | 变式题卡片顶部「变式题 / 上次这道题没做对」提示；答错且 `has_variant` 时**禁止原地重交**（提交按钮禁用、重做按钮隐藏），出入口改为「换个情境重做」；`retryStage()` 重新拉清单并停在原阶段、且跳过关卡指引；答对变式后原题带「已通过」提示，不再显示未作答 |
| 前端 `LevelStudio` | 变式题不占题序，折叠成「备选 N」区块（可展开/删除）；任务卡题数与阶段页签数字只数参与闯关的题 |

### 口径不变的地方（重要）

- **阶段分母不变**：变式作答归一到原题 id，`item_counts` / `stage_of` / `answered_all`
  全部沿用原口径，不会出现"多出半道题、阶段分算出 150"。
- **能力分不变**：`item_evidence` 按 `item_id` 映射知识点，归一后仍指原题。
- **同类再练仍不计分**：那是另一个出口（`/practice/*`），只判分不入账，不影响总分与排行。
- **没有新表、没有新字段**：全部用 `stage_submissions.detail` 与 `questions.tags` 承载。

### 回归探针

```bash
# 后端全链路（错一次→换题→答对归一→再错仍换→答对恢复）
python tools/variant_retry_probe.py [API] [COURSE] [TASK] [STAGE] [CLASS_ID]
# 本地
python tools/variant_retry_probe.py
# 服务器
/opt/dsh/.venv/bin/python /tmp/variant_retry_probe.py http://127.0.0.1:4399/api/v1 c-xjp59n 1.1 0 55

# UI（老师端备选折叠 + 学生端换题）
node tools/variant_retry_probe.mjs <teacherToken> <uid> c-xjp59n 1.1 --class 55 \
     --origin http://121.36.61.216:4399 --api http://121.36.61.216:4399/api/v1
```

结果：本地/服务器各 25 项后端断言 + 21 项 UI 断言全过；测试账号跑完按 id 精确删除，
数据回到基线（1292 用户 / 55 班 50 人 / 寄生虫课 104 条选课 / 10729 条作答）。
