"""老师后台接口。

设计理念：**老师只负责教学内容**。
- 关卡/题目/5C 条目 → 老师用可视化表单编辑
- 能力维度拆分、任务权重、5C 门槛映射、出题 → 智能体生成后老师审核

所有写操作都走「加载 → 变更 → Pydantic 校验 → 落盘」，
因此老师不可能通过后台把学科包改成非法状态。
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any, AsyncGenerator, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from app.schemas.pack import (
    AbilityDim,
    CategoryMeta,
    CourseMeta,
    STANDARD_ENV_KINDS,
    KnowledgeResource,
    OutcomeItem,
    PackLevel,
    Provenance,
    QuestionItem,
    StageDef,
    SubjectPack,
)
from app.services.agents import AbilityAgent, ContentAgent, ItemAgent, OutcomeAgent
from app.services.llm import LLMUnavailable
from app.services.packs import PackError, PackNotFound, get_store
from app.services.question_types import registry

_bearer = HTTPBearer(auto_error=False)

#: 开发期可放开（.env 里设 ADMIN_OPEN=true），生产必须校验教师身份
import os  # noqa: E402

ADMIN_OPEN = os.getenv("ADMIN_OPEN", "false").lower() in ("1", "true", "yes")


async def require_teacher(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
) -> int:
    """要求教师角色。ADMIN_OPEN=true 时跳过（仅用于本地开发）。"""
    if ADMIN_OPEN:
        return 0
    if creds is None:
        raise HTTPException(status_code=401, detail="需要登录")
    from app.core.security import decode_token

    try:
        user_id, role = decode_token(creds.credentials)
    except Exception:
        raise HTTPException(status_code=401, detail="登录凭证无效或已过期")
    if role not in ("teacher", "admin"):
        raise HTTPException(status_code=403, detail="仅教师可访问教学管理后台")
    return user_id


# --------------------------------------------------------------------------
# 通用：加载 -> 变更 -> 校验 -> 保存
# --------------------------------------------------------------------------

def _load(course_id: str) -> SubjectPack:
    """加载学科包用于**编辑**。

    注意：这里必须深拷贝。PackStore.load() 会按 mtime 缓存 SubjectPack 实例，
    而本模块的写接口都是「就地改对象 → 重新校验 → 落盘」。如果直接改缓存实例，
    一旦校验失败（422），改动已经留在缓存里了 —— 下一个 GET 会读到未落盘的脏数据，
    后续无关请求也会被这份脏数据连累而失败。
    """
    try:
        pack = get_store().load(course_id)
    except PackNotFound:
        raise HTTPException(status_code=404, detail=f"学科包不存在：{course_id}")
    except PackError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return pack.model_copy(deep=True)


def _save(pack: SubjectPack, course_id: str) -> Dict[str, Any]:
    """重新校验后落盘；校验失败返回 422 与可读原因。"""
    try:
        # 用 Pydantic 重新校验一次（例如老师改了权重导致不归一化时会被自动修正）
        pack = SubjectPack.model_validate(pack.model_dump())
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"学科包校验失败：{exc}")
    try:
        get_store().save(pack)
    except PackError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    # 带上新的 rev，前端存下来用于下一次乐观锁校验
    return {"ok": True, "stats": pack.stats(), "rev": _rev(course_id)}


# --------------------------------------------------------------------------
# 并发保护：同一学科包的写操作串行 + 乐观锁
#
# 所有写接口都是「读整个学科包 → 改 → 写盘」，本身不是原子的：
#   - 两个老师同时保存 → 后写的整份覆盖先写的（丢改动）
#   - 老师 A 打开页面后老师 B 改了，A 再保存 → 把 B 的改动覆盖掉
# 前者用按课程维度的 asyncio.Lock 串行化，后者用 rev（学科包文件 mtime）做乐观锁。
# --------------------------------------------------------------------------

_locks: Dict[str, asyncio.Lock] = {}


def _lock_for(course_id: str) -> asyncio.Lock:
    lock = _locks.get(course_id)
    if lock is None:
        lock = asyncio.Lock()
        _locks[course_id] = lock
    return lock


def _rev(course_id: str) -> str:
    """学科包的版本号：直接用 YAML 文件的 mtime_ns（save 后必变）。"""
    try:
        return str(get_store().path_of(course_id).stat().st_mtime_ns)
    except Exception:  # noqa: BLE001
        return ""


async def guard_write(
    course_id: str,
    request: Request,
    rev: Optional[str] = Query(None, description="乐观锁版本号（GET pack 返回的 rev）"),
) -> AsyncGenerator[None, None]:
    """读请求直接放行；写请求先拿锁，再校验版本号，最后才执行端点。"""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        yield
        return
    async with _lock_for(course_id):
        if rev and rev != _rev(course_id):
            raise HTTPException(
                status_code=409,
                detail="学科包已被其他人修改过，请点「重新加载」后再保存（避免覆盖别人的改动）",
            )
        yield


router = APIRouter(dependencies=[Depends(guard_write)])


class ResourceIn(BaseModel):
    """知识点资源入参（与 KnowledgeResource 同构）"""

    type: str = "link"
    title: str = ""
    url: str = ""
    description: str = ""


# --------------------------------------------------------------------------
# 读取
# --------------------------------------------------------------------------

@router.get("/{course_id}/pack", summary="读取学科包（后台编辑用）")
async def get_pack(course_id: str, _: int = Depends(require_teacher)):
    pack = _load(course_id)
    return {
        "course": pack.course.model_dump(),
        "levels": [lv.model_dump() for lv in pack.levels],
        "ability_dims": [d.model_dump() for d in pack.ability_dims],
        "task_ability": pack.task_ability,
        "outcomes": [o.model_dump() for o in pack.outcomes],
        "categories": {k: v.model_dump() for k, v in pack.categories.items()},
        "knowledge": pack.knowledge.model_dump(),
        "stages": {tid: [s.model_dump() for s in sts] for tid, sts in pack.stages.items()},
        "env_templates": [e.model_dump() for e in pack.env_templates],
        "agents": pack.agents.model_dump(),
        "stats": pack.stats(),
        "rev": _rev(course_id),
    }


@router.get("/{course_id}/gradebook", summary="学情总览（班级/课程维度）")
async def gradebook(
    course_id: str,
    class_id: Optional[int] = Query(None),
    _: int = Depends(require_teacher),
):
    """按学科包聚合学生进度、能力分布与 5C 达成情况。

    需要数据库；若未配置则返回空结构而不是报错，便于先跑通前端。
    """
    from app.core.database import AsyncSessionLocal  # 延迟导入，避免无 DB 时报错

    pack = _load(course_id)
    try:
        from sqlalchemy import func, select

        from app.models.learning import TaskCompletion
        from app.models.base import User

        async with AsyncSessionLocal() as db:  # type: ignore[attr-defined]
            # class_id 原先收下就丢掉了：老师选"某个班"其实拿到的是全量数据。
            # 这里真的按班级成员过滤；班里有 0 个人时直接返回空，不要误显示别班。
            member_ids: Optional[List[int]] = None
            if class_id is not None:
                from app.models.base import ClassMember

                member_ids = [
                    int(r[0])
                    for r in (
                        await db.execute(
                            select(ClassMember.user_id).where(ClassMember.class_id == class_id)
                        )
                    ).all()
                ]
                if not member_ids:
                    return {
                        "available": True,
                        "course": pack.course.name,
                        "tasks_total": len(pack.all_tasks()),
                        "class_id": class_id,
                        "class_size": 0,
                        "students": [],
                    }

            stmt = select(
                TaskCompletion.user_id,
                func.avg(TaskCompletion.score).label("avg_score"),
                func.count(TaskCompletion.task_id).label("done"),
            ).where(TaskCompletion.course_id == course_id)
            if member_ids is not None:
                stmt = stmt.where(TaskCompletion.user_id.in_(member_ids))

            rows = (await db.execute(stmt.group_by(TaskCompletion.user_id))).all()
            users = {
                u.id: u.name
                for u in (await db.execute(select(User))).scalars().all()
            }
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "reason": f"数据库不可用：{exc}", "students": []}

    from app.services import learning as engine

    students = []
    for uid, avg_score, done in rows:
        students.append(
            {
                "user_id": uid,
                "name": users.get(uid, str(uid)),
                "avg_score": round(float(avg_score or 0), 1),
                "tasks_completed": int(done),
                "progress_percent": int(round(int(done) / max(1, len(pack.all_tasks())) * 100)),
            }
        )
    students.sort(key=lambda s: s["avg_score"], reverse=True)
    return {
        "available": True,
        "course": pack.course.name,
        "tasks_total": len(pack.all_tasks()),
        "class_id": class_id,
        "students": students,
    }


@router.get("/{course_id}/hard-items", summary="难点题排行（错得最多的题 → 变式题）")
async def hard_items(
    course_id: str,
    limit: int = Query(10, ge=1, le=50),
    min_attempts: int = Query(1, ge=1, le=100),
    _: int = Depends(require_teacher),
):
    """聚合"学生最后一次作答还是没做对"的题，供老师一键出同知识点的变式题。

    - `stage_submissions` 每个 (学生, 题) 只有一行（唯一约束），score 是**最后一次**判分；
      所以这里统计的是"**最后仍没做对**"，而不是"历史上错过一次" —— 老师要补的是**还没过关的坎**。
    - 排序：错的人数多的在前，其次平均分低的在前（同样多人错，分更低的更该补）。
    """
    from app.core.database import AsyncSessionLocal

    pack = _load(course_id)
    item_meta: Dict[str, Dict[str, Any]] = {}
    for tid, sts in pack.stages.items():
        for st in sts:
            for it in st.items:
                item_meta[it.id] = {
                    "task_id": tid,
                    "stage": st.stage,
                    "type": it.type,
                    "title": it.title,
                    "stem": str(
                        (it.payload or {}).get("stem")
                        or (it.payload or {}).get("question")
                        or (it.payload or {}).get("prompt")
                        or ""
                    )[:160],
                    "draft": bool(it.draft),
                }

    try:
        from sqlalchemy import case, func, select

        from app.models.learning import StageSubmission

        async with AsyncSessionLocal() as db:  # type: ignore[attr-defined]
            rows = (
                await db.execute(
                    select(
                        StageSubmission.item_id,
                        StageSubmission.item_type,
                        func.count(StageSubmission.id).label("attempts"),
                        func.sum(case((StageSubmission.is_correct.is_(False), 1), else_=0)).label("wrong"),
                        func.avg(StageSubmission.score).label("avg_score"),
                    )
                    .where(StageSubmission.course_id == course_id)
                    .group_by(StageSubmission.item_id, StageSubmission.item_type)
                )
            ).all()
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "reason": f"数据库不可用：{exc}", "items": []}

    # 知识点索引只建一次（原来在循环里按题重建，题目一多就是 O(题数 × 节点数)）
    by_id = {n.id: n for n in pack.knowledge.nodes}
    task_nodes = pack.knowledge.task_node_map or {}

    out: List[Dict[str, Any]] = []
    for item_id, item_type, attempts, wrong, avg_score in rows:
        meta = item_meta.get(item_id)
        if meta is None:
            continue  # 题库已改（题被删/改过 id）：跳过，别给老师一个点不开的"难点"
        attempts = int(attempts or 0)
        if attempts < min_attempts:
            continue
        nodes = task_nodes.get(meta["task_id"]) or []
        out.append(
            {
                "item_id": item_id,
                "type": item_type or meta["type"],
                "title": meta["title"],
                "stem": meta["stem"],
                "task_id": meta["task_id"],
                "stage": meta["stage"],
                "draft": meta["draft"],
                "attempts": attempts,
                "wrong": int(wrong or 0),
                "wrong_rate": round(int(wrong or 0) / max(1, attempts), 3),
                "avg_score": round(float(avg_score or 0), 1),
                "node_ids": nodes,
                "node_names": [by_id[i].name for i in nodes if i in by_id],
            }
        )

    out.sort(key=lambda r: (-r["wrong"], r["avg_score"]))
    return {
        "available": True,
        "course": pack.course.name,
        "total": len(out),
        "items": out[:limit],
    }


# --------------------------------------------------------------------------
# 编辑：课程 / 关卡 / 阶段 / 题目
# --------------------------------------------------------------------------

@router.put("/{course_id}/course", summary="修改课程信息")
async def update_course_meta(course_id: str, meta: CourseMeta = Body(...), _: int = Depends(require_teacher)):
    if meta.id != course_id:
        raise HTTPException(status_code=422, detail="不允许修改学科包标识 id")
    pack = _load(course_id)
    pack.course = meta
    return _save(pack, course_id)


@router.put("/{course_id}/levels", summary="整体替换关卡与任务")
async def update_levels(course_id: str, levels: List[PackLevel] = Body(...), _: int = Depends(require_teacher)):
    pack = _load(course_id)
    pack.levels = levels
    # 清理已被删除任务遗留的 stages / weights，避免校验失败
    valid = {t.id for lv in levels for t in lv.tasks}
    pack.stages = {k: v for k, v in pack.stages.items() if k in valid}
    pack.task_ability = {k: v for k, v in pack.task_ability.items() if k in valid}
    return _save(pack, course_id)


@router.put("/{course_id}/stages/{task_id}", summary="替换某任务的阶段（含题目）")
async def update_task_stages(
    course_id: str, task_id: str, stages: List[StageDef] = Body(...), _: int = Depends(require_teacher)
):
    pack = _load(course_id)
    if task_id not in {t.id for t in pack.all_tasks()}:
        raise HTTPException(status_code=404, detail=f"任务不存在：{task_id}")
    for st in stages:
        for it in st.items:
            if it.type not in registry.all():
                raise HTTPException(status_code=422, detail=f"未注册的题型：{it.type}（题目 {it.id}）")
            problems = await registry.validate_item(it.type, it.payload)
            if problems:
                raise HTTPException(
                    status_code=422,
                    detail=f"题目 {it.id}（{it.type}）不合法：{'；'.join(problems)}",
                )
    pack.stages[task_id] = sorted(stages, key=lambda s: s.stage)
    return _save(pack, course_id)


@router.post("/{course_id}/tasks/{task_id}/items", summary="向某任务的阶段追加题目")
async def add_item(
    course_id: str,
    task_id: str,
    stage: int = Query(...),
    item: QuestionItem = Body(...),
    _: int = Depends(require_teacher),
):
    pack = _load(course_id)
    stages = pack.stages.setdefault(task_id, [])
    target = next((s for s in stages if s.stage == stage), None)
    if target is None:
        target = StageDef(stage=stage, title=f"阶段 {stage}", items=[])
        stages.append(target)
        stages.sort(key=lambda s: s.stage)
    if item.type not in registry.all():
        raise HTTPException(status_code=422, detail=f"未注册的题型：{item.type}")
    # 同一个任务里不允许重复 id：前端用 item.id 当 key，重复会导致只渲染出一条、
    # 作答记录也会互相覆盖 —— 表现为"我明明加了题，学生端看不到"。
    if any(x.id == item.id for st in stages for x in st.items):
        raise HTTPException(
            status_code=409,
            detail=f"题目 id 已存在：{item.id}（换个 id，或直接编辑那道题）",
        )
    problems = await registry.validate_item(item.type, item.payload)
    if problems:
        raise HTTPException(status_code=422, detail="；".join(problems))
    target.items.append(item)
    return _save(pack, course_id)


class DraftApproveRequest(BaseModel):
    """要放行的草稿题目 id；不传 = 全部放行。"""

    item_ids: Optional[List[str]] = None


@router.post("/{course_id}/drafts/approve", summary="批量放行草稿（一次读改写）")
async def approve_drafts(
    course_id: str,
    req: DraftApproveRequest = Body(default_factory=DraftApproveRequest),
    _: int = Depends(require_teacher),
):
    """把 draft=true 的题一次性放行。

    前端原来按任务分组、每个任务发一次 PUT（每次都是「读整个学科包 → 改 → 写盘」），
    12 条草稿跨 5 个任务就是 5 次全量重写 —— 又慢又容易跟别人的编辑互相覆盖。
    """
    pack = _load(course_id)
    wanted = set(req.item_ids or [])
    approved = 0
    for stages in pack.stages.values():
        for st in stages:
            for it in st.items:
                if it.draft and (not wanted or it.id in wanted):
                    it.draft = False
                    approved += 1
    if approved:
        _save(pack, course_id)
    return {"ok": True, "approved": approved}


@router.delete("/{course_id}/items/{item_id}", summary="删除题目")
async def delete_item(course_id: str, item_id: str, _: int = Depends(require_teacher)):
    pack = _load(course_id)
    found = False
    for tid, stages in pack.stages.items():
        for st in stages:
            before = len(st.items)
            st.items = [it for it in st.items if it.id != item_id]
            if len(st.items) != before:
                found = True
    if not found:
        raise HTTPException(status_code=404, detail=f"题目不存在：{item_id}")
    return _save(pack, course_id)


@router.post("/{course_id}/items/preview", summary="预览判分（老师试答）")
async def preview_item(
    course_id: str,
    type_id: str = Body(..., embed=True),
    payload: Dict[str, Any] = Body(..., embed=True),
    answer: Any = Body(None, embed=True),
    teacher_id: int = Depends(require_teacher),
):
    """老师试答。

    实验题（sql_exec / code_run）与主观题（short_answer）在这里也要真的跑起来：
    老师看到的必须是**真实判分**——如果只回一句"环境不可用"，老师根本没法判断
    题目配置对不对。运行环境/批改服务不可用时，插件自己会给出可区分的原因。
    """
    from app.services.llm import get_llm
    from app.services.question_types import EvalContext
    from app.services.runtime import get_runtime

    pack = _load(course_id)
    qt = registry.get(type_id)
    needs_runtime = bool(qt and qt.needs_runtime)
    needs_llm = bool(qt and str(qt.category) == "subjective")

    ctx = EvalContext(
        user_id=teacher_id,
        course_id=course_id,
        pack=pack.model_dump(mode="json"),
        runtime=get_runtime() if needs_runtime else None,
        llm=get_llm() if needs_llm else None,
    )
    verdict = await registry.evaluate({"type": type_id, "payload": payload}, answer, ctx)
    return verdict.to_dict()


# --------------------------------------------------------------------------
# 编辑：能力维度 / 权重 / 5C
# --------------------------------------------------------------------------

@router.put("/{course_id}/knowledge/{node_id}/resources", summary="编辑某个知识点的资源（PPT / 视频 / 文档 / 链接）")
async def update_node_resources(
    course_id: str,
    node_id: str,
    resources: List[ResourceIn] = Body(...),
    _: int = Depends(require_teacher),
):
    """替换一个知识点挂的资源列表。

    知识图谱详情面板里「知识点 / 视频 / PPT / 练习题」四块读的就是这里的 resources，
    老师自己传的 PPT、录的视频链接，加上就是学生的可见内容。
    """
    pack = _load(course_id)
    node = next((n for n in pack.knowledge.nodes if n.id == node_id), None)
    if node is None:
        raise HTTPException(status_code=404, detail=f"知识点不存在：{node_id}")
    node.resources = [
        KnowledgeResource(
            type=r.type,
            title=(r.title or "").strip(),
            url=(r.url or "").strip(),
            description=(r.description or "").strip(),
        )
        for r in resources
    ]
    return _save(pack, course_id)


# --------------------------------------------------------------------------
# 资源文件上传：老师直接传本地文件（PPT / 视频 / 文档），不用再去网盘找链接
# --------------------------------------------------------------------------

#: 扩展名 → 资源类型（ResourceType）
_RES_EXT_TYPES = {
    ".pdf": "pdf",
    ".doc": "doc", ".docx": "doc", ".txt": "doc", ".md": "doc",
    ".ppt": "ppt", ".pptx": "ppt",
    ".mp4": "video", ".webm": "video", ".mov": "video", ".avi": "video", ".mkv": "video",
    ".mp3": "audio", ".wav": "audio", ".m4a": "audio",
    ".jpg": "image", ".jpeg": "image", ".png": "image", ".gif": "image", ".webp": "image", ".svg": "image",
    ".zip": "doc",
}

#: 单文件上限：PPT / 录课视频常见体量
_RES_MAX_BYTES = 300 * 1024 * 1024


def _static_root() -> str:
    """后端静态目录（与 main.py 的 /static 挂载指向同一处）。"""
    import os

    return os.path.join(os.path.dirname(__file__), "..", "..", "..", "static")


@router.post("/{course_id}/knowledge/upload-resource", summary="上传资源文件 → 返回可直接挂到知识点上的 type/title/url")
async def upload_resource_file(
    course_id: str,
    file: UploadFile = File(...),
    _: int = Depends(require_teacher),
):
    """老师在「知识点资源」里选本地文件上传，后端存到 static/uploads/<课程>/ 下，
    返回 {type, title, url}。前端把返回值 push 进资源草稿，点「保存资源」落盘——
    上传本身不改学科包 YAML，只搬运文件。
    """
    import os
    import re as _re
    import uuid as _uuid

    _load(course_id)  # 校验课程存在（404）

    raw_name = file.filename or ""
    suffix = os.path.splitext(raw_name)[1].lower()
    res_type = _RES_EXT_TYPES.get(suffix)
    if res_type is None:
        supported = "、".join(sorted(_RES_EXT_TYPES))
        raise HTTPException(
            status_code=422,
            detail=f"不支持的格式 {suffix or '(无扩展名)'}，支持：{supported}",
        )

    # 文件名清洗：去掉路径分隔与危险片段，保留中文名（老师认得）
    safe_stem = _re.sub(r'[\\/:*?"<>|\r\n\t]', "_", os.path.splitext(raw_name)[0]).strip("._ ") or "资源"
    stored_name = f"{_uuid.uuid4().hex[:8]}_{safe_stem}{suffix}"

    upload_dir = os.path.join(_static_root(), "uploads", course_id)
    os.makedirs(upload_dir, exist_ok=True)
    dest = os.path.join(upload_dir, stored_name)

    # 流式写盘 + 大小限制（不整读进内存，视频大文件也不撑爆）
    size = 0
    try:
        with open(dest, "wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > _RES_MAX_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=f"文件超过 {_RES_MAX_BYTES // (1024 * 1024)}MB 上限",
                    )
                out.write(chunk)
    except HTTPException:
        os.unlink(dest)
        raise
    finally:
        await file.close()

    return {
        "ok": True,
        "type": res_type,
        "title": safe_stem,
        "size": size,
        # 相对路径：dev 走 vite 代理，build 后走后端 /static，两边都通
        "url": f"/static/uploads/{course_id}/{stored_name}",
    }


@router.put("/{course_id}/ability-dims", summary="替换能力维度（老师审核后保存）")
async def update_dims(course_id: str, dims: List[AbilityDim] = Body(...), _: int = Depends(require_teacher)):
    pack = _load(course_id)
    valid = {d.id for d in dims}
    # 维度被删除时同步清理引用，避免校验失败
    pack.task_ability = {
        t: {k: v for k, v in w.items() if k in valid} for t, w in pack.task_ability.items()
    }
    pack.task_ability = {t: w for t, w in pack.task_ability.items() if w}
    for o in pack.outcomes:
        o.requirements = {k: v for k, v in o.requirements.items() if k in valid}
        o.weights = {k: v for k, v in o.weights.items() if k in valid}
    pack.outcomes = [o for o in pack.outcomes if o.requirements]
    pack.ability_dims = dims
    return _save(pack, course_id)


@router.put("/{course_id}/task-ability", summary="替换任务×能力权重矩阵")
async def update_task_ability(
    course_id: str, weights: Dict[str, Dict[str, float]] = Body(...), _: int = Depends(require_teacher)
):
    pack = _load(course_id)
    pack.task_ability = weights  # SubjectPack 校验会自动归一化
    return _save(pack, course_id)


@router.put("/{course_id}/outcomes", summary="替换 5C 目标库")
async def update_outcomes(course_id: str, outcomes: List[OutcomeItem] = Body(...), _: int = Depends(require_teacher)):
    pack = _load(course_id)
    pack.outcomes = outcomes
    return _save(pack, course_id)


@router.put("/{course_id}/categories", summary="修改 5C 分类元数据")
async def update_categories(
    course_id: str, cats: Dict[str, CategoryMeta] = Body(...), _: int = Depends(require_teacher)
):
    pack = _load(course_id)
    pack.categories = cats
    return _save(pack, course_id)


# --------------------------------------------------------------------------
# 智能体：触发与审核
# --------------------------------------------------------------------------

class OutcomeImportBody(BaseModel):
    subject: str = ""
    items: List[Dict[str, Any]] = []
    research_date: str = ""
    require_sources: bool = True
    apply: bool = True


@router.post("/{course_id}/agent/ability-split", summary="智能体：拆分能力维度 + 生成任务权重")
async def agent_ability_split(
    course_id: str,
    max_dims: int = Query(6, ge=3, le=12),
    apply: bool = Query(False, description="true=直接写入学科包；false=仅返回建议供审核"),
    _: int = Depends(require_teacher),
):
    pack = _load(course_id)
    agent = AbilityAgent()
    stages = {tid: [s.model_dump() for s in sts] for tid, sts in pack.stages.items()}
    try:
        result = await agent.run(
            pack.course.name, pack.course.description,
            [n.model_dump() for n in pack.knowledge.nodes],
            [lv.model_dump() for lv in pack.levels],
            stages, max_dims=max_dims,
        )
    except LLMUnavailable as exc:
        raise HTTPException(status_code=503, detail=f"智能体不可用：{exc}")

    if apply:
        pack.ability_dims = [AbilityDim(**d) for d in result["dims"]]
        pack.task_ability = result["task_ability"]
        saved = _save(pack, course_id)
        return {"ok": True, "applied": True, "dims": result["dims"], "task_ability": result["task_ability"], **saved}
    return {"ok": True, "applied": False, "proposal": result}


@router.post("/{course_id}/agent/outcome-import", summary="智能体：导入外部调研的 5C 条目并映射")
async def agent_outcome_import(
    course_id: str,
    body: OutcomeImportBody = Body(...),
    _: int = Depends(require_teacher),
):
    """**推荐路径**：由具备联网能力的智能体调研好 5C 条目（含来源 URL）后导入。"""
    pack = _load(course_id)
    if not pack.ability_dims:
        raise HTTPException(status_code=422, detail="请先生成能力维度，再映射 5C 门槛")
    agent = OutcomeAgent()
    imported = agent.import_items(
        body.subject or pack.course.name,
        body.items,
        allowed_dims=[d.id for d in pack.ability_dims],
        require_sources=body.require_sources,
    )
    items = imported["items"]
    if not items:
        raise HTTPException(status_code=422, detail=f"没有可导入的条目：{imported['dropped'][:5]}")

    max_dim = {d.id: 100 for d in pack.ability_dims}
    mapped = await agent.map_requirements(pack.course.name, items, [d.model_dump() for d in pack.ability_dims], max_dim_score=max_dim)
    report = agent.validate_outcomes(mapped, max_dim, [d.model_dump() for d in pack.ability_dims])

    if body.apply:
        pack.outcomes = [
            OutcomeItem(
                id=o["id"], category=o["category"], title=o["title"], desc=o.get("desc", ""),
                meta=o.get("meta", ""), requirements=o.get("requirements") or {},
                weights=o.get("weights") or {},
                provenance=Provenance(
                    agent="outcome-agent",
                    researched_at=body.research_date or o.get("research_date", ""),
                    source_urls=o.get("source_urls") or [],
                    evidence=o.get("evidence", ""),
                    confidence=o.get("confidence", "medium"),
                ),
            )
            for o in mapped
        ]
        saved = _save(pack, course_id)
        return {"ok": True, "applied": True, "imported": len(items), "dropped": imported["dropped"], "validation": report, **saved}
    return {"ok": True, "applied": False, "proposal": mapped, "validation": report, "dropped": imported["dropped"]}


@router.post("/{course_id}/agent/outcome-research", summary="智能体：联网实时探查 5C（需配置搜索 API）")
async def agent_outcome_research(
    course_id: str,
    min_per_category: int = Query(4, ge=1, le=10),
    apply: bool = Query(False),
    _: int = Depends(require_teacher),
):
    pack = _load(course_id)
    if not pack.ability_dims:
        raise HTTPException(status_code=422, detail="请先生成能力维度")
    agent = OutcomeAgent()
    if not agent.search.has_search():
        raise HTTPException(
            status_code=503,
            detail="未配置搜索 API（TAVILY_API_KEY / SERPER_API_KEY / BOCHA_API_KEY 均缺失）。"
                   "请改用 /agent/outcome-import：由具备联网能力的智能体调研后导入。",
        )
    try:
        res = await agent.research(
            pack.course.name, dims=[d.model_dump() for d in pack.ability_dims],
            hints=pack.agents.research_hints, audience=pack.agents.audience,
            min_per_category=min_per_category,
        )
        max_dim = {d.id: 100 for d in pack.ability_dims}
        mapped = await agent.map_requirements(pack.course.name, res["items"], [d.model_dump() for d in pack.ability_dims], max_dim_score=max_dim)
    except LLMUnavailable as exc:
        raise HTTPException(status_code=503, detail=f"智能体不可用：{exc}")

    report = agent.validate_outcomes(mapped, max_dim, [d.model_dump() for d in pack.ability_dims])
    if apply:
        pack.outcomes = [
            OutcomeItem(
                id=o["id"], category=o["category"], title=o["title"], desc=o.get("desc", ""),
                meta=o.get("meta", ""), requirements=o.get("requirements") or {},
                weights=o.get("weights") or {},
                provenance=Provenance(
                    agent="outcome-agent", researched_at=datetime.now().strftime("%Y-%m-%d"),
                    source_urls=o.get("source_urls") or [], evidence=o.get("evidence", ""),
                    confidence=o.get("confidence", "medium"),
                ),
            )
            for o in mapped
        ]
        saved = _save(pack, course_id)
        return {"ok": True, "applied": True, "found": len(mapped), "notes": res.get("notes"), "validation": report, **saved}
    return {"ok": True, "applied": False, "proposal": mapped, "notes": res.get("notes"), "validation": report}


class GenerateItemsBody(BaseModel):
    task_id: str
    knowledge_point: str = ""
    type_id: str = "choice"
    count: int = 3
    difficulty: int = 3
    extra_hint: str = ""
    apply: bool = False


@router.post("/{course_id}/agent/generate-items", summary="智能体：按题型出题")
async def agent_generate_items(
    course_id: str, body: GenerateItemsBody = Body(...), _: int = Depends(require_teacher)
):
    pack = _load(course_id)
    tasks = {t.id: t for t in pack.all_tasks()}
    if body.task_id not in tasks:
        raise HTTPException(status_code=404, detail=f"任务不存在：{body.task_id}")
    lv = pack.level_of(body.task_id)
    agent = ItemAgent()
    existing = [
        it.title
        for st in pack.stages.get(body.task_id, [])
        for it in st.items
        if it.title
    ]
    try:
        res = await agent.generate_and_validate(
            course_name=pack.course.name,
            knowledge_point=body.knowledge_point or tasks[body.task_id].name,
            type_id=body.type_id,
            count=body.count,
            difficulty=body.difficulty,
            background=lv.goal if lv else "",
            existing_stems=existing,
            extra_hint=body.extra_hint,
        )
    except LLMUnavailable as exc:
        raise HTTPException(status_code=503, detail=f"智能体不可用：{exc}")

    if body.apply and res["items"]:
        stages = pack.stages.setdefault(body.task_id, [])
        target = next((s for s in stages if s.stage == 0), None)
        if target is None:
            target = StageDef(stage=0, title=f"{tasks[body.task_id].name} 练习", items=[])
            stages.append(target)
            stages.sort(key=lambda s: s.stage)
        base = len(target.items)
        # 智能体（LLM）常会自己编一个 env_id（如 "python3"、"pg-bank-v2"）。
        # 标准语言由 SubjectPack 校验时自动补模板；编造出来的这里直接丢掉，
        # 让题目按"语言推断"跑，而不是把整份学科包卡在保存不上。
        known_envs = {e.id for e in pack.env_templates} | set(STANDARD_ENV_KINDS)
        for k, it in enumerate(res["items"]):
            payload = dict(it["payload"] or {})
            env_id = payload.get("env_id")
            if env_id and str(env_id) not in known_envs:
                payload.pop("env_id", None)
            target.items.append(
                QuestionItem(
                    id=f"{body.task_id}-0-{base + k + 1}",
                    type=it["type"], title=it.get("title", ""),
                    payload=payload, generated_by="item-agent",
                )
            )
        saved = _save(pack, course_id)
        return {"ok": True, "applied": True, "generated": res["generated"], "accepted": res["accepted"], **saved}
    return {"ok": True, "applied": False, "items": res["items"], "rejected": res["rejected"], "generated": res["generated"]}


# --------------------------------------------------------------------------
# 教材接入
# --------------------------------------------------------------------------

class TextbookImportBody(BaseModel):
    """教材导入请求。

    source:
      - "db"       从旧系统教材表（textbook_sections）读，node_ids 已人工映射
      - "docx"     解析 .docx（按标题切节），再用知识点名做兜底匹配
      - "sections" 老师/智能体直接给结构化小节（可带 node_ids）
    """

    source: str = "db"
    sections: List[Dict[str, Any]] = []
    docx_path: str = ""
    replace: bool = True
    apply: bool = True


@router.post("/{course_id}/textbook/import", summary="教材接入：教材 → 知识点资源")
async def import_textbook(
    course_id: str, body: TextbookImportBody = Body(...), _: int = Depends(require_teacher)
):
    from app.services import textbook as tb

    pack = _load(course_id)

    note = ""
    if body.source == "db":
        sections, note = await tb.load_sections_from_db()
    elif body.source == "docx":
        if not body.docx_path:
            raise HTTPException(status_code=422, detail="source=docx 时必须提供 docx_path")
        try:
            sections = tb.parse_docx(body.docx_path)
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))
    elif body.source == "sections":
        sections = tb.sections_from_payload(body.sections)
    else:
        raise HTTPException(status_code=422, detail="source 只支持 db / docx / sections")

    if not sections:
        raise HTTPException(status_code=422, detail="没有可导入的教材内容" + ("：" + note if note else ""))

    stats = tb.ingest(pack, sections, source=body.source, replace=body.replace)
    if not body.apply:
        return {"ok": True, "applied": False, "note": note, **stats}

    path = tb.save_asset(course_id, sections, body.source)
    saved = _save(pack, course_id)
    return {
        "ok": True,
        "applied": True,
        "note": note,
        "asset": str(path),
        "stats": saved.get("stats"),
        **{k: v for k, v in stats.items()},
    }

@router.post("/{course_id}/textbook/upload", summary="上传教材 → 自动解析、划分知识点、挂资源")
async def upload_textbook(
    course_id: str,
    file: UploadFile = File(...),
    replace: bool = True,
    _: int = Depends(require_teacher),
):
    """老师上传 Word/PDF/Markdown 教材文件，一步完成：解析章节 → 按章划分知识点
    （一章一点，已有同名知识点直接复用）→ 小节挂为知识点教材资源 → 落盘。

    幂等：重复上传同一教材，章名全部命中现有知识点 → 建点 0、资源不堆叠。
    """
    import os
    import tempfile

    from app.schemas.pack import KnowledgeNode

    from app.services import textbook as tb
    from app.services.textbook_formats import parse_any

    pack = _load(course_id)

    suffix = os.path.splitext(file.filename or "")[1].lower()
    if suffix not in (".md", ".markdown", ".txt", ".docx", ".pdf"):
        raise HTTPException(
            status_code=422,
            detail=f"不支持的格式 {suffix}，支持 .md / .markdown / .txt / .docx / .pdf",
        )

    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(await file.read())
        tmp_path = tmp.name

    try:
        sections = parse_any(tmp_path)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"解析失败：{exc}")
    finally:
        os.unlink(tmp_path)

    if not sections:
        raise HTTPException(status_code=422, detail="文件里没抽到任何内容（扫描版 PDF 请先 OCR）")

    # --- 自动划分：一章一点；divide_rule 内部已优先复用同名/包含匹配的现有知识点 ---
    draft = ContentAgent().divide_rule(pack=pack, sections=sections)
    new_nodes = draft["new_nodes"]
    reuse_map: Dict[str, List[str]] = dict(draft["reuse_map"])

    # 保险：草稿仍产出与现有同名的新点（正常不会发生）→ 并入复用，保证幂等
    name_to_id = {n.name: n.id for n in pack.knowledge.nodes}
    merged: List[Dict[str, Any]] = []
    for node in new_nodes:
        nid = name_to_id.get(node["name"])
        if nid:
            reuse_map.setdefault(nid, []).extend(node["section_ids"])
        else:
            merged.append(node)
    ContentAgent.assign_ids({"new_nodes": merged}, {n.id for n in pack.knowledge.nodes})

    # --- 资源规划 ---
    sec_map = {s.id: s for s in sections}
    resources_by_node: Dict[str, List] = {}
    for node in merged:
        for sid in node["section_ids"]:
            if sid in sec_map:
                resources_by_node.setdefault(node["id"], []).append(tb.build_resource(course_id, sec_map[sid]))
    for nid, sids in reuse_map.items():
        for sid in sids:
            if sid in sec_map:
                resources_by_node.setdefault(nid, []).append(tb.build_resource(course_id, sec_map[sid]))

    # --- 写入：先清本课程历史教材资源（幂等不堆叠），再建点、挂资源 ---
    removed = 0
    if replace:
        marker = "/api/v1/courses/" + course_id + "/textbook/"
        for n in pack.knowledge.nodes:
            keep = [r for r in n.resources if marker not in (r.url or "")]
            removed += len(n.resources) - len(keep)
            n.resources = keep
    for node in merged:
        pack.knowledge.nodes.append(
            KnowledgeNode(
                id=node["id"],
                name=node["name"],
                chapter=node["chapter"],
                parent=node.get("parent"),
                description=node["description"],
            )
        )
    by_id = {n.id: n for n in pack.knowledge.nodes}
    for nid, res_list in resources_by_node.items():
        by_id[nid].resources.extend(res_list)

    asset_path = tb.save_asset(course_id, sections, "upload")
    saved = _save(pack, course_id)

    return {
        "ok": True,
        "filename": file.filename,
        "asset": str(asset_path),
        "sections_count": len(sections),
        "nodes_created": len(merged),
        "nodes_reused": len(reuse_map),
        "resources_added": sum(len(v) for v in resources_by_node.values()),
        "resources_removed": removed,
        "unassigned_count": len(draft["unassigned"]),
        "sections_preview": [
            {"id": s.id, "title": s.title, "chapter": s.chapter, "excerpt": s.excerpt()}
            for s in sections[:30]
        ],
        "stats": saved.get("stats"),
    }


# --------------------------------------------------------------------------
# 知识点管理：手动添加 / 删除（教材导入页签的两条主路径之一）
#
# 自动划分走 upload 一步到位；这里是老师自己补点、删点。
# --------------------------------------------------------------------------

class KnowledgeNodeBody(BaseModel):
    """手动添加知识点。parent 传现有知识点 id 时作为其子节点（数字层级 id：<父id>.<序号>）。"""

    name: str
    chapter: Optional[int] = None
    description: str = ""
    parent: Optional[str] = None


@router.post("/{course_id}/knowledge/nodes", summary="手动添加知识点（可指定父节点）")
async def add_knowledge_node(
    course_id: str, body: KnowledgeNodeBody = Body(...), _: int = Depends(require_teacher)
):
    from app.schemas.pack import KnowledgeNode

    pack = _load(course_id)
    name = (body.name or "").strip()
    if not name:
        raise HTTPException(status_code=422, detail="知识点名称不能为空")
    if len(name) > 24:
        raise HTTPException(status_code=422, detail="知识点名称过长（≤ 24 字）")
    known_ids = {n.id for n in pack.knowledge.nodes}
    if name in {n.name for n in pack.knowledge.nodes}:
        raise HTTPException(status_code=422, detail=f"知识点「{name}」已存在")
    if body.parent and body.parent not in known_ids:
        raise HTTPException(status_code=422, detail=f"父知识点 {body.parent} 不存在")

    draft = ContentAgent.assign_ids(
        {"new_nodes": [{"name": name, "description": body.description or "",
                        "chapter": body.chapter, "parent_key": body.parent}]},
        known_ids,
    )
    node = draft["new_nodes"][0]
    pack.knowledge.nodes.append(
        KnowledgeNode(
            id=node["id"],
            name=name,
            chapter=body.chapter,
            parent=node.get("parent"),
            description=body.description or "",
        )
    )
    saved = _save(pack, course_id)
    return {
        "ok": True,
        "node": {"id": node["id"], "name": name, "chapter": body.chapter,
                 "parent": node.get("parent"), "description": body.description or ""},
        "knowledge_nodes_total": len(pack.knowledge.nodes),
        "stats": saved.get("stats"),
    }


@router.delete("/{course_id}/knowledge/nodes/{node_id}", summary="删除知识点（级联删子节点，自动清理任务/图谱里的引用）")
async def delete_knowledge_node(
    course_id: str, node_id: str, _: int = Depends(require_teacher)
):
    pack = _load(course_id)
    node = next((n for n in pack.knowledge.nodes if n.id == node_id), None)
    if node is None:
        raise HTTPException(status_code=404, detail=f"知识点 {node_id} 不存在")

    # 级联收集子孙：父删了子不能悬空（multi 层结构下必须有这步）
    ids_to_delete = {node_id}
    while True:
        extra = {
            n.id for n in pack.knowledge.nodes
            if n.parent in ids_to_delete and n.id not in ids_to_delete
        }
        if not extra:
            break
        ids_to_delete |= extra
    cascade = sorted(ids_to_delete - {node_id})

    resources_dropped = sum(
        len(n.resources) for n in pack.knowledge.nodes if n.id in ids_to_delete
    )
    pack.knowledge.nodes = [n for n in pack.knowledge.nodes if n.id not in ids_to_delete]

    # 图谱边：两头任一是被删点 → 删
    pack.knowledge.edges = [
        e for e in pack.knowledge.edges
        if e.source not in ids_to_delete and e.target not in ids_to_delete
    ]
    # 任务引用 + task_node_map
    for lv in pack.levels:
        for t in lv.tasks:
            if any(x in (t.knowledge_nodes or []) for x in ids_to_delete):
                t.knowledge_nodes = [x for x in t.knowledge_nodes if x not in ids_to_delete]
    for nids in (pack.knowledge.task_node_map or {}).values():
        nids[:] = [x for x in nids if x not in ids_to_delete]

    saved = _save(pack, course_id)
    return {
        "ok": True,
        "deleted": node_id,
        "cascade_deleted": cascade,
        "resources_dropped": resources_dropped,
        "knowledge_nodes_total": len(pack.knowledge.nodes),
        "stats": saved.get("stats"),
    }

