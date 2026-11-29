"""SQL 工作区初始化测试（不连数据库）。

覆盖"学科包驱动工作区"这条链路里能离线验证的部分：
1. 能从学科包解析出环境模板
2. 能按模板读出建表 / 种子 SQL（demo 库应为 13 条）
3. schema 级语句被跳过（防止学生之间串通）
4. 路径穿越、文件缺失都只告警不炸

真正执行 SQL 需要数据库，属于 tests/test_runtime.py 的范畴。

运行：python tests/test_workspace_template.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]        # backend/
PROJECT_ROOT = Path(__file__).resolve().parents[2]  # 项目根（含 packs/ 与 database/）
sys.path.insert(0, str(ROOT))

from app.api.v1.sql import (  # noqa: E402
    _TEMPLATE_FORBIDDEN,
    _strip_comments_and_literals,
    _template_statements,
    load_env_by_course,
)

FAILS = []


def check(name, cond, extra=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILS.append(name)


def main() -> int:
    print("=== 1) 从学科包解析环境模板 ===")
    env = load_env_by_course("database")
    check("database 包能解析出 database 类型模板", env is not None and env.get("kind") == "database",
          str(env and env.get("id")))
    check("模板 id 为 pg-bank", (env or {}).get("id") == "pg-bank", str((env or {}).get("id")))

    check("按 env_id 精确取模板",
          (load_env_by_course("database", "pg-bank") or {}).get("id") == "pg-bank")
    check("不存在的课程 → None", load_env_by_course("no-such-course") is None)
    check("空 course_id → None", load_env_by_course("") is None)

    print("=== 2) 模板 SQL 被正确读出 ===")
    stmts = _template_statements(env)
    check("语句数 = 13（5 表 + 8 条种子）", len(stmts) == 13, f"实际 {len(stmts)}")
    kinds = [_strip_comments_and_literals(s).split()[0].upper() for s in stmts]
    check("包含 5 条 CREATE TABLE", kinds.count("CREATE") == 5, str(kinds))
    check("包含 8 条 INSERT", kinds.count("INSERT") == 8, str(kinds))

    print("=== 3) schema 级语句必须被跳过 ===")
    fake_dir = PROJECT_ROOT / "database"
    probe = fake_dir / "_probe_schema_level.sql"
    probe.write_text(
        "CREATE SCHEMA bank_schema;\n"
        "CREATE TABLE ok_table (id int);\n"
        "DROP SCHEMA public CASCADE;\n",
        encoding="utf-8",
    )
    try:
        bad_env = {"id": "probe", "schema_sql": "database/_probe_schema_level.sql"}
        got = _template_statements(bad_env)
        check("CREATE SCHEMA / DROP SCHEMA 被剔除，只留 CREATE TABLE",
              len(got) == 1 and "ok_table" in got[0], str(got))
        check("过滤规则本身识别 schema 级语句",
              bool(_TEMPLATE_FORBIDDEN.match("CREATE SCHEMA x"))
              and not bool(_TEMPLATE_FORBIDDEN.match("CREATE TABLE x (id int)")))
    finally:
        probe.unlink(missing_ok=True)

    print("=== 4) 异常路径只告警不炸 ===")
    check("指向项目外 → 空结果",
          _template_statements({"id": "x", "schema_sql": "../../../etc/passwd"}) == [])
    check("文件不存在 → 空结果",
          _template_statements({"id": "x", "schema_sql": "database/__nope__.sql"}) == [])
    check("模板为 None → 空结果", _template_statements(None) == [])
    check("模板没有 schema_sql/seed_sql → 空结果", _template_statements({"id": "x"}) == [])

    print(f"\n失败 {len(FAILS)} 项")
    if FAILS:
        print("失败明细：" + "、".join(FAILS))
        return 1
    return 0


def test_workspace_template():
    assert main() == 0


if __name__ == "__main__":
    sys.exit(main())
