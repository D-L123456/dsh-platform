"""5C 联网调研作业（课 / 赛 / 证 / 研 / 岗）。

为什么做成"作业"而不是一个同步接口
--------------------------------
一次调研 = 十几组联网检索 + 4 次模型归类 + 1 次门槛映射，全程两三分钟。
同步接口只能让老师盯着一个转圈，看不到中间发生了什么：
搜了哪些词、命中了哪些链接、哪一类归出了几条。

所以拆成四步、每步都往外报：

    ① 联网检索   按类别生成检索式，抓公开网页，链接实时进入"命中链接"
    ② 模型归类   只拿第①步的真实材料做归纳，每条必须带来源 URL
    ③ 映射门槛   把条目对到本课的能力维度，产出 requirements / weights
    ④ 写入看板   前端把结果并进草稿区，老师确认后点保存才落库

接口：
    POST /admin/{cid}/5c/discover        启动，立刻返回 job_id
    GET  /admin/{cid}/5c/discover/{jid}  轮询：步骤 / 进度 / 日志 / 链接 / 条目
    POST /admin/{cid}/5c/discover/{jid}/cancel

并发：同一门课同时只允许一个作业在跑（再点就复用正在跑的那个）。
"""

from __future__ import annotations

import asyncio
import copy
import logging
import time
import uuid
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from app.services.agents.outcome import CATEGORY_LABEL, CATEGORIES, OutcomeAgent
from app.services.search import SearchUnavailable

logger = logging.getLogger(__name__)

#: 内存里最多留多少个作业供轮询（够翻回上一次结果就行）
MAX_JOBS = 24
#: 日志 / 链接的展示上限，防止跑一本书的调研把内存撑起来
MAX_LOGS = 240
MAX_LINKS = 200

JOBS: Dict[str, Dict[str, Any]] = {}
_TASKS: Dict[str, "asyncio.Task[Any]"] = {}
_RUNNING: Dict[str, str] = {}  # course_id -> job_id

STEPS: List[Dict[str, str]] = [
    {"id": "search", "label": "联网检索", "hint": "按类别生成检索式，抓公开网页"},
    {"id": "analyze", "label": "模型归类", "hint": "从材料里提取条目，逐条带来源"},
    {"id": "map", "label": "映射门槛", "hint": "对到本课能力维度，给出阈值"},
    {"id": "done", "label": "写入看板", "hint": "并进草稿区，确认后再保存"},
]

#: 课程目标由老师自己定，联网调研不做这一类
RESEARCH_CATS = [c for c in CATEGORIES if c != "course"]


def _host(url: str) -> str:
    try:
        h = urlparse(url).hostname or ""
        return h[4:] if h.startswith("www.") else h
    except Exception:  # noqa: BLE001
        return ""


def _now() -> float:
    return time.time()


def _log(job: Dict[str, Any], text: str, kind: str = "info") -> None:
    job["logs"].append({"ts": _now(), "text": text, "kind": kind})
    if len(job["logs"]) > MAX_LOGS:
        del job["logs"][: len(job["logs"]) - MAX_LOGS]


def _new_job(course_id: str, subject: str, per_category: int) -> Dict[str, Any]:
    cats = {c: {"status": "pending", "links": 0, "items": 0} for c in RESEARCH_CATS}
    return {
        "id": "job-" + uuid.uuid4().hex[:10],
        "course_id": course_id,
        "subject": subject,
        "per_category": per_category,
        "status": "running",
        "step": "search",
        "pct": 2,
        "started_at": _now(),
        "finished_at": 0.0,
        "cancel": False,
        "logs": [],
        "links": [],
        "items": [],
        "cats": cats,
        "stats": {"queries": 0, "links": 0, "items": 0},
        "notes": "",
        "validation": None,
        "error": "",
        "steps": STEPS,
    }


def snapshot(job: Dict[str, Any]) -> Dict[str, Any]:
    """深拷贝再返回：作业线程随时在改这个字典，直接序列化会偶发
    "dictionary changed size during iteration"。"""
    return copy.deepcopy(job)


async def _run(
    job: Dict[str, Any],
    *,
    subject: str,
    dims: List[Dict[str, Any]],
    hints: List[str],
    audience: str,
    per_category: int,
) -> None:
    agent = OutcomeAgent()
    cats = RESEARCH_CATS
    gathered: Dict[str, list] = {}
    try:
        # ---------------- ① 联网检索 ----------------
        job["step"] = "search"
        _log(job, f"开始调研「{subject}」，共 {len(cats)} 类目标")

        def make_hooks(cat: str):
            def hooks(kind: str, *args: Any) -> None:
                if kind == "query":
                    q, n = args[0], args[1]
                    job["stats"]["queries"] += 1
                    _log(job, f"检索「{q}」→ {n} 条")
                elif kind == "links":
                    fresh = args[0]
                    for r in fresh:
                        job["links"].append(
                            {
                                "title": r.title[:90],
                                "url": r.url,
                                "host": _host(r.url),
                                "snippet": r.snippet[:180],
                                "category": cat,
                            }
                        )
                    if len(job["links"]) > MAX_LINKS:
                        del job["links"][: len(job["links"]) - MAX_LINKS]
                    job["stats"]["links"] = len(job["links"])
                    job["cats"][cat]["links"] += len(fresh)
                    # 检索阶段一格一格往前挪：不然前 25 秒进度条一直停在 2%，
                    # 看起来像卡住了（真实进度只有每类检索完才跳一次）
                    job["pct"] = max(job["pct"], min(40, 5 + job["stats"]["queries"]))
                elif kind == "error":
                    _log(job, f"检索失败「{args[0]}」：{args[1]}", "warn")

            return hooks

        for i, cat in enumerate(cats):
            if job["cancel"]:
                raise asyncio.CancelledError
            label = CATEGORY_LABEL.get(cat, cat)
            job["cats"][cat]["status"] = "searching"
            _log(job, f"检索「{label}」…")
            try:
                gathered[cat] = await agent._gather(subject, cat, hints, hooks=make_hooks(cat))
                _log(job, f"「{label}」命中 {len(gathered[cat])} 条链接", "ok")
            except SearchUnavailable as exc:
                gathered[cat] = []
                job["cats"][cat]["status"] = "failed"
                _log(job, f"「{label}」没搜到结果：{exc}", "warn")
            job["cats"][cat]["status"] = "searched" if gathered.get(cat) else "failed"
            job["pct"] = 6 + int(36 * (i + 1) / len(cats))

        if not any(gathered.values()):
            raise RuntimeError(
                "四类都没搜到可用链接。检查网络或搜索 API（TAVILY_API_KEY / SERPER_API_KEY / BOCHA_API_KEY）。"
            )

        # ---------------- ② 模型归类 ----------------
        job["step"] = "analyze"
        items: List[Dict[str, Any]] = []
        seen_titles: set[str] = set()
        notes: List[str] = []
        for i, cat in enumerate(cats):
            if job["cancel"]:
                raise asyncio.CancelledError
            label = CATEGORY_LABEL.get(cat, cat)
            results = gathered.get(cat) or []
            if not results:
                job["cats"][cat]["status"] = "failed"
                job["cats"][cat]["items"] = 0
                continue
            job["cats"][cat]["status"] = "structuring"
            _log(job, f"归类「{label}」的 {len(results)} 条材料…")
            try:
                got = await agent._structure_category(
                    subject, cat, results,
                    min_items=per_category, dims=dims, audience=audience,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("归类 %s 失败：%s", cat, exc)
                got = []
                notes.append(f"{label}：归类失败（{str(exc)[:60]}）")
                job["cats"][cat]["status"] = "failed"
                _log(job, f"「{label}」归类失败：{str(exc)[:80]}", "warn")
            else:
                job["cats"][cat]["status"] = "done"
                if len(got) < per_category:
                    notes.append(f"{label}：只归出 {len(got)} 条（目标 {per_category} 条）")

            added = 0
            for it in got:
                key = str(it.get("title", "")).strip()
                if not key or key in seen_titles:
                    continue
                seen_titles.add(key)
                items.append(it)
                added += 1
            job["cats"][cat]["items"] = added
            job["items"] = list(items)  # 每类完成就下发，前端立刻能看到
            job["stats"]["items"] = len(items)
            job["pct"] = 42 + int(44 * (i + 1) / len(cats))
            _log(job, f"「{label}」归类出 {added} 条", "ok" if added else "warn")

        if not items:
            raise RuntimeError("有链接但没有归出任何条目，模型可能只给了空结果。可再试一次。")

        # ---------------- ③ 映射门槛 ----------------
        job["step"] = "map"
        _log(job, f"把 {len(items)} 条目标对到能力维度…")
        max_dim = {d["id"]: 100 for d in dims}
        mapped = await agent.map_requirements(subject, items, dims, max_dim_score=max_dim)
        if job["cancel"]:
            raise asyncio.CancelledError
        job["items"] = mapped
        job["stats"]["items"] = len(mapped)
        job["validation"] = agent.validate_outcomes(mapped, max_dim, dims)
        job["pct"] = 96
        _log(job, "门槛映射完成", "ok")

        # ---------------- ④ 完成 ----------------
        job["notes"] = "；".join(notes)
        job["step"] = "done"
        job["status"] = "done"
        job["pct"] = 100
        _log(job, f"完成：{len(mapped)} 条已加入看板，确认后点「保存修改」", "ok")
    except asyncio.CancelledError:
        job["status"] = "cancelled"
        job["step"] = "done"
        job["pct"] = 100
        _log(job, "已停止（已归出的条目仍留在看板草稿里）", "warn")
    except Exception as exc:  # noqa: BLE001
        logger.exception("5C 调研作业失败")
        job["status"] = "error"
        job["error"] = str(exc)[:400]
        _log(job, f"调研中断：{str(exc)[:200]}", "warn")
    finally:
        job["finished_at"] = _now()
        for cat in RESEARCH_CATS:
            if job["cats"][cat]["status"] in ("searching", "structuring"):
                job["cats"][cat]["status"] = "done"
        if _RUNNING.get(job["course_id"]) == job["id"]:
            _RUNNING.pop(job["course_id"], None)
        _TASKS.pop(job["id"], None)


def start(
    course_id: str,
    subject: str,
    *,
    dims: List[Dict[str, Any]],
    hints: Optional[List[str]] = None,
    audience: str = "本科生",
    per_category: int = 3,
) -> tuple[Dict[str, Any], bool]:
    """启动（或复用）一门课的调研作业，返回 (job, 是否复用)。"""
    running_id = _RUNNING.get(course_id)
    if running_id:
        old = JOBS.get(running_id)
        if old and old["status"] == "running":
            return old, True

    job = _new_job(course_id, subject, per_category)
    JOBS[job["id"]] = job
    _RUNNING[course_id] = job["id"]
    _prune()

    task = asyncio.create_task(
        _run(
            job,
            subject=subject,
            dims=dims,
            hints=hints or [],
            audience=audience,
            per_category=per_category,
        )
    )
    _TASKS[job["id"]] = task
    return job, False


def get(course_id: str, job_id: str) -> Optional[Dict[str, Any]]:
    job = JOBS.get(job_id)
    if not job or job["course_id"] != course_id:
        return None
    return job


def cancel(course_id: str, job_id: str) -> bool:
    job = get(course_id, job_id)
    if not job or job["status"] != "running":
        return False
    job["cancel"] = True
    return True


def latest(course_id: str) -> Optional[Dict[str, Any]]:
    """该课最近一次作业（前端进页面时用来恢复"上次调研到哪了"）。"""
    mine = [j for j in JOBS.values() if j["course_id"] == course_id]
    return max(mine, key=lambda j: j["started_at"]) if mine else None


def _prune() -> None:
    if len(JOBS) <= MAX_JOBS:
        return
    for jid, _ in sorted(JOBS.items(), key=lambda kv: kv[1]["started_at"])[
        : len(JOBS) - MAX_JOBS
    ]:
        if JOBS[jid]["status"] == "running":
            continue
        JOBS.pop(jid, None)
