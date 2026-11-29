"""学科包存储与加载。

学科包以 YAML 落盘在 `packs/` 目录，文件名即 course_id。
支持：列出、加载（带 mtime 缓存）、保存（校验后写盘）、导出、删除。
"""

from __future__ import annotations

import shutil
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from app.schemas.pack import SubjectPack


class PackError(Exception):
    """学科包读写/校验错误。"""


class PackNotFound(PackError):
    pass


@dataclass
class _CacheEntry:
    mtime: float
    pack: SubjectPack


class PackStore:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._cache: Dict[str, _CacheEntry] = {}
        self._lock = threading.Lock()

    # ---------- 路径 ----------

    def path_of(self, course_id: str) -> Path:
        safe = self._safe_id(course_id)
        return self.root / f"{safe}.yaml"

    @staticmethod
    def _safe_id(course_id: str) -> str:
        cid = (course_id or "").strip()
        if not cid or not all(c.isalnum() or c in "-_" for c in cid):
            raise PackError(f"非法学科包标识：{course_id!r}（只允许字母数字与 -_）")
        return cid

    # ---------- 读 ----------

    def exists(self, course_id: str) -> bool:
        try:
            return self.path_of(course_id).is_file()
        except PackError:
            return False

    def list_ids(self) -> List[str]:
        return sorted(p.stem for p in self.root.glob("*.yaml") if not p.name.startswith("_"))

    def load(self, course_id: str, *, use_cache: bool = True) -> SubjectPack:
        path = self.path_of(course_id)
        if not path.is_file():
            raise PackNotFound(f"学科包不存在：{course_id}")
        mtime = path.stat().st_mtime
        with self._lock:
            hit = self._cache.get(course_id)
            if use_cache and hit and hit.mtime == mtime:
                # 必须返回副本：调用方（后台编辑、教材导入、批量脚本）会就地修改 pack，
                # 直接交出缓存对象会让"没有保存的改动"污染之后所有读取。
                return hit.pack.model_copy(deep=True)
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            raise PackError(f"YAML 解析失败：{exc}") from exc
        try:
            pack = SubjectPack.model_validate(raw)
        except Exception as exc:
            raise PackError(f"学科包校验失败：{exc}") from exc
        with self._lock:
            self._cache[course_id] = _CacheEntry(mtime=mtime, pack=pack)
        return pack.model_copy(deep=True)

    def list_summaries(self) -> List[Dict[str, Any]]:
        out = []
        for cid in self.list_ids():
            try:
                pack = self.load(cid)
            except PackError as exc:
                out.append({"id": cid, "name": cid, "error": str(exc)})
                continue
            out.append(
                {
                    "id": pack.course.id,
                    "name": pack.course.name,
                    "direction": pack.course.direction,
                    "description": pack.course.description,
                    "theme": pack.course.theme.model_dump(),
                    "stats": pack.stats(),
                    "updated_at": datetime.fromtimestamp(
                        self.path_of(cid).stat().st_mtime, tz=timezone.utc
                    ).isoformat(),
                }
            )
        return out

    # ---------- 写 ----------

    def save(self, pack: SubjectPack, *, course_id: Optional[str] = None) -> Path:
        cid = course_id or pack.course.id
        path = self.path_of(cid)
        if path.exists():
            backup = path.with_suffix(f".yaml.bak")
            shutil.copyfile(path, backup)
        data = pack.model_dump(mode="json", exclude_none=True)
        header = (
            f"# 学科包：{pack.course.name}（{cid}）\n"
            f"# 由 DSH 学科通用平台管理；可视化编辑请使用老师后台，勿手工破坏结构。\n\n"
        )
        tmp = path.with_suffix(".yaml.tmp")
        tmp.write_text(
            header + yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=120),
            encoding="utf-8",
        )
        tmp.replace(path)
        with self._lock:
            self._cache.pop(cid, None)
        return path

    def delete(self, course_id: str) -> bool:
        path = self.path_of(course_id)
        if not path.is_file():
            return False
        path.unlink()
        # 备份与临时文件要一起删：只删主文件的话，删掉的学科包还整份躺在 packs/ 里
        # （save() 每次写都会留一份 .yaml.bak），既占地方又会被目录扫描当成学科包。
        for suffix in (".yaml.bak", ".yaml.tmp"):
            leftover = path.with_suffix(suffix)
            if leftover.is_file():
                leftover.unlink()
        with self._lock:
            self._cache.pop(course_id, None)
        return True

    def duplicate(self, course_id: str, new_id: str, new_name: Optional[str] = None) -> SubjectPack:
        pack = self.load(course_id)
        clone = pack.model_copy(deep=True)
        clone.course.id = self._safe_id(new_id)
        if new_name:
            clone.course.name = new_name
        else:
            clone.course.name = f"{pack.course.name}（副本）"
        self.save(clone)
        return clone


# --------------------------------------------------------------------------
# 单例
# --------------------------------------------------------------------------

_DEFAULT_ROOT = Path(__file__).resolve().parents[3] / "packs"
_store: Optional[PackStore] = None


def get_store() -> PackStore:
    global _store
    if _store is None:
        _store = PackStore(_DEFAULT_ROOT)
    return _store


def set_root(root: Path) -> None:
    """测试用：切换学科包根目录。"""
    global _store
    _store = PackStore(root)
