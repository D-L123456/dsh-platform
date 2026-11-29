"""教材导入作业：把「上传 → 解析 → AI 划分 → 挂资源 → 落结构」做成老师看得见的进度。

为什么要作业化
------------
一本 300 页 Word + AI 划分，实测 40~120 秒；整本 PDF 更久。同步接口在这段时间里
只有一个转圈：老师不知道是在读文件、在调模型，还是已经卡死 —— 也就没法判断
"要不要重传"。所以拆成三件事：

- `start()`  收文件、起 asyncio 任务，立刻返回 job_id（上传本身只花几百毫秒）
- `state()`  秒回：跑到第几步、第几 %、每一步的结论、最近日志
- 前端 900ms 轮一次，逐条点亮步骤

步骤同时承担"解释"职责：不只报百分比，还要说清这一步读到了什么
（`96 节 · 12 章`）、AI 到底动没动手（`AI 覆盖 96/96 个小节，规则只到 61%`）。
老师最常问的"AI 现在在干嘛"，答案就在当前步的 detail 和日志里。

并发：同一门课同时只允许一个作业。再点导入会复用正在跑的那个，
避免两次导入同时写同一个学科包。
"""

from __future__ import annotations

import asyncio
import copy
import json
import logging
import os
import tempfile
import time
import uuid
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.schemas.pack import KnowledgeNode
from app.services import pack_ops
from app.services import textbook as tb
from app.services.agents import ContentAgent
from app.services.textbook_formats import parse_any

logger = logging.getLogger(__name__)

#: 内存里最多留多少个作业供轮询（够翻回上一次导入就行）
MAX_JOBS = 24
MAX_LOGS = 120

#: 步骤表。base/cap 用来给进度条分段：AI 划分那一步跨度最大，
#: 因为它最慢，不能让数字卡在 46% 一动不动。
STEPS: List[Dict[str, Any]] = [
    {"id": "receive", "label": "接收文件", "hint": "校验格式，暂存原件", "base": 2, "cap": 6},
    {"id": "parse", "label": "解析文档", "hint": "抽出正文与章 / 节标题", "base": 6, "cap": 26},
    {"id": "split", "label": "切分小节", "hint": "长文没有章节时按知识点重新分段", "base": 26, "cap": 46},
    {"id": "divide", "label": "划分知识点", "hint": "一章一点，同名知识点直接复用", "base": 46, "cap": 74},
    {"id": "attach", "label": "挂教材资源", "hint": "每个小节挂到对应知识点上", "base": 74, "cap": 84},
    {"id": "graph", "label": "生成图谱", "hint": "写章节结构，画布可直接浏览", "base": 84, "cap": 93},
    {"id": "library", "label": "存入教材库", "hint": "导入后随时能翻原文", "base": 93, "cap": 99},
]

#: 每步开始时的说明：老师看到的第一句"AI 在做什么"，不能是"处理中…"
PARSE_HINT = {
    ".pdf": "正在读 PDF 的文字层（有文字层的页直接取字，不跑 OCR）",
    ".docx": "正在解压 .docx，按标题样式认章 / 节",
    ".doc": "正在解析 .doc（先直读正文，读不全时借本机 Word 转一次）",
    ".md": "正在按 Markdown 标题切章 / 节",
    ".markdown": "正在按 Markdown 标题切章 / 节",
    ".txt": "正在按纯文本标题行切节",
}

JOBS: Dict[str, Dict[str, Any]] = {}
_TASKS: Dict[str, "asyncio.Task[Any]"] = {}
_RUNNING: Dict[str, str] = {}  # course_id -> job_id


class TextbookImportError(Exception):
    """导入过程中可预期的失败（文件为空、格式不支持…），message 直接给老师看。"""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


# --------------------------------------------------------------------------
# 小工具
# --------------------------------------------------------------------------

def _now() -> float:
    return time.time()


def _human(size: int) -> str:
    n = float(size or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def _secs(t0: float) -> str:
    d = _now() - t0
    return f"用时 {d:.1f} 秒" if d < 60 else f"用时 {int(d // 60)} 分 {int(d % 60)} 秒"


def _covered(draft: Dict[str, Any]) -> int:
    """统计被分配掉的小节数（复用 + 新建）。"""
    sids = {sid for v in (draft.get("reuse_map") or {}).values() for sid in v}
    for node in (draft.get("new_nodes") or []):
        sids |= set(node.get("section_ids") or [])
    return len(sids)


def _step_ref(job: Dict[str, Any], sid: str) -> Dict[str, Any]:
    for st in job["steps"]:
        if st["id"] == sid:
            return st
    raise KeyError(sid)


def _begin(job: Dict[str, Any], sid: str) -> None:
    """进入某一步：标记 running，并把进度条推到这一步的起点。"""
    st = _step_ref(job, sid)
    st["state"] = "running"
    st["detail"] = ""
    job["step"] = sid
    job["pct"] = max(job["pct"], st["base"])
    job["step_at"] = _now()


def _finish(job: Dict[str, Any], sid: str, detail: str = "", state: str = "done") -> None:
    st = _step_ref(job, sid)
    st["state"] = state
    st["detail"] = detail
    job["pct"] = max(job["pct"], st["cap"])


def _log(job: Dict[str, Any], text: str, kind: str = "info") -> None:
    job["logs"].append({"ts": _now(), "text": text, "kind": kind})
    if len(job["logs"]) > MAX_LOGS:
        del job["logs"][: len(job["logs"]) - MAX_LOGS]


def _new_job(course_id: str, filename: str, size: int, suffix: str,
             replace: bool, divide_mode: str) -> Dict[str, Any]:
    return {
        "id": "imp-" + uuid.uuid4().hex[:10],
        "course_id": course_id,
        "filename": filename,
        "suffix": suffix,
        "size": size,
        "replace": replace,
        "divide_mode": divide_mode,
        "status": "running",
        "step": "receive",
        "pct": 0,
        "step_at": _now(),
        "started_at": _now(),
        "finished_at": 0.0,
        "steps": [dict(s, state="pending", detail="") for s in STEPS],
        "logs": [],
        "result": None,
        "error": "",
    }


def snapshot(job: Dict[str, Any]) -> Dict[str, Any]:
    """深拷贝再返回：作业随时在改这个字典，直接序列化会偶发
    "dictionary changed size during iteration"。"""
    out = copy.deepcopy(job)
    out["step_seconds"] = round(max(0.0, _now() - job.get("step_at", 0)), 1)
    out["elapsed"] = round(max(0.0, (job.get("finished_at") or _now()) - job["started_at"]), 1)
    for st in out["steps"]:
        st.pop("base", None)
        st.pop("cap", None)
    return out


async def _tick(job: Dict[str, Any]) -> None:
    """当前步还没结论时，让进度条慢慢往前爬。

    没有这个，AI 划分那一两分钟里数字一动不动，看起来就像卡死了 ——
    哪怕后台其实一直在等模型返回。每步有 cap，不会越过下一步。
    """
    while job["status"] == "running":
        await asyncio.sleep(1.5)
        try:
            st = _step_ref(job, job["step"])
        except KeyError:
            continue
        if st["state"] == "running" and job["pct"] < st["cap"]:
            job["pct"] += 1


def _fail(job: Dict[str, Any], message: str) -> None:
    job["status"] = "error"
    job["error"] = message
    try:
        st = _step_ref(job, job["step"])
        st["state"] = "error"
        st["detail"] = message[:120]
    except KeyError:
        pass
    _log(job, message, "error")


# --------------------------------------------------------------------------
# 对外：启动 / 查询
# --------------------------------------------------------------------------

def running_for(course_id: str) -> Optional[Dict[str, Any]]:
    jid = _RUNNING.get(course_id)
    job = JOBS.get(jid) if jid else None
    return job if job and job["status"] == "running" else None


def start(
    course_id: str,
    *,
    filename: str,
    raw: bytes,
    replace: bool = True,
    divide_mode: str = "auto",
) -> Dict[str, Any]:
    """起一个导入作业，立刻返回快照（内含 job_id）。

    必须从事件循环里调用（端点内），内部用 `asyncio.create_task` 跑。
    """
    alive = running_for(course_id)
    if alive is not None:
        # 同一门课已经在导入：复用，别让两个作业同时写同一个学科包
        return snapshot(alive)

    suffix = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    job = _new_job(course_id, filename, len(raw), suffix, replace, (divide_mode or "auto").lower())
    JOBS[job["id"]] = job
    _RUNNING[course_id] = job["id"]

    task = asyncio.create_task(_run(job, raw))
    _TASKS[job["id"]] = task
    task.add_done_callback(lambda _t, jid=job["id"]: _TASKS.pop(jid, None))
    _prune()
    return snapshot(job)


def get(course_id: str, job_id: str) -> Optional[Dict[str, Any]]:
    job = JOBS.get(job_id)
    if job is None or job["course_id"] != course_id:
        return None
    return snapshot(job)


def latest(course_id: str) -> Optional[Dict[str, Any]]:
    """这门课最近一次导入（刷新页面后能接着看进度）。"""
    mine = [j for j in JOBS.values() if j["course_id"] == course_id]
    if not mine:
        return None
    return snapshot(max(mine, key=lambda j: j["started_at"]))


async def run_sync(
    course_id: str,
    *,
    filename: str,
    raw: bytes,
    replace: bool = True,
    divide_mode: str = "auto",
) -> Dict[str, Any]:
    """同步跑完整条流水线并直接返回结果（不建作业、不加锁）。

    ⚠️ 调用方必须**已经持有** `pack_ops.lock_for(course_id)`（同步上传接口的
    路由依赖就拿着它）。这里再 `async with` 同一把锁会死锁 —— asyncio.Lock 不可重入。
    """
    suffix = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    job = _new_job(course_id, filename, len(raw), suffix, replace, (divide_mode or "auto").lower())
    return await _pipeline(job, raw)


def _prune() -> None:
    if len(JOBS) <= MAX_JOBS:
        return
    done = sorted(
        (j for j in JOBS.values() if j["status"] != "running"),
        key=lambda j: j["started_at"],
    )
    for j in done[: max(0, len(JOBS) - MAX_JOBS)]:
        JOBS.pop(j["id"], None)


# --------------------------------------------------------------------------
# 作业主体
# --------------------------------------------------------------------------

async def _run(job: Dict[str, Any], raw: bytes) -> None:
    course_id = job["course_id"]
    ticker = asyncio.create_task(_tick(job))
    try:
        # 全程持锁：导入要几分钟，期间老师在旁边点一次「保存」，
        # 会被作业手里的旧快照整份覆盖（少几个知识点，且没人知道为什么）。
        async with pack_ops.lock_for(course_id):
            result = await _pipeline(job, raw)
        job["status"] = "done"
        job["pct"] = 100
        job["result"] = result
        _log(
            job,
            f"导入完成：{result['sections_count']} 节 · 新建 {result['nodes_created']} 个知识点"
            f" · 复用 {result['nodes_reused']} 个"
            + (
                f" · 清掉上一本 {result['nodes_removed']} 个"
                if result.get("nodes_removed")
                else ""
            )
            + (
                f" · 图谱 {result['structure_chapters']}"
                if result.get("structure_chapters")
                else ""
            ),
            "ok",
        )
    except TextbookImportError as exc:
        _fail(job, exc.message)
    except pack_ops.PackEditError as exc:
        _fail(job, exc.message)
    except asyncio.CancelledError:
        _fail(job, "导入被中断（服务重启）")
        raise
    except Exception as exc:  # noqa: BLE001
        logger.exception("教材导入作业失败：%s", job["id"])
        _fail(job, f"导入失败：{type(exc).__name__}: {exc}"[:240])
    finally:
        ticker.cancel()
        job["finished_at"] = _now()
        _RUNNING.pop(course_id, None)


def _parse_error_text(exc: Exception) -> str:
    """把解析器的异常翻成老师**能照着做**的一句话。

    解析器原始报错带临时文件路径（`...\\Temp\\tmpkpj6g5zr.pdf`），直接甩给老师
    既看不懂也不知道下一步该点哪里；`ValueError:` 这种类名更是不该出现在界面上。
    """
    raw = str(exc)
    if "没有可提取的文字层" in raw:
        return (
            "这份 PDF 里没有文字层（扫描版 / 纯图片）。"
            "请点右上角「识别整本」逐页 OCR，或换成 Word / 文本文件再导入。"
        )
    if "无法识别" in raw or "unsupported" in raw.lower():
        return "这个文件解析不了：请确认是正常的 .pdf / .docx / .doc / .md / .txt，而不是改了后缀的图片。"
    return f"解析失败：{raw.splitlines()[0][:160]}"


async def _pipeline(job: Dict[str, Any], raw: bytes) -> Dict[str, Any]:
    course_id = job["course_id"]
    filename = job["filename"]
    suffix = job["suffix"]
    divide_mode = job["divide_mode"]
    if divide_mode not in ("rule", "ai", "auto"):
        raise TextbookImportError("divide_mode 只支持 rule / ai / auto")

    tmp_path = ""
    try:
        # ---------------- ① 接收文件 ----------------
        _begin(job, "receive")
        _log(job, f"收到《{filename}》（{_human(job['size'])}），开始导入")
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(raw)
            tmp_path = tmp.name
        # 读课程包 = YAML 解析 + Pydantic 全量校验，一本教材的包实测 1.3 秒。
        # 直接在事件循环里跑，这段时间整站都卡着（进度条也不动），所以扔线程。
        pack = await asyncio.to_thread(pack_ops.load_for_edit, course_id)
        _finish(job, "receive", f"{_human(job['size'])} · {suffix.lstrip('.').upper()}")
        _log(
            job,
            f"课程「{pack.course.name}」现有 {len(pack.knowledge.nodes)} 个知识点，"
            "同名知识点会直接复用、不会重复建",
        )

        # ---------------- ② 解析文档 ----------------
        _begin(job, "parse")
        _log(job, PARSE_HINT.get(suffix, "正在抽取正文…"))
        t0 = _now()
        # 解析是纯 CPU/IO：扔线程跑，别把事件循环卡住（卡住的这几秒里，
        # 其他老师的请求全在排队，表现为"导入时整站转圈"）
        try:
            sections = await asyncio.to_thread(parse_any, tmp_path)
        except Exception as exc:  # noqa: BLE001
            logger.warning("教材解析失败（%s）：%s", suffix, exc)
            raise TextbookImportError(_parse_error_text(exc))
        if not sections:
            raise TextbookImportError(
                "文件里没抽到任何内容：扫描版 PDF 请先「识别整本」，Word 请确认正文不是整页图片"
            )
        chapters = {s.chapter.strip() for s in sections if (s.chapter or "").strip()}
        _finish(
            job,
            "parse",
            f"{len(sections)} 节" + (f" · {len(chapters)} 章" if chapters else ""),
        )
        _log(
            job,
            f"解析完成：{len(sections)} 节"
            + (f"、{len(chapters)} 章" if chapters else "（无章信息）")
            + f"（{_secs(t0)}）",
            "ok",
        )

        # ---------------- ③ 切分小节 ----------------
        # 纯文本没有章节结构时，切出来只有 1 节（标题还是文件名），
        # 后面无论规则还是 AI 分配都只能挂到 1 个知识点上 —— 看起来成功，
        # 实际整本挤在一点。这种情况要动的是"切"这一步。
        _begin(job, "split")
        used_ai = False
        ai_note = ""
        if not settings.INGEST_AI_MAP or divide_mode == "rule":
            _finish(job, "split", "已按关闭 AI 切分处理，沿用原文结构", state="skipped")
        elif not tb._looks_flat(sections):
            _finish(job, "split", f"文件自带 {len(sections)} 节，不需要重新切", state="skipped")
            _log(job, "文件自带章节结构，跳过「AI 重新分段」")
        else:
            _log(
                job,
                f"全文只有 1 节（约 {len(sections[0].content or '')} 字），"
                "交给 AI 按知识点重新分段…",
            )
            t_split = _now()
            ai_secs = await tb.ai_split_sections(sections[0].content, pack)
            if len(ai_secs) > 1:
                sections = ai_secs
                used_ai = True
                ai_note = f"AI 切分：把 1 节长文拆成 {len(ai_secs)} 个小节"
                _finish(job, "split", f"AI 拆成 {len(ai_secs)} 个小节")
                _log(job, f"{ai_note}（{_secs(t_split)}）", "ok")
            else:
                ai_note = "AI 切分未产生更细的划分，保留原文单节"
                _finish(job, "split", "AI 没切出更细的段落，保留单节", state="skipped")
                _log(job, ai_note, "warn")

        # ---------------- ④ 划分知识点 ----------------
        _begin(job, "divide")
        t_div = _now()
        agent = ContentAgent()
        draft = agent.divide_rule(pack=pack, sections=sections)
        total = max(1, len(sections))
        rule_cov = _covered(draft)
        _log(
            job,
            f"先按规则分：章标题 → 知识点，覆盖 {rule_cov}/{len(sections)} 个小节",
        )

        if divide_mode != "rule" and settings.INGEST_AI_MAP and (
            divide_mode == "ai" or rule_cov / total < 0.6
        ):
            # 这一句必须在 await 之前写进日志：它是模型调用期间老师唯一能看到的信息
            _log(
                job,
                f"AI 正在读 {len(sections)} 个小节的标题和正文开头，"
                "判断哪些该合成一个知识点、哪些属于已有知识点…",
            )
            try:
                ai_draft = await agent.divide(pack=pack, sections=sections)
                ai_cov = _covered(ai_draft)
                if ai_cov > rule_cov:
                    draft = ai_draft
                    used_ai = True
                    ai_note = (
                        f"AI 划分：覆盖 {ai_cov}/{total} 个小节"
                        f"（规则仅 {round(rule_cov / total * 100)}%）"
                    )
                    _log(job, ai_note, "ok")
                else:
                    ai_note = (
                        f"AI 划分未优于规则（规则覆盖 {round(rule_cov / total * 100)}%），"
                        "保留规则结果"
                    )
                    _log(job, ai_note, "warn")
            except Exception as exc:  # noqa: BLE001
                ai_note = f"AI 划分不可用，已降级为规则：{str(exc)[:80]}"
                _log(job, ai_note, "warn")
                logger.warning("教材导入 AI 划分失败，降级规则：%s", exc)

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

        _finish(job, "divide", f"新建 {len(merged)} 个 · 复用 {len(reuse_map)} 个")
        _log(
            job,
            f"知识点定稿：新建 {len(merged)} 个、复用 {len(reuse_map)} 个现有知识点"
            f"（{_secs(t_div)}）",
            "ok",
        )

        # ---------------- ⑤ 挂教材资源 ----------------
        _begin(job, "attach")
        sec_map = {s.id: s for s in sections}
        resources_by_node: Dict[str, List[Any]] = {}
        for node in merged:
            for sid in node["section_ids"]:
                if sid in sec_map:
                    resources_by_node.setdefault(node["id"], []).append(
                        tb.build_resource(course_id, sec_map[sid])
                    )
        for nid, sids in reuse_map.items():
            for sid in sids:
                if sid in sec_map:
                    resources_by_node.setdefault(nid, []).append(
                        tb.build_resource(course_id, sec_map[sid])
                    )

        # 先清本课程历史教材资源（幂等不堆叠），再建点、挂资源。
        # 换教材（replace）还要清掉**上一本生成的知识点**：导入产的节点描述统一带
        # 「来自教材」前缀（content.py 打标），没被新书同名复用的就删，连边和任务
        # 引用一起清，否则错教材的章会永远挂在图上（老师只能干瞪眼删不掉）。
        # 老师改过描述 = 视为自己的节点，不自动删；同名复用的保留，重传同一本
        # 教材时全部命中复用 → 一个都不删，幂等与任务绑定都不受影响。
        removed = 0
        nodes_removed = 0
        if job["replace"]:
            marker = "/api/v1/courses/" + course_id + "/textbook/"
            doomed: set[str] = {
                n.id
                for n in pack.knowledge.nodes
                if (n.description or "").startswith("来自教材") and n.id not in reuse_map
            }
            if doomed:
                nodes_removed = pack_ops.remove_nodes(pack, doomed)
                _log(job, f"换教材：清掉上一本生成的 {nodes_removed} 个知识点", "info")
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

        attached = sum(len(v) for v in resources_by_node.values())
        _finish(job, "attach", f"{attached} 个小节 → {len(resources_by_node)} 个知识点")
        _log(
            job,
            f"挂了 {attached} 个小节作为教材资源"
            + (f"，清掉上一版 {removed} 条旧教材资源" if removed else "，无旧资源需要清理"),
            "ok",
        )

        # ---------------- ⑥ 生成知识图谱 ----------------
        _begin(job, "graph")
        # 按教材章节补「章 → 节」层级：divide_rule 对"标题正好等于已有知识点"的小节
        # 走复用分支，不会建父节点，否则已有知识点会全部悬在顶层、章节点成为孤立兄弟。
        node_of_section: Dict[str, str] = {}
        for nid, sids in reuse_map.items():
            for sid in sids:
                node_of_section[sid] = nid
        for node in merged:
            for sid in node.get("section_ids") or []:
                node_of_section[sid] = node["id"]
        hierarchy = tb.apply_chapter_hierarchy(pack, sections, node_of_section)

        asset_path = tb.save_asset(course_id, sections, "upload")

        # 落教材结构（知识图谱画布的数据源）：不写这一步，老师会看到"已解析 N 节"
        # 但画布仍是空态 —— 解析成功了，页面上却什么都没发生。
        struct_note = ""
        try:
            from app.services import ocr_job

            chapters_out = tb.structure_from_sections(sections)
            (ocr_job.ocr_dir(course_id) / "structure.json").write_text(
                json.dumps({"chapters": chapters_out, "toc": []}, ensure_ascii=False, indent=1),
                encoding="utf-8",
            )
            struct_note = f"{len(chapters_out)} 章"
            _finish(job, "graph", f"{len(chapters_out)} 章 · {len(sections)} 节")
            _log(job, f"知识图谱已生成：{len(chapters_out)} 章 {len(sections)} 节", "ok")
        except Exception as exc:  # noqa: BLE001
            logger.warning("教材结构落盘失败（不影响建点）：%s", exc)
            _finish(job, "graph", "结构落盘失败，但知识点已生成", state="skipped")
            _log(job, f"章节结构落盘失败：{str(exc)[:80]}（知识点仍已生成）", "warn")

        # ---------------- ⑦ 存入教材库 ----------------
        _begin(job, "library")
        material_note = ""
        try:
            from app.services import material as mat

            mat.ingest_file(course_id, filename or ("textbook" + suffix), raw, embed=False)
            info = mat.summarize(course_id)
            if info.get("kind") == "pdf":
                material_note = f"教材库已保存（{info.get('pages', 0)} 页）"
            else:
                material_note = f"教材库已保存（{info.get('chunks', 0)} 段）"
            _finish(job, "library", material_note.replace("教材库已保存", "已保存"))
            _log(job, material_note + "，导入后点「教材」能翻原文", "ok")
        except Exception as exc:  # noqa: BLE001
            logger.warning("教材入库失败（不影响建图）：%s", exc)
            material_note = "教材库保存失败，但知识点已生成"
            _finish(job, "library", material_note, state="skipped")
            _log(job, material_note, "warn")

        # 同理：落盘要约 1.6 秒，卡在循环上就是"点完导入整个站转圈"
        saved = await asyncio.to_thread(pack_ops.save_pack, pack, course_id)

        return {
            "ok": True,
            "filename": filename,
            "asset": str(asset_path),
            "divide_mode": "ai" if used_ai else "rule",
            "divide_note": ai_note,
            "sections_count": len(sections),
            "nodes_created": len(merged),
            "nodes_reused": len(reuse_map),
            "hierarchy": hierarchy,
            "resources_added": attached,
            "resources_removed": removed,
            "nodes_removed": nodes_removed,
            "material_note": material_note,
            "structure_chapters": struct_note,
            "unassigned_count": len(draft["unassigned"]),
            "sections_preview": [
                {"id": s.id, "title": s.title, "chapter": s.chapter, "excerpt": s.excerpt()}
                for s in sections[:30]
            ],
            "stats": saved.get("stats"),
        }
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except Exception:  # noqa: BLE001
                pass
