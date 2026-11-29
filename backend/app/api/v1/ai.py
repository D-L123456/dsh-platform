from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Security
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text
from typing import List, AsyncGenerator, Dict, Any
from app.core.access import can_read_content
from app.core.database import get_db
from app.models.base import User
from app.models.learning import TaskCompletion
from app.services import kb as kb_service
from app.services.packs import PackError, PackNotFound, get_store
from app.schemas.ai import ChatRequest, ChatMessage
from app.tools.agent_tools import TOOLS_SCHEMA, execute_tool, search_web
from app.core.config import settings
from app.core.security import get_current_user_id, decode_token
from app.services.llm import LLMUnavailable, get_llm
from pydantic import BaseModel
import asyncio
import json
import logging

logger = logging.getLogger("ai")


router = APIRouter()
security = HTTPBearer(auto_error=False)


async def get_optional_user_id(
    credentials: HTTPAuthorizationCredentials = Security(security),
) -> int:
    """未登录 / token 无效时返回 0（游客）。

    注意：这里曾 `return 1`，等于把匿名访客当成 1 号用户 —— 1 号通常是最早创建的
    管理员/教师账号，匿名请求因此会以该用户身份带入学习上下文。0 是"无身份"的
    约定值，下游 get_course_learning_context 查不到用户时会自然降级为空上下文。
    """
    if credentials and credentials.credentials:
        try:
            user_id, _ = decode_token(credentials.credentials)
            return user_id
        except HTTPException:
            pass
    return 0


#: 模型层不可用时的兜底文案。前端与接口靠它判断"这不是回答，是降级"，
#: 不能把它当普通正文渲染 —— 否则学生看到一段"抱歉…"还配着教材页码，
#: 会以为 AI 真的答了、只是答非所问。
LLM_DOWN_TEXT = "抱歉，AI服务暂时不可用，请稍后再试。"


async def _stream_llm(formatted: List[Dict[str, Any]]) -> AsyncGenerator[str, None]:
    """AI 助学的模型层：统一走 LLMClient。

    之前这里自己直连 settings.LLM_API_URL，qwen3-32b 下线后整条 AI 助学
    都在报「AI服务暂时不可用」，却享受不到公共客户端里的网关兜底；
    reasoning_content 的过滤也交给客户端统一处理。
    """
    try:
        async for chunk in get_llm().chat_stream(formatted, temperature=0.7, max_tokens=2048):
            yield chunk
    except LLMUnavailable as exc:
        logger.warning("AI 助学模型不可用：%s", exc)
        yield LLM_DOWN_TEXT


async def call_llm_stream(system_prompt: str, messages: List[ChatMessage]) -> AsyncGenerator[str, None]:
    formatted = [{"role": "system", "content": system_prompt}]
    for m in messages:
        formatted.append({"role": m.role, "content": m.content})
    async for chunk in _stream_llm(formatted):
        yield chunk


async def run_agent_loop(
    system_prompt: str,
    user_messages: List[ChatMessage],
    user_id: int,
    db: AsyncSession,
    max_tool_rounds: int = 5
) -> AsyncGenerator[str, None]:
    async for chunk in call_llm_stream(system_prompt, user_messages):
        yield chunk


# ---------------------------------------------------------------------------
# 学科无关的 AI 助学上下文
#
# 旧口径把 openGauss / bank_schema / "数据库闯关" 写死在系统提示里，换学科包之后
# AI 仍然按数据库回答（小学数学 1.1 点 AI助学，给的还是 SQL 那一套）。
# 这里改成按当前学科包重建：这门课是什么、有哪些关卡任务、当前任务的题目与知识点。
# ---------------------------------------------------------------------------


def build_subject_brief(pack) -> str:
    """把学科包概括成一段"这门课是什么"的说明。"""
    c = pack.course
    lines: List[str] = []
    if c.description:
        lines.append(f"课程简介：{c.description}")
    if getattr(c, "tags", None):
        lines.append("关键词：" + "、".join(c.tags))
    levels = getattr(pack, "levels", None) or []
    if levels:
        lines.append("关卡与任务：")
        for lv in levels:
            tasks = "；".join(f"{t.id} {t.name}" for t in (lv.tasks or []))
            goal = f"（{lv.goal}）" if lv.goal else ""
            lines.append(f"  L{lv.lv} {lv.title}{goal}：{tasks}")
    dims = getattr(pack, "ability_dims", None) or []
    if dims:
        lines.append("能力维度：" + "、".join(d.name for d in dims))
    cats = getattr(pack, "categories", None) or {}
    if cats:
        lines.append("5C 目标类别：" + "、".join(m.label for m in cats.values()))
    return "\n".join(lines) or "（学科包未提供更多说明）"


def build_subject_knowledge(pack, task_id: str) -> str:
    """当前任务挂在图谱上的知识点（含描述与学习目标）—— 这才是"学科知识"。"""
    kg = getattr(pack, "knowledge", None)
    if not kg or not task_id:
        return "（未指定任务）"
    by_id = {n.id: n for n in (kg.nodes or [])}
    ids = (kg.task_node_map or {}).get(task_id) or []
    lines: List[str] = []
    for nid in ids:
        n = by_id.get(nid)
        if not n:
            continue
        seg = f"- {n.name}"
        if n.description:
            seg += f"：{n.description}"
        if n.goal:
            seg += f"（学习目标：{n.goal}）"
        lines.append(seg)
    return "\n".join(lines) or "（这个任务暂未挂知识点）"


async def get_course_learning_context(user_id: int, course_id: str, pack, db: AsyncSession) -> str:
    """用户在这个学科包下的学习数据（task_completions 自带 course_id，天然按学科隔离）。"""
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    rows = (
        await db.execute(
            select(TaskCompletion.task_id, TaskCompletion.score).where(
                TaskCompletion.user_id == user_id, TaskCompletion.course_id == course_id
            )
        )
    ).all()
    done = {r[0]: r[1] for r in rows}
    all_tasks = [t for lv in (getattr(pack, "levels", None) or []) for t in (lv.tasks or [])]
    parts: List[str] = []
    if user:
        parts.append(f"姓名: {user.name}\n班级: {user.class_name or '未设置'}")
    parts.append(f"本学科任务数: {len(all_tasks)}，已完成: {len(done)}")
    done_lines = [f"  - {tid}（{score} 分）" for tid, score in list(done.items())[:15]]
    if done_lines:
        parts.append("已完成任务：\n" + "\n".join(done_lines))
    todo = [f"  - {t.id} {t.name}（未完成）" for t in all_tasks if t.id not in done]
    if todo:
        parts.append("未完成任务：\n" + "\n".join(todo[:15]))
    return "\n".join(parts)


SUBJECT_PROMPT_TEMPLATE = """你是「通用闯关学习智能体」的 AI 学习助手。学生当前所在学科：{course_name}（{direction}）。

## 当前时间
当前日期：{current_date}

## 这门学科
{course_brief}

## 你的职责
1. 只围绕**当前这门学科**回答。学生问什么学科，就用那个学科的概念、符号和方法讲解；**不要默认这是数据库/SQL 课**。
2. 学生卡在某个任务或题目时，给思路和关键步骤的提示，**不要直接给出最终答案**，引导他自己完成。
3. 解释概念时优先使用下面给出的【当前任务上下文】和【学科知识】，不要编造学科包里没有的内容。
4. 回答简洁、有针对性，使用中文，适当使用 emoji。

## 工具使用策略
当前后端环境暂不支持自动工具调用。请不要声称自己调用了 web_search、sql_execute、schema_inspect、explain_plan 等工具，也不要输出任何工具调用 JSON。

## 页面跳转规则
当需要引导用户前往某个功能页面时，在回复末尾插入如下 JSON 块（每行一个）：
{{ "action": "nav", "label": "按钮文字", "url": "路由路径" }}

可选路由：
- /play/{course_id} — 这门课的闯关页
- /capability/{course_id} — 能力图谱与 5C 达成度
- /courses — 选课中心

## 回答要求
- 使用中文，适当使用 emoji
- 技术问题优先参考【学科知识】与【当前任务上下文】
- 学习进度问题结合【用户学习数据】回答
- 若被问到最新动态/新闻，只能基于【网络搜索结果】作答，不要编造信息

【用户学习数据】
{user_context}

【当前任务上下文】
{task_context}

【学科知识】
{subject_knowledge}

【教材相关知识】
{textbook_context}

【网络搜索结果】
{web_context}"""


@router.post("/chat")
async def chat(
    req: ChatRequest,
    current_user_id: int = Depends(get_optional_user_id),
    db: AsyncSession = Depends(get_db),
):
    try:
        last_user_msg = ""
        for m in reversed(req.messages):
            if m.role == "user":
                last_user_msg = m.content
                break

        web_context = ""
        if "[网络搜索]" in last_user_msg:
            query = last_user_msg.replace("[网络搜索]", "").strip()
            web_raw = await search_web(query, db)
            try:
                web_data = json.loads(web_raw)
                web_context = f"搜索关键词：{web_data.get('query', query)}\n"
                for i, result in enumerate(web_data.get("results", []), 1):
                    web_context += f"{i}. {result.get('title', '')} - {result.get('url', '')}\n"
                web_context += f"\n提示：{web_data.get('hint', '')}"
            except Exception:
                web_context = web_raw

        # 带了 course_id 且学科包能加载 → 按这门课重建上下文；
        # 否则（老的 /challenge 页面、全局 AI 助手）保持原来的数据库口径。
        course_id = (req.course_id or "").strip()
        pack = None
        if course_id:
            try:
                pack = get_store().load(course_id)
            except (PackNotFound, PackError):
                pack = None

        # ---- 知识库检索：教材正文 + 能力图谱 + 章节结构 ----
        # 学生问什么就现场检索什么，命中的片段连同页码/章节一起喂给模型，
        # 回答里才能说出"在教材第 182 页"，而不是凭参数记忆泛泛而谈。
        kb_hits: List[Dict[str, Any]] = []
        # 教材正文比"关卡简介"敏感得多：没选这门课的人不该借 AI 把书读完。
        # 所以检索前先按课程可读权限过一道（匿名 = 不放行）。
        can_read = False
        if course_id and pack is not None and current_user_id:
            try:
                me = (
                    await db.execute(select(User).where(User.id == current_user_id))
                ).scalar_one_or_none()
                can_read = bool(me) and await can_read_content(me, course_id, db)
            except Exception as exc:  # noqa: BLE001
                logger.warning("知识库权限判定失败：%s", exc)

        if course_id and pack is not None and can_read:
            query = last_user_msg.replace("[网络搜索]", "").strip()
            # 首条提示的问题很笼统（"给我这一步的提示"），单靠它检索等于瞎猜；
            # 客户端带的上下文里有【任务】【知识点】，掺进去检索才打得准。
            ctx = (req.context or "").strip()
            if ctx:
                query = (query + "\n" + ctx[:300]).strip()
            if query:
                try:
                    kb_hits = await asyncio.to_thread(kb_service.search, course_id, pack, query, 6)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("知识库检索失败：%s", exc)

        current_date = datetime.now().strftime("%Y-%m-%d")
        if pack is not None:
            user_context = await get_course_learning_context(current_user_id, course_id, pack, db)
            system_prompt = SUBJECT_PROMPT_TEMPLATE.format(
                course_name=pack.course.name,
                direction=pack.course.direction or "未设置",
                current_date=current_date,
                course_brief=build_subject_brief(pack),
                course_id=course_id,
                user_context=user_context,
                task_context=(req.context or "").strip() or "（客户端未提供当前任务上下文）",
                subject_knowledge=build_subject_knowledge(pack, (req.task_id or "").strip()),
                textbook_context=kb_service.context_block(kb_hits),
                web_context=web_context or "未进行网络搜索。",
            )
            if kb_hits:
                system_prompt += kb_service.citation_rule(kb_hits)
        else:
            # 没带 course_id 的调用方（脚本/第三方）也走同一套**学科中立**提示词，
            # 只是没有学科包细节。旧分支是整套 openGauss / bank_schema 的写死说法。
            system_prompt = SUBJECT_PROMPT_TEMPLATE.format(
                course_name="通用闯关学习智能体",
                direction="未指定",
                current_date=current_date,
                course_brief="（客户端未提供学科包 id）",
                course_id="",
                user_context="（未提供学科包，无法给出该学生的学科学习数据）",
                task_context=(req.context or "").strip() or "（客户端未提供当前任务上下文）",
                subject_knowledge="（未提供学科包）",
                textbook_context="（未提供学科包）",
                web_context=web_context or "未进行网络搜索。",
            )

        if not req.stream:
            chunks = []
            async for chunk in run_agent_loop(system_prompt, req.messages, current_user_id, db):
                chunks.append(chunk)
            text = "".join(chunks)
            degraded = text.strip() == LLM_DOWN_TEXT
            return {
                "content": text,
                "sources": kb_hits,
                # 模型不可用 ≠ 回答为空：检索到的教材出处是真实可用的，
                # 前端据此把"降级"与"参考位置"分开呈现，别把道歉当答案。
                "degraded": degraded,
                "degraded_reason": "模型服务暂不可用" if degraded else "",
            }

        async def event_stream():
            yield f"data: {json.dumps({'status': 'connected', 'sources': kb_hits}, ensure_ascii=False)}\n\n"
            async for chunk in run_agent_loop(system_prompt, req.messages, current_user_id, db):
                if chunk.strip() == LLM_DOWN_TEXT:
                    # 不发正文：这不是回答。前端收到 degraded 后渲染"模型不可用 + 重试"，
                    # 但保留已经下发的 sources（它们是真检索到的）。
                    yield f"data: {json.dumps({'degraded': True, 'degraded_reason': '模型服务暂不可用'}, ensure_ascii=False)}\n\n"
                    continue
                yield f"data: {json.dumps({'content': chunk}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no"
            }
        )
    except Exception as e:
        logger.error(f"AI chat error: {type(e).__name__}: {e}")
        raise HTTPException(status_code=500, detail=f"AI服务处理失败: {type(e).__name__}")
