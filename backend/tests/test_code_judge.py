"""编程题（code_run）判题与出题约束测试。

覆盖两件事：
A. 出题约束：AI 生成的编程题必须是 LeetCode 式（函数式），服务端能拒收不合规的
B. 判题正确性：harness 能取参调用、序列化返回值、结构化比对

B 部分需要本机 Python 解释器（不需要数据库）。代码执行默认关闭，
测试里把 `runtime.RUNTIME_BACKEND` 临时设为 "local"。

运行：python tests/test_code_judge.py
"""
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services import runtime as runtime_mod  # noqa: E402
from app.services.question_types import EvalContext, registry  # noqa: E402
from app.services.runtime import get_runtime  # noqa: E402

FAILS = []


def check(name, cond, extra=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILS.append(name)


# ---------------------------------------------------------------- 出题约束

GOOD_ITEM = {
    "stem": "实现冒泡排序，返回升序列表",
    "language": "python",
    "judge_mode": "return",
    "function_name": "bubble_sort",
    "scaffold": "def bubble_sort(arr):\n    # 在此实现\n    pass\n",
    "solution": (
        "def bubble_sort(arr):\n"
        "    n = len(arr)\n"
        "    for i in range(n):\n"
        "        for j in range(n - i - 1):\n"
        "            if arr[j] > arr[j + 1]:\n"
        "                arr[j], arr[j + 1] = arr[j + 1], arr[j]\n"
        "    return arr\n"
    ),
    "testcases": [
        {"input": "[[5, 2, 9, 1, 3]]", "expected": "[1, 2, 3, 5, 9]", "hidden": False, "weight": 1},
        {"input": "[[]]", "expected": "[]", "hidden": True, "weight": 1},
        {"input": "[[1, 1, 1]]", "expected": "[1, 1, 1]", "hidden": True, "weight": 1},
    ],
    "time_limit_ms": 5000,
}


def bad_variant(**over):
    item = {k: (v.copy() if isinstance(v, list) else v) for k, v in GOOD_ITEM.items()}
    item.update(over)
    return item


async def test_generation_rules():
    qt = registry.require("code_run")
    print("=== A) 出题约束：合规题目应通过 ===")
    check("合规题目无错误", await qt.validate_for_generation(GOOD_ITEM) == [],
          str(await qt.validate_for_generation(GOOD_ITEM)))

    print("=== A) 出题约束：不合规应被拒收 ===")
    cases = [
        ("退回 stdio 模式", bad_variant(judge_mode="stdio")),
        ("缺 function_name", bad_variant(function_name="")),
        ("function_name 非法", bad_variant(function_name="2-bad name")),
        ("input 不是 JSON", bad_variant(testcases=[{"input": "5,2,9", "expected": "[2,5,9]"}])),
        ("input 不是数组", bad_variant(testcases=[{"input": '{"a": 1}', "expected": "1"}])),
        ("缺 expected", bad_variant(testcases=[{"input": "[[1]]"}])),
        ("缺 solution", bad_variant(solution="")),
        ("scaffold 含 __main__", bad_variant(scaffold="def bubble_sort(a):\n    pass\nif __name__ == '__main__':\n    print(1)\n")),
        ("scaffold 读写 stdin", bad_variant(scaffold="import sys\ndef bubble_sort(a):\n    return a\nx = sys.stdin.read()\n")),
        ("scaffold 用 input()", bad_variant(scaffold="def bubble_sort(a):\n    return a\nx = input()\n")),
        ("solution 里没有对应函数", bad_variant(solution="def other(a):\n    return a\n")),
        ("用例为空", bad_variant(testcases=[])),
        ("语言不支持函数式", bad_variant(language="javascript")),
    ]
    for name, item in cases:
        errs = await qt.validate_for_generation(item)
        check(name, bool(errs), f"-> {errs[0] if errs else '*** 被放行了 ***'}")

    print("=== A) 手工出题不受『必须函数式』限制 ===")
    stdio_item = {
        "stem": "读入列表并输出排序结果",
        "language": "python",
        "judge_mode": "stdio",
        "testcases": [{"stdin": "[3,1,2]", "expected_stdout": "[1, 2, 3]"}],
    }
    check("stdio 模式可通过手工校验", await qt.validate_item(stdio_item) == [],
          str(await qt.validate_item(stdio_item)))
    check("stdio 模式不能通过 AI 校验",
          bool(await qt.validate_for_generation(stdio_item)))


# ---------------------------------------------------------------- 判题正确性

async def run_item(item, code, trusted=False):
    ctx = EvalContext(
        user_id=1,
        item={"type": "code_run", "payload": item},
        runtime=get_runtime(),
        trusted=trusted,
    )
    return await registry.evaluate({"type": "code_run", "payload": item}, {"code": code}, ctx)


async def test_judge():
    print("=== B) 判题：正确解法应满分 ===")
    v = await run_item(GOOD_ITEM, GOOD_ITEM["solution"])
    check("全部用例通过 -> 100", v.score == 100, f"score={v.score} feedback={v.feedback}")

    print("=== B) 判题：错误解法应部分得分 ===")
    partial = "def bubble_sort(arr):\n    return sorted(arr)[:1] + arr[1:]\n"
    v = await run_item(GOOD_ITEM, partial)
    check("部分用例失败 -> 分数 < 100", v.score < 100, f"score={v.score} feedback={v.feedback}")
    check("detail 记录了 mode=return", v.detail.get("mode") == "return", str(v.detail.get("mode")))

    print("=== B) 判题：隐藏用例不泄露答案 ===")
    hidden = [d for d in v.detail.get("cases", []) if d.get("hidden")]
    check("隐藏用例的 expected 为 None", all(d.get("expected") is None for d in hidden),
          str([d.get("expected") for d in hidden]))

    print("=== B) 判题：函数里 print 不影响判分 ===")
    noisy = (
        "def bubble_sort(arr):\n"
        "    print('debug:', arr)\n"
        "    return sorted(arr)\n"
    )
    v = await run_item(GOOD_ITEM, noisy)
    check("stdout 被污染仍能判对", v.score == 100, f"score={v.score} feedback={v.feedback}")

    print("=== B) 判题：__main__ 演示块不干扰 ===")
    with_main = GOOD_ITEM["solution"] + "\nif __name__ == '__main__':\n    print(bubble_sort([3, 1]))\n"
    v = await run_item(GOOD_ITEM, with_main)
    check("__main__ 块被跳过", v.score == 100, f"score={v.score} feedback={v.feedback}")

    print("=== B) 判题：运行期异常给出可读反馈 ===")
    broken = "def bubble_sort(arr):\n    return arr[10]\n"
    v = await run_item(GOOD_ITEM, broken)
    check("异常 -> 0 分且带错误信息",
          v.score == 0 and ("IndexError" in v.feedback or "错误" in v.feedback),
          f"score={v.score} feedback={v.feedback[:120]}")

    print("=== B) 判题：死循环被超时打断 ===")
    hang = "def bubble_sort(arr):\n    while True:\n        pass\n"
    slow_item = dict(GOOD_ITEM, time_limit_ms=1000)
    v = await run_item(slow_item, hang)
    check("超时 -> 0 分且提示超时",
          v.score == 0 and ("超时" in v.feedback or "timeout" in v.feedback.lower()),
          f"score={v.score} feedback={v.feedback[:120]}")

    print("=== B) 判题：没定义目标函数时提示明确 ===")
    v = await run_item(GOOD_ITEM, "def something_else(a):\n    return a\n")
    check("缺函数 -> 提示找不到函数",
          v.score == 0 and "函数" in v.feedback, f"feedback={v.feedback[:120]}")

    print("=== B) 判题：返回值结构比对 ===")
    dict_item = dict(
        GOOD_ITEM,
        function_name="two_sum",
        solution="def two_sum(nums, target):\n    seen = {}\n    for i, n in enumerate(nums):\n        if target - n in seen:\n            return [seen[target - n], i]\n        seen[n] = i\n    return []\n",
        testcases=[
            {"input": "[[2, 7, 11, 15], 9]", "expected": "[0, 1]", "hidden": False, "weight": 1},
            {"input": "[[3, 3], 6]", "expected": "[0, 1]", "hidden": True, "weight": 1},
            {"input": "[[1, 2], 99]", "expected": "[]", "hidden": True, "weight": 1},
        ],
    )
    v = await run_item(dict_item, dict_item["solution"])
    check("多参数函数（two_sum(nums,target)）判分正确", v.score == 100,
          f"score={v.score} feedback={v.feedback}")


async def test_backend_gating():
    """执行后端分级：不同部署方按自己的信任模型选择。"""
    print("=== C) 执行后端分级 ===")
    code = GOOD_ITEM["solution"]

    runtime_mod.RUNTIME_BACKEND = "off"
    v = await run_item(GOOD_ITEM, code)
    check("off：学生提交不执行", v.score == 0 and "未开启" in v.feedback, v.feedback[:80])

    runtime_mod.RUNTIME_BACKEND = "local_teacher_only"
    v = await run_item(GOOD_ITEM, code, trusted=False)
    check("teacher_only：学生提交不执行", v.score == 0 and "只允许老师" in v.feedback, v.feedback[:80])

    v = await run_item(GOOD_ITEM, code, trusted=True)
    check("teacher_only：老师试跑可执行且满分", v.score == 100, f"score={v.score} {v.feedback[:60]}")

    runtime_mod.RUNTIME_BACKEND = "docker"
    v = await run_item(GOOD_ITEM, code)
    check("非法/未接入后端：明确报错而不是静默降级",
          v.score == 0 and "未接入" in v.feedback, v.feedback[:80])

    runtime_mod.RUNTIME_BACKEND = "local"
    v = await run_item(GOOD_ITEM, code)
    check("local：学生提交可执行", v.score == 100, f"score={v.score}")


async def main():
    runtime_mod.RUNTIME_BACKEND = "local"
    await test_generation_rules()
    await test_judge()
    await test_backend_gating()
    print(f"\n失败 {len(FAILS)} 项")
    if FAILS:
        print("失败明细：" + "、".join(FAILS))
        return 1
    return 0


def test_code_judge():
    assert asyncio.run(main()) == 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
