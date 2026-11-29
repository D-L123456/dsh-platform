from fastapi import FastAPI, Response
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.core.config import settings
from app.core.database import engine, Base
# 旧的「数据库课专用」路由（task / knowledge / leaderboard / textbook / egg / report）已下线：
# 它们的数据全部写死在 user_tasks / challenge_reports 这类老表里，换学科包就不成立。
# 学科通用版对应能力在 submission / courses / admin / report_pack 里。
from app.api.v1 import user, ai, sql, auth, classes
from app.api.v1 import courses, question_types, submission, admin, enrollments, report_pack, course_center, growth
from app.api.v1 import material, kb, recommend, swarm
import logging
import os

logger = logging.getLogger(__name__)

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    openapi_url=f"{settings.API_V1_STR}/openapi.json"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)

app.include_router(auth.router, prefix=f"{settings.API_V1_STR}/auth", tags=["auth"])
app.include_router(user.router, prefix=f"{settings.API_V1_STR}/user", tags=["user"])
app.include_router(ai.router, prefix=f"{settings.API_V1_STR}/ai", tags=["ai"])
app.include_router(sql.router, prefix=f"{settings.API_V1_STR}/sql", tags=["sql"])
app.include_router(classes.router, prefix=f"{settings.API_V1_STR}/classes", tags=["classes"])

# ---- 学科通用平台新增（学科包驱动，与旧 SQL 专用接口并存） ----
app.include_router(courses.router, prefix=f"{settings.API_V1_STR}/courses", tags=["courses"])
app.include_router(
    question_types.router, prefix=f"{settings.API_V1_STR}/question-types", tags=["question-types"]
)
app.include_router(submission.router, prefix=f"{settings.API_V1_STR}/submit", tags=["submission"])
app.include_router(admin.router, prefix=f"{settings.API_V1_STR}/admin", tags=["admin"])
app.include_router(material.router, prefix=f"{settings.API_V1_STR}/material", tags=["material"])
# 课程知识库：教材正文 + 能力图谱 + 章节结构的检索层（AI 助学引用它作答）
app.include_router(kb.router, prefix=f"{settings.API_V1_STR}/kb", tags=["kb"])
app.include_router(enrollments.router, prefix=f"{settings.API_V1_STR}/enrollments", tags=["enrollments"])
# 课程中心：选课中心（/catalog/courses）与我的课程（/me/courses）
app.include_router(course_center.catalog_router,
                   prefix=f"{settings.API_V1_STR}/catalog", tags=["catalog"])
app.include_router(course_center.me_router,
                   prefix=f"{settings.API_V1_STR}/me", tags=["me"])
# 学科包版 AI 闯关报告（/reports/course/{course}），与老的 /reports/user/* 并存
app.include_router(report_pack.router, prefix=f"{settings.API_V1_STR}/reports", tags=["reports"])
app.include_router(growth.router, prefix=f"{settings.API_V1_STR}/growth", tags=["growth"])
# 5C 智能推荐：按学生真实学情 + 课程包内 5C 目标做流式个性化建议
app.include_router(recommend.router, prefix=f"{settings.API_V1_STR}/recommend", tags=["recommend"])
# 5C 专家团：3 角色 × 4 个 C 的蜂群协作，入场探查 / 思考链 / 评审报告（SSE）
app.include_router(swarm.router, prefix=f"{settings.API_V1_STR}/swarm", tags=["swarm"])

static_dir = os.path.join(os.path.dirname(__file__), "..", "static")
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

gx_dir = os.path.join(os.path.dirname(__file__), "..", "..", "competition")

if os.path.exists(gx_dir):
    app.mount("/gx", StaticFiles(directory=gx_dir), name="gx")

dist_dir = os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist")
if os.path.exists(dist_dir):
    _assets = os.path.join(dist_dir, "assets")
    _textures = os.path.join(dist_dir, "textures")
    if os.path.exists(_assets):
        app.mount("/assets", StaticFiles(directory=_assets), name="assets")
    if os.path.exists(_textures):
        app.mount("/textures", StaticFiles(directory=_textures), name="textures")


@app.get("/")
async def root():
    index_path = os.path.join(dist_dir, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": f"{settings.PROJECT_NAME} API", "version": settings.VERSION, "docs": "/docs"}


@app.get("/health")
async def health():
    """健康检查 + 运行时能力自述（前端/运维据此判断哪些题型可用）。"""
    from app.services.packs import get_store
    from app.services.runtime import runtime_status
    from app.services.search import search_status

    try:
        courses = get_store().list_ids()
    except Exception:  # noqa: BLE001
        courses = []
    return {
        "status": "ok",
        "version": settings.VERSION,
        "courses": courses,
        "runtime": runtime_status(),
        "search": search_status(),
    }


_dist_root_files = {"favicon.svg", "ai-avatar.png", "report-preview.html",
                    "5a5e1d70b0581a5034d2630a409255f.png"}


@app.get("/{full_path:path}")
async def spa_fallback(full_path: str):
    """单端口部署：未命中的路径一律回退到 index.html，交给前端路由。

    旧实现是 `/{filename}`，只匹配**单段**路径，导致 `/play/math-g1`
    这类深链在刷新时 404（用户直接访问/刷新页面就白屏）。这里改成多段通配。

    注意：`/api/**` 不能被回退成 HTML —— 否则前端拿到 200 的 HTML，
    比 404 更难排查。
    """
    if full_path in _dist_root_files:
        fp = os.path.join(dist_dir, full_path)
        if os.path.isfile(fp):
            return FileResponse(fp)

    if full_path.startswith("api/"):
        return Response(status_code=404)

    index_path = os.path.join(dist_dir, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return Response(status_code=404)


@app.on_event("startup")
async def create_tables():
    """建表，并报告平台表实际落在哪个 schema。

    通用模板默认 DB_SCHEMA=public。如果检测到别的 schema 里已经存在 users 表
    （典型情况：从旧版本迁移过来，表还在 bank_schema），这里明确提示该改哪个配置 ——
    否则会静默新建一套空表，让人以为数据丢了。
    """
    from sqlalchemy import text

    try:
        async with engine.connect() as conn:
            rows = await conn.execute(
                text("SELECT table_schema FROM information_schema.tables WHERE table_name = 'users'")
            )
            existing = sorted({r[0] for r in rows})
        if existing and settings.DB_SCHEMA not in existing:
            logger.warning(
                "检测到 users 表在 %s，但当前 DB_SCHEMA=%s。"
                "若是存量部署，请在 .env 中设置 DB_SCHEMA=%s 后重启；"
                "若是全新建库，可忽略本提示。",
                existing, settings.DB_SCHEMA, existing[0],
            )
        else:
            logger.info("平台数据 schema = %s", settings.DB_SCHEMA)
    except Exception as exc:  # noqa: BLE001 - 诊断失败不应阻止启动
        logger.warning("schema 诊断跳过：%s", exc)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # 课程归属：补列 + 把 packs/*.yaml 登记进 courses 表。
    # 不做这一步，升级后的所有课程都没有 owner —— 谁都编辑不了。
    from app.core.database import AsyncSessionLocal
    from app.services.course_registry import ensure_course_columns, sync_courses

    await ensure_course_columns(engine)
    try:
        async with AsyncSessionLocal() as db:
            report = await sync_courses(db)
        logger.info(
            "课程归属就绪：新建 %s 个 %s，更新 %s 个，无归属 %s 个",
            len(report.get("created") or []), report.get("created") or [],
            len(report.get("updated") or []), len(report.get("orphan") or []),
        )
        if report.get("orphan"):
            logger.warning("以下学科包没有可用归属人，请设置 COURSE_DEFAULT_OWNER：%s",
                           report["orphan"])
    except Exception as exc:  # noqa: BLE001 - 同步失败不阻断启动
        logger.warning("课程归属同步失败（可稍后手动重跑）：%s", exc)

    # 知识库索引冷启动预热：大教材首次 build_index 要读 1873 段教材块 +
    # 2068 条向量（实测约 4 秒），恰好撞上老师/学生第一次打开图谱页最慢。
    # 放后台线程跑，服务先可用，索引随后就绪；失败只记日志。
    import asyncio

    def _warm_kb():
        from app.services import kb as kb_svc
        from app.services import material as mat_svc
        from app.services.packs import get_store

        store = get_store()
        try:
            summaries = store.list_summaries()
        except Exception:  # noqa: BLE001
            return
        for s in summaries:
            cid = s.get("id")
            if not cid or not mat_svc.chunks_path(cid).exists():
                continue
            try:
                kb_svc.stats(cid, store.load(cid))
            except Exception as exc:  # noqa: BLE001
                logger.warning("知识库预热失败（%s）：%s", cid, exc)

    asyncio.create_task(asyncio.to_thread(_warm_kb))