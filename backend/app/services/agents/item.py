"""出题智能体。

老师给定「知识点 + 题型 + 数量 + 难度」，智能体产出符合该题型
`editor_schema` 的完整题目。生成后**必须经老师审核**才写入学科包。

关键设计：把题型的 `editor_schema` 一起喂给模型，让模型按该题型的
真实字段结构作答，因此新增题型无需改本文件。
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from app.services.llm import LLMClient, LLMUnavailable, get_llm
from app.services.question_types import registry

logger = logging.getLogger(__name__)

SYSTEM = """你是一位经验丰富的命题老师，擅长设计能真正区分学生能力水平的题目。

命题原则：
1. 题目必须紧扣给定的知识点，不要超纲，也不要考纯记忆。
2. 干扰项（错误选项）必须是**学生真实会犯的错误**（常见误解、易混淆概念），
   而不是明显荒谬的选项。禁止出现"以上都对""以上都不对"这类偷懒选项。
3. 题干要情境化：尽可能给出具体场景/数据/代码，而不是干巴巴地问定义。
4. 必须提供解析（explain），说明为什么正确项对、干扰项错在哪。
5. 严格按给定的 JSON Schema 字段输出，字段名一个都不能错。

只输出 JSON，不要任何解释文字。"""


#: 编程题的硬约束。放在提示词里是"告诉模型怎么做"，真正的兜底是
#: CodeRun.validate_for_generation() —— 模型经常漏字段或退回到自己熟悉的
#: stdin/stdout 写法，提示词约束不住，必须由服务端拒收。
PROGRAMMING_RULES = """
【编程题硬性要求 —— 不符合会被服务端直接拒绝，请务必遵守】
1. 采用 LeetCode 式「函数式作答」：学生**只实现一个函数**，不读标准输入、不打印输出。
2. payload.judge_mode 必须是 "return"。
3. payload.function_name 必须填写：学生要实现的函数名（如 bubble_sort）。
4. 测试用例用 input / expected 两个字段，**不要用 stdin / expected_stdout**：
   - input：按函数形参顺序的 JSON 数组。函数是 bubble_sort(arr) 时写 [[5, 2, 9]]；
     两个参数 add(a, b) 时写 [3, 4]。
   - expected：函数返回值的 JSON，如 [2, 5, 9]；函数无返回值写 null。
5. 必须给出 solution（参考解法），其中必须包含 function_name 对应的 def。
6. scaffold 只放函数骨架和 docstring：
   禁止写 input()、禁止写 sys.stdin、禁止写 if __name__ == "__main__":、禁止放示例调用。
7. 至少 3 个用例：1 个示例（hidden=false）+ 2 个隐藏（hidden=true），覆盖空输入、
   单元素、重复值、负数等边界。
8. 只能用标准库；禁止读写文件、网络、多线程、随机数（随机会导致判题不稳定）。
"""


class ItemAgent:
    name = "item-agent"

    def __init__(self, llm: Optional[LLMClient] = None):
        self.llm = llm or get_llm()

    async def generate(
        self,
        *,
        course_name: str,
        knowledge_point: str,
        knowledge_desc: str = "",
        type_id: str = "choice",
        count: int = 3,
        difficulty: int = 3,
        background: str = "",
        existing_stems: Optional[List[str]] = None,
        extra_hint: str = "",
    ) -> List[Dict[str, Any]]:
        qt = registry.get(type_id)
        if qt is None:
            raise ValueError(f"未注册的题型：{type_id}")

        schema_txt = json.dumps(qt.editor_schema, ensure_ascii=False, indent=2)
        avoid = ""
        if existing_stems:
            avoid = "\n【已有题目，请勿重复或近似】\n" + "\n".join(
                f"- {s}" for s in existing_stems[:10]
            )
        # 编程题额外加约束：只有 code_run 需要函数式作答，sql_exec 等不适用
        rules = PROGRAMMING_RULES if type_id == "code_run" else ""

        user = f"""【课程】{course_name}
【知识点】{knowledge_point}
【知识点说明】{knowledge_desc or '（无）'}
【场景/背景】{background or '（无，请自行设定贴近实际的场景）'}
【题型】{qt.label}（type = "{type_id}"）
【题目数量】{count}
【难度】{difficulty}/5（1=基础识记，3=理解应用，5=综合分析）
{extra_hint}{avoid}{rules}

该题型的 payload 必须严格符合以下 JSON Schema：
{schema_txt}

请出 {count} 道题。

输出 JSON：
{{
  "items": [
    {{
      "title": "题目简短标题",
      "payload": {{ ...严格符合上面的 editor_schema... }}
    }}
  ]
}}"""

        data = await self.llm.chat_json(
            [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}],
            temperature=0.7,
            max_tokens=6000,
        )
        raw = (data or {}).get("items") if isinstance(data, dict) else data
        if not isinstance(raw, list):
            raise LLMUnavailable("出题未返回有效 items")

        out: List[Dict[str, Any]] = []
        for i, it in enumerate(raw):
            if not isinstance(it, dict):
                continue
            payload = it.get("payload")
            if not isinstance(payload, dict):
                continue
            out.append(
                {
                    "title": (it.get("title") or f"{knowledge_point} 练习 {i + 1}")[:80],
                    "type": type_id,
                    "payload": payload,
                }
            )
        return out

    async def generate_and_validate(self, **kwargs) -> Dict[str, Any]:
        """出题 + 服务端校验，把不合格的题目挑出来。

        注意这里用的是 `validate_for_generation` 而不是 `validate_item`：
        后者是"手工出题也会走"的最低标准，前者额外要求 AI 产物符合
        更严格的格式（例如编程题必须是函数式判题）。
        """
        items = await self.generate(**kwargs)
        good, bad = [], []
        for it in items:
            problems = await registry.validate_generation(it["type"], it["payload"])
            if problems:
                bad.append({"title": it.get("title"), "problems": problems, "payload": it["payload"]})
            else:
                good.append(it)
        return {"items": good, "rejected": bad, "generated": len(items), "accepted": len(good)}
