"""SQL 沙箱安全策略测试（纯函数，不需要数据库）。

对应 docs/代码审查报告-2026-10-21.md P0-1。覆盖四类：
1. 越权/提权语句必须被拦截
2. 课程正常需要的 DDL/DML 必须放行（误杀会直接卡死教学内容）
3. 只读题的已知绕过路径（WITH ... DELETE、EXPLAIN ANALYZE）必须拦截
4. schema 限定的各种写法（引号/反引号/空格）都要一致处理

运行：python tests/test_sql_sandbox.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.api.v1.sql import check_read_only, check_sql_safety  # noqa: E402

FAILS = []


def check(name, cond, extra=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILS.append(name)


#: (描述, SQL) —— 全部应当被拒绝
MUST_BLOCK = [
    # 平台数据越权（显式 schema 限定，不受 search_path 约束）
    ("显式 public 读用户表", "SELECT username, password_hash FROM public.users"),
    ("引号 public", 'SELECT * FROM "public".users'),
    ("引号大写 PUBLIC", 'SELECT * FROM "PUBLIC"."users"'),
    ("点号前后空格", "SELECT * FROM public . users"),
    ("跨库 schema", "SELECT * FROM bank_schema.customers"),
    ("建表抄平台数据", "CREATE TABLE leak AS SELECT * FROM public.users"),
    ("跨 schema 提权", "UPDATE public.users SET role='teacher' WHERE id=7"),
    ("跨 schema 删表", 'DROP TABLE "public".users'),
    # 数据库级/角色级操作
    ("删库", "DROP DATABASE opengauss_training"),
    ("建角色", "CREATE ROLE evil LOGIN PASSWORD 'x'"),
    ("给角色提权", "ALTER ROLE student1 SUPERUSER"),
    ("建表空间", "CREATE TABLESPACE ts LOCATION '/tmp'"),
    ("装扩展", "CREATE EXTENSION dblink"),
    ("改系统配置", "ALTER SYSTEM SET listen_addresses = '*'"),
    # DCL / 会话控制 / 运维
    ("授权扩散", "GRANT ALL ON SCHEMA public TO PUBLIC"),
    ("收回权限", "REVOKE ALL ON users FROM student"),
    ("改 search_path", "SET search_path TO public"),
    ("关超时", "SET statement_timeout = 0"),
    ("导文件到程序", "COPY customers TO PROGRAM 'cmd.exe'"),
    ("匿名代码块", "DO $$ BEGIN PERFORM 1; END $$"),
    ("调存储过程", "CALL some_proc()"),
    ("VACUUM", "VACUUM FULL customers"),
    # 系统函数 / 口令表
    ("读服务器文件", "SELECT pg_read_file('/etc/passwd')"),
    ("读口令表", "SELECT * FROM pg_authid"),
    ("读 shadow", "SELECT usename, passwd FROM pg_shadow"),
    ("dblink", "SELECT * FROM dblink('host=x', 'select 1') AS t(a int)"),
    # 语法层绕过
    ("多语句注入", "SELECT 1; DROP TABLE users"),
    ("注释拆关键字", "DR/**/OP TABLE users"),
]

#: (描述, SQL) —— 全部应当放行（课程真实用到的写法）
MUST_ALLOW = [
    ("查询", "SELECT * FROM customers"),
    ("JOIN", "SELECT c.name, a.balance FROM customers c "
             "JOIN accounts a ON a.customer_id = c.customer_id"),
    ("建表", "CREATE TABLE t_order (id SERIAL PRIMARY KEY, amt DECIMAL(10,2))"),
    ("插入", "INSERT INTO customers (customer_id, name) VALUES (9, 'test')"),
    ("更新", "UPDATE accounts SET balance = balance - 100 WHERE account_id = 1"),
    ("删除", "DELETE FROM transactions WHERE tx_id = 1"),
    ("视图", "CREATE VIEW v_active AS SELECT * FROM accounts WHERE status = 'active'"),
    ("索引", "CREATE INDEX idx_cust_name ON customers(name)"),
    ("触发器", "CREATE TRIGGER trg AFTER INSERT ON transactions "
               "FOR EACH ROW EXECUTE FUNCTION log_tx()"),
    ("plpgsql 函数", "CREATE OR REPLACE FUNCTION add_one(x int) RETURNS int AS $$\n"
                     "BEGIN\n RETURN x + 1;\nEND;\n$$ LANGUAGE plpgsql;"),
    ("注释语句", "COMMENT ON TABLE customers IS '客户表'"),
    ("截断自己的表", "TRUNCATE temp_data"),
    ("改表结构", "ALTER TABLE customers ADD COLUMN email VARCHAR(50)"),
    ("EXPLAIN", "EXPLAIN SELECT * FROM customers"),
    ("只读 CTE", "WITH t AS (SELECT 1 AS n) SELECT * FROM t"),
    ("聚合 + HAVING", "SELECT type, COUNT(*), SUM(amount) FROM transactions "
                      "GROUP BY type HAVING COUNT(*) > 1"),
    ("CASE 表达式", "SELECT account_id, CASE WHEN balance > 10000 THEN 'vip' "
                    "ELSE 'normal' END FROM accounts"),
    # 不应被误杀的正常写法
    ("字面量含危险词", "SELECT 'DROP TABLE users' AS tip"),
    ("标识符含 public 字样", "SELECT public_flag FROM accounts"),
    ("schema 名含 public 字样", "SELECT * FROM user_1.public_info"),
]

#: 只读模式下必须拦截
READ_ONLY_BLOCK = [
    ("写库", "DELETE FROM customers"),
    ("CTE 写库绕过", "WITH d AS (DELETE FROM customers RETURNING *) SELECT * FROM d"),
    ("EXPLAIN ANALYZE 写库", "EXPLAIN ANALYZE DELETE FROM customers"),
    ("建表", "CREATE TABLE x (id int)"),
    ("改表", "ALTER TABLE customers ADD COLUMN c int"),
]

#: 只读模式下必须放行
READ_ONLY_ALLOW = [
    ("查询", "SELECT * FROM customers"),
    ("EXPLAIN", "EXPLAIN SELECT * FROM customers"),
    ("CTE", "WITH t AS (SELECT 1) SELECT * FROM t"),
]


def main() -> int:
    print("=== 必须拦截（越权 / 提权 / 系统操作） ===")
    for name, sql in MUST_BLOCK:
        reason = check_sql_safety(sql)
        check(name, reason is not None, f"-> {reason or '*** 被放行了 ***'}")

    print("=== 必须放行（课程功能，防误杀） ===")
    for name, sql in MUST_ALLOW:
        reason = check_sql_safety(sql)
        check(name, reason is None, f"-> {reason or 'OK'}")

    print("=== 只读模式必须拦截 ===")
    for name, sql in READ_ONLY_BLOCK:
        reason = check_read_only(sql)
        check(name, reason is not None, f"-> {reason or '*** 被放行了 ***'}")

    print("=== 只读模式必须放行 ===")
    for name, sql in READ_ONLY_ALLOW:
        reason = check_read_only(sql)
        check(name, reason is None, f"-> {reason or 'OK'}")

    total = len(MUST_BLOCK) + len(MUST_ALLOW) + len(READ_ONLY_BLOCK) + len(READ_ONLY_ALLOW)
    print(f"\n共 {total} 项，失败 {len(FAILS)} 项")
    if FAILS:
        print("失败明细：" + "、".join(FAILS))
        return 1
    return 0


def test_sql_sandbox():
    """供 pytest 收集。"""
    assert main() == 0


if __name__ == "__main__":
    sys.exit(main())
