"""题型插件体系的冒烟测试（不依赖数据库 / FastAPI）。"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.question_types import EvalContext, registry  # noqa: E402


async def main() -> int:
    metas = registry.list_meta()
    print(f"已注册题型 {len(metas)} 个：")
    for m in metas:
        flag = " [需运行时]" if m["needs_runtime"] else ""
        print(f"  - {m['icon']} {m['label']:<14} id={m['id']:<14} category={m['category']:<11}{flag}")
    print()

    failures = []

    def check(name, cond, extra=""):
        mark = "PASS" if cond else "FAIL"
        print(f"[{mark}] {name} {extra}")
        if not cond:
            failures.append(name)

    # --- choice
    item = {"type": "choice", "payload": {"stem": "1+1=?", "options": ["1", "2", "3"], "answer": 1}}
    v = await registry.evaluate(item, 1)
    check("单选-正确", v.correct and v.score == 100)
    v = await registry.evaluate(item, 0)
    check("单选-错误", not v.correct and v.score == 0, f"feedback={v.feedback}")

    # --- multi_choice 部分分
    item = {"type": "multi_choice", "payload": {"stem": "选偶数", "options": ["1", "2", "3", "4"], "answers": [1, 3]}}
    v = await registry.evaluate(item, [1, 3])
    check("多选-全对", v.correct and v.score == 100)
    v = await registry.evaluate(item, [1])
    check("多选-漏选给部分分", not v.correct and 0 < v.score < 100, f"score={v.score}")

    # --- judge
    item = {"type": "judge", "payload": {"stem": "地球是圆的", "answer": True}}
    check("判断-正确", (await registry.evaluate(item, True)).correct)

    # --- fill_blank 多空 + 部分分
    item = {"type": "fill_blank", "payload": {"stem": "{{1}} 是质数", "blanks": [
        {"accept": ["2", "二"]}, {"accept": ["Three", "3"]}]}}
    v = await registry.evaluate(item, ["2", "xxx"])
    check("填空-部分分", v.score == 50, f"score={v.score} feedback={v.feedback}")
    v = await registry.evaluate(item, ["二", "THREE"])
    check("填空-大小写与同义词", v.correct, f"score={v.score}")

    # --- sql_guide 归一化比对
    item = {"type": "sql_guide", "payload": {
        "task_title": "建库",
        "guide": ["-- 请补充：创建数据库 bank_system"],
        "answers": ["CREATE DATABASE bank_system;"],
        "match_mode": "normalized",
    }}
    v = await registry.evaluate(item, "create   database  bank_system")
    check("SQL补全-归一化匹配", v.correct, f"feedback={v.feedback}")
    v = await registry.evaluate(item, "CREATE DATABASE other_db")
    check("SQL补全-错误反馈含缺失关键字", not v.correct and "bank_system" in v.feedback,
          f"feedback={v.feedback}")

    # --- sql_guide 禁止关键字
    item2 = {"type": "sql_guide", "payload": {"answers": ["DROP TABLE x"], "forbidden_keywords": ["drop"]}}
    v = await registry.evaluate(item2, "DROP TABLE x")
    check("SQL补全-禁止关键字拦截", not v.correct and "不允许" in v.feedback, f"feedback={v.feedback}")

    # --- sql_guide：脚手架（含注释）仍在提交里时不应误判（前端编辑器初始内容就是 guide）
    item3 = {"type": "sql_guide", "payload": {
        "guide": [
            "-- 【业务背景】客户在手机银行APP修改密码",
            "-- 安全要求：必须校验旧密码",
            "",
            "UPDATE accounts SET password = 'new456'",
            "-- 请补充：WHERE 条件",
        ],
        "answers": ["UPDATE accounts SET password = 'new456' WHERE account_id = 1 AND password = 'old123';"],
        "match_mode": "normalized",
    }}
    submitted_with_scaffold = "\n".join([
        "-- 【业务背景】客户在手机银行APP修改密码",
        "-- 安全要求：必须校验旧密码",
        "",
        "UPDATE accounts SET password = 'new456'",
        "WHERE account_id = 1 AND password = 'old123';",
        "-- 请补充：WHERE 条件",
    ])
    v = await registry.evaluate(item3, submitted_with_scaffold)
    check("SQL补全-保留脚手架注释仍判对", v.correct, f"feedback={v.feedback}")

    v = await registry.evaluate(item3, "/* 块注释 */ UPDATE accounts SET password = 'new456' WHERE account_id = 1 AND password = 'old123';")
    check("SQL补全-块注释被剥离", v.correct, f"feedback={v.feedback}")

    v = await registry.evaluate(item3, submitted_with_scaffold.replace("account_id = 1", "account_id = 9"))
    check("SQL补全-改错仍判错", not v.correct)

    # 注释里的英文不应污染关键字反馈
    v = await registry.evaluate(item3, "-- DELETE FROM accounts 提示\nUPDATE accounts SET password = 'new456' WHERE account_id = 1")
    check("SQL补全-注释英文不参与关键字比对", "delete" not in str(v.detail.get("extra_keywords", [])).lower(),
          f"extra={v.detail.get('extra_keywords')}")

    # --- sql_exec 无运行时优雅降级
    item = {"type": "sql_exec", "payload": {"stem": "查询", "expected_sql": "SELECT 1"}}
    v = await registry.evaluate(item, {"sql": "SELECT 1"})
    check("SQL实验题-无运行时降级比对", v.correct, f"feedback={v.feedback}")

    # --- code_run 无运行时
    item = {"type": "code_run", "payload": {"stem": "输出", "language": "python",
                                            "testcases": [{"stdin": "", "expected_stdout": "hi"}]}}
    v = await registry.evaluate(item, {"code": "print('hi')"})
    check("编程题-无运行时明确报错", not v.correct and "环境" in v.feedback, f"feedback={v.feedback}")

    # --- fix_bug
    item = {"type": "fix_bug", "payload": {"stem": "修复", "bugs": [
        {"id": "a", "desc": "OWNER=root 错误", "options": ["改 postgres", "不改"], "answer": 0},
        {"id": "b", "desc": "编码错误", "options": ["改 UTF8", "不改"], "answer": 0}]}}
    v = await registry.evaluate(item, {"picks": [0, 0]})
    check("错误修复-全对", v.correct and v.score == 100)
    v = await registry.evaluate(item, {"picks": [0, 1]})
    check("错误修复-部分分", v.score == 50, f"score={v.score}")

    # --- line_match
    item = {"type": "line_match", "payload": {"stem": "配对", "pairs": [
        {"left": "CREATE DATABASE", "right": "建库"}, {"left": "CREATE TABLE", "right": "建表"}]}}
    v = await registry.evaluate(item, {"mapping": {"0": "建库", "1": "建表"}})
    check("连线题-全对", v.correct)

    # --- order
    item = {"type": "order", "payload": {"stem": "排序", "items": ["A", "B", "C"]}}
    v = await registry.evaluate(item, {"order": ["A", "B", "C"]})
    check("排序题-正确", v.correct)
    v = await registry.evaluate(item, {"order": ["A", "C", "B"]})
    check("排序题-部分分", v.score == 33 or v.score == 34, f"score={v.score}")

    # --- table_design
    item = {"type": "table_design", "payload": {"stem": "设计客户表", "expected_columns": [
        {"name": "customer_id", "type": "INTEGER", "pk": True, "nullable": False},
        {"name": "name", "type": "VARCHAR(50)", "nullable": False}]}}
    v = await registry.evaluate(item, {"columns": [
        {"name": "customer_id", "type": "INTEGER", "pk": True, "nullable": False},
        {"name": "name", "type": "VARCHAR(50)", "nullable": False}]})
    check("表结构设计-全对", v.correct and v.score == 100, f"score={v.score}")
    v = await registry.evaluate(item, {"columns": [{"name": "customer_id", "type": "INTEGER", "pk": True, "nullable": False}]})
    check("表结构设计-缺列反馈", v.score == 50 and "name" in v.feedback, f"feedback={v.feedback}")

    # --- short_answer 无 LLM 降级
    item = {"type": "short_answer", "payload": {"stem": "解释范式", "keywords": ["第一范式", "第二范式"]}}
    v = await registry.evaluate(item, "第一范式要求列不可再分")
    check("简答题-无LLM降级关键词", v.score == 50, f"score={v.score}")

    # --- validate_item
    errs = await registry.validate_item("choice", {"options": ["a", "b"], "answer": 5})
    check("出题校验-捕获越界答案", len(errs) == 1, f"errs={errs}")

    # --- 未知题型
    v = await registry.evaluate({"type": "nope", "payload": {}}, "x")
    check("未知题型-优雅处理", not v.correct and "未知题型" in v.feedback)

    print()
    if failures:
        print(f"❌ {len(failures)} 项失败：{failures}")
        return 1
    print("✅ 全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
