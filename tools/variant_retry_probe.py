"""变式题「备选 + 答错换题」端到端探针。

验证的是一条完整链路：
    学生答错原题 → 重进本关拿到变式题（retry_of）
    → 提交变式题 → 成绩归一写回原题（不新增行、分母不涨）
    → 答对后重新进关，恢复原题

用法：
    python tools/variant_retry_probe.py [API_BASE] [COURSE_ID] [TASK_ID] [STAGE] [CLASS_ID]

默认打本地 8000。脚本自己建一个临时学生账号（挂在 51 班），跑完删库清理。
"""

from __future__ import annotations

import sys
import uuid

# 服务器 venv 里只有 httpx（后端依赖），没有 requests —— 用 httpx 才能两边都跑
import httpx

API = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/api/v1"
COURSE = sys.argv[2] if len(sys.argv) > 2 else "c-xjp59n"
TASK = sys.argv[3] if len(sys.argv) > 3 else "1.1"
STAGE = int(sys.argv[4]) if len(sys.argv) > 4 else 0
CLASS_ID = int(sys.argv[5]) if len(sys.argv) > 5 else 51

s = httpx.Client(trust_env=False, timeout=120)

ok_count = 0
fail_count = 0


def check(name: str, cond: bool, extra: str = "") -> None:
    global ok_count, fail_count
    if cond:
        ok_count += 1
        print(f"  [OK]   {name}" + (f" — {extra}" if extra else ""))
    else:
        fail_count += 1
        print(f"  [FAIL] {name}" + (f" — {extra}" if extra else ""))


def H(token: str) -> dict:
    return {"Authorization": "Bearer " + token}


def login(username: str, password: str) -> dict:
    return s.post(f"{API}/auth/login", json={"username": username, "password": password}, timeout=30).json()


def manifest(token: str) -> dict:
    return s.get(f"{API}/courses/{COURSE}/manifest", headers=H(token), timeout=60).json()


def stage_items(mf: dict, stage: int = STAGE) -> list:
    for st in (mf.get("stages") or {}).get(TASK) or []:
        if st.get("stage") == stage:
            return st.get("items") or []
    return []


print("== 教师登录 / 建测试学生 ==")
t = login("teacher_sun", "123456")
if not t.get("success"):
    print("教师登录失败，终止：", t)
    sys.exit(1)
tt = t["token"]

sno = "T" + uuid.uuid4().hex[:6].upper()
r = s.post(
    f"{API}/classes/{CLASS_ID}/roster/import",
    headers=H(tt),
    json={"rows": [{"student_no": sno, "name": "变式探针"}], "reset_passwords": False},
    timeout=120,
)
acc = (r.json().get("accounts") or [{}])[0]
pwd = acc.get("password")
print(f"  学生 {sno} 密码 {pwd} 状态 {acc.get('status')}")
if not pwd:
    print("建号失败，终止：", r.text[:300])
    sys.exit(1)

st = login(sno, pwd)
if not st.get("success"):
    print("学生登录失败：", st)
    sys.exit(1)
tok = st["token"]

print("== 初始清单：应是原题、无 retry_of ==")
mf = manifest(tok)
items = stage_items(mf)
origin = next((it for it in items if it.get("id") == f"{TASK}-{STAGE}-1"), None)
check("清单里有原题 1.1-0-1", origin is not None, origin.get("id") if origin else "")
check("原题没有 retry_of 标记", bool(origin) and not origin.get("retry_of"))
check("清单里没有变式题本身", all(not it.get("retry_of") for it in items), f"{len(items)} 题")

if not origin:
    print("找不到原题，终止")
    sys.exit(1)

payload = origin.get("payload") or {}
answer = payload.get("answer", 0)
options = payload.get("options") or []
wrong = 1 if answer == 0 else 0
if not options:
    wrong = "这不是一个正确选项" if not isinstance(answer, bool) else (not answer)


def submit(token: str, item_id: str, value) -> dict:
    return s.post(
        f"{API}/submit/{COURSE}/{TASK}/stage/{STAGE}",
        headers=H(token),
        json={"answers": {item_id: value}, "elapsed_ms": 3000},
        timeout=90,
    ).json()


print("== 第一次作答：故意答错 ==")
res = submit(tok, origin["id"], wrong)
v = (res.get("verdicts") or [{}])[0]
check("判分为错", v.get("correct") is False, f"score={v.get('score')}")
check("告知前端该题有备选", v.get("has_variant") is True, f"has_variant={v.get('has_variant')}")

print("== 重进本关：原题应被换成变式题 ==")
mf2 = manifest(tok)
items2 = stage_items(mf2)
retry = next((it for it in items2 if it.get("retry_of") == origin["id"]), None)
check("下发的是变式题（带 retry_of）", retry is not None, retry.get("id") if retry else "未替换")
check("变式题 id 与原题不同", bool(retry) and retry.get("id") != origin["id"])
check("题量没变（换题不是加题）", len(items2) == len(items), f"{len(items)} → {len(items2)}")
check("提示文案存在", bool(retry) and bool(retry.get("retry_reason")))

if not retry:
    print("没有变式题，终止")
    sys.exit(1)

print("== 提交变式题：成绩应归到原题 ==")
v_ans = (retry.get("payload") or {}).get("answer", 0)
res2 = submit(tok, retry["id"], v_ans)
v2 = (res2.get("verdicts") or [{}])[0]
check("变式题判分为对", v2.get("correct") is True, f"score={v2.get('score')}")
check("回给前端的 item_id 是变式题 id", v2.get("item_id") == retry["id"])
check("写库归到原题 id", v2.get("stored_item_id") == origin["id"], str(v2.get("stored_item_id")))
check("detail 记了变式来源", (v2.get("detail") or {}).get("variant_item_id") == retry["id"])
check("阶段分不超过 100", int(res2.get("stage_score") or 0) <= 100, f"stage_score={res2.get('stage_score')}")

print("== 断点续做：shown_item_id 应是变式题 ==")
state = s.get(f"{API}/submit/{COURSE}/{TASK}/state", headers=H(tok), timeout=30).json()
row = next((a for a in state.get("answers") or [] if a.get("item_id") == origin["id"]), None)
check("库里仍是原题一行", row is not None and row.get("item_id") == origin["id"])
check("shown_item_id 记录当时呈现的变式题", bool(row) and row.get("shown_item_id") == retry["id"], str(row and row.get("shown_item_id")))
check("这一行只有一条（没有多出半道题）", sum(1 for a in state.get("answers") or [] if (a.get("shown_item_id") or a.get("item_id")) in (origin["id"], retry["id"])) == 1)

print("== 再错一次：仍然换题（不是只换一次就放回原题） ==")
v_wrong = 1 if v_ans == 0 else 0
res3 = submit(tok, retry["id"], v_wrong)
v3 = (res3.get("verdicts") or [{}])[0]
check("变式题判分为错", v3.get("correct") is False)
check("阶段任务分不超 100", int(res3.get("task_score") or 0) <= 100, f"task_score={res3.get('task_score')}")
mf2b = manifest(tok)
items2b = stage_items(mf2b)
retry2 = next((it for it in items2b if it.get("retry_of") == origin["id"]), None)
check("重进本关仍是变式题", retry2 is not None, retry2.get("id") if retry2 else "被放回原题")
check("题量依旧不变", len(items2b) == len(items), f"{len(items)} → {len(items2b)}")

print("== 答对后重进：恢复原题 ==")
res4 = submit(tok, (retry2 or retry)["id"], v_ans)
check("最后一次答对", (res4.get("verdicts") or [{}])[0].get("correct") is True)
mf3 = manifest(tok)
items3 = stage_items(mf3)
back = next((it for it in items3 if it.get("id") == origin["id"]), None)
check("原题回来了", back is not None)
check("不再带 retry_of", bool(back) and not back.get("retry_of"))
check("标成「已通过（用变式答对）」", bool(back) and back.get("passed_by_variant") is True,
      str(back and back.get("passed_note")))

print("== 清理 ==")
d = s.delete(f"{API}/classes/{CLASS_ID}/members/{acc.get('user_id')}", headers=H(tt), timeout=30)
print(f"  删除测试学生 {sno}: {d.status_code}")

print(f"\n结果：{ok_count} 通过 / {fail_count} 失败")
sys.exit(0 if fail_count == 0 else 1)
