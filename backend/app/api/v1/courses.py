"""学科包（课程）接口。

这是前端「去硬编码」的入口：一次 GET /courses/{id}/manifest 就能拿到
关卡、题目、能力维度、5C 目标、知识图谱的全部配置。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

import logging

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import (
    ALL_SCOPES,
    SCOPE_STUDENT_DATA,
    can_edit_content,
    can_read_content,
    has_grant,
    is_course_owner,
    pending_request_exists,
    require_course_owner,
    require_course_row,
)
from app.core.database import get_db
from app.core.deps import CurrentUser, current_user, require_roles
from app.models.base import Class
from app.models.course import Course, CourseAccessRequest, CourseGrant
from app.models.learning import CourseEnrollment
from app.schemas.pack import SubjectPack
from app.services.course_center import visible_courses
from app.services.class_policy import (
    get_policy,
    pack_for_policy,
    policy_block,
    policy_for_student,
)
from app.services.packs import PackError, PackNotFound, get_store
from app.services.learning import pack_live
from app.services import variants

router = APIRouter()
logger = logging.getLogger(__name__)

_TEACHER = Depends(require_roles("teacher", "admin"))


def _store():
    return get_store()


@router.get("/", summary="我能看到的课程（我创建的 + 我选的 + 被授权的）")
async def list_courses(
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    """不再是"全站学科包列表"。

    选课中心走 `/catalog/courses`（只给摘要），这里只返回我有权看到的课程，
    避免任何人一登录就看到全校的课。
    """
    return {"courses": await visible_courses(db, me)}


def _stage_without_drafts(
    st: Any,
    retry: Optional[Dict[str, Any]] = None,
    passed: Optional[set] = None,
    alt_origins: Optional[set] = None,
) -> Optional[Dict[str, Any]]:
    """阶段出去给学生看之前，把草稿题和已删除题剔掉。

    - 阶段里还有已发布题 → 保留阶段（题更少）；
    - 整段都是草稿 → **整个阶段都不出现**：学生看不到幽灵阶段，进度计算也不会被它挡住
      （否则"这关有个阶段一道题都没有、也就永远做不完"，任务永远通不了关）。

    `retry` = {原题 id: 备选（变式）题}。命中的原题会**被换成变式题下发**：
    学生上次做错、这次重进本关，看到的是同考点不同情境的另一道题，
    照抄上次的答案没用。变式题自己的 id 会下发（提交时后端归一写回原题，
    见 services/variants.py），并带 ``retry_of`` 让前端能提示"本题已换"。
    """
    dump = st.model_dump()
    items: List[Dict[str, Any]] = []
    for it in dump.get("items", []):
        if it.get("draft") or it.get("deleted"):
            continue
        # 变式题不进正常闯关序列：它只在命中 retry 时顶替原题出现
        if "variant" in (it.get("tags") or []):
            continue
        alt = (retry or {}).get(it.get("id"))
        # 这道题（或它顶替的原题）到底有没有备选：前端据此决定要不要给
        # 「换个情境重做」——没有备选时点了只会重新拉一份一模一样的清单，
        # 学生看到的就是"点了没反应"。题库里一条备选都没有的题占大多数。
        _origin_for_alt = it.get("id")
        if alt is None:
            # 这道题上次是用变式答对的：原题恢复下发，但要告诉前端"已通过"，
            # 否则它显示成未作答，学生顺手再答一次会把分数打下去。
            if it.get("id") in (passed or ()):
                it["passed_by_variant"] = True
                it["passed_note"] = "上次用同考点的变式题答对了，本题已通过"
            it["has_variant"] = bool(alt_origins and it.get("id") in alt_origins)
            items.append(it)
            continue
        v = alt.model_dump()
        v["retry_of"] = it.get("id")
        v["retry_of_title"] = it.get("title") or ""
        v["retry_reason"] = "上次这道题没做对，已换成同考点的变式题"
        # 已经换成变式了：还能不能再换，取决于**原题**有没有备选
        v["has_variant"] = bool(alt_origins and v.get("retry_of") in alt_origins)
        items.append(v)
    if not items:
        return None
    dump["items"] = items
    return dump


@router.get("/{course_id}/manifest", summary="获取学科包完整清单（前端主入口）")
async def get_manifest(
    course_id: str,
    class_id: Optional[int] = Query(None, description="老师预览某个班的投放效果时传；学生不需要传"),
    retry_item: Optional[str] = Query(
        None,
        description="只把这**一道**答错的题换成备选（变式）题；不传则按整卷所有错题换",
    ),
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    # 未选课 / 未被授权 / 不是创建者 → 不能拿题目内容（目录摘要走 /catalog/courses）
    await require_course_row(db, course_id)
    if not await can_read_content(me, course_id, db):
        raise HTTPException(
            status_code=403,
            detail="你还没有加入这门课程。请先在选课中心选课，或向任课老师申请",
        )
    try:
        pack = _store().load(course_id)
    except PackNotFound:
        raise HTTPException(status_code=404, detail=f"学科包不存在：{course_id}")
    except PackError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    # 班级投放策略：同一份课程包，不同班看到的内容可以不同。
    # - 学生：按自己的班级自动套用（看不到的题连 id 都不下发）；
    # - 老师：只有显式传 class_id 预览时才套用，否则看到完整课程包（要编内容）。
    # 注意要在**建清单之前**裁剪 pack：进度、题数、能力分母都按同一份 pack 算。
    cls = None
    policy = None
    if class_id is not None:
        if not await can_edit_content(me, course_id, db):
            raise HTTPException(status_code=403, detail="只有这门课的授课老师可以预览班级投放")
        cls = (await db.execute(select(Class).where(Class.id == class_id))).scalar_one_or_none()
        if not cls or (cls.course_id and cls.course_id != course_id):
            raise HTTPException(status_code=404, detail="班级不存在或不属于这门课")
        policy = await get_policy(db, class_id)
    elif not me.is_teacher:
        cls, policy = await policy_for_student(db, me.id, course_id)

    pack = pack_for_policy(pack, policy)
    # 还没出题 / 题目全是草稿的任务不出现在学生清单里（详见 learning.pack_live）
    pack = pack_live(pack)

    # 变式题当「备选」用：学生上次做错的原题，这次重进本关就换成变式题下发。
    # 只对学生生效 —— 老师看的是自己要编的题库，本来也没有作答记录；
    # 老师想验证效果可以直接用学生账号走一遍，免得在自己的编辑视图里看到被替换的题。
    retry: Dict[str, Any] = {}
    passed_by_variant: set = set()
    if not me.is_teacher:
        live_ids = [
            it.id
            for sts in pack.stages.values()
            for st in sts
            for it in st.items
            if not it.hidden
        ]
        wrong, passed_by_variant = await variants.attempt_state(db, me.id, course_id, live_ids)
        retry = variants.retry_overrides(pack, wrong)
        # 学生点"这一题换个变式"时只换这一道：整卷一起换会让他刚看好的
        # 其它题也变样，位置和题号全乱（一次只改一个变量，人才跟得上）。
        if retry_item:
            retry = {k: v for k, v in retry.items() if k == retry_item}

    # 哪些原题配了备选（变式）：下发到每条题上，前端据此决定
    # 「换个情境重做」按钮该不该出现 —— 没备选时点了等于什么都不发生。
    alt_origins = {o for (o, _st) in variants.alias_map(pack).values()}

    manifest = {
        "manifest_version": pack.pack_version,
        "course": pack.course.model_dump(),
        "levels": [lv.model_dump() for lv in pack.levels],
        "ability_dims": [d.model_dump() for d in pack.ability_dims],
        "task_ability": pack.task_ability,
        "outcomes": [o.model_dump() for o in pack.outcomes],
        "categories": {k: v.model_dump() for k, v in pack.categories.items()},
        "knowledge": pack.knowledge.model_dump(),
        # 学生端清单**不下发草稿**（后台走 /admin/{id}/pack，那里草稿照常可见可改）
        "stages": {
            tid: [
                d
                for d in (
                    _stage_without_drafts(s, retry, passed_by_variant, alt_origins)
                    for s in sts
                )
                if d is not None
            ]
            for tid, sts in pack.stages.items()
        },
        "env_templates": [e.model_dump() for e in pack.env_templates],
        "agents": pack.agents.model_dump(),
        "stats": pack.stats(),
    }

    # 有班就要把投放摘要下发给前端（哪怕没配策略，也要告诉学生"你在这个班"）
    if cls is not None:
        manifest["policy"] = policy_block(policy, cls)
    return manifest


@router.get("/{course_id}/stats", summary="学科包概览统计")
async def get_stats(
    course_id: str,
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    await require_course_row(db, course_id)
    if not await can_read_content(me, course_id, db):
        raise HTTPException(status_code=403, detail="无权查看该课程")
    try:
        return _store().load(course_id).stats()
    except PackNotFound:
        raise HTTPException(status_code=404, detail=f"学科包不存在：{course_id}")


@router.get("/{course_id}/export", summary="导出学科包 YAML", response_class=PlainTextResponse)
async def export_pack(
    course_id: str,
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    await require_course_row(db, course_id)
    if not await can_edit_content(me, course_id, db):
        raise HTTPException(status_code=403, detail="只有课程创建者或被授权的老师可以导出源文件")
    path = _store().path_of(course_id)
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"学科包不存在：{course_id}")
    return PlainTextResponse(path.read_text(encoding="utf-8"), media_type="application/x-yaml")


@router.post("/", summary="创建学科包")
async def create_course(
    pack: SubjectPack = Body(...),
    me: CurrentUser = _TEACHER,
    db: AsyncSession = Depends(get_db),
):
    store = _store()
    if store.exists(pack.course.id):
        raise HTTPException(status_code=409, detail=f"学科包已存在：{pack.course.id}")
    try:
        store.save(pack)
    except PackError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    # 建课程的人就是这门课的主人（客户端说了不算）
    db.add(Course(
        id=pack.course.id,
        owner_id=me.id,
        name=pack.course.name,
        direction=pack.course.direction or "",
        status="draft",
        source_path=f"packs/{pack.course.id}.yaml",
    ))
    await db.commit()
    return {"ok": True, "course_id": pack.course.id, "stats": pack.stats()}


class CourseStatusBody(BaseModel):
    status: Literal["draft", "published", "archived"]


@router.patch("/{course_id}/status", summary="发布 / 下架课程")
async def set_course_status(
    course_id: str,
    body: CourseStatusBody,
    me: CurrentUser = Depends(require_course_owner),
    db: AsyncSession = Depends(get_db),
):
    """发布后学生能在选课中心看到并自由选修；draft 只能凭班级码入班。

    下架（archived）会同时从选课中心撤下，但已入班/已选课的学生不受影响。
    发布前不硬性拦空课（建课模板允许从空课程开始），但返回内容提示，
    免得老师把一张只有名字的课推出去。
    """
    store = _store()
    if not store.exists(course_id):
        raise HTTPException(status_code=404, detail=f"学科包不存在：{course_id}")
    row = (await db.execute(select(Course).where(Course.id == course_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="课程不存在或尚未登记归属")
    row.status = body.status
    await db.commit()

    warnings: List[str] = []
    if body.status == "published":
        try:
            pack = store.load(course_id)
            if not pack.knowledge.nodes:
                warnings.append("还没有知识点，建议先导入教材或手建能力图谱")
            if not pack.all_tasks():
                warnings.append("还没有关卡任务，学生进去没有可闯的内容")
            if not pack.outcomes:
                warnings.append("还没有 5C 目标，能力雷达缺少目标出口")
        except Exception as exc:  # noqa: BLE001 - 提示失败不影响发布结果
            logger.warning("发布时读取课程包摘要失败：%s", exc)
    return {"ok": True, "course_id": course_id, "status": body.status, "warnings": warnings}


@router.put("/{course_id}", summary="整体更新学科包（老师后台保存）")
async def update_course(
    course_id: str,
    pack: SubjectPack = Body(...),
    me: CurrentUser = Depends(require_course_owner),
    db: AsyncSession = Depends(get_db),
):
    store = _store()
    if not store.exists(course_id):
        raise HTTPException(status_code=404, detail=f"学科包不存在：{course_id}")
    try:
        path = store.save(pack, course_id=course_id)
    except PackError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return {"ok": True, "path": str(path), "stats": pack.stats()}


@router.delete("/{course_id}", summary="删除学科包")
async def delete_course(
    course_id: str,
    me: CurrentUser = Depends(require_course_owner),
    db: AsyncSession = Depends(get_db),
):
    # 课程一旦有人在上，就不能删文件：班级会指向空课程、学生记录成孤儿。
    # 这类课程应该「下架」（保留历史与学情），而不是抹掉。
    class_count = (
        await db.execute(select(func.count(Class.id)).where(Class.course_id == course_id))
    ).scalar() or 0
    enroll_count = (
        await db.execute(
            select(func.count(CourseEnrollment.id)).where(
                CourseEnrollment.course_id == course_id,
                CourseEnrollment.active == True,  # noqa: E712
            )
        )
    ).scalar() or 0
    if class_count or enroll_count:
        raise HTTPException(
            status_code=409,
            detail=(
                f"这门课还有 {class_count} 个班级、{enroll_count} 名在学学生，不能删除。"
                "如果要停止使用，请改为「下架」；确认不再需要时，先删除班级并让学生退课。"
            ),
        )

    if not _store().delete(course_id):
        raise HTTPException(status_code=404, detail=f"学科包不存在：{course_id}")
    # 文件删掉了，归属记录也要跟着删，否则会留下指向空文件的孤儿课程
    row = (await db.execute(select(Course).where(Course.id == course_id))).scalar_one_or_none()
    if row is not None:
        await db.delete(row)
        await db.commit()
    return {"ok": True}


@router.post("/{course_id}/duplicate", summary="复制学科包")
async def duplicate_course(course_id: str, new_id: str = Query(...), new_name: Optional[str] = None,
                           me: CurrentUser = Depends(require_course_owner),
                           db: AsyncSession = Depends(get_db)):
    try:
        clone = _store().duplicate(course_id, new_id, new_name)
    except PackNotFound:
        raise HTTPException(status_code=404, detail=f"学科包不存在：{course_id}")
    except PackError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    # ---- 教材资产跟着复制 ----
    # 只复制 YAML 是不够的：知识点上的 resources 存的是绝对路径
    # `/api/v1/courses/<源课程>/textbook/<小节>`，教材正文在 packs/_textbook/<源课程>.json。
    # 不一起搬的话，副本的教材全部指向源课程，源课程一改就全断。
    from app.services import textbook as tb

    src_asset_path = tb.asset_path(course_id)
    asset_copied = False
    if src_asset_path.is_file():
        try:
            import json as _json

            asset = _json.loads(src_asset_path.read_text(encoding="utf-8"))
            asset["course_id"] = clone.course.id
            tb.asset_path(clone.course.id).write_text(
                _json.dumps(asset, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            asset_copied = True
        except Exception as exc:  # noqa: BLE001
            logger.warning("复制教材资产失败（%s → %s）：%s", course_id, clone.course.id, exc)

    # 把副本里指向源课程的资源 URL 改写成指向自己
    prefix = f"/courses/{course_id}/"
    rewritten = 0
    for node in clone.knowledge.nodes:
        for res in (node.resources or []):
            if prefix in (res.url or ""):
                res.url = res.url.replace(prefix, f"/courses/{clone.course.id}/")
                rewritten += 1
    if rewritten:
        _store().save(clone, course_id=clone.course.id)

    # 副本归复制它的人
    db.add(Course(
        id=clone.course.id,
        owner_id=me.id,
        name=clone.course.name,
        direction=clone.course.direction or "",
        status="draft",
        source_path=f"packs/{clone.course.id}.yaml",
    ))
    await db.commit()
    return {
        "ok": True,
        "course_id": clone.course.id,
        "stats": clone.stats(),
        "textbook_asset_copied": asset_copied,
        "resource_urls_rewritten": rewritten,
    }


@router.post("/{course_id}/validate", summary="校验学科包（不落盘）")
async def validate_course(course_id: str, pack: SubjectPack = Body(...)):
    """供老师后台在保存前做服务端校验；返回可读的问题列表。"""
    problems: List[str] = []
    store = _store()
    try:
        if store.exists(course_id):
            current = store.load(course_id)
            if current.course.id != pack.course.id:
                problems.append(
                    f"course.id 被改动（{current.course.id} -> {pack.course.id}），请勿修改标识"
                )
    except PackError:
        pass

    # 检查题目引用的题型是否存在
    from app.services.question_types import registry

    known = set(registry.all())
    for tid, sts in pack.stages.items():
        for st in sts:
            for it in st.items:
                if it.type not in known:
                    problems.append(f"任务 {tid} 阶段 {st.stage} 使用了未注册的题型：{it.type}")

    # 检查实验题是否有环境模板
    if any(it.payload.get("env_id") for sts in pack.stages.values() for st in sts for it in st.items):
        if not pack.env_templates:
            problems.append("存在引用实验环境的题目，但 env_templates 为空")

    return {"ok": not problems, "problems": problems, "stats": pack.stats()}


# --------------------------------------------------------------------------
# 教材（学科包自带资产，见 app/services/textbook.py）
# --------------------------------------------------------------------------

@router.get("/{course_id}/textbook", summary="教材目录（章节树，不含正文）")
async def textbook_index(
    course_id: str,
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.services.textbook import load_asset

    # 教材是课程内容的一部分：原来这两个接口没有登录依赖，任何人拿到 course_id
    # 就能读全文（含别人还没发布的课）。这里和 manifest 用同一套判断。
    await require_course_row(db, course_id)
    if not await can_read_content(me, course_id, db):
        raise HTTPException(
            status_code=403,
            detail="你还没有加入这门课程。请先在选课中心选课，或向任课老师申请",
        )
    if not _store().exists(course_id):
        raise HTTPException(status_code=404, detail="学科包不存在：" + course_id)
    data = load_asset(course_id)
    if not data:
        return {"course_id": course_id, "available": False, "count": 0, "sections": []}
    return {
        "course_id": course_id,
        "available": True,
        "source": data.get("source", ""),
        "created_at": data.get("created_at", ""),
        "count": len(data.get("sections") or []),
        "sections": [
            {
                "id": s.get("id"),
                "title": s.get("title"),
                "chapter": s.get("chapter"),
                "node_ids": s.get("node_ids") or [],
                "length": len(s.get("content") or ""),
            }
            for s in data.get("sections") or []
        ],
    }


@router.get("/{course_id}/textbook/{section_id}", summary="读取教材小节正文")
async def textbook_section(
    course_id: str,
    section_id: str,
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.services.textbook import find_section

    await require_course_row(db, course_id)
    if not await can_read_content(me, course_id, db):
        raise HTTPException(
            status_code=403,
            detail="你还没有加入这门课程。请先在选课中心选课，或向任课老师申请",
        )
    if not _store().exists(course_id):
        raise HTTPException(status_code=404, detail="学科包不存在：" + course_id)
    sec = find_section(course_id, section_id)
    if not sec:
        raise HTTPException(status_code=404, detail="教材小节不存在：" + section_id)
    return sec


# --------------------------------------------------------------------------
# 课程访问授权（A 批给 B）与数据访问申请（B 向 A 要）
# --------------------------------------------------------------------------

class GrantBody(BaseModel):
    grantee_id: int
    scope: str = "student_data"     # content_read | content_edit | student_data
    expires_at: Optional[str] = None


class RequestBody(BaseModel):
    scope: str = "student_data"
    reason: str = ""


class DecideBody(BaseModel):
    approve: bool = True


@router.get("/{course_id}/access", summary="我对这门课有什么权限")
async def my_access(
    course_id: str,
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    await require_course_row(db, course_id)
    return {
        "course_id": course_id,
        "is_owner": await is_course_owner(me.id, course_id, db),
        "can_read": await can_read_content(me, course_id, db),
        "can_edit": await can_edit_content(me, course_id, db),
        "can_view_student_data": (
            me.role == "admin"
            or await is_course_owner(me.id, course_id, db)
            or await has_grant(me.id, course_id, SCOPE_STUDENT_DATA, db)
        ),
    }


@router.get("/{course_id}/grants", summary="课程创建者查看授权名单")
async def list_grants(
    course_id: str,
    me: CurrentUser = Depends(require_course_owner),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(CourseGrant).where(
                CourseGrant.course_id == course_id, CourseGrant.revoked_at.is_(None)
            )
        )
    ).scalars().all()
    return {"grants": [
        {"grantee_id": g.grantee_id, "scope": g.scope,
         "expires_at": g.expires_at.isoformat() if g.expires_at else None,
         "created_at": g.created_at.isoformat() if g.created_at else None}
        for g in rows
    ]}


@router.post("/{course_id}/grants", summary="授权别人查看/编辑本课程")
async def create_grant(
    course_id: str,
    body: GrantBody,
    me: CurrentUser = Depends(require_course_owner),
    db: AsyncSession = Depends(get_db),
):
    if body.scope not in ALL_SCOPES:
        raise HTTPException(status_code=422, detail=f"scope 只能是 {list(ALL_SCOPES)}")
    if body.grantee_id == me.id:
        raise HTTPException(status_code=409, detail="不需要给自己授权")
    row = (
        await db.execute(
            select(CourseGrant).where(
                CourseGrant.course_id == course_id,
                CourseGrant.grantee_id == body.grantee_id,
                CourseGrant.scope == body.scope,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        row = CourseGrant(course_id=course_id, grantee_id=body.grantee_id,
                          scope=body.scope, granted_by=me.id)
        db.add(row)
    else:
        row.revoked_at = None
        row.granted_by = me.id
    await db.commit()
    return {"ok": True, "course_id": course_id, "grantee_id": body.grantee_id, "scope": body.scope}


@router.delete("/{course_id}/grants/{grantee_id}", summary="撤销授权")
async def revoke_grant(
    course_id: str,
    grantee_id: int,
    scope: str = Query("student_data"),
    me: CurrentUser = Depends(require_course_owner),
    db: AsyncSession = Depends(get_db),
):
    row = (
        await db.execute(
            select(CourseGrant).where(
                CourseGrant.course_id == course_id,
                CourseGrant.grantee_id == grantee_id,
                CourseGrant.scope == scope,
                CourseGrant.revoked_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="没有这条授权")
    row.revoked_at = datetime.utcnow()
    await db.commit()
    return {"ok": True}


@router.post("/{course_id}/access-requests", summary="向课程创建者申请访问")
async def create_access_request(
    course_id: str,
    body: RequestBody,
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    await require_course_row(db, course_id)
    if await is_course_owner(me.id, course_id, db):
        raise HTTPException(status_code=409, detail="这是你自己的课程，无需申请")
    if body.scope not in ALL_SCOPES:
        raise HTTPException(status_code=422, detail=f"scope 只能是 {list(ALL_SCOPES)}")
    if await pending_request_exists(db, course_id, me.id, body.scope):
        raise HTTPException(status_code=409, detail="你已经有一条待审批的申请")
    req = CourseAccessRequest(course_id=course_id, requester_id=me.id,
                              scope=body.scope, reason=body.reason or "")
    db.add(req)
    await db.commit()
    return {"ok": True, "id": req.id, "status": "pending"}


@router.get("/{course_id}/access-requests", summary="课程创建者查看申请列表")
async def list_access_requests(
    course_id: str,
    status_filter: str = Query("pending", alias="status"),
    me: CurrentUser = Depends(require_course_owner),
    db: AsyncSession = Depends(get_db),
):
    q = select(CourseAccessRequest).where(CourseAccessRequest.course_id == course_id)
    if status_filter and status_filter != "all":
        q = q.where(CourseAccessRequest.status == status_filter)
    rows = (await db.execute(q.order_by(CourseAccessRequest.created_at.desc()))).scalars().all()
    return {"requests": [
        {"id": r.id, "requester_id": r.requester_id, "scope": r.scope,
         "reason": r.reason, "status": r.status,
         "created_at": r.created_at.isoformat() if r.created_at else None}
        for r in rows
    ]}


@router.post("/{course_id}/access-requests/{request_id}/decide", summary="审批访问申请")
async def decide_access_request(
    course_id: str,
    request_id: int,
    body: DecideBody,
    me: CurrentUser = Depends(require_course_owner),
    db: AsyncSession = Depends(get_db),
):
    req = (
        await db.execute(
            select(CourseAccessRequest).where(
                CourseAccessRequest.id == request_id,
                CourseAccessRequest.course_id == course_id,
            )
        )
    ).scalar_one_or_none()
    if req is None:
        raise HTTPException(status_code=404, detail="申请不存在")
    if req.status != "pending":
        raise HTTPException(status_code=409, detail=f"该申请已处理（{req.status}）")

    req.status = "approved" if body.approve else "rejected"
    req.decided_by = me.id
    req.decided_at = datetime.utcnow()

    if body.approve:
        # 同意即落授权，之后访问走正常的 grant 判定
        row = (
            await db.execute(
                select(CourseGrant).where(
                    CourseGrant.course_id == course_id,
                    CourseGrant.grantee_id == req.requester_id,
                    CourseGrant.scope == req.scope,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            db.add(CourseGrant(course_id=course_id, grantee_id=req.requester_id,
                               scope=req.scope, granted_by=me.id))
        else:
            row.revoked_at = None
            row.granted_by = me.id

    await db.commit()
    return {"ok": True, "id": req.id, "status": req.status}
