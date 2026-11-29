"""内置题型插件。

每个插件声明 `editor_schema`，老师后台据此自动渲染出题表单；
声明 `evaluate()`，实现该题型的判分逻辑。

新增题型 = 在本文件（或任意模块）里加一个类并 `@register`，
前后端其余代码均无需改动。
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

from .base import (
    EvalContext,
    QuestionType,
    TypeCategory,
    Verdict,
    normalize_sql,
    normalize_text,
    sql_statements,
    sql_tokens,
)
from .registry import register


# ==========================================================================
# 客观题
# ==========================================================================

@register
class SingleChoice(QuestionType):
    id = "choice"
    label = "单选题"
    icon = "🔘"
    category = TypeCategory.OBJECTIVE
    description = "从若干选项中选出一个正确答案"
    renderer = "choice"
    editor_schema = {
        "type": "object",
        "required": ["stem", "options", "answer"],
        "properties": {
            "stem": {"type": "string", "title": "题干", "format": "textarea"},
            "options": {
                "type": "array", "title": "选项",
                "items": {"type": "string"},
                "minItems": 2,
            },
            "answer": {"type": "integer", "title": "正确选项序号（从 0 开始）", "minimum": 0},
            "explain": {"type": "string", "title": "解析", "format": "textarea"},
            "difficulty": {"type": "integer", "title": "难度 1-5", "minimum": 1, "maximum": 5, "default": 3},
        },
    }

    async def evaluate(self, answer: Any, ctx: EvalContext) -> Verdict:
        p = ctx.item.get("payload") or {}
        correct = p.get("answer")
        ok = answer is not None and int(answer) == int(correct)
        options = p.get("options") or []
        right = options[correct] if isinstance(correct, int) and 0 <= correct < len(options) else ""
        return Verdict(
            correct=ok,
            score=100 if ok else 0,
            feedback="回答正确" if ok else "回答错误",
            detail={"expected": correct, "expected_text": right},
        )

    async def validate_item(self, payload: Dict[str, Any]) -> List[str]:
        errs = []
        opts = payload.get("options") or []
        ans = payload.get("answer")
        if not isinstance(ans, int) or not (0 <= ans < len(opts)):
            errs.append("answer 必须是 options 中的合法序号")
        return errs


@register
class MultiChoice(QuestionType):
    id = "multi_choice"
    label = "多选题"
    icon = "☑️"
    category = TypeCategory.OBJECTIVE
    description = "选出所有正确选项，支持部分分"
    renderer = "multi_choice"
    editor_schema = {
        "type": "object",
        "required": ["stem", "options", "answers"],
        "properties": {
            "stem": {"type": "string", "title": "题干", "format": "textarea"},
            "options": {"type": "array", "title": "选项", "items": {"type": "string"}, "minItems": 2},
            "answers": {"type": "array", "title": "正确选项序号集合", "items": {"type": "integer"}},
            "explain": {"type": "string", "title": "解析", "format": "textarea"},
            "partial_credit": {"type": "boolean", "title": "启用部分分", "default": True},
        },
    }

    async def evaluate(self, answer: Any, ctx: EvalContext) -> Verdict:
        p = ctx.item.get("payload") or {}
        expected = set(int(x) for x in (p.get("answers") or []))
        got = set(int(x) for x in (answer or []))
        if not expected:
            return Verdict(correct=False, score=0, feedback="题目未配置答案")
        if got == expected:
            return Verdict(correct=True, score=100, feedback="全部选对", detail={"expected": sorted(expected)})
        if not p.get("partial_credit", True):
            return Verdict(correct=False, score=0, feedback="选择有误", detail={"expected": sorted(expected)})
        hit = len(got & expected)
        miss = len(expected - got)
        wrong = len(got - expected)
        ratio = max(0.0, (hit - wrong) / len(expected))
        return Verdict(
            correct=False,
            score=int(round(ratio * 100)),
            feedback=f"漏选 {miss} 项，错选 {wrong} 项",
            detail={"expected": sorted(expected), "got": sorted(got)},
        )


@register
class Judge(QuestionType):
    id = "judge"
    label = "判断题"
    icon = "⚖️"
    category = TypeCategory.OBJECTIVE
    description = "判断陈述是否正确"
    renderer = "judge"
    editor_schema = {
        "type": "object",
        "required": ["stem", "answer"],
        "properties": {
            "stem": {"type": "string", "title": "陈述", "format": "textarea"},
            "answer": {"type": "boolean", "title": "正确答案（对/错）"},
            "explain": {"type": "string", "title": "解析", "format": "textarea"},
        },
    }

    async def evaluate(self, answer: Any, ctx: EvalContext) -> Verdict:
        p = ctx.item.get("payload") or {}
        expected = bool(p.get("answer"))
        got = answer
        if isinstance(got, str):
            s = got.strip().lower()
            got = True if s in ("true", "1", "yes", "对", "正确") else (
                False if s in ("false", "0", "no", "错", "错误") else None)
        # None / 空串 / 无法识别 = 未作答，判错（旧实现 bool(None)=False 会误判答案 false 的题）
        ok = got is not None and bool(got) is expected
        return Verdict(correct=ok, score=100 if ok else 0, feedback="正确" if ok else "错误")


@register
class FillBlank(QuestionType):
    id = "fill_blank"
    label = "填空题"
    icon = "✏️"
    category = TypeCategory.OBJECTIVE
    description = "填写文本答案，支持多空、多答案、正则与部分分"
    renderer = "fill_blank"
    editor_schema = {
        "type": "object",
        "required": ["stem", "blanks"],
        "properties": {
            "stem": {"type": "string", "title": "题干（用 {{1}} {{2}} 标记空位）", "format": "textarea"},
            "blanks": {
                "type": "array", "title": "各空答案",
                "items": {
                    "type": "object",
                    "properties": {
                        "accept": {"type": "array", "title": "可接受答案", "items": {"type": "string"}},
                        "regex": {"type": "string", "title": "正则（可选，优先于 accept）"},
                        "case_sensitive": {"type": "boolean", "title": "区分大小写", "default": False},
                    },
                },
            },
            "explain": {"type": "string", "title": "解析", "format": "textarea"},
        },
    }

    def _match_one(self, spec: Dict[str, Any], got: Any) -> bool:
        raw = "" if got is None else str(got)
        case = bool(spec.get("case_sensitive"))
        rx = spec.get("regex")
        if rx:
            flags = 0 if case else re.IGNORECASE
            try:
                return re.fullmatch(rx, raw.strip(), flags) is not None
            except re.error:
                return False
        g = normalize_text(raw, case=case)
        for acc in spec.get("accept") or []:
            if normalize_text(acc, case=case) == g:
                return True
        return False

    async def evaluate(self, answer: Any, ctx: EvalContext) -> Verdict:
        p = ctx.item.get("payload") or {}
        blanks = p.get("blanks") or []
        if not blanks:
            return Verdict(correct=False, score=0, feedback="题目未配置答案")
        given = answer if isinstance(answer, list) else [answer]
        hits = []
        for i, spec in enumerate(blanks):
            hits.append(self._match_one(spec, given[i] if i < len(given) else None))
        n_ok = sum(1 for h in hits if h)
        score = int(round(n_ok / len(blanks) * 100))
        return Verdict(
            correct=n_ok == len(blanks),
            score=score,
            feedback=f"答对 {n_ok}/{len(blanks)} 空",
            breakdown={f"blank{i+1}": (100 if h else 0) for i, h in enumerate(hits)},
            detail={"hits": hits},
        )


# ==========================================================================
# 实验题（需要运行时）
# ==========================================================================

@register
class SqlExec(QuestionType):
    id = "sql_exec"
    label = "SQL 实验题"
    icon = "🗄️"
    category = TypeCategory.LAB
    description = "在沙箱数据库执行 SQL，并与期望结果集比对"
    renderer = "sql_exec"
    needs_runtime = True
    editor_schema = {
        "type": "object",
        "required": ["stem"],
        "properties": {
            "stem": {"type": "string", "title": "任务描述", "format": "textarea"},
            "background": {"type": "string", "title": "业务背景", "format": "textarea"},
            "scaffold": {"type": "string", "title": "初始代码脚手架", "format": "code", "language": "sql"},
            "expected_sql": {"type": "string", "title": "参考答案 SQL", "format": "code", "language": "sql"},
            "assert_mode": {
                "type": "string", "title": "判定方式",
                "enum": ["result_set", "sql_equivalent", "no_error", "schema_check"],
                "default": "result_set",
            },
            "expected_rows": {"type": "array", "title": "期望结果集（result_set 模式）", "items": {"type": "array"}},
            "expected_columns": {"type": "array", "title": "期望列名", "items": {"type": "string"}},
            "schema_assert": {"type": "object", "title": "结构断言（schema_check 模式）"},
            "env_id": {"type": "string", "title": "实验环境模板"},
        },
    }

    async def evaluate(self, answer: Any, ctx: EvalContext) -> Verdict:
        p = ctx.item.get("payload") or {}
        sql = answer.get("sql") if isinstance(answer, dict) else answer
        if not sql or not str(sql).strip():
            return Verdict(correct=False, score=0, feedback="未填写 SQL")

        mode = p.get("assert_mode", "result_set")

        # 无运行时：退化为参考答案表面比对（保证不崩，但能力受限）
        if ctx.runtime is None:
            exp = p.get("expected_sql")
            if not exp:
                return Verdict(correct=False, score=0, feedback="该题需要实验环境，当前环境不可用")
            ok = normalize_sql(sql) == normalize_sql(exp)
            return Verdict(correct=ok, score=100 if ok else 0,
                           feedback="与参考答案一致" if ok else "与参考答案不一致（未启用实验环境，仅做文本比对）")

        result = await ctx.runtime.execute(
            env_id=p.get("env_id"), code=str(sql), language="sql",
            user_id=ctx.user_id, read_only=(mode == "result_set"), pack=ctx.pack,
        )
        # 环境不可用 != 学生写错了，必须给出可区分的原因
        if result.get("env_unavailable"):
            return Verdict(correct=False, score=0,
                           feedback=result.get("error") or "实验环境不可用",
                           detail={"runtime": result})
        if not result.get("success"):
            return Verdict(correct=False, score=0, feedback=f"执行失败：{result.get('error') or result.get('message')}",
                           detail={"runtime": result})

        if mode == "no_error":
            return Verdict(correct=True, score=100, feedback="执行成功", detail={"runtime": result})

        if mode == "schema_check":
            spec = p.get("schema_assert") or {}
            return await self._check_schema(spec, result, ctx)

        # result_set：比对列与行（顺序无关）
        exp_rows = p.get("expected_rows")
        if exp_rows is None:
            exp_sql = p.get("expected_sql")
            if not exp_sql:
                return Verdict(correct=False, score=0, feedback="题目未配置期望结果集",
                               detail={"runtime": result})
            exp_res = await ctx.runtime.execute(env_id=p.get("env_id"), code=exp_sql,
                                                language="sql", user_id=ctx.user_id, read_only=True, pack=ctx.pack)
            if not exp_res.get("success"):
                return Verdict(correct=False, score=0, feedback="参考答案执行失败，请联系教师",
                               detail={"runtime": exp_res})
            exp_rows = exp_res.get("rows") or []
            exp_cols = exp_res.get("columns") or []
        else:
            exp_cols = p.get("expected_columns") or []

        got_rows = result.get("rows") or []
        got_cols = result.get("columns") or []

        def canon(rows):
            return sorted(tuple("" if c is None else str(c).strip() for c in r) for r in rows)

        rows_ok = canon(got_rows) == canon(exp_rows)
        cols_ok = (not exp_cols) or ([c.lower() for c in got_cols] == [c.lower() for c in exp_cols])
        ok = rows_ok and cols_ok
        # detail 里带上真实的执行结果：老师试答时能直接看到"跑出了什么"，
        # 学生答错时也能看到自己的列/行与期望的差异——这比一句"结果集不匹配"有用得多。
        if ok:
            return Verdict(correct=True, score=100, feedback="结果正确",
                           detail={"row_count": len(got_rows), "columns": got_cols,
                                   "rows": got_rows, "runtime": result})
        return Verdict(
            correct=False, score=0,
            feedback=("列名不匹配" if not cols_ok else "结果集不匹配"),
            detail={"expected_rows": len(exp_rows), "got_rows": len(got_rows),
                    "expected_columns": exp_cols, "got_columns": got_cols,
                    "columns": got_cols, "rows": got_rows, "runtime": result},
        )

    async def _check_schema(self, spec: Dict[str, Any], result: Dict[str, Any], ctx: EvalContext) -> Verdict:
        got_cols = [str(c).lower() for c in (result.get("columns") or [])]
        need = [str(c).lower() for c in (spec.get("columns") or [])]
        missing = [c for c in need if c not in got_cols]
        ok = not missing
        return Verdict(correct=ok, score=100 if ok else 0,
                       feedback="结构符合要求" if ok else f"缺少列：{', '.join(missing)}",
                       detail={"got_columns": got_cols, "required": need})


#: 判题结果标记。学生代码自己 print 的内容会排在它前面，取最后一次出现的位置即可。
_RESULT_MARKER = "@@DSH-RESULT@@"

#: 已实现函数式（LeetCode 风格）harness 的语言。新增语言在这里加生成器即可。
_HARNESS_LANGS = {"python"}

#: Python 判题 harness。思路：学生代码以 `exec` 方式装进独立命名空间执行，
#: 这样 `if __name__ == "__main__":` 的演示代码不会被触发；函数名由题目指定，
#: 参数从 stdin 读 JSON，返回值序列化后带标记写回 stdout。
_PY_HARNESS = '''
import io as __dsh_io
import json as __dsh_json
import sys as __dsh_sys

__dsh_ns = dict(__name__="__dsh_submission__")
exec(compile({src!r}, "<submission>", "exec"), __dsh_ns)

__dsh_fn = __dsh_ns.get({fn!r})
if not callable(__dsh_fn):
    __dsh_sys.stderr.write("未找到可调用的函数：{fn}")
    __dsh_sys.exit(2)

__dsh_raw = __dsh_sys.stdin.read()
__dsh_args = __dsh_json.loads(__dsh_raw) if __dsh_raw.strip() else []

__dsh_stdout = __dsh_sys.stdout
__dsh_sys.stdout = __dsh_io.StringIO()
try:
    __dsh_ret = __dsh_fn(*__dsh_args)
finally:
    __dsh_sys.stdout = __dsh_stdout

__dsh_stdout.write("\\n{marker}" + __dsh_json.dumps(__dsh_ret, ensure_ascii=False, default=str))
'''


def build_python_harness(function_name: str, source: str) -> str:
    """生成"调用学生函数并打印返回值"的完整程序。"""
    return _PY_HARNESS.format(
        src=source, fn=function_name, marker=_RESULT_MARKER
    )


def _loads_or_raw(value: Any) -> Any:
    """期望值既可能是 JSON（`[1,2]`、`null`），也可能是裸文本。先按 JSON 解析。"""
    if not isinstance(value, str):
        return value
    text = value.strip()
    if not text:
        return ""
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return text


def _deep_equal(a: Any, b: Any) -> bool:
    """结构化比较。数字容忍 int/float 差异，列表看顺序，字典不看顺序。"""
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) <= 1e-9 * max(1.0, abs(float(a)), abs(float(b)))
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_deep_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return set(a.keys()) == set(b.keys()) and all(_deep_equal(a[k], b[k]) for k in a)
    return a == b


@register
class CodeRun(QuestionType):
    id = "code_run"
    label = "编程题"
    icon = "💻"
    category = TypeCategory.LAB
    description = "学生只实现函数，按测试用例比对返回值（LeetCode 风格）"
    renderer = "code_run"
    needs_runtime = True
    editor_schema = {
        "type": "object",
        "required": ["stem", "language", "testcases"],
        "properties": {
            "stem": {"type": "string", "title": "题目描述", "format": "textarea"},
            "background": {"type": "string", "title": "背景故事", "format": "textarea"},
            "language": {"type": "string", "title": "语言", "enum": ["python", "javascript", "java", "cpp", "c", "go", "sql"], "default": "python"},
            "judge_mode": {
                "type": "string", "title": "判题方式", "enum": ["return", "stdio"], "default": "return",
                "description": "return=学生只写函数（推荐，LeetCode 风格）；stdio=学生自己读写标准输入（旧模式）",
            },
            "function_name": {
                "type": "string", "title": "需实现的函数名",
                "description": "return 模式必填，例如 bubble_sort",
            },
            "scaffold": {"type": "string", "title": "初始代码", "format": "code"},
            "solution": {"type": "string", "title": "参考解法", "format": "code"},
            "testcases": {
                "type": "array", "title": "测试用例", "minItems": 1,
                "items": {
                    "type": "object",
                    "properties": {
                        "input": {"type": "string", "title": "入参（JSON 数组）", "description": "按函数形参顺序，如 [[5,2,9]]"},
                        "expected": {"type": "string", "title": "期望返回值（JSON）", "description": "如 [2,5,9]，无返回值填 null"},
                        "stdin": {"type": "string", "title": "标准输入（stdio 模式）"},
                        "expected_stdout": {"type": "string", "title": "期望输出（stdio 模式）"},
                        "hidden": {"type": "boolean", "title": "隐藏用例", "default": False},
                        "weight": {"type": "number", "title": "权重", "default": 1},
                    },
                },
            },
            "time_limit_ms": {"type": "integer", "title": "时间限制(ms)", "default": 5000},
            "env_id": {"type": "string", "title": "运行环境模板"},
        },
    }

    def default_payload(self) -> Dict[str, Any]:
        return {
            "stem": "",
            "language": "python",
            "judge_mode": "return",
            "function_name": "",
            "scaffold": "",
            "solution": "",
            "testcases": [],
            "time_limit_ms": 5000,
        }

    # -- 模式判定 ---------------------------------------------------------

    @staticmethod
    def _judge_mode(payload: Dict[str, Any]) -> str:
        """显式声明优先；没声明时按字段推断，保证旧题目（stdio）不被误伤。"""
        mode = str(payload.get("judge_mode") or "").strip().lower()
        if mode in ("return", "stdio"):
            return mode
        return "return" if payload.get("function_name") else "stdio"

    # -- 出题校验 ---------------------------------------------------------

    async def validate_item(self, payload: Dict[str, Any]) -> List[str]:
        errs: List[str] = []
        cases = payload.get("testcases") or []
        if not isinstance(cases, list) or not cases:
            errs.append("编程题至少要有一个测试用例")
            return errs

        mode = self._judge_mode(payload)
        if mode == "return":
            fn = str(payload.get("function_name") or "").strip()
            if not fn:
                errs.append("return 模式必须指定 function_name（学生要实现的函数名）")
            elif not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", fn):
                errs.append(f"function_name 不是合法标识符：{fn!r}")
            for i, c in enumerate(cases, 1):
                if not isinstance(c, dict):
                    errs.append(f"第 {i} 个测试用例格式错误")
                    continue
                if "expected" not in c:
                    errs.append(f"第 {i} 个测试用例缺少 expected（期望返回值）")
                args = c.get("input", "[]")
                if isinstance(args, str):
                    try:
                        parsed = json.loads(args or "[]")
                    except ValueError:
                        errs.append(f"第 {i} 个测试用例的 input 不是合法 JSON：{args[:40]!r}")
                        continue
                    if not isinstance(parsed, list):
                        errs.append(f"第 {i} 个测试用例的 input 必须是 JSON 数组（按形参顺序）")
        else:
            for i, c in enumerate(cases, 1):
                if not isinstance(c, dict):
                    errs.append(f"第 {i} 个测试用例格式错误")
                    continue
                if "expected_stdout" not in c:
                    errs.append(f"第 {i} 个测试用例缺少 expected_stdout")
        return errs

    async def validate_for_generation(self, payload: Dict[str, Any]) -> List[str]:
        """AI 出题的硬约束：必须是函数式，且必须能自检。"""
        errs = await self.validate_item(payload)
        mode = self._judge_mode(payload)
        lang = str(payload.get("language") or "python").lower()

        if mode != "return":
            errs.append(
                "AI 生成的编程题必须是函数式判题（judge_mode=return）："
                "学生只实现函数并返回结果，不读标准输入、不打印输出"
            )
        if lang not in _HARNESS_LANGS:
            errs.append(
                f"语言 {lang!r} 暂不支持函数式判题（已支持：{', '.join(sorted(_HARNESS_LANGS))}）。"
                "请改用 python 出题"
            )
        if not str(payload.get("solution") or "").strip():
            errs.append("缺少参考解法 solution，无法自检（请老师用 solution 跑一遍全部用例）")

        src = str(payload.get("scaffold") or "") + "\n" + str(payload.get("solution") or "")
        if "__main__" in src:
            errs.append("scaffold/solution 不应包含 __main__ 演示块（判题时会被跳过，容易让学生困惑）")
        if re.search(r"\binput\s*\(", src) or "sys.stdin" in src:
            errs.append("函数式题目不应读写标准输入：请把入参改为函数参数")

        # 分别校验：scaffold 要给出函数骨架，solution 要是能跑的参考实现。
        # 合成一个字符串查会漏 —— scaffold 有 def 就遮住了 solution 里没写函数的情况。
        fn = str(payload.get("function_name") or "").strip()
        if fn:
            def_re = re.compile(rf"def\s+{re.escape(fn)}\s*\(")
            if not def_re.search(str(payload.get("scaffold") or "")):
                errs.append(f"scaffold 里没有 {fn} 的函数定义（学生看不到要写哪个函数）")
            if not def_re.search(str(payload.get("solution") or "")):
                errs.append(f"solution 里没有 {fn} 的函数定义，参考解法用不了")
        return errs

    # -- 判题 -------------------------------------------------------------

    async def evaluate(self, answer: Any, ctx: EvalContext) -> Verdict:
        p = ctx.item.get("payload") or {}
        code = answer.get("code") if isinstance(answer, dict) else answer
        if not code or not str(code).strip():
            return Verdict(correct=False, score=0, feedback="未提交代码")
        cases = p.get("testcases") or []
        if ctx.runtime is None:
            return Verdict(correct=False, score=0, feedback="该题需要代码运行环境，当前环境不可用")

        mode = self._judge_mode(p)
        if mode == "return":
            lang = str(p.get("language") or "python").lower()
            if lang not in _HARNESS_LANGS:
                return Verdict(
                    correct=False, score=0,
                    feedback=f"该语言（{lang}）暂不支持函数式判题，请联系老师改题",
                )
            fn = str(p.get("function_name") or "").strip()
            if not fn:
                return Verdict(correct=False, score=0, feedback="题目未配置 function_name，无法判题")
            return await self._judge_return(p, str(code), cases, ctx, fn)
        return await self._judge_stdio(p, str(code), cases, ctx)

    @staticmethod
    def _extract_result(r: Dict[str, Any]):
        """从 stdout 里取 harness 写回的返回值。返回 (值, 错误信息)。"""
        stdout = str(r.get("stdout") or "")
        idx = stdout.rfind(_RESULT_MARKER)
        if idx < 0:
            reason = str(r.get("error") or r.get("stderr") or "").strip()
            if not reason:
                reason = "代码没有返回结果（可能崩溃、超时，或没有定义目标函数）"
            # traceback 最后几行才有用
            tail = "\n".join(reason.splitlines()[-6:])[:600]
            return None, tail
        raw = stdout[idx + len(_RESULT_MARKER):].strip()
        try:
            return json.loads(raw), None
        except (ValueError, TypeError):
            return raw, None

    async def _judge_return(
        self,
        p: Dict[str, Any],
        code: str,
        cases: List[Dict[str, Any]],
        ctx: EvalContext,
        function_name: str,
    ) -> Verdict:
        program = build_python_harness(function_name, code)
        time_limit = int(p.get("time_limit_ms") or 5000)

        if not cases:
            r = await ctx.runtime.execute(
                env_id=p.get("env_id"), code=program, language="python",
                stdin="[]", user_id=ctx.user_id, time_limit_ms=time_limit, pack=ctx.pack,
                trusted=ctx.trusted,
            )
            if r.get("env_unavailable"):
                return Verdict(correct=False, score=0,
                               feedback=r.get("error") or "运行环境不可用", detail={"runtime": r})
            _, err = self._extract_result(r)
            ok = err is None and bool(r.get("success"))
            return Verdict(correct=ok, score=100 if ok else 0,
                           feedback="运行通过" if ok else f"运行失败：{err}",
                           detail={"runtime": r})

        total_w = sum(float(c.get("weight", 1)) for c in cases) or 1.0
        earned = 0.0
        details = []
        for i, c in enumerate(cases, 1):
            args = c.get("input", "[]")
            if isinstance(args, (list, dict)):
                stdin = json.dumps(args, ensure_ascii=False)
            else:
                stdin = str(args or "[]").strip() or "[]"

            r = await ctx.runtime.execute(
                env_id=p.get("env_id"), code=program, language="python",
                stdin=stdin, user_id=ctx.user_id, time_limit_ms=time_limit, pack=ctx.pack,
                trusted=ctx.trusted,
            )
            if r.get("env_unavailable"):
                return Verdict(correct=False, score=0,
                               feedback=r.get("error") or "运行环境不可用",
                               detail={"runtime": r})

            got, err = self._extract_result(r)
            expected = _loads_or_raw(c.get("expected"))
            ok = err is None and bool(r.get("success")) and _deep_equal(got, expected)
            if ok:
                earned += float(c.get("weight", 1))

            hidden = bool(c.get("hidden"))
            details.append({
                "case": i,
                "passed": ok,
                "hidden": hidden,
                "input": None if hidden else stdin,
                "got": None if hidden else got,
                "expected": None if hidden else expected,
                "error": None if ok else err,
            })

        score = int(round(earned / total_w * 100))
        n_pass = sum(1 for d in details if d["passed"])
        first_fail = next((d for d in details if not d["passed"]), None)
        # 隐藏用例的 input/got/expected 已被抹掉，用它拼提示会变成"期望 None，实际 None"，
        # 所以优先挑一个可见的失败用例来说明差异。
        visible_fail = next((d for d in details if not d["passed"] and not d["hidden"]), None)
        if score == 100:
            feedback = f"全部 {len(cases)} 个用例通过"
        elif first_fail and first_fail.get("error"):
            feedback = f"通过 {n_pass}/{len(cases)} 个用例；第 {first_fail['case']} 个运行出错：{first_fail['error']}"
        else:
            feedback = f"通过 {n_pass}/{len(cases)} 个用例"
            if visible_fail:
                feedback += (
                    f"；第 {visible_fail['case']} 个期望 {visible_fail['expected']!r}，"
                    f"实际 {visible_fail['got']!r}"
                )
            elif first_fail:
                feedback += f"；第 {first_fail['case']} 个（隐藏用例）未通过"

        return Verdict(
            correct=score == 100,
            score=score,
            feedback=feedback,
            breakdown={f"case{d['case']}": (100 if d["passed"] else 0) for d in details},
            detail={"mode": "return", "function": function_name, "cases": details},
        )

    async def _judge_stdio(
        self,
        p: Dict[str, Any],
        code: str,
        cases: List[Dict[str, Any]],
        ctx: EvalContext,
    ) -> Verdict:
        """旧模式：学生自己读写标准输入，比对整段输出。保留以兼容存量题目。"""
        if not cases:
            r = await ctx.runtime.execute(env_id=p.get("env_id"), code=code,
                                          language=p.get("language", "python"), user_id=ctx.user_id,
                                          pack=ctx.pack, trusted=ctx.trusted)
            if r.get("env_unavailable"):
                return Verdict(correct=False, score=0,
                               feedback=r.get("error") or "运行环境不可用", detail={"runtime": r})
            ok = bool(r.get("success"))
            return Verdict(correct=ok, score=100 if ok else 0,
                           feedback="运行通过" if ok else f"运行失败：{r.get('error')}",
                           detail={"runtime": r})

        total_w = sum(float(c.get("weight", 1)) for c in cases) or 1.0
        earned = 0.0
        details = []
        for i, c in enumerate(cases):
            r = await ctx.runtime.execute(
                env_id=p.get("env_id"), code=code, language=p.get("language", "python"),
                stdin=c.get("stdin", ""), user_id=ctx.user_id,
                time_limit_ms=p.get("time_limit_ms", 5000),
                pack=ctx.pack, trusted=ctx.trusted,
            )
            if r.get("env_unavailable"):
                return Verdict(correct=False, score=0,
                               feedback=r.get("error") or "运行环境不可用",
                               detail={"runtime": r})
            got = (r.get("stdout") or "").strip()
            exp = (c.get("expected_stdout") or "").strip()
            ok = bool(r.get("success")) and normalize_text(got) == normalize_text(exp)
            if ok:
                earned += float(c.get("weight", 1))
            details.append({
                "case": i + 1, "passed": ok, "hidden": c.get("hidden", False),
                "got": None if c.get("hidden") else got,
                "expected": None if c.get("hidden") else exp,
                "error": r.get("error"),
            })
        score = int(round(earned / total_w * 100))
        n_pass = sum(1 for d in details if d["passed"])
        return Verdict(correct=score == 100, score=score,
                       feedback=f"通过 {n_pass}/{len(cases)} 个测试用例",
                       breakdown={f"case{i+1}": (100 if d["passed"] else 0) for i, d in enumerate(details)},
                       detail={"mode": "stdio", "cases": details})


# ==========================================================================
# 主观题（LLM rubric）
# ==========================================================================

@register
class ShortAnswer(QuestionType):
    id = "short_answer"
    label = "简答/论述题"
    icon = "📝"
    category = TypeCategory.SUBJECTIVE
    description = "开放作答，由 LLM 按评分点 rubric 判分"
    renderer = "short_answer"
    editor_schema = {
        "type": "object",
        "required": ["stem", "rubric"],
        "properties": {
            "stem": {"type": "string", "title": "题目", "format": "textarea"},
            "background": {"type": "string", "title": "背景材料", "format": "textarea"},
            "reference": {"type": "string", "title": "参考答案", "format": "textarea"},
            "rubric": {
                "type": "array", "title": "评分点",
                "items": {
                    "type": "object",
                    "required": ["point", "score"],
                    "properties": {
                        "point": {"type": "string", "title": "评分点描述"},
                        "score": {"type": "number", "title": "分值"},
                    },
                },
            },
            "min_words": {"type": "integer", "title": "最少字数", "default": 0},
            "keywords": {"type": "array", "title": "必备关键词（缺失扣分）", "items": {"type": "string"}},
        },
    }

    async def evaluate(self, answer: Any, ctx: EvalContext) -> Verdict:
        p = ctx.item.get("payload") or {}
        text = answer.get("text") if isinstance(answer, dict) else answer
        text = "" if text is None else str(text).strip()
        min_words = int(p.get("min_words") or 0)
        if not text:
            return Verdict(correct=False, score=0, feedback="未作答")
        if min_words and len(text) < min_words:
            return Verdict(correct=False, score=0, feedback=f"字数不足（至少 {min_words} 字）")

        rubric = p.get("rubric") or []
        if ctx.llm is None or not rubric:
            # 无 LLM：退化为关键词覆盖度
            kws = p.get("keywords") or []
            if not kws:
                return Verdict(correct=False, score=0,
                               feedback="该题需要智能体批改，当前批改服务不可用")
            hit = [k for k in kws if k in text]
            score = int(round(len(hit) / len(kws) * 100))
            return Verdict(correct=score >= 60, score=score,
                           feedback=f"命中关键词 {len(hit)}/{len(kws)}",
                           detail={"hit": hit, "miss": [k for k in kws if k not in hit]})

        verdict = await ctx.llm.grade_rubric(
            stem=p.get("stem", ""), reference=p.get("reference", ""),
            rubric=rubric, answer=text, keywords=p.get("keywords") or [],
        )
        total = sum(float(r.get("score", 0)) for r in rubric) or 1.0
        # 模型偶尔只返回 points 而漏 total_score：回退为各评分点得分之和，避免判 0。
        if verdict.get("total_score") is not None:
            got = float(verdict.get("total_score") or 0)
        else:
            got = sum(float(pt.get("score", 0)) for pt in (verdict.get("points") or []))
        score = max(0, min(100, int(round(got / total * 100))))
        return Verdict(
            correct=score >= int(p.get("pass_score", 60)),
            score=score,
            feedback=verdict.get("feedback", ""),
            breakdown={str(i + 1): v.get("score", 0) for i, v in enumerate(verdict.get("points", []))},
            detail={"points": verdict.get("points", [])},
        )


# ==========================================================================
# 交互题（现有 fix-opt / LineMatch 的通用化）
# ==========================================================================

@register
class FixBug(QuestionType):
    id = "fix_bug"
    label = "错误修复题"
    icon = "🔧"
    category = TypeCategory.INTERACTIVE
    description = "代码/方案中有若干处错误，为每处选择正确的修复方式"
    renderer = "fix_bug"
    editor_schema = {
        "type": "object",
        "required": ["stem", "bugs"],
        "properties": {
            "stem": {"type": "string", "title": "题目说明", "format": "textarea"},
            "code": {"type": "string", "title": "待修复的代码/方案", "format": "code"},
            "bugs": {
                "type": "array", "title": "错误点",
                "items": {
                    "type": "object",
                    "required": ["id", "desc", "options", "answer"],
                    "properties": {
                        "id": {"type": "string", "title": "编号"},
                        "desc": {"type": "string", "title": "错误描述"},
                        "line": {"type": "integer", "title": "行号（可选）"},
                        "options": {"type": "array", "title": "修复选项", "items": {"type": "string"}},
                        "answer": {"type": "integer", "title": "正确选项序号"},
                    },
                },
            },
            "explain": {"type": "string", "title": "整体解析", "format": "textarea"},
        },
    }

    async def evaluate(self, answer: Any, ctx: EvalContext) -> Verdict:
        p = ctx.item.get("payload") or {}
        bugs = p.get("bugs") or []
        if not bugs:
            return Verdict(correct=False, score=0, feedback="题目未配置错误点")
        picks = answer.get("picks") if isinstance(answer, dict) else answer
        picks = picks or []
        hits = []
        for i, b in enumerate(bugs):
            got = picks[i] if i < len(picks) else None
            hits.append(got is not None and int(got) == int(b.get("answer")))
        n_ok = sum(1 for h in hits if h)
        score = int(round(n_ok / len(bugs) * 100))
        return Verdict(
            correct=n_ok == len(bugs), score=score,
            feedback=f"修复正确 {n_ok}/{len(bugs)} 处",
            breakdown={b.get("id", str(i)): (100 if h else 0) for i, (b, h) in enumerate(zip(bugs, hits))},
        )


@register
class LineMatch(QuestionType):
    id = "line_match"
    label = "连线题"
    icon = "🔗"
    category = TypeCategory.INTERACTIVE
    description = "将左栏与右栏配对"
    renderer = "line_match"
    editor_schema = {
        "type": "object",
        "required": ["stem", "pairs"],
        "properties": {
            "stem": {"type": "string", "title": "题目说明", "format": "textarea"},
            "pairs": {
                "type": "array", "title": "正确配对",
                "items": {
                    "type": "object",
                    "required": ["left", "right"],
                    "properties": {
                        "left": {"type": "string", "title": "左项"},
                        "right": {"type": "string", "title": "右项"},
                    },
                },
            },
        },
    }

    async def evaluate(self, answer: Any, ctx: EvalContext) -> Verdict:
        p = ctx.item.get("payload") or {}
        pairs = p.get("pairs") or []
        if not pairs:
            return Verdict(correct=False, score=0, feedback="题目未配置配对")
        mapping = answer.get("mapping") if isinstance(answer, dict) else answer
        mapping = mapping or {}
        hits = []
        for i, pr in enumerate(pairs):
            left = pr.get("left")
            got = mapping.get(str(i), mapping.get(left))
            # 空作答不给分：避免误配的 empty right 让 ""=="" 白拿分。
            hits.append(bool(normalize_text(got)) and normalize_text(got) == normalize_text(pr.get("right")))
        n_ok = sum(1 for h in hits if h)
        score = int(round(n_ok / len(pairs) * 100))
        return Verdict(correct=n_ok == len(pairs), score=score, feedback=f"配对正确 {n_ok}/{len(pairs)}")


@register
class Ordering(QuestionType):
    id = "order"
    label = "排序题"
    icon = "🔢"
    category = TypeCategory.INTERACTIVE
    description = "将条目排成正确顺序（如执行步骤、流程）"
    renderer = "order"
    editor_schema = {
        "type": "object",
        "required": ["stem", "items"],
        "properties": {
            "stem": {"type": "string", "title": "题目说明", "format": "textarea"},
            "items": {"type": "array", "title": "按正确顺序排列的条目", "items": {"type": "string"}},
        },
    }

    async def evaluate(self, answer: Any, ctx: EvalContext) -> Verdict:
        p = ctx.item.get("payload") or {}
        expected = p.get("items") or []
        if not expected:
            return Verdict(correct=False, score=0, feedback="题目未配置排序项")
        got = answer.get("order") if isinstance(answer, dict) else answer
        got = got or []
        if len(got) != len(expected):
            return Verdict(correct=False, score=0, feedback="排序不完整")
        ok = all(normalize_text(a) == normalize_text(b) for a, b in zip(got, expected))
        if ok:
            return Verdict(correct=True, score=100, feedback="顺序正确")
        # 相邻对部分分
        pos_ok = sum(1 for a, b in zip(got, expected) if normalize_text(a) == normalize_text(b))
        return Verdict(correct=False, score=int(round(pos_ok / len(expected) * 100)),
                       feedback=f"位置正确 {pos_ok}/{len(expected)}")


# ==========================================================================
# 结构题
# ==========================================================================

@register
class TableDesign(QuestionType):
    id = "table_design"
    label = "表结构设计题"
    icon = "🧱"
    category = TypeCategory.STRUCTURE
    description = "拖拽/填写设计数据表结构，断言列名、类型、约束"
    renderer = "table_design"
    editor_schema = {
        "type": "object",
        "required": ["stem", "expected_columns"],
        "properties": {
            "stem": {"type": "string", "title": "设计需求", "format": "textarea"},
            "background": {"type": "string", "title": "业务背景", "format": "textarea"},
            "table_name": {"type": "string", "title": "表名"},
            "expected_columns": {
                "type": "array", "title": "期望列",
                "items": {
                    "type": "object",
                    "required": ["name", "type"],
                    "properties": {
                        "name": {"type": "string", "title": "列名"},
                        "type": {"type": "string", "title": "类型"},
                        "nullable": {"type": "boolean", "title": "可空", "default": True},
                        "pk": {"type": "boolean", "title": "主键", "default": False},
                        "default": {"type": "string", "title": "默认值"},
                        "check": {"type": "string", "title": "检查约束"},
                    },
                },
            },
            "strict_type": {"type": "boolean", "title": "严格匹配类型", "default": False},
        },
    }

    async def evaluate(self, answer: Any, ctx: EvalContext) -> Verdict:
        p = ctx.item.get("payload") or {}
        expected = p.get("expected_columns") or []
        cols = answer.get("columns") if isinstance(answer, dict) else answer
        cols = cols or []
        if not expected:
            return Verdict(correct=False, score=0, feedback="题目未配置期望结构")
        got = {normalize_text(c.get("name")): c for c in cols if c.get("name")}
        strict_type = bool(p.get("strict_type"))
        per_col = {}
        for ec in expected:
            key = normalize_text(ec.get("name"))
            gc = got.get(key)
            if not gc:
                per_col[ec["name"]] = 0
                continue
            ok = True
            if strict_type and normalize_text(gc.get("type")) != normalize_text(ec.get("type")):
                ok = False
            if bool(gc.get("pk", False)) != bool(ec.get("pk", False)):
                ok = False
            if ec.get("nullable") is False and gc.get("nullable") is not False:
                ok = False
            per_col[ec["name"]] = 100 if ok else 50
        score = int(round(sum(per_col.values()) / len(expected))) if expected else 0
        # 用逐列全对判定，而非 round 后的分数：300 列错 1 列得 99.83 会进位成 100。
        all_correct = bool(expected) and all(v == 100 for v in per_col.values())
        missing = [k for k, v in per_col.items() if v == 0]
        return Verdict(
            correct=all_correct, score=score,
            feedback="结构完全正确" if all_correct else (f"缺少列：{', '.join(missing)}" if missing else "部分列定义不正确"),
            breakdown=per_col,
        )


@register
class SqlGuide(QuestionType):
    """现有系统的核心题型：带业务背景的 SQL 填空脚手架（guide[] + answer[]）。"""

    id = "sql_guide"
    label = "引导式 SQL 补全"
    icon = "🧩"
    category = TypeCategory.OBJECTIVE
    description = "给出业务背景与部分代码，学生补全缺失片段"
    renderer = "sql_guide"
    editor_schema = {
        "type": "object",
        "required": ["task_title", "guide", "answers"],
        "properties": {
            "task_title": {"type": "string", "title": "阶段标题"},
            "guide": {
                "type": "array", "title": "脚手架（每行一条，含业务背景与'请补充'提示）",
                "items": {"type": "string", "format": "textarea"},
            },
            "answers": {
                "type": "array", "title": "可接受答案（按行，多条=多行脚本）",
                "items": {"type": "string", "format": "textarea"},
            },
            "match_mode": {
                "type": "string", "title": "比对方式",
                "enum": ["normalized", "exact", "keywords", "contains"],
                "default": "normalized",
            },
            "required_keywords": {"type": "array", "title": "必须包含的关键字", "items": {"type": "string"}},
            "forbidden_keywords": {"type": "array", "title": "禁止出现的关键字", "items": {"type": "string"}},
        },
    }

    async def evaluate(self, answer: Any, ctx: EvalContext) -> Verdict:
        p = ctx.item.get("payload") or {}
        code = answer.get("sql") if isinstance(answer, dict) else answer
        code = "" if code is None else str(code)
        if not code.strip():
            return Verdict(correct=False, score=0, feedback="未作答")

        tokens = set(sql_tokens(code))
        body_nc = normalize_sql(code)
        # 词边界匹配，避免禁 "or" 误杀 "orders"；并在剥注释后的正文上匹配短语。
        forbidden = [
            k for k in (p.get("forbidden_keywords") or [])
            if normalize_text(k) and (
                normalize_text(k) in tokens
                or re.search(r"(?<![a-z0-9_])" + re.escape(normalize_text(k)) + r"(?![a-z0-9_])", body_nc)
            )
        ]
        if forbidden:
            return Verdict(correct=False, score=0, feedback=f"出现了不允许的用法：{', '.join(forbidden)}")

        mode = p.get("match_mode", "normalized")
        answers = p.get("answers") or []
        if not answers:
            return Verdict(correct=False, score=0, feedback="题目未配置答案")

        if mode == "exact":
            ok = any(code.strip() == a.strip() for a in answers)
        elif mode == "contains":
            ok = any(normalize_text(a) in normalize_text(code) for a in answers)
        elif mode == "keywords":
            need = [normalize_text(k) for k in (p.get("required_keywords") or [])]
            if not need:
                need = [normalize_text(k) for k in sql_tokens(answers[0])]
            hit = [k for k in need if k in normalize_text(code)]
            score = int(round(len(hit) / len(need) * 100)) if need else 0
            return Verdict(correct=score == 100, score=score,
                           feedback=f"关键字命中 {len(hit)}/{len(need)}",
                           detail={"missing": [k for k in need if k not in hit]})
        else:  # normalized
            got_norm = normalize_sql(code)
            ok = any(got_norm == normalize_sql(a) for a in answers)
            if not ok:
                # 容错：脚手架本身可能已含真实 SQL（如把 SET 部分先给出），
                # 此时学生提交会包含脚手架语句 + 自己的补充。
                # 按**整条语句**匹配（而非子串包含）：否则参考 "SELECT 1" 会被
                # "SELECT 100" 误判为包含。
                got_stmts = sql_statements(code)
                ok = any(
                    (na := normalize_sql(a)) and na in got_stmts
                    for a in answers
                )

        if not ok:
            # 给出更细的反馈：关键字覆盖度
            ref = set(sql_tokens(answers[0]))
            got = set(sql_tokens(code))
            miss = sorted(ref - got)
            extra = sorted(got - ref)
            fb = "与参考答案不一致"
            if miss:
                fb += f"；缺少：{', '.join(miss[:6])}"
            if extra:
                fb += f"；多余：{', '.join(extra[:6])}"
            return Verdict(correct=False, score=0, feedback=fb,
                           detail={"missing_keywords": miss, "extra_keywords": extra})
        return Verdict(correct=True, score=100, feedback="答案正确")
