"""实验运行时测试：需要数据库可用。

覆盖：
- 数据库题真正在学生的隔离 schema 里执行
- 正确结果集判满分 / 错误结果集判错
- 只读模式拦截写操作
- 多语句脚本按顺序执行
- 代码题在未开启时的明确降级
"""
import asyncio
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services.question_types import EvalContext, registry  # noqa: E402
from app.services.runtime import get_runtime, runtime_status  # noqa: E402

FAILS = []


def check(name, cond, extra=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILS.append(name)


def sql_exec_item(**payload):
    base = {"stem": "实验题", "env_id": "pg-bank", "assert_mode": "result_set"}
    base.update(payload)
    return {"type": "sql_exec", "payload": base}


async def main() -> int:
    rt = get_runtime()
    uid = abs(hash(uuid.uuid4().hex)) % 100000 + 1000  # 独立 user_id -> 独立 schema
    ctx = EvalContext(user_id=uid, course_id="database", runtime=rt)

    print("== 运行时状态 ==")
    st = runtime_status()
    for k, v in st.items():
        if k != "interpreters":
            print(f"  {k}: {v}")
    print(f"  interpreters: python={'有' if st['interpreters']['python'] else '无'} "
          f"node={'有' if st['interpreters']['node'] else '无'}")

    print("\n== 1) 直接执行 SQL（建立基础数据）==")
    r = await rt.execute(
        code="CREATE TABLE IF NOT EXISTS t_probe (id INTEGER PRIMARY KEY, name VARCHAR(20));",
        language="sql", user_id=uid,
    )
    check("建表成功", r["success"], f"{r.get('message') or r.get('error')}")

    r = await rt.execute(
        code="SELECT 1 AS n, 'hello' AS s;", language="sql", user_id=uid,
    )
    check("查询返回列与行", r["success"] and r["columns"] == ["n", "s"] and len(r["rows"]) == 1,
          f"columns={r.get('columns')} rows={r.get('rows')}")

    print("\n== 2) 多语句脚本顺序执行 ==")
    r = await rt.execute(
        code=(
            "INSERT INTO t_probe (id, name) VALUES (1, 'a');"
            "INSERT INTO t_probe (id, name) VALUES (2, 'b');"
            "SELECT count(*) AS c FROM t_probe;"
        ),
        language="sql", user_id=uid,
    )
    check("多语句执行成功且返回末条结果", r["success"] and r["rows"] and int(r["rows"][0][0]) >= 2,
          f"rows={r.get('rows')} err={r.get('error')}")

    print("\n== 3) sql_exec 题型：结果集比对 ==")
    item = sql_exec_item(
        stem="统计 t_probe 的行数",
        expected_sql="SELECT count(*) AS c FROM t_probe;",
    )
    v = await registry.evaluate(item, {"sql": "SELECT count(*) AS c FROM t_probe;"}, ctx)
    check("正确结果集判满分", v.correct and v.score == 100, f"feedback={v.feedback}")

    v = await registry.evaluate(item, {"sql": "SELECT count(*) AS c FROM t_probe WHERE id > 999;"}, ctx)
    check("错误结果集判错", not v.correct, f"feedback={v.feedback}")

    print("\n== 4) sql_exec：no_error / schema_check 模式 ==")
    it2 = sql_exec_item(stem="随便跑个语句", assert_mode="no_error")
    v = await registry.evaluate(it2, {"sql": "SELECT * FROM t_probe;"}, ctx)
    check("no_error 模式：成功即满分", v.correct, f"feedback={v.feedback}")

    it3 = sql_exec_item(stem="查列", assert_mode="schema_check",
                        schema_assert={"columns": ["id", "name"]})
    v = await registry.evaluate(it3, {"sql": "SELECT id, name FROM t_probe;"}, ctx)
    check("schema_check 模式：列匹配即满分", v.correct, f"feedback={v.feedback}")

    it4 = sql_exec_item(stem="查列", assert_mode="schema_check",
                        schema_assert={"columns": ["id", "missing_col"]})
    v = await registry.evaluate(it4, {"sql": "SELECT id, name FROM t_probe;"}, ctx)
    check("schema_check 模式：缺列判错并指出", not v.correct and "missing_col" in v.feedback,
          f"feedback={v.feedback}")

    print("\n== 5) 安全：危险语句被拦截 ==")
    it5 = sql_exec_item(stem="危险", assert_mode="no_error")
    v = await registry.evaluate(it5, {"sql": "DROP DATABASE opengauss_training;"}, ctx)
    check("DROP 受保护数据库被拦截", not v.correct and "拦截" in (v.feedback + str(v.detail)),
          f"feedback={v.feedback[:80]}")

    v = await registry.evaluate(it5, {"sql": "SELECT pg_read_file('/etc/passwd');"}, ctx)
    check("读取服务端文件被拦截", not v.correct, f"feedback={v.feedback[:80]}")

    print("\n== 6) 学生隔离：不同 user_id 不共享 schema ==")
    uid2 = uid + 77777
    r = await rt.execute(code="SELECT count(*) AS c FROM t_probe;", language="sql", user_id=uid2)
    # uid2 的 schema 里没有 t_probe（或至少不是 uid 的那份）
    check("其它学生看不到该表（隔离生效）", (not r["success"]) or not r["rows"] or int(r["rows"][0][0]) == 0,
          f"success={r['success']} rows={r.get('rows')} err={(r.get('error') or '')[:60]}")

    print("\n== 7) 代码题：未开启时明确降级 ==")
    ci = {"type": "code_run", "payload": {
        "stem": "输出 hi", "language": "python", "env_id": "py-basic",
        "testcases": [{"stdin": "", "expected_stdout": "hi"}],
    }}
    v = await registry.evaluate(ci, {"code": "print('hi')"}, ctx)
    if st["code_runtime_enabled"]:
        check("代码题在已开启时正常运行", v.correct, f"score={v.score} feedback={v.feedback[:80]}")
    else:
        # 关键：要给出"环境原因"，而不是笼统判成"测试用例没通过"
        env_reason = any(k in v.feedback for k in ("实验环境", "未启用", "解释器"))
        check("代码题在环境不可用时给出明确原因（不误判为做错）",
              not v.correct and env_reason and "测试用例" not in v.feedback,
              f"feedback={v.feedback[:90]}")

    print("\n== 8) 无环境模板时优雅降级 ==")
    it6 = sql_exec_item(stem="理论课题", env_id="", assert_mode="result_set")
    v = await registry.evaluate(it6, {"sql": "SELECT 1;"}, EvalContext(user_id=uid, runtime=None))
    check("无 runtime 时降级为文本比对", not v.correct and "环境" in v.feedback,
          f"feedback={v.feedback[:80]}")

    print()
    if FAILS:
        print(f"❌ {len(FAILS)} 项失败：{FAILS}")
        return 1
    print("✅ 运行时测试全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
