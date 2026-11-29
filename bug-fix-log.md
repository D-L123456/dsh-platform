# open2_3d 项目 Bug 修复日志

> 记录日期：2026-09-07
> 项目：openGauss 数据库实训平台 3D 元宇宙版（open2_3d）

---

## Bug 1: 闯关完成后徽章弹窗关闭无跳转

**现象**：用户完成全部闯关阶段后，徽章弹窗（BadgeAwardModal）关闭时停留在当前页面，无任何跳转。

**根因**：`ChallengeView.vue` 的 `onBadgeAwardClose` 方法在 `expAllDone` 分支中只关闭弹窗，未实现跳转逻辑。

**修复**：`frontend/src/views/ChallengeView.vue:552` — `expAllDone` 时跳转 `/gx/galaxy.html?p=${curLv}`（0-based 索引，指向下一关行星；全部通关时 p=0 回第1关）。

**状态**：已修复 ✅

---

## Bug 2: avatar_demo.html 一进展厅就展开光屏（误改）

**现象**：用户反馈"一进展厅就展开光屏"，预期是进展厅后看到开场动画，手动点击展板才展开。

**根因**：初次修复 Bug 1 时误改了 `avatar_demo.html`，添加了 `autoFocusLevel` / `skipIntroAndFocus` / URL 参数解析逻辑，导致进展厅自动聚焦展板并展开光屏。

**修复**：撤销 `competition/avatar_demo.html` 的所有修改，恢复原样（保留开场动画）。同时恢复 `MetaverseView.vue:280` 的 `onJumpLevel`，跳 avatar_demo.html 不传 level 参数。

**状态**：已修复 ✅（恢复原样）

---

## Bug 3: 实验综合报告每次重新生成，无持久化

**现象**：用户每次打开实验综合报告都重新调用 LLM 生成，耗时长且无缓存。

**根因**：后端无实验综合报告存储表和缓存端点；前端 `ExperimentReportModal` 每次都走生成流程。

**修复**：
- 后端：`backend/app/models/base.py` 新增 `ExperimentReport` 模型（id, user_id, experiment_level, report_content, created_at, updated_at）
- 后端：`backend/app/api/v1/report.py` 新增 `GET /api/v1/reports/experiment/{user_id}/{exp_lv}`（查缓存）和 `POST /api/v1/reports/experiment/save`（存缓存）
- 前端：`frontend/src/api/task.ts` 新增 `getExperimentReport` / `saveExperimentReport` 函数
- 前端：`frontend/src/components/common/ExperimentReportModal.vue` 打开时先调 GET 查缓存，有则直接展示；无则生成后调 POST 存储

**验证**：手动建表 `experiment_reports`，curl 测试 GET（404 无缓存）→ POST 存入 → GET（200 返回缓存）均通过。

**状态**：已修复 ✅

---

## Bug 4: 挑战题目难度过高

**现象**：用户反馈当前挑战题目"有点难"，要求按 `open2` 里面挑战部分的题目重新设计。

**根因**：open2_3d 原挑战题目为复杂版（每个任务 519 行，完整三阶段交互），题目难度偏高。

**修复**：
- 用户澄清要的是 `open2/metaverse/frontend` 版（简单版，293 行，"每个挑战只写一句话"）
- 从 `open2/metaverse/frontend/src/components/challenge/` 复制 15 个 `Task*Stages.vue` 到 open2_3d
- 复制 `taskDetail.ts` 和 `challengeAnswers.ts`（新增文件）到 `frontend/src/data/`

**状态**：已修复 ✅

---

## Bug 5: 替换挑战题目后构建失败 — 缺 challengeAnswers.ts

**现象**：复制 metaverse 版组件后 `npm run build` 报错，找不到 `challengeAnswers.ts`。

**根因**：metaverse 版组件 import 了 `challengeAnswers.ts`，但初次复制时遗漏该文件。

**修复**：从 `open2/metaverse/frontend/src/data/challengeAnswers.ts` 复制到 `frontend/src/data/challengeAnswers.ts`。

**状态**：已修复 ✅

---

## Bug 6: onStageComplete 收到 undefined task_id（404 + 422）

**现象**：替换 metaverse 版挑战组件后，完成阶段时后端报 404（任务不存在）和 422（参数校验失败）。

**根因**：metaverse 版 `Task*Stages.vue` 的 `emit('complete')` **不传参数**，而 open2_3d 的 `ChallengeView.vue` 原 `onStageComplete(doneTaskId)` 期望接收任务 ID 参数。参数缺失导致 `doneTaskId` 为 undefined，后续 API 调用用 undefined 作为 task_id。

**修复**：`frontend/src/views/ChallengeView.vue` 的 `onStageComplete` 方法加兜底：`const tid = doneTaskId || taskId.value`，优先用传入参数，无则用当前路由的 taskId。

**状态**：已修复 ✅

---

## Bug 7: AI 报告存储失败（undefined task_id 连锁）

**现象**：用户报告 AI 报告存储 bug，报告生成后无法保存。

**根因**：与 Bug 6 同一根因。`onStageComplete` 收到 undefined task_id 后，后续生成报告和存储报告的 API 调用都用了 undefined 作为 task_id，导致 404/422。

**修复**：随 Bug 6 一并修复（`tid` 兜底逻辑）。

**状态**：已修复 ✅

---

## 运维问题 1: 后端重启残留旧进程

**现象**：用 `schtasks /end /tn open2_3d_be` 停止后端后，端口 8001 仍被占用，新启动的后端无法绑定。

**根因**：`schtasks /end` 无法干净杀掉 uvicorn 子进程（python.exe 子进程残留）。

**解决**：改用 `Get-NetTCPConnection -LocalPort 8001` 查 PID + `Stop-Process -Id <pid> -Force` 杀进程，再 `schtasks /run /tn open2_3d_be` 启动。

**状态**：已解决 ✅

---

## 运维问题 2: experiment_reports 表未自动创建

**现象**：后端新增 ExperimentReport 模型后，启动时未自动建表，GET/POST 端点报 500。

**根因**：`Base.metadata.create_all` 未覆盖新表（可能因连接时机或现有表已存在跳过 create_all）。

**解决**：手动执行 SQL 建表：
```sql
CREATE TABLE experiment_reports (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    experiment_level INTEGER NOT NULL,
    report_content TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(user_id, experiment_level)
);
```

**状态**：已解决 ✅

---

## 运维问题 3: PowerShell curl 别名冲突

**现象**：PowerShell 中 `curl` 是 `Invoke-WebRequest` 别名，用法与真正 curl 不同，测试 API 时参数不兼容。

**解决**：改用 `curl.exe` 调用真正的 curl。

**状态**：已解决 ✅

---

## 运维问题 4: FastAPI openapi 路径误用

**现象**：访问 `/openapi.json` 返回 404。

**根因**：FastAPI 挂载在 `/api/v1` 前缀下，openapi 路径应为 `/api/v1/openapi.json`。

**解决**：改用正确路径访问。

**状态**：已解决 ✅

---

## 总结

| 编号 | 类型 | 状态 |
|------|------|------|
| Bug 1 | 闯关跳转缺失 | ✅ 已修复 |
| Bug 2 | avatar_demo 误改 | ✅ 已恢复 |
| Bug 3 | 报告无持久化 | ✅ 已修复 |
| Bug 4 | 题目难度过高 | ✅ 已替换 |
| Bug 5 | 缺 challengeAnswers.ts | ✅ 已补齐 |
| Bug 6 | undefined task_id | ✅ 已修复 |
| Bug 7 | AI 报告存储失败 | ✅ 已修复 |
| 运维 1 | 后端重启残留进程 | ✅ 已解决 |
| 运维 2 | 表未自动创建 | ✅ 已解决 |
| 运维 3 | curl 别名冲突 | ✅ 已解决 |
| 运维 4 | openapi 路径误用 | ✅ 已解决 |

所有修改已通过 `npm run build` 构建验证（635 模块构建成功）。