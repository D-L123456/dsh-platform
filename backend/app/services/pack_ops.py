"""学科包读写的唯一入口（HTTP 端点与后台作业共用）。

为什么单拉一层：教材导入改成了后台作业，作业里没有 HTTP 上下文，
既不能抛 `HTTPException`，也不该反过来 import `app.api`。把「加载 → 校验 → 落盘」
和「按课程串行化的锁」收在这里：

- API 层把 `PackEditError` 翻译成 404 / 422 / 409；
- 后台作业把同一个异常翻译成任务失败原因。

两边改的必须是同一份实现 —— 否则作业写进来的包跳过了 Pydantic 强校验，
老师下次打开工作台会看到一份读不出来的课程。
"""

from __future__ import annotations

import asyncio
from typing import Any, Dict

from app.schemas.pack import SubjectPack
from app.services.packs import PackError, PackNotFound, get_store


class PackEditError(Exception):
    """编辑学科包失败。`status` 让 API 层直接映射成 HTTP 状态码。"""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status
        self.message = message


def load_for_edit(course_id: str) -> SubjectPack:
    """加载学科包用于**编辑**。

    注意：这里必须深拷贝。PackStore.load() 会按 mtime 缓存 SubjectPack 实例，
    而写接口都是「就地改对象 → 重新校验 → 落盘」。如果直接改缓存实例，
    一旦校验失败，改动已经留在缓存里了 —— 下一个 GET 会读到未落盘的脏数据。
    """
    try:
        pack = get_store().load(course_id)
    except PackNotFound:
        raise PackEditError(f"学科包不存在：{course_id}", 404)
    except PackError as exc:
        raise PackEditError(str(exc), 422)
    return pack.model_copy(deep=True)


def save_pack(pack: SubjectPack, course_id: str) -> Dict[str, Any]:
    """重新校验后落盘；校验失败抛 PackEditError（带可读原因）。"""
    try:
        # 用 Pydantic 重新校验一次（例如老师改了权重导致不归一化时会被自动修正）
        pack = SubjectPack.model_validate(pack.model_dump())
    except Exception as exc:  # noqa: BLE001
        raise PackEditError(f"学科包校验失败：{exc}", 422)
    try:
        # 必须显式传 course_id：不传时 PackStore 用 pack.course.id 决定文件名，
        # 两者一旦不一致（复制/改 id 得到的包）就会写进另一门课。
        get_store().save(pack, course_id=course_id)
    except PackError as exc:
        raise PackEditError(str(exc), 422)
    return {"ok": True, "stats": pack.stats(), "rev": rev_of(course_id)}


def rev_of(course_id: str) -> str:
    """学科包的版本号：直接用 YAML 文件的 mtime_ns（save 后必变）。"""
    try:
        return str(get_store().path_of(course_id).stat().st_mtime_ns)
    except Exception:  # noqa: BLE001
        return ""


def remove_nodes(pack: SubjectPack, ids) -> int:
    """从知识图谱删一批节点：连带关系边与任务引用（防挂空）。

    调用方负责圈定删除范围（比如只删「来自教材」标记的导入产物），
    这里不做业务判断，只保证删得干净、引用不留悬空。返回实际删除数。
    """
    doomed = {i for i in ids if i}
    if not doomed:
        return 0
    before = len(pack.knowledge.nodes)
    pack.knowledge.nodes = [n for n in pack.knowledge.nodes if n.id not in doomed]
    removed = before - len(pack.knowledge.nodes)
    if not removed:
        return 0
    pack.knowledge.edges = [
        e for e in pack.knowledge.edges if e.source not in doomed and e.target not in doomed
    ]
    for lv in pack.levels:
        for t in lv.tasks:
            if t.knowledge_nodes:
                t.knowledge_nodes = [k for k in t.knowledge_nodes if k not in doomed]
    tnm = pack.knowledge.task_node_map
    for tid in list(tnm):
        kept = [k for k in tnm[tid] if k not in doomed]
        if kept:
            tnm[tid] = kept
        else:
            del tnm[tid]
    return removed


# --------------------------------------------------------------------------
# 并发保护：同一学科包的写操作串行
#
# 所有写操作都是「读整个学科包 → 改 → 写盘」，本身不是原子的：
# 两个老师同时保存 → 后写的整份覆盖先写的（丢改动）。
# 用按课程维度的 asyncio.Lock 串行化。
#
# 导入作业也要拿这把锁（而且要拿满全程）：它一跑几分钟，如果期间不锁，
# 老师在旁边点一次「保存」就会被作业的旧快照覆盖。
# --------------------------------------------------------------------------

_locks: Dict[str, asyncio.Lock] = {}


def lock_for(course_id: str) -> asyncio.Lock:
    lock = _locks.get(course_id)
    if lock is None:
        lock = asyncio.Lock()
        _locks[course_id] = lock
    return lock
