import re
import psycopg2

DATABASE_URL = "postgresql://postgres:postgres@localhost:5432/opengauss_training"

# 精确映射：知识节点ID -> 教材内容提取规则
# source_chapter: 从哪一章提取
# extract_type: 提取方式
#   "section": 提取整个二级标题下的内容
#   "subsection": 提取三级标题下的内容
#   "range": 提取从start_sub到end_sub之间的内容
#   "custom": 自定义提取逻辑
# start_pattern / end_pattern: 用于定位的标题模式
NODE_EXTRACT_RULES = [
    # === 分支1: 能够使用数据库 ===
    # 1.1 安装和配置openGauss -> 第2章全部（4个小节都相关）
    {"node_id": "1.1", "source_chapter": 2, "extract_type": "section", "start_pattern": r"##\s*2\.1", "end_pattern": r"##\s*2\.5", "title": "openGauss安装与配置"},

    # 1.2.1 使用create,alter建库表和修改表 -> 3.1数据类型 + 4.1.2 DDL + 4.1.4 DML
    {"node_id": "1.2.1", "source_chapter": 3, "extract_type": "section", "start_pattern": r"##\s*3\.1", "end_pattern": r"##\s*3\.2", "title": "openGauss数据类型"},
    {"node_id": "1.2.1", "source_chapter": 4, "extract_type": "subsection", "start_pattern": r"###\s*4\.1\.2", "end_pattern": r"###\s*4\.1\.4", "title": "DDL数据定义语言"},
    {"node_id": "1.2.1", "source_chapter": 4, "extract_type": "subsection", "start_pattern": r"###\s*4\.1\.4", "end_pattern": r"###\s*4\.1\.5", "title": "DML数据操纵语言"},

    # 1.2.2 使用Data Studio可视化工具 -> 3.1中Data Studio相关段落
    {"node_id": "1.2.2", "source_chapter": 3, "extract_type": "section", "start_pattern": r"##\s*3\.1", "end_pattern": r"##\s*3\.2", "title": "Data Studio与数据类型"},

    # 1.3.1 数据表关系与约束 -> 3.3.1+3.3.2+3.3.4+3.3.5
    {"node_id": "1.3.1", "source_chapter": 3, "extract_type": "range", "sub_patterns": [r"###\s*3\.3\.1", r"###\s*3\.3\.2", r"###\s*3\.3\.4", r"###\s*3\.3\.5"], "title": "数据表关系与约束"},

    # 1.3.2 行存表与列存表 -> 3.2.1+3.2.2
    {"node_id": "1.3.2", "source_chapter": 3, "extract_type": "range", "sub_patterns": [r"###\s*3\.2\.1", r"###\s*3\.2\.2"], "title": "行存表与列存表"},

    # 1.3.3 内存表 -> 10.2 MOT
    {"node_id": "1.3.3", "source_chapter": 10, "extract_type": "section", "start_pattern": r"##\s*10\.2", "end_pattern": r"##\s*10\.3", "title": "MOT内存优化表"},

    # 1.3.4 增删改查基本语句 -> 3.3.6 + 4.1.4 DML
    {"node_id": "1.3.4", "source_chapter": 3, "extract_type": "subsection", "start_pattern": r"###\s*3\.3\.6", "end_pattern": r"##\s*3\.4", "title": "修改与删除表"},
    {"node_id": "1.3.4", "source_chapter": 4, "extract_type": "subsection", "start_pattern": r"###\s*4\.1\.4", "end_pattern": r"###\s*4\.1\.5", "title": "DML增删改查"},

    # 1.4.1 子查询 -> 4.2.6
    {"node_id": "1.4.1", "source_chapter": 4, "extract_type": "subsection", "start_pattern": r"###\s*4\.2\.6", "end_pattern": r"###\s*4\.2\.7", "title": "子查询"},

    # 1.4.2 嵌套查询 -> 4.2.6 (嵌套查询和子查询在教材中是同一节)
    {"node_id": "1.4.2", "source_chapter": 4, "extract_type": "subsection", "start_pattern": r"###\s*4\.2\.6", "end_pattern": r"###\s*4\.2\.7", "title": "嵌套查询"},

    # 1.4.3 分组查询 -> 4.2.9
    {"node_id": "1.4.3", "source_chapter": 4, "extract_type": "subsection", "start_pattern": r"###\s*4\.2\.9", "end_pattern": r"###\s*4\.2\.10", "title": "分组查询"},

    # 1.4.4 多表查询 -> 4.2.5
    {"node_id": "1.4.4", "source_chapter": 4, "extract_type": "subsection", "start_pattern": r"###\s*4\.2\.5", "end_pattern": r"###\s*4\.2\.6", "title": "多表连接查询"},

    # 1.4.5 聚集查询 -> 4.2.8
    {"node_id": "1.4.5", "source_chapter": 4, "extract_type": "subsection", "start_pattern": r"###\s*4\.2\.8", "end_pattern": r"###\s*4\.2\.9", "title": "聚集查询"},

    # === 分支2: 能够实现数据优化和封装 ===
    # 2.1.1 使用视图优化查询 -> 5.1
    {"node_id": "2.1.1", "source_chapter": 5, "extract_type": "section", "start_pattern": r"##\s*5\.1", "end_pattern": r"##\s*5\.2", "title": "视图"},

    # 2.1.2 使用索引优化查询 -> 5.2
    {"node_id": "2.1.2", "source_chapter": 5, "extract_type": "section", "start_pattern": r"##\s*5\.2", "end_pattern": r"##\s*5\.3", "title": "索引"},

    # 2.2.1 使用事务实现业务数据一致性 -> 5.3
    {"node_id": "2.2.1", "source_chapter": 5, "extract_type": "section", "start_pattern": r"##\s*5\.3", "end_pattern": r"##\s*5\.4", "title": "事务"},

    # 2.2.2 使用存储过程封装业务操作 -> 6.1
    {"node_id": "2.2.2", "source_chapter": 6, "extract_type": "section", "start_pattern": r"##\s*6\.1", "end_pattern": r"##\s*6\.2", "title": "存储过程"},

    # 2.2.3 使用触发器实现日志管理 -> 6.2+6.3
    {"node_id": "2.2.3", "source_chapter": 6, "extract_type": "section", "start_pattern": r"##\s*6\.2", "end_pattern": r"##\s*6\.4", "title": "触发器与游标"},

    # === 分支3: 能够进行数据库设计 ===
    # 3.1 根据需求绘制ER图 -> 7.1+7.2+7.3
    {"node_id": "3.1", "source_chapter": 7, "extract_type": "range_sections", "start_pattern": r"##\s*7\.1", "end_pattern": r"##\s*7\.4", "title": "需求分析与ER图设计"},

    # 3.2 使用三范式进行数据库设计 -> 7.4.3
    {"node_id": "3.2", "source_chapter": 7, "extract_type": "subsection", "start_pattern": r"###\s*7\.4\.3", "end_pattern": r"##\s*7\.5", "title": "三范式与规范设计"},

    # 3.3 概念、逻辑、物理结构设计 -> 7.3+7.4.1+7.4.2+7.5.1
    {"node_id": "3.3", "source_chapter": 7, "extract_type": "range_sections", "start_pattern": r"##\s*7\.3", "end_pattern": r"###\s*7\.5\.2", "title": "概念逻辑物理结构设计"},

    # 3.4 正则化与反范式化 -> 7.5.2+7.5.3+7.6
    {"node_id": "3.4", "source_chapter": 7, "extract_type": "range_sections", "start_pattern": r"###\s*7\.5\.2", "end_pattern": r"##\s*7\.7", "title": "正则化与反范式化"},

    # === 分支4: 能够进行数据库开发 ===
    # 4.1 开发设计规范 -> 8.1
    {"node_id": "4.1", "source_chapter": 8, "extract_type": "section", "start_pattern": r"##\s*8\.1", "end_pattern": r"##\s*8\.2", "title": "开发设计规范"},

    # 4.2.1 JDBC接口 -> 8.2
    {"node_id": "4.2.1", "source_chapter": 8, "extract_type": "section", "start_pattern": r"##\s*8\.2", "end_pattern": r"##\s*8\.3", "title": "基于JDBC开发"},

    # 4.2.2 ODBC接口 -> 8.4
    {"node_id": "4.2.2", "source_chapter": 8, "extract_type": "section", "start_pattern": r"##\s*8\.4", "end_pattern": r"##\s*8\.5", "title": "基于ODBC开发"},

    # 4.2.3 Python接口 -> 8.3
    {"node_id": "4.2.3", "source_chapter": 8, "extract_type": "section", "start_pattern": r"##\s*8\.3", "end_pattern": r"##\s*8\.4", "title": "基于Psycopg开发"},

    # === 分支5: 能够实现数据库迁移 ===
    # 5.1-5.5 -> 第9章9.1节各子节
    {"node_id": "5.1", "source_chapter": 9, "extract_type": "custom_9_1", "sub": "9.1.2-full", "title": "全量迁移"},
    {"node_id": "5.2", "source_chapter": 9, "extract_type": "custom_9_1", "sub": "9.1.2-incr", "title": "增量迁移"},
    {"node_id": "5.3", "source_chapter": 9, "extract_type": "custom_9_1", "sub": "9.1.4", "title": "反向迁移"},
    {"node_id": "5.4", "source_chapter": 9, "extract_type": "custom_9_1", "sub": "9.1.3", "title": "数据校验"},
    {"node_id": "5.5", "source_chapter": 9, "extract_type": "custom_9_1", "sub": "9.1.5", "title": "一站式迁移工具"},

    # === 分支6: 能够数据库性能调优 ===
    # 6.1-6.7 -> 第9章9.2节各子节
    {"node_id": "6.1", "source_chapter": 9, "extract_type": "subsection", "start_pattern": r"###\s*9\.2\.1", "end_pattern": r"###\s*9\.2\.2", "title": "执行计划与WDR报告"},
    {"node_id": "6.2", "source_chapter": 9, "extract_type": "subsection", "start_pattern": r"###\s*9\.2\.2", "end_pattern": r"###\s*9\.2\.3", "title": "表结构优化"},
    {"node_id": "6.3", "source_chapter": 9, "extract_type": "subsection", "start_pattern": r"###\s*9\.2\.3", "end_pattern": r"###\s*9\.2\.4", "title": "索引优化"},
    {"node_id": "6.4", "source_chapter": 9, "extract_type": "subsection", "start_pattern": r"###\s*9\.2\.5", "end_pattern": r"###\s*9\.2\.6", "title": "子查询优化"},
    {"node_id": "6.5", "source_chapter": 9, "extract_type": "subsection", "start_pattern": r"###\s*9\.2\.4", "end_pattern": r"###\s*9\.2\.5", "title": "参数优化"},
    {"node_id": "6.6", "source_chapter": 9, "extract_type": "subsection", "start_pattern": r"###\s*9\.2\.6", "end_pattern": r"###\s*9\.2\.7", "title": "SQL改写"},
    {"node_id": "6.7", "source_chapter": 9, "extract_type": "subsection", "start_pattern": r"###\s*9\.2\.7", "end_pattern": r"##\s*9\.3", "title": "CBO优化器"},

    # === 分支7: 掌握openGauss高级特性 ===
    # 7.1 安全特性 -> 10.1
    {"node_id": "7.1", "source_chapter": 10, "extract_type": "section", "start_pattern": r"##\s*10\.1", "end_pattern": r"##\s*10\.2", "title": "安全高阶特性"},
    # 7.2 MOT -> 10.2
    {"node_id": "7.2", "source_chapter": 10, "extract_type": "section", "start_pattern": r"##\s*10\.2", "end_pattern": r"##\s*10\.3", "title": "MOT内存优化表"},
    # 7.3 AI特性 -> 10.3
    {"node_id": "7.3", "source_chapter": 10, "extract_type": "section", "start_pattern": r"##\s*10\.3", "end_pattern": r"##\s*10\.4", "title": "AI特性"},

    # === 分支8: 成为openGauss开发者 ===
    # 8.1 社区组织 -> 10.4.1
    {"node_id": "8.1", "source_chapter": 10, "extract_type": "subsection", "start_pattern": r"###\s*10\.4\.1", "end_pattern": r"###\s*10\.4\.2", "title": "社区组织"},
    # 8.2 社区贡献 -> 10.4.2
    {"node_id": "8.2", "source_chapter": 10, "extract_type": "subsection", "start_pattern": r"###\s*10\.4\.2", "end_pattern": r"##\s*10\.5", "title": "社区贡献"},
    # 8.3 代码发布 -> 11.1+11.2
    {"node_id": "8.3", "source_chapter": 11, "extract_type": "range_sections", "start_pattern": r"##\s*11\.1", "end_pattern": None, "title": "场景综合实验"},
]


def extract_between_patterns(content, start_pattern, end_pattern=None):
    start_match = re.search(start_pattern, content, re.MULTILINE)
    if not start_match:
        return ""
    start = start_match.end()
    if end_pattern:
        remaining = content[start:]
        end_match = re.search(end_pattern, remaining, re.MULTILINE)
        if end_match:
            end = start + end_match.start()
        else:
            end = len(content)
    else:
        end = len(content)
    return content[start:end].strip()


def extract_subsections(content, sub_patterns):
    parts = []
    for pat in sub_patterns:
        match = re.search(pat, content, re.MULTILINE)
        if match:
            start = match.end()
            remaining = content[start:]
            next_heading = re.search(r'(?:^|\n)(?:##\s+\d+\.\d+|###\s+\d+\.\d+)', remaining, re.MULTILINE)
            if next_heading:
                end = start + next_heading.start()
            else:
                end = len(content)
            parts.append(content[start:end].strip())
    return "\n\n".join(parts)


def main():
    conn = psycopg2.connect(DATABASE_URL)
    cur = conn.cursor()

    cur.execute("SELECT id, chapter_number, content_md FROM textbook_chapters ORDER BY chapter_number")
    chapters = cur.fetchall()
    chapters_map = {ch_num: content for _, ch_num, content in chapters}
    chapters_id_map = {ch_num: ch_id for ch_id, ch_num, _ in chapters}

    cur.execute("TRUNCATE textbook_sections")

    total = 0
    for rule in NODE_EXTRACT_RULES:
        node_id = rule["node_id"]
        ch_num = rule["source_chapter"]
        title = rule["title"]
        extract_type = rule["extract_type"]
        content_md = chapters_map.get(ch_num, "")
        ch_id = chapters_id_map.get(ch_num)

        if not content_md or not ch_id:
            print(f"  SKIP {node_id} (no chapter {ch_num})")
            continue

        extracted = ""

        if extract_type == "section":
            extracted = extract_between_patterns(content_md, rule["start_pattern"], rule.get("end_pattern"))
        elif extract_type == "subsection":
            extracted = extract_between_patterns(content_md, rule["start_pattern"], rule.get("end_pattern"))
        elif extract_type == "range":
            extracted = extract_subsections(content_md, rule["sub_patterns"])
        elif extract_type == "range_sections":
            extracted = extract_between_patterns(content_md, rule["start_pattern"], rule.get("end_pattern"))
        elif extract_type == "custom_9_1":
            sub = rule.get("sub", "")
            if sub == "9.1.2-full":
                s912 = extract_between_patterns(content_md, r"9\.1\.2", r"9\.1\.3")
                fm = re.search(r'1\.全量迁移', s912)
                im = re.search(r'2\.增量迁移', s912)
                if fm and im:
                    extracted = s912[fm.start():im.start()].strip()
                else:
                    extracted = s912
            elif sub == "9.1.2-incr":
                s912 = extract_between_patterns(content_md, r"9\.1\.2", r"9\.1\.3")
                im = re.search(r'2\.增量迁移', s912)
                if im:
                    extracted = s912[im.start():].strip()
                else:
                    extracted = s912
            elif sub == "9.1.3":
                extracted = extract_between_patterns(content_md, r"9\.1\.3", r"9\.1\.4")
            elif sub == "9.1.4":
                extracted = extract_between_patterns(content_md, r"9\.1\.4", r"9\.1\.5")
            elif sub == "9.1.5":
                extracted = extract_between_patterns(content_md, r"9\.1\.5", r"##\s*9\.2")

        if not extracted:
            print(f"  WARN {node_id} -> {title}: no content extracted")
            continue

        section_number = f"node-{node_id}-{total}"

        cur.execute(
            "INSERT INTO textbook_sections (chapter_id, section_number, title, content_md, node_ids, position_index) VALUES (%s, %s, %s, %s, %s, %s)",
            (ch_id, section_number, title, extracted, [node_id], total)
        )
        total += 1
        print(f"  {node_id:8s} | {title[:30]:30s} | {len(extracted):6d} chars")

    conn.commit()
    cur.close()
    conn.close()
    print(f"\nTotal: {total} sections")


if __name__ == "__main__":
    main()
