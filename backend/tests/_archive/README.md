# 已归档的测试与脚本

这里的内容**不再参与 `tools/run_backend_tests.py` / `run_frontend_tests.py`**，
保留只为可追溯（想恢复就移回上一级目录）。

## 后端测试（2026-10-24 归档）

| 脚本 | 归档原因 |
|---|---|
| `test_admin_api.py` | 用新注册的普通老师读/改 owner=24 的课程包，断言"应该 200"——这正是 10-23 修掉的 P0，现在 403 是正确行为 |
| `test_class_flow.py` | 仍按旧契约传 `teacher_id` 建班；接口已改为从 token 取身份 |
| `test_e2e_live.py` | 全流程以匿名身份走，`manifest` 现在要求登录 |
| `test_item_draft.py` | 复制学科包后以非 owner 身份操作 |
| `test_hard_items.py` | 同上 |
| `test_lab_runtime.py` | 老师试答依赖"任意老师可访问任意课程" |
| `test_math_g1_delivery.py` | 建临时课用新注册老师，非 owner → 403 |
| `test_resource_upload.py` | 依赖上述复制 + 非 owner 操作链 |

**共同根因**：这些测试写于"教师角色 = 全平台权限"的时期。10-23 引入课程级权限
（owner / grant / 本课带班老师）后，它们的前提不再成立。

**恢复方式**：改用课程 owner 身份（`tests/_authx.py` 的 `owner_headers()`），
或让测试自己建课并成为 owner。参考已改造好的 `test_admin_authz.py` / `test_upload_authz.py` / `test_soft_delete.py`。

## 前端一次性探针（2026-10-24 归档）

`_flow_probe.py` / `_run_probe.py` / `ui_probe_playwright.py` / `ui_student_flow.py`
—— 早期手工排查用的临时脚本，功能已被 `tools/e2e_acceptance.py` 与 `tools/verify_*.py` 覆盖。
