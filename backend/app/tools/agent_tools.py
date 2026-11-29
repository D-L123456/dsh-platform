import json
import os
import re
import time
import httpx
from typing import Any, Dict, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text
from app.models.base import User, UserTask, Task, KnowledgeNode, TextbookChapter, TextbookSection
from app.api.v1.sql import execute_sql_raw, check_sql_safety, ensure_user_schema


TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "sql_execute",
            "description": "在数据库中执行SQL语句并返回结果。用于查询数据、验证SQL、展示查询结果等场景。执行范围限于当前学生自己的隔离工作区。",
            "parameters": {
                "type": "object",
                "properties": {
                    "sql": {
                        "type": "string",
                        "description": "要执行的SQL语句"
                    },
                    "read_only": {
                        "type": "boolean",
                        "description": "是否只读模式（仅允许SELECT/EXPLAIN/SHOW），默认true"
                    }
                },
                "required": ["sql"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "schema_inspect",
            "description": "查看数据库表结构信息，包括表名、字段、类型、约束等。不传table_name则列出所有表。",
            "parameters": {
                "type": "object",
                "properties": {
                    "table_name": {
                        "type": "string",
                        "description": "表名（不含schema前缀），如'accounts'。不传则列出所有表。"
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "explain_plan",
            "description": "获取SQL语句的执行计划，用于分析查询性能。",
            "parameters": {
                "type": "object",
                "properties": {
                    "sql": {
                        "type": "string",
                        "description": "要分析执行计划的SQL语句"
                    }
                },
                "required": ["sql"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "task_hint",
            "description": "获取指定闯关任务的提示信息，包括描述、知识点和SQL模板。用于学生卡关时给提示。",
            "parameters": {
                "type": "object",
                "properties": {
                    "task_id": {
                        "type": "string",
                        "description": "任务ID，如'1.1', '2.3', '3.1'等"
                    }
                },
                "required": ["task_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "progress_analyze",
            "description": "分析学生的学习进度，包括各进阶完成情况、薄弱环节、学习连续性等。",
            "parameters": {
                "type": "object",
                "properties": {}
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "sql_review",
            "description": "审查学生提交的SQL代码，检查语法、风格、性能和安全性问题。",
            "parameters": {
                "type": "object",
                "properties": {
                    "sql": {
                        "type": "string",
                        "description": "学生提交的SQL代码"
                    }
                },
                "required": ["sql"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "practice_generate",
            "description": "根据学生薄弱环节生成SQL练习题。返回题目描述和参考答案。",
            "parameters": {
                "type": "object",
                "properties": {
                    "topic": {
                        "type": "string",
                        "description": "练习主题，如'JOIN', '子查询', '聚合函数', '视图'等"
                    },
                    "difficulty": {
                        "type": "string",
                        "enum": ["入门", "进阶", "高级"],
                        "description": "难度级别，默认'进阶'"
                    },
                    "count": {
                        "type": "integer",
                        "description": "生成题目数量，默认3"
                    }
                },
                "required": ["topic"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "knowledge_navigate",
            "description": "查询知识图谱中的节点信息和关联关系，用于推荐学习路径。",
            "parameters": {
                "type": "object",
                "properties": {
                    "node_id": {
                        "type": "string",
                        "description": "知识点ID，如'K01'。不传则返回知识图谱概览。"
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "data_visualize",
            "description": "生成SQL查询结果的图表描述（柱状图/饼图/折线图），返回图表配置供前端渲染。",
            "parameters": {
                "type": "object",
                "properties": {
                    "sql": {
                        "type": "string",
                        "description": "用于生成图表的SQL查询"
                    },
                    "chart_type": {
                        "type": "string",
                        "enum": ["bar", "pie", "line"],
                        "description": "图表类型：bar柱状图/pie饼图/line折线图，默认bar"
                    },
                    "title": {
                        "type": "string",
                        "description": "图表标题"
                    }
                },
                "required": ["sql", "title"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "搜索openGauss官方文档和技术资料，返回相关文档链接和摘要。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "搜索关键词，如'CREATE VIEW语法'、'索引优化'等"
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "web_fetch",
            "description": "抓取指定网页的正文内容，返回 Markdown 格式文本。用于获取 openGauss 官方文档、博客等技术资料。",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "要抓取的网页 URL"
                    },
                    "max_chars": {
                        "type": "integer",
                        "description": "返回内容的最大字符数，默认 3000"
                    }
                },
                "required": ["url"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "filesystem_read",
            "description": "读取教材内容。不传chapter_number则列出所有章节目录，传则返回该章节的正文内容。",
            "parameters": {
                "type": "object",
                "properties": {
                    "chapter_number": {
                        "type": "integer",
                        "description": "章节号（1-13），不传则列出所有章节"
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "db_operate",
            "description": "标准化数据库运维操作：列出表/索引/锁/连接/慢查询等。operation可选：list_tables, show_indexes, show_locks, show_connections, show_slow_queries, custom。",
            "parameters": {
                "type": "object",
                "properties": {
                    "operation": {
                        "type": "string",
                        "enum": ["list_tables", "show_indexes", "show_locks", "show_connections", "show_slow_queries", "custom"],
                        "description": "操作类型，默认list_tables"
                    },
                    "sql": {
                        "type": "string",
                        "description": "当operation为custom时的自定义SQL"
                    }
                },
                "required": ["operation"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "time_stats",
            "description": "统计用户学习时长和活跃度，包括累计学习时长、连续学习天数、最近学习时间、各任务耗时等。",
            "parameters": {
                "type": "object",
                "properties": {}
            }
        }
    }
]


async def execute_tool(
    tool_name: str,
    arguments: Dict[str, Any],
    user_id: int,
    db: AsyncSession
) -> str:
    try:
        if tool_name == "sql_execute":
            return await _tool_sql_execute(arguments, user_id)
        elif tool_name == "schema_inspect":
            return await _tool_schema_inspect(arguments, user_id)
        elif tool_name == "explain_plan":
            return await _tool_explain_plan(arguments, user_id)
        elif tool_name == "task_hint":
            return await _tool_task_hint(arguments, db)
        elif tool_name == "progress_analyze":
            return await _tool_progress_analyze(user_id, db)
        elif tool_name == "sql_review":
            return await _tool_sql_review(arguments, user_id)
        elif tool_name == "practice_generate":
            return await _tool_practice_generate(arguments)
        elif tool_name == "knowledge_navigate":
            return await _tool_knowledge_navigate(arguments, db)
        elif tool_name == "data_visualize":
            return await _tool_data_visualize(arguments, user_id)
        elif tool_name == "web_search":
            return await _tool_web_search(arguments)
        elif tool_name == "web_fetch":
            return await _tool_web_fetch(arguments)
        elif tool_name == "filesystem_read":
            return await _tool_filesystem_read(arguments, db)
        elif tool_name == "db_operate":
            return await _tool_db_operate(arguments, user_id)
        elif tool_name == "time_stats":
            return await _tool_time_stats(user_id, db)
        else:
            return f"未知工具: {tool_name}"
    except Exception as e:
        return f"工具执行错误: {str(e)}"


async def _tool_sql_execute(args: Dict[str, Any], user_id: int) -> str:
    """AI 助学执行 SQL。范围限于该学生自己的工作区（user_{id}）。

    旧实现有两处问题，一并修掉：
    1. `execute_sql_raw(sql)` 少传 user_id —— 一调用就 TypeError；
    2. 用 `SET search_path TO bank_schema` 拼多语句 —— 既绑死学科，
       又会被 execute_sql_raw 的单语句校验拦下（设置 search_path 是它的职责）。
    """
    sql = args.get("sql", "")
    read_only = args.get("read_only", True)

    safety = check_sql_safety(sql)
    if safety:
        return json.dumps({"error": safety}, ensure_ascii=False)

    if read_only:
        first_word = sql.upper().strip().split()[0] if sql.strip() else ""
        if first_word not in ("SELECT", "EXPLAIN", "SHOW", "DESCRIBE", "WITH"):
            return json.dumps({"error": "只读模式下仅允许查询语句"}, ensure_ascii=False)

    await ensure_user_schema(user_id)
    result = await execute_sql_raw(sql, user_id, read_only=read_only)
    return json.dumps({
        "success": result.success,
        "columns": result.columns,
        "rows": result.rows[:50],
        "row_count": result.row_count,
        "message": result.message,
        "error": result.error,
        "execution_time_ms": result.execution_time_ms
    }, ensure_ascii=False, default=str)


async def _tool_schema_inspect(args: Dict[str, Any], user_id: int) -> str:
    table_name = args.get("table_name")
    if table_name and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", str(table_name)):
        return json.dumps({"error": "表名不合法"}, ensure_ascii=False)

    # current_schema() 会解析成该学生自己的工作区，不再写死任何学科 schema
    if table_name:
        sql = f"""
        SELECT column_name, data_type, is_nullable, column_default,
               character_maximum_length, numeric_precision, numeric_scale
        FROM information_schema.columns
        WHERE table_schema = current_schema() AND table_name = '{table_name}'
        ORDER BY ordinal_position
        """
    else:
        sql = """
        SELECT table_name,
               (SELECT count(*) FROM information_schema.columns c
                WHERE c.table_schema = current_schema() AND c.table_name = t.table_name) as column_count
        FROM information_schema.tables t
        WHERE table_schema = current_schema() AND table_type = 'BASE TABLE'
        ORDER BY table_name
        """

    await ensure_user_schema(user_id)
    result = await execute_sql_raw(sql, user_id, read_only=True)
    if not result.success:
        return json.dumps({"error": result.error}, ensure_ascii=False)

    if table_name:
        cols = []
        for row in result.rows:
            cols.append({
                "name": row[0],
                "type": row[1],
                "nullable": row[2] == "YES",
                "default": row[3]
            })
        return json.dumps({"table": table_name, "columns": cols}, ensure_ascii=False)
    else:
        tables = [{"name": r[0], "columns": r[1]} for r in result.rows]
        return json.dumps({"tables": tables}, ensure_ascii=False)


async def _tool_explain_plan(args: Dict[str, Any], user_id: int) -> str:
    sql = args.get("sql", "")
    explain_sql = f"EXPLAIN ANALYZE {sql}"
    await ensure_user_schema(user_id)
    result = await execute_sql_raw(explain_sql, user_id)
    if not result.success:
        return json.dumps({"error": result.error}, ensure_ascii=False)
    plan_lines = [row[0] for row in result.rows] if result.rows else []
    return json.dumps({"plan": "\n".join(plan_lines), "execution_time_ms": result.execution_time_ms}, ensure_ascii=False)


async def _tool_task_hint(args: Dict[str, Any], db: AsyncSession) -> str:
    task_id = args.get("task_id", "")
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        return json.dumps({"error": f"任务 {task_id} 不存在"}, ensure_ascii=False)

    return json.dumps({
        "task_id": task.id,
        "name": task.name,
        "level": task.level,
        "description": task.description if hasattr(task, 'description') and task.description else "",
        "hint": "尝试从基础语法开始，逐步构建复杂查询。先查看当前工作区的表结构，理解数据之间的关系。"
    }, ensure_ascii=False)


async def _tool_progress_analyze(user_id: int, db: AsyncSession) -> str:
    user_result = await db.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()
    if not user:
        return json.dumps({"error": "用户不存在"}, ensure_ascii=False)

    completed_result = await db.execute(
        select(UserTask).where(UserTask.user_id == user_id, UserTask.is_correct == True)
    )
    completed = completed_result.scalars().all()

    all_tasks_result = await db.execute(select(Task))
    all_tasks = all_tasks_result.scalars().all()

    completed_ids = {ut.task_id for ut in completed}
    total = len(all_tasks)
    done = len(completed)

    level_progress = {}
    for t in all_tasks:
        if t.level not in level_progress:
            level_progress[t.level] = {"total": 0, "done": 0, "tasks": []}
        level_progress[t.level]["total"] += 1
        level_progress[t.level]["tasks"].append(t.id)
        if t.id in completed_ids:
            level_progress[t.level]["done"] += 1

    weak_areas = []
    for lv in sorted(level_progress.keys()):
        info = level_progress[lv]
        rate = info["done"] / info["total"] if info["total"] > 0 else 0
        if rate < 0.5:
            weak_areas.append(f"进阶{lv}({rate:.0%}完成)")

    return json.dumps({
        "total_progress": f"{done}/{total} ({round(done/total*100)}%)" if total > 0 else "0%",
        "consecutive_days": user.consecutive_days,
        "sql_exec_count": user.sql_exec_count,
        "level_progress": {f"进阶{lv}": f"{info['done']}/{info['total']}" for lv, info in sorted(level_progress.items())},
        "weak_areas": weak_areas,
        "completed_tasks": sorted(list(completed_ids)),
        "incomplete_tasks": sorted([t.id for t in all_tasks if t.id not in completed_ids])
    }, ensure_ascii=False)


async def _tool_sql_review(args: Dict[str, Any], user_id: int) -> str:
    sql = args.get("sql", "")

    issues = []
    upper = sql.upper().strip()

    if "SELECT *" in upper:
        issues.append("⚠️ 使用了 SELECT *，建议明确指定需要的字段，提高可读性和性能")
    if "INSERT" in upper and "RETURNING" not in upper:
        issues.append("💡 INSERT 语句可考虑添加 RETURNING 子句返回插入的数据")
    if upper.count("JOIN") > 3:
        issues.append("⚠️ 多表JOIN(>3)，注意查询性能，考虑是否可以分解")
    if "WHERE" not in upper and ("UPDATE" in upper or "DELETE" in upper):
        issues.append("🚨 UPDATE/DELETE 没有 WHERE 条件，会影响所有行！")
    if "OR" in upper and "WHERE" in upper:
        issues.append("💡 WHERE中使用OR可能影响索引使用，考虑用UNION ALL替代")
    if "LIKE" in upper and "%" in sql and sql.index("%") < sql.upper().index("LIKE") + 5:
        issues.append("⚠️ 前缀模糊查询(LIKE '%xxx')无法使用索引")
    if ";" in sql[:-1]:
        issues.append("⚠️ SQL中包含多个分号，可能存在SQL注入风险")

    try:
        result = await execute_sql_raw(f"EXPLAIN {sql}", user_id, read_only=True)
        if result.success and result.rows:
            plan = str(result.rows[0][0])
            if "Seq Scan" in plan and "Index" not in plan:
                issues.append("📊 执行计划显示全表扫描(Seq Scan)，考虑添加索引")
    except Exception:
        pass

    if not issues:
        issues.append("✅ SQL代码看起来不错，没有发现明显问题")

    return json.dumps({"sql": sql, "review": issues}, ensure_ascii=False)


async def _tool_practice_generate(args: Dict[str, Any]) -> str:
    topic = args.get("topic", "SQL基础")
    difficulty = args.get("difficulty", "进阶")
    count = args.get("count", 3)

    return json.dumps({
        "message": f"请基于topic和difficulty，在LLM回复中直接生成{count}道关于{topic}的{difficulty}难度练习题，基于当前工作区的表结构。每题包含：题目描述、参考SQL、难度说明。",
        "topic": topic,
        "difficulty": difficulty,
        "count": count
    }, ensure_ascii=False)


async def _tool_knowledge_navigate(args: Dict[str, Any], db: AsyncSession) -> str:
    node_id = args.get("node_id")

    if node_id:
        result = await db.execute(select(KnowledgeNode).where(KnowledgeNode.id == node_id))
        node = result.scalar_one_or_none()
        if not node:
            return json.dumps({"error": f"知识点 {node_id} 不存在"}, ensure_ascii=False)
        related = await db.execute(
            select(KnowledgeNode).where(KnowledgeNode.parent_id == node_id)
        )
        children = related.scalars().all()
        return json.dumps({
            "node": {"id": node.id, "name": node.name},
            "children": [{"id": c.id, "name": c.name} for c in children]
        }, ensure_ascii=False)
    else:
        result = await db.execute(select(KnowledgeNode))
        nodes = result.scalars().all()
        tree = {}
        for n in nodes:
            if n.parent_id is None:
                tree[n.id] = {"name": n.name, "children": []}
        for n in nodes:
            if n.parent_id and n.parent_id in tree:
                tree[n.parent_id]["children"].append({"id": n.id, "name": n.name})
        return json.dumps({"knowledge_tree": tree}, ensure_ascii=False)


async def _tool_data_visualize(args: Dict[str, Any], user_id: int) -> str:
    sql = args.get("sql", "")
    chart_type = args.get("chart_type", "bar")
    title = args.get("title", "数据图表")

    result = await execute_sql_raw(sql, user_id, read_only=True)
    if not result.success:
        return json.dumps({"error": result.error}, ensure_ascii=False)

    return json.dumps({
        "chart": {
            "type": chart_type,
            "title": title,
            "columns": result.columns,
            "rows": result.rows[:100],
            "row_count": result.row_count
        }
    }, ensure_ascii=False, default=str)


async def _tool_web_search(args: Dict[str, Any]) -> str:
    query = args.get("query", "")
    docs_base = "https://docs.opengauss.org/zh/docs/openGauss-5.0.0/docs"
    doc_links = [
        {"title": "开发者指南", "url": f"{docs_base}/Developerguide/Developerguide.html", "keywords": ["开发", "sql", "函数", "存储过程", "触发器", "视图", "事务"]},
        {"title": "参考手册", "url": f"{docs_base}/Reference/Reference.html", "keywords": ["参考", "语法", "命令", "数据类型", "操作符"]},
        {"title": "工具指南", "url": f"{docs_base}/Toolguide/Toolguide.html", "keywords": ["工具", "gsql", "gs_dump", "导入", "导出"]},
        {"title": "安全指南", "url": f"{docs_base}/Securityguide/Securityguide.html", "keywords": ["安全", "权限", "角色", "审计", "加密"]},
        {"title": "性能调优", "url": f"{docs_base}/Performancetuning/Performancetuning.html", "keywords": ["性能", "调优", "索引", "执行计划", "优化"]},
    ]
    query_lower = query.lower()
    matched = [d for d in doc_links if any(kw in query_lower for kw in d["keywords"])]
    if not matched:
        matched = doc_links[:3]
    return json.dumps({
        "query": query,
        "results": [{"title": d["title"], "url": d["url"]} for d in matched],
        "hint": f"以上是openGauss官方文档中与「{query}」相关的内容，建议参考。"
    }, ensure_ascii=False)


async def _tool_web_fetch(args: Dict[str, Any]) -> str:
    url = args.get("url", "")
    max_chars = int(args.get("max_chars", 3000))
    if not url:
        return json.dumps({"error": "url 参数不能为空"}, ensure_ascii=False)

    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
            resp = await client.get(url, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"
            })
            resp.raise_for_status()
            html = resp.text
    except Exception as e:
        return json.dumps({"error": f"抓取网页失败: {str(e)}"}, ensure_ascii=False)

    text = _html_to_text(html)
    text = text[:max_chars]
    return json.dumps({
        "url": url,
        "content": text,
        "length": len(text),
        "hint": "以上是从网页抓取到的正文内容，请基于此回答，并标注信息来源。"
    }, ensure_ascii=False)


def _html_to_text(html: str) -> str:
    import re
    html = re.sub(r"<script[\s\S]*?</script>", " ", html, flags=re.IGNORECASE)
    html = re.sub(r"<style[\s\S]*?</style>", " ", html, flags=re.IGNORECASE)
    html = re.sub(r"<nav[\s\S]*?</nav>", " ", html, flags=re.IGNORECASE)
    html = re.sub(r"<footer[\s\S]*?</footer>", " ", html, flags=re.IGNORECASE)
    html = re.sub(r"<header[\s\S]*?</header>", " ", html, flags=re.IGNORECASE)
    html = re.sub(r"<aside[\s\S]*?</aside>", " ", html, flags=re.IGNORECASE)

    html = re.sub(r"<br\s*/?>", "\n", html, flags=re.IGNORECASE)
    html = re.sub(r"</p>", "\n\n", html, flags=re.IGNORECASE)
    html = re.sub(r"</div>", "\n", html, flags=re.IGNORECASE)
    html = re.sub(r"</li>", "\n", html, flags=re.IGNORECASE)
    html = re.sub(r"</h[1-6]>", "\n\n", html, flags=re.IGNORECASE)
    html = re.sub(r"<[^>]+>", " ", html)

    text = html
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


async def search_web(query: str, db: AsyncSession) -> str:
    return await _tool_web_search({"query": query})


async def _tool_filesystem_read(args: Dict[str, Any], db: AsyncSession) -> str:
    chapter_number = args.get("chapter_number")
    if not chapter_number:
        result = await db.execute(select(TextbookChapter).order_by(TextbookChapter.chapter_number))
        chapters = result.scalars().all()
        return json.dumps({
            "chapters": [{"chapter_number": c.chapter_number, "title": c.title} for c in chapters]
        }, ensure_ascii=False)
    result = await db.execute(
        select(TextbookChapter).where(TextbookChapter.chapter_number == chapter_number)
    )
    chapter = result.scalar_one_or_none()
    if not chapter:
        return json.dumps({"error": f"章节 {chapter_number} 不存在"}, ensure_ascii=False)
    sections_result = await db.execute(
        select(TextbookSection)
        .where(TextbookSection.chapter_id == chapter.id)
        .order_by(TextbookSection.position_index)
    )
    sections = sections_result.scalars().all()
    content_parts = [f"# 第{chapter.chapter_number}章 {chapter.title}\n"]
    for s in sections:
        content_parts.append(f"## {s.section_number} {s.title}\n{s.content_md}\n")
    return json.dumps({
        "chapter_number": chapter.chapter_number,
        "title": chapter.title,
        "content": "\n".join(content_parts)[:8000]
    }, ensure_ascii=False)


async def _tool_db_operate(args: Dict[str, Any], user_id: int) -> str:
    operation = args.get("operation", "list_tables")
    # 用 current_schema() 代替写死的学科 schema：学生在哪个工作区，就看哪个工作区
    sql_map = {
        "list_tables": "SELECT schemaname, tablename FROM pg_tables WHERE schemaname = current_schema() ORDER BY tablename",
        "show_indexes": "SELECT schemaname, tablename, indexname, indexdef FROM pg_indexes WHERE schemaname = current_schema() ORDER BY tablename",
        "show_locks": "SELECT relation::regclass AS table_name, mode, pid, granted FROM pg_locks WHERE relation IS NOT NULL ORDER BY relation",
        "show_connections": "SELECT state, count(*) AS cnt FROM pg_stat_activity GROUP BY state ORDER BY cnt DESC",
        "show_slow_queries": "SELECT query, calls, total_exec_time, mean_exec_time, rows FROM pg_stat_statements ORDER BY mean_exec_time DESC LIMIT 10",
    }
    if operation == "custom":
        sql = args.get("sql", "")
        if not sql:
            return json.dumps({"error": "custom操作需要提供sql参数"}, ensure_ascii=False)
    else:
        sql = sql_map.get(operation, sql_map["list_tables"])
    await ensure_user_schema(user_id)
    result = await execute_sql_raw(sql, user_id)
    if not result.success:
        return json.dumps({"error": result.error, "operation": operation}, ensure_ascii=False)
    return json.dumps({
        "operation": operation,
        "columns": result.columns,
        "rows": result.rows[:50],
        "row_count": result.row_count
    }, ensure_ascii=False, default=str)


async def _tool_time_stats(user_id: int, db: AsyncSession) -> str:
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        return json.dumps({"error": "用户不存在"}, ensure_ascii=False)
    tasks_result = await db.execute(
        select(UserTask).where(UserTask.user_id == user_id, UserTask.is_correct == True)
    )
    completed = tasks_result.scalars().all()
    total_minutes = user.total_study_time or 0
    hours = total_minutes // 60
    minutes = total_minutes % 60
    return json.dumps({
        "user": user.name,
        "total_study_time": f"{hours}小时{minutes}分钟",
        "total_study_minutes": total_minutes,
        "consecutive_days": user.consecutive_days,
        "last_study_date": str(user.last_study_date) if user.last_study_date else "无",
        "sql_exec_count": user.sql_exec_count,
        "completed_tasks": len(completed),
        "avg_time_per_task": f"{total_minutes // max(len(completed), 1)}分钟" if completed else "无",
    }, ensure_ascii=False)