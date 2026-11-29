from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
import asyncio
import logging
import re
import time
from pathlib import Path

import sqlparse

from app.core.config import settings
from app.core.security import get_current_user_id

logger = logging.getLogger(__name__)

router = APIRouter()

# ---------------------------------------------------------------------------
# SQL 沙箱策略
#
# 旧实现是纯黑名单（9 条正则），挡不住：
#   SELECT password_hash FROM users          -> 全站密码哈希
#   DROP TABLE users                         -> 删业务表
#   UPDATE users SET role='teacher'          -> 给自己提权
#   WITH d AS (DELETE ... RETURNING *) ...   -> 绕过 read_only
# SQL 上黑名单无法穷举，所以改成四层：
#   1) 语句类型白名单（ALLOWED_STATEMENT_TYPES）
#   2) CREATE/ALTER/DROP 的对象类型再收一层（FORBIDDEN_OBJECTS）
#   3) 禁止显式引用平台 schema（public / bank_schema）
#   4) 沙箱 search_path 默认不含 public（core/config.py: SQL_SANDBOX_INCLUDE_PUBLIC）
#
# 说明：这一层的作用是"把门槛抬到写不出明显越权语句"，真正的根因修复是给每个
# 学生独立的低权限数据库角色（REVOKE public / 每 schema 一个 owner），见
# docs/代码审查报告-2026-10-21.md P0-1 阶段 2。
# ---------------------------------------------------------------------------

#: 允许的语句首关键字
ALLOWED_STATEMENT_TYPES = {
    "SELECT", "INSERT", "UPDATE", "DELETE",
    "CREATE", "ALTER", "DROP", "TRUNCATE", "COMMENT",
    "EXPLAIN", "SHOW", "VALUES", "WITH",
}

#: 只读模式下允许的语句类型
READ_ONLY_KEYWORDS = {"SELECT", "EXPLAIN", "SHOW", "VALUES", "WITH"}

#: 只读模式下任何位置都不允许出现的数据修改关键字
#: （用于挡住 WITH ... DELETE 和 EXPLAIN ANALYZE DELETE 这两条已知绕过）
DML_KEYWORDS = ("INSERT", "UPDATE", "DELETE", "MERGE", "TRUNCATE", "CREATE", "ALTER", "DROP")

#: CREATE/ALTER/DROP 后紧跟这些对象时直接拒绝。
#: 数据库级/表空间级操作在共享实例上无法按学生隔离；角色与权限操作是提权通道。
FORBIDDEN_OBJECTS = {
    "DATABASE", "TABLESPACE", "ROLE", "USER", "GROUP", "EXTENSION",
    "SERVER", "SUBSCRIPTION", "PUBLICATION", "FOREIGN", "LANGUAGE",
    "REASSIGN", "OWNED", "SYSTEM",
}

#: 会话控制与运维类语句：学生没有理由执行，且能改变沙箱行为
FORBIDDEN_STATEMENT_TYPES = {
    "GRANT", "REVOKE", "SET", "RESET", "DO", "CALL", "COPY",
    "VACUUM", "ANALYZE", "CLUSTER", "REINDEX", "REFRESH", "DISCARD",
    "CHECKPOINT", "LOCK", "LISTEN", "NOTIFY", "PREPARE", "EXECUTE",
    "DEALLOCATE", "DECLARE", "FETCH", "MOVE", "SECURITY", "IMPORT",
}

#: 平台自身 schema 的显式限定引用一律拒绝（学生只在 user_{id} 里工作）。
#: 注意要兼容 `"public".users` 这种带引号写法：显式 schema 限定**不受 search_path 限制**，
#: 只靠 search_path 不含 public 是挡不住它的。
_PLATFORM_SCHEMA_RE = re.compile(
    r"""["'`\[]?\b(public|bank_schema)\b["'`\]]?\s*[.]""",
    re.IGNORECASE,
)

#: 纵深防御：白名单之外的兜底，针对系统危险函数/对象
DANGEROUS_PATTERNS = [
    r"\bPG_READ_FILE\b",
    r"\bPG_READ_BINARY_FILE\b",
    r"\bPG_LS_DIR\b",
    r"\bPG_SLEEP\b",
    r"\bPG_AUTHID\b",
    r"\bPG_SHADOW\b",
    r"\bLO_IMPORT\b",
    r"\bLO_EXPORT\b",
    r"\bDBLINK\b",
    r"\bCOPY\b.*\bPROGRAM\b",
    r"\bDROP\s+SCHEMA\s+PG_",
    r"\bALTER\s+SYSTEM\b",
]


class SqlExecuteRequest(BaseModel):
    sql: str
    read_only: bool = False
    #: 可选：指定学科包 / 环境模板，工作区按该模板的 schema_sql、seed_sql 初始化。
    #: 不传则只建一个空 schema —— 平台不再自带任何学科的表结构。
    course_id: str = ""
    env_id: str = ""


class SqlExecuteResponse(BaseModel):
    success: bool
    columns: List[str] = []
    rows: List[List[Any]] = []
    row_count: int = 0
    message: str = ""
    error: Optional[str] = None
    execution_time_ms: float = 0


#: 工作区初始化只做一件事：建出这个学生自己的 schema。
#: 表结构一律来自学科包的 `env_templates.schema_sql / seed_sql`。
#: 平台代码里**不允许**出现任何具体学科的表 —— 否则这个模板只能自己用。
_WORKSPACE_BOOTSTRAP = 'CREATE SCHEMA IF NOT EXISTS "{schema}"'

#: 模板 SQL 里出现这些语句一律跳过：schema 级操作会突破学生之间的隔离
_TEMPLATE_FORBIDDEN = re.compile(r"^\s*(CREATE|DROP|ALTER)\s+SCHEMA\b", re.IGNORECASE)


def user_schema_name(user_id: int) -> str:
    return f"user_{user_id}"


def _project_root() -> Path:
    """项目根（同时含 packs/ 与 database/ 的目录）。"""
    return Path(__file__).resolve().parents[4]


def load_env_by_course(course_id: str, env_id: str = "") -> Optional[Dict[str, Any]]:
    """按学科包取环境模板。env_id 为空时取第一个 database 类型模板。"""
    if not course_id:
        return None
    from app.services.packs import PackError, PackNotFound, get_store

    try:
        pack = get_store().load(course_id)
    except (PackNotFound, PackError):
        return None
    templates = [e.model_dump() for e in (pack.env_templates or [])]
    if env_id:
        return next((e for e in templates if e.get("id") == env_id), None)
    return next((e for e in templates if e.get("kind") == "database"), None)


def _template_statements(env: Optional[Dict[str, Any]]) -> List[str]:
    """读取环境模板声明的建表 / 种子 SQL。

    路径相对项目根。文件缺失只告警不抛错 —— 学科包写错路径不该让学生
    连 SQL 面板都打不开。
    """
    if not env:
        return []
    root = _project_root().resolve()
    out: List[str] = []
    for key in ("schema_sql", "seed_sql"):
        rel = env.get(key)
        if not rel:
            continue
        path = (root / str(rel)).resolve()
        if path != root and root not in path.parents:
            logger.warning("环境模板 %s 的 %s 指向项目外，已忽略：%s", env.get("id"), key, rel)
            continue
        if not path.is_file():
            logger.warning("环境模板 %s 的 %s 文件不存在：%s", env.get("id"), key, path)
            continue
        try:
            raw = path.read_text(encoding="utf-8")
        except OSError as exc:  # 权限 / 编码问题
            logger.warning("读取 %s 失败：%s", path, exc)
            continue
        for stmt in _split_statements(raw):
            if _TEMPLATE_FORBIDDEN.match(_strip_comments_and_literals(stmt)):
                logger.warning(
                    "环境模板 %s 的 %s 含 schema 级语句，已跳过：%s",
                    env.get("id"), key, stmt[:60],
                )
                continue
            out.append(stmt)
    return out


def _split_statements(sql: str) -> List[str]:
    return [s.strip() for s in sqlparse.split(sql) if s.strip()]


def _strip_comments_and_literals(sql: str) -> str:
    """去掉注释与字符串字面量后再做关键字判定。

    两个方向都需要：`DR/**/OP TABLE` 会让正则匹配不到，而
    `SELECT 'DROP TABLE users'` 会让正常查询被误杀。
    """
    try:
        parsed = sqlparse.parse(sql)
    except Exception:  # noqa: BLE001 - 解析失败时退回原文，交给后续白名单兜底
        return re.sub(r"\s+", " ", sql).strip()
    if not parsed:
        return ""
    parts: List[str] = []
    for tok in parsed[0].flatten():
        # 注释直接丢弃。字符串字面量要丢弃（避免 `SELECT 'DROP TABLE users'` 误杀），
        # 但**双引号标识符不能丢**：sqlparse 把 `"public"` 归为 Literal.String.Symbol，
        # 一起擦掉的话 `"public".users` 就绕过 schema 检查了。
        if tok.ttype in sqlparse.tokens.Comment:
            parts.append(" ")
        elif (
            tok.ttype in sqlparse.tokens.Literal.String
            and tok.ttype is not sqlparse.tokens.Literal.String.Symbol
        ):
            parts.append(" ")
        else:
            parts.append(str(tok))
    return re.sub(r"\s+", " ", "".join(parts)).strip()


def _first_keyword(sql: str) -> str:
    norm = _strip_comments_and_literals(sql)
    match = re.match(r"([A-Za-z]+)", norm)
    return match.group(1).upper() if match else ""


def check_read_only(sql: str) -> Optional[str]:
    """只读题的守卫：既限制语句类型，也禁止任何位置出现数据修改关键字。

    只做"首关键字在白名单里"是不够的 —— `WITH d AS (DELETE ... RETURNING *) SELECT`
    的首关键字是 WITH，`EXPLAIN ANALYZE DELETE ...` 的首关键字是 EXPLAIN，两者都能写库。
    """
    kw = _first_keyword(sql)
    if kw not in READ_ONLY_KEYWORDS:
        return f"只读模式下仅允许 {', '.join(sorted(READ_ONLY_KEYWORDS))} 语句"
    upper = _strip_comments_and_literals(sql).upper()
    for dml in DML_KEYWORDS:
        if re.search(rf"\b{dml}\b", upper):
            return (
                f"只读模式下检测到数据修改关键字 {dml}。"
                "该题只允许查询（WITH 子句里也不能带写操作）。"
            )
    return None


def check_sql_safety(sql: str) -> Optional[str]:
    """返回 None 表示放行，否则返回给用户看的拒绝原因。"""
    norm = _strip_comments_and_literals(sql)
    if not norm:
        return "SQL 语句不能为空"

    if len(_split_statements(sql)) > 1:
        return "禁止执行多条SQL语句（检测到分号分隔的多语句）"

    kw = _first_keyword(sql)
    if not kw:
        return "无法识别的 SQL 语句"
    if kw in FORBIDDEN_STATEMENT_TYPES:
        return f"不允许的语句类型：{kw}"
    if kw not in ALLOWED_STATEMENT_TYPES:
        return f"不支持的语句类型：{kw}"

    # CREATE / ALTER / DROP 后面跟的对象类型再收一层
    obj_match = re.match(
        r"(CREATE|ALTER|DROP)\s+"
        r"(?:OR\s+REPLACE\s+)?"
        r"(?:TEMP(?:ORARY)?\s+)?"
        r"(?:UNIQUE\s+)?"
        r"(?:IF\s+(?:NOT\s+)?EXISTS\s+)?"
        r"([A-Za-z]+)",
        norm,
        re.IGNORECASE,
    )
    if obj_match:
        obj = obj_match.group(2).upper()
        if obj in FORBIDDEN_OBJECTS:
            verb = obj_match.group(1).upper()
            return f"危险操作被拦截：禁止对 {obj} 级别对象执行 {verb}（数据库级操作不可在共享实例上按学生隔离）"

    if _PLATFORM_SCHEMA_RE.search(norm):
        return "禁止访问平台自身的 schema（public / bank_schema）"

    upper = norm.upper()
    for pattern in DANGEROUS_PATTERNS:
        if re.search(pattern, upper):
            return f"危险操作被拦截: {pattern}"
    return None


#: 已初始化的 (user_id, env_id)。不同学科包共用同一个 user_{id} schema，
#: 因此模板只初始化一次；换课程不会重复灌数据。
_initialized_schemas: set[tuple[int, str]] = set()
_init_lock = asyncio.Lock()


async def ensure_user_schema(user_id: int, env: Optional[Dict[str, Any]] = None) -> None:
    """初始化学生的隔离 schema（幂等 + 进程内缓存）。

    表结构来自 `env`（学科包里的环境模板）：
      - 有 schema_sql / seed_sql  → 按模板建表灌数据
      - 没有模板                  → 只建空 schema，学生拿到一片空白自己建表

    平台代码里不再有任何具体学科的表，换学科不需要改代码。
    """
    from app.core.database import engine
    from sqlalchemy import text

    env_id = str((env or {}).get("id") or "")
    key = (user_id, env_id)
    if key in _initialized_schemas:
        return

    async with _init_lock:
        if key in _initialized_schemas:
            return
        schema = _quote_ident(user_schema_name(user_id))
        statements = _template_statements(env)
        async with engine.begin() as conn:
            # 先建 schema，再把 search_path 指向它：模板里的建表语句都是不带前缀的，
            # 靠 search_path 落到这个学生自己的 schema 里。
            await conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {schema}"))
            await conn.execute(text(f"SET LOCAL search_path TO {schema}"))
            for stmt in statements:
                await conn.execute(text(stmt))
        _initialized_schemas.add(key)
        logger.info(
            "工作区就绪 user=%s env=%s 语句数=%s",
            user_id, env_id or "(空模板)", len(statements),
        )


def _quote_ident(name: str) -> str:
    """把标识符安全地包成双引号形式（schema 名虽然是 user_{int}，仍按规范转义）。"""
    return '"' + name.replace('"', '""') + '"'


async def execute_sql_raw(
    sql: str, user_id: int, read_only: bool = False
) -> SqlExecuteResponse:
    """在学生的隔离 schema 里执行单条 SQL。

    与旧实现的三个关键差异：
    1. 用 `SET LOCAL` 而非 `SET`：会话级状态只在当前事务内有效，事务结束自动复原。
       旧写法会把 search_path 留在还回连接池的连接上，下一位调用方（例如 admin 的
       学情查询，它直接用 AsyncSessionLocal 且不重设）可能在别的学生的 schema 里读写。
    2. 加 `statement_timeout`：大表笛卡尔积不再能占住连接。
    3. 结果集 `fetchmany` 截断：`fetchall()` 无上限，一亿行直接打爆内存。
    """
    from app.core.database import engine
    from sqlalchemy import text

    schema = user_schema_name(user_id)
    timeout_ms = max(100, int(settings.SQL_STATEMENT_TIMEOUT_MS))
    row_cap = max(1, int(settings.SQL_MAX_ROWS))

    start = time.time()
    trans = None
    try:
        async with engine.connect() as conn:
            trans = await conn.begin()
            try:
                await conn.execute(
                    text(f"SET LOCAL search_path TO {_quote_ident(schema)}")
                )
                await conn.execute(text(f"SET LOCAL statement_timeout = {timeout_ms}"))

                result = await conn.execute(text(sql))

                if result.returns_rows:
                    columns = list(result.keys())
                    rows = result.fetchmany(row_cap)
                    # 多取一行，用于判断"是否还有更多"（不把剩余行读进内存）
                    truncated = result.fetchone() is not None
                    elapsed = (time.time() - start) * 1000
                    message = f"查询成功，返回 {len(rows)} 行"
                    if truncated:
                        message += f"（结果超过 {row_cap} 行，已截断）"
                    payload = SqlExecuteResponse(
                        success=True,
                        columns=columns,
                        rows=[list(r) for r in rows],
                        row_count=len(rows),
                        message=message,
                        execution_time_ms=round(elapsed, 2),
                    )
                else:
                    elapsed = (time.time() - start) * 1000
                    rowcount = getattr(result, "rowcount", None)
                    message = (
                        f"影响 {rowcount} 行" if rowcount is not None else "执行成功"
                    )
                    payload = SqlExecuteResponse(
                        success=True,
                        message=message,
                        execution_time_ms=round(elapsed, 2),
                    )

                # 只读题用回滚收尾：只读语义由事务机制保证，而不是靠关键字匹配
                if read_only:
                    await trans.rollback()
                else:
                    await trans.commit()
                return payload
            finally:
                if trans.is_active:
                    await trans.rollback()
    except Exception as e:  # noqa: BLE001 - 数据库异常要原样翻译给学生看
        elapsed = (time.time() - start) * 1000
        error_msg = str(e)
        lower_msg = error_msg.lower()
        if "already exists" in lower_msg:
            # 保留原有宽容语义：重复建表不算失败，学生重跑脚本不会被判错
            return SqlExecuteResponse(
                success=True,
                message="创建成功（对象已存在，未重复创建）",
                execution_time_ms=round(elapsed, 2),
            )
        if "syntax error" in lower_msg:
            error_msg = f"语法错误: {error_msg}"
        elif "does not exist" in lower_msg:
            error_msg = f"对象不存在: {error_msg}"
        elif "permission denied" in lower_msg:
            error_msg = f"权限不足: {error_msg}"
        elif "statement timeout" in lower_msg or "canceling statement" in lower_msg:
            error_msg = f"执行超时（超过 {timeout_ms} ms），请检查是否缺少连接条件或索引"
        return SqlExecuteResponse(
            success=False,
            error=error_msg,
            execution_time_ms=round(elapsed, 2),
        )

# 注：HTTP 路由（/execute、/execute-batch、/init-schema）已移除。
# 前端没有 SQL 执行面板了，学生作答走 POST /submit/{cid}/{task}/stage/{n}，
# 由 runtime 直接调用本模块的 execute_sql_raw / check_sql_safety /
# ensure_user_schema，不再需要一层 HTTP 中转。
