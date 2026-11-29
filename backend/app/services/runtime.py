"""实验运行时 —— 把题型插件的 `ctx.runtime` 接到真实执行环境。

设计目标
--------
- **学科包声明环境**：`env_templates` 里 `kind = database / python / node / none`，
  插件只拿 `env_id`，不关心后端怎么跑。
- **数据库题开箱可用**：直接复用既有的按用户隔离 schema 机制（`user_{id}`），
  天然做到学生之间互不污染。
- **代码题默认关闭**：任意代码执行是高危能力，必须显式开启
  （`.env` 里 `ENABLE_CODE_RUNTIME=true`），否则插件会收到明确的"环境不可用"，
  自动降级为文本比对而不是崩溃。
- **统一返回结构**：`{success, columns, rows, row_count, stdout, stderr, message, error, execution_time_ms}`，
  让 `sql_exec` / `code_run` 共用。
"""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.config import settings

logger = logging.getLogger(__name__)

def _flag(name: str, default: bool) -> bool:
    """先看进程环境变量，再看 .env（pydantic-settings 读进来的）。

    .env 里的值不会自动进 os.environ —— 早先这里只读 os.getenv，
    结果在 .env 里配了 ENABLE_CODE_RUNTIME=true 也永远false。
    """
    raw = os.getenv(name)
    if raw is not None:
        return raw.strip().lower() in ("1", "true", "yes", "on")
    return default


#: 代码执行后端。通用模板不该替采纳方决定信任模型，所以做成显式开关：
#:   off                —— 不执行（默认）
#:   local_teacher_only —— 只执行老师主动触发的"试跑参考解法"
#:   local              —— 学生提交也执行（本机子进程，**无沙箱**，仅限可信内网）
#: docker 等容器后端尚未接入，配了会明确报错而不是静默降级。
BACKENDS = ("off", "local_teacher_only", "local")
HOME_BACKEND = (os.getenv("RUNTIME_BACKEND") or getattr(settings, "RUNTIME_BACKEND", "off") or "off").strip().lower()


def _legacy_enabled() -> bool:
    """兼容旧配置 ENABLE_CODE_RUNTIME=true。只在 RUNTIME_BACKEND 没说清时生效。"""
    return _flag("ENABLE_CODE_RUNTIME", bool(getattr(settings, "ENABLE_CODE_RUNTIME", False)))


def _resolve_backend() -> str:
    if HOME_BACKEND in BACKENDS:
        # 旧开关打开而新配置仍是默认 off 时，按 local 处理（保持旧行为）
        if HOME_BACKEND == "off" and _legacy_enabled():
            return "local"
        return HOME_BACKEND
    return "invalid"


RUNTIME_BACKEND = _resolve_backend()

#: 兼容旧代码：ENABLE_CODE_RUNTIME 等价于"允许执行"（不管是不是只给老师）
ENABLE_CODE_RUNTIME = RUNTIME_BACKEND in ("local", "local_teacher_only")

#: 单次执行的最长墙钟时间（秒）
MAX_WALL_SECONDS = int(os.getenv("RUNTIME_MAX_SECONDS") or getattr(settings, "RUNTIME_MAX_SECONDS", 15) or 15)

#: 输出截断上限
MAX_OUTPUT_CHARS = 20000

#: 传给学生代码的环境变量白名单。
#:
#: 子进程**绝不能**继承 os.environ：此前这里是 `env={**os.environ, ...}`，学生提交
#: 一句 `import os; print(os.environ)` 就能拿到 JWT_SECRET（可伪造任意用户令牌）、
#: LLM_API_KEY、DATABASE_URL。注意这仍是"减少泄漏"，不是沙箱 —— 真正的隔离要靠
#: 容器（--network=none --read-only --user），见 docs/代码审查报告-2026-10-21.md P0-5。
_ENV_ALLOWLIST_POSIX = ("PATH", "LANG", "LC_ALL")
_ENV_ALLOWLIST_WIN = ("PATH", "SYSTEMROOT", "SYSTEMDRIVE", "COMSPEC", "PATHEXT", "WINDIR")
#: 工具链需要的非敏感变量（不含任何密钥）
_ENV_TOOLCHAIN = ("JAVA_HOME", "NODE_PATH")


def _sandbox_env(tmpdir: Path) -> Dict[str, str]:
    """构造子进程环境：只放行 shell 运行必需项 + 指向临时目录的 HOME/TMP。"""
    keys = _ENV_ALLOWLIST_WIN if os.name == "nt" else _ENV_ALLOWLIST_POSIX
    env = {k: os.environ[k] for k in keys if k in os.environ}
    env.update({k: os.environ[k] for k in _ENV_TOOLCHAIN if k in os.environ})
    env.update(
        {
            "PYTHONIOENCODING": "utf-8",
            "PYTHONUTF8": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "HOME": str(tmpdir),
            "USERPROFILE": str(tmpdir),
            "TMPDIR": str(tmpdir),
            "TMP": str(tmpdir),
            "TEMP": str(tmpdir),
        }
    )
    return env


def _json_safe(value: Any) -> Any:
    """把执行结果里的值转成可 JSON 序列化的形式（Decimal/date 等转字符串）。"""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    return str(value)


@dataclass
class ExecResult:
    success: bool = False
    columns: List[str] = field(default_factory=list)
    rows: List[List[Any]] = field(default_factory=list)
    row_count: int = 0
    stdout: str = ""
    stderr: str = ""
    message: str = ""
    error: Optional[str] = None
    execution_time_ms: float = 0.0
    #: 环境本身不可用（未配置 / 未启用），区别于"代码写错了"。
    #: 题型插件据此给出明确提示，而不是判成"测试用例没通过"。
    env_unavailable: bool = False

    def to_dict(self) -> Dict[str, Any]:
        # 结果集要能塞进判分详情回给前端，而 asyncpg 会给出 Decimal / datetime 等
        # 不可 JSON 序列化的对象（曾经导致提交接口 500）。统一转成 JSON 安全的标量：
        # 判分比对用的是字符串化后的值，因此这里的转换不改变判定语义。
        return {
            "success": self.success,
            "columns": [_json_safe(c) for c in self.columns],
            "rows": [[_json_safe(c) for c in row] for row in self.rows],
            "row_count": self.row_count,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "message": self.message,
            "error": self.error,
            "execution_time_ms": self.execution_time_ms,
            "env_unavailable": self.env_unavailable,
        }


class RuntimeUnavailable(RuntimeError):
    """该学科包 / 当前部署没有可用的执行环境。"""


#: 语言 → 运行时类型。环境模板只用于指定特殊镜像/依赖，
#: 不是运行的必要条件：一门课没声明 env_templates 也该能跑标准语言的题。
_KIND_BY_LANGUAGE = {
    "sql": "database",
    "postgresql": "database",
    "mysql": "database",
    "python": "python",
    "python3": "python",
    "javascript": "node",
    "js": "node",
    "typescript": "node",
    "node": "node",
    "java": "java",
    "shell": "shell",
    "bash": "shell",
    "sh": "shell",
}


class RuntimeService:
    """按学科包的环境模板分发执行。"""

    # ------------------------------------------------------------------

    async def execute(
        self,
        *,
        env_id: Optional[str] = None,
        code: str,
        language: str = "sql",
        user_id: int = 0,
        read_only: bool = False,
        stdin: str = "",
        time_limit_ms: int = 5000,
        pack: Optional[Dict[str, Any]] = None,
        trusted: bool = False,
    ) -> Dict[str, Any]:
        """执行代码/脚本。

        `trusted=True` 表示"这是老师主动发起的，例如试跑参考解法"。
        RUNTIME_BACKEND=local_teacher_only 时只有可信调用才会真正执行。
        """
        env = self._find_env(env_id, pack)
        # 环境模板优先（可指定镜像/依赖）；没有模板时按语言推断标准运行时
        kind = (env or {}).get("kind") or _KIND_BY_LANGUAGE.get((language or "").lower(), "none")
        if kind == "none" and env_id:
            # 声明了 env_id 却找不到模板，视为配置错误（而不是静默降级）
            return ExecResult(
                success=False,
                error=f"学科包声明了实验环境 {env_id!r}，但 env_templates 里找不到该模板。",
                env_unavailable=True,
            ).to_dict()

        code = (code or "").strip()
        if not code:
            return ExecResult(success=False, error="代码为空").to_dict()

        try:
            if kind == "database" or language == "sql":
                return await self._exec_sql(code, user_id=user_id, read_only=read_only, env=env)
            if kind in ("python", "node", "java", "shell"):
                return await self._exec_code(code, kind=kind, stdin=stdin,
                                             time_limit_ms=time_limit_ms, env=env,
                                             trusted=trusted)
            return ExecResult(
                success=False,
                error=f"该学科包未配置实验环境（env_id={env_id!r}, kind={kind!r}）。"
                      "纯理论课的这些题型会自动降级为文本比对。",
                env_unavailable=True,
            ).to_dict()
        except Exception as exc:  # noqa: BLE001
            logger.exception("运行时执行失败")
            return ExecResult(success=False, error=f"执行异常：{exc}").to_dict()

    # ------------------------------------------------------------------

    @staticmethod
    def _find_env(env_id: Optional[str], pack: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        if not env_id or not pack:
            return None
        for e in pack.get("env_templates") or []:
            if e.get("id") == env_id:
                return e
        return None

    # ------------------------------------------------------------------
    # 数据库
    # ------------------------------------------------------------------

    async def _exec_sql(
        self,
        code: str,
        *,
        user_id: int,
        read_only: bool,
        env: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """在学生的隔离 schema 里执行 SQL。

        允许脚本里有多条语句：顺序执行，返回最后一条"有结果集"的语句的输出。
        """
        from app.api.v1.sql import check_sql_safety, ensure_user_schema, execute_sql_raw

        # 1) 逐条安全校验（而不是直接拒绝多语句）
        from app.api.v1.sql import _split_statements

        statements = _split_statements(code)
        if not statements:
            return ExecResult(success=False, error="没有可执行的 SQL 语句").to_dict()
        for st in statements:
            issue = check_sql_safety(st)
            if issue:
                return ExecResult(success=False, error=issue).to_dict()

        # 只读题（assert_mode=result_set）真的只允许读：
        # 环境隔离在"学生自己的 schema"里，但只读语义仍要守住，
        # 否则学生用 DDL 蒙答案、或误删自己后续题目的数据表都会很莫名。
        if read_only:
            from app.api.v1.sql import check_read_only

            for st in statements:
                ro_issue = check_read_only(st)
                if ro_issue:
                    return ExecResult(success=False, error=ro_issue).to_dict()

        # 工作区的表结构来自学科包的环境模板（env），平台不再自带任何学科的表
        await ensure_user_schema(user_id, env)

        start = time.time()
        last: Optional[Dict[str, Any]] = None
        ddl_count = 0
        for st in statements:
            if st.strip().startswith("--"):
                continue
            res = await execute_sql_raw(st, user_id, read_only=read_only)
            d = res.model_dump() if hasattr(res, "model_dump") else dict(res)
            if not d.get("success"):
                return ExecResult(
                    success=False,
                    error=d.get("error") or "执行失败",
                    message=d.get("message", ""),
                    execution_time_ms=(time.time() - start) * 1000,
                ).to_dict()
            if d.get("columns"):
                last = d
            else:
                ddl_count += 1

        elapsed = (time.time() - start) * 1000
        if last:
            return ExecResult(
                success=True,
                columns=last.get("columns") or [],
                rows=last.get("rows") or [],
                row_count=last.get("row_count") or len(last.get("rows") or []),
                message=f"查询成功，返回 {last.get('row_count', 0)} 行",
                execution_time_ms=round(elapsed, 2),
            ).to_dict()
        return ExecResult(
            success=True,
            message=f"执行成功（{ddl_count} 条语句）",
            execution_time_ms=round(elapsed, 2),
        ).to_dict()

    # ------------------------------------------------------------------
    # 代码（默认关闭）
    # ------------------------------------------------------------------

    async def _exec_code(
        self,
        code: str,
        *,
        kind: str,
        stdin: str,
        time_limit_ms: int,
        env: Optional[Dict[str, Any]],
        trusted: bool = False,
    ) -> Dict[str, Any]:
        if RUNTIME_BACKEND not in BACKENDS:
            configured = HOME_BACKEND if RUNTIME_BACKEND == "invalid" else RUNTIME_BACKEND
            return ExecResult(
                success=False,
                error=(
                    f"RUNTIME_BACKEND={configured!r} 尚未接入或取值非法；"
                    f"可选值：{', '.join(BACKENDS)}（容器后端尚未接入）。"
                ),
                env_unavailable=True,
            ).to_dict()
        if RUNTIME_BACKEND == "off":
            return ExecResult(
                success=False,
                error="本部署未开启代码执行（RUNTIME_BACKEND=off）。"
                      "如需支持编程题，请管理员在 .env 中设置 RUNTIME_BACKEND。",
                env_unavailable=True,
            ).to_dict()
        if RUNTIME_BACKEND == "local_teacher_only" and not trusted:
            return ExecResult(
                success=False,
                error="本部署只允许老师试跑参考解法，暂不支持学生在线判分；"
                      "你的代码已保存，老师可线下查看。",
                env_unavailable=True,
            ).to_dict()

        exe = self._interpreter(kind)
        if not exe:
            return ExecResult(
                success=False,
                error=f"服务端未安装 {kind} 解释器，无法运行该语言的题目。",
                env_unavailable=True,
            ).to_dict()

        suffix = {"python": ".py", "node": ".js", "java": ".java", "shell": ".sh"}.get(kind, ".txt")
        tmpdir = Path(tempfile.mkdtemp(prefix="dsh_run_"))
        src = tmpdir / f"main{suffix}"
        src.write_text(code, encoding="utf-8")

        timeout = max(1.0, min(time_limit_ms / 1000.0, MAX_WALL_SECONDS))
        start = time.time()
        try:
            proc = await asyncio.create_subprocess_exec(
                *exe, str(src),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(tmpdir),
                env=_sandbox_env(tmpdir),
            )
            try:
                out, err = await asyncio.wait_for(
                    proc.communicate(stdin.encode("utf-8")), timeout=timeout
                )
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()
                return ExecResult(
                    success=False,
                    error=f"执行超时（>{timeout:.1f}s）",
                    execution_time_ms=(time.time() - start) * 1000,
                ).to_dict()

            elapsed = (time.time() - start) * 1000
            stdout = out.decode("utf-8", "replace")[:MAX_OUTPUT_CHARS]
            stderr = err.decode("utf-8", "replace")[:MAX_OUTPUT_CHARS]
            ok = proc.returncode == 0
            return ExecResult(
                success=ok,
                stdout=stdout,
                stderr=stderr,
                message="运行成功" if ok else f"运行失败（退出码 {proc.returncode}）",
                error=None if ok else (stderr.strip()[:500] or "运行失败"),
                execution_time_ms=round(elapsed, 2),
            ).to_dict()
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    @staticmethod
    def _interpreter(kind: str) -> Optional[List[str]]:
        if kind == "python":
            return [sys.executable]
        if kind == "node":
            exe = shutil.which("node")
            return [exe] if exe else None
        if kind == "shell":
            exe = shutil.which("bash") or shutil.which("sh")
            return [exe] if exe else None
        if kind == "java":
            exe = shutil.which("java")
            return [exe] if exe else None
        return None


_service: Optional[RuntimeService] = None


def get_runtime() -> RuntimeService:
    global _service
    if _service is None:
        _service = RuntimeService()
    return _service


def runtime_status() -> Dict[str, Any]:
    """供后台/健康检查展示运行时能力。"""
    return {
        "database": True,
        "backend": RUNTIME_BACKEND,
        "code_runtime_enabled": ENABLE_CODE_RUNTIME,
        "teacher_only": RUNTIME_BACKEND == "local_teacher_only",
        "max_wall_seconds": MAX_WALL_SECONDS,
        "interpreters": {
            "python": sys.executable,
            "node": shutil.which("node"),
            "bash": shutil.which("bash") or shutil.which("sh"),
            "java": shutil.which("java"),
        },
    }
