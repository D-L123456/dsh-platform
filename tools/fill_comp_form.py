# -*- coding: utf-8 -*-
"""按 DSH 项目内容填写创新赛作品信息收集表。

策略：只用文本级编辑（replace_text / insert_text / batch_execute），
不调用 doc_set_table_cells —— 该工具写入横向合并单元格会给表加列。
"""
import json
import subprocess

EDS = r"D:\workbuddy\resources\app.asar.unpacked\resources\plugins\workbuddy-builtin\skills\workbuddy-local-office-edit\edsdk.py"
PY = r"D:\python\python.exe"
F = r"C:/Users/11523/Downloads/赛题1-作品信息收集表-DSH智课工坊.docx"
TMP = r"D:\DSH\tools\_cell_args.json"

BLACK = {"font_family": "微软雅黑", "font_size": 12, "color": "000000", "italic": False}


def call(tool, args):
    with open(TMP, "w", encoding="utf-8") as f:
        json.dump(args, f, ensure_ascii=False)
    p = subprocess.run([PY, EDS, "call", tool, "--json-file", TMP],
                       capture_output=True, text=True, encoding="utf-8")
    out = (p.stdout or "").strip()
    try:
        return json.loads(out)
    except Exception:
        return {"raw": out, "err": True}


def cell_range(row, col):
    t = call("doc_list_tables", {"file_id": F})["tables"][0]
    assert t["col_count"] == 5, f"表格列数异常 {t['col_count']}"
    for c in t["editable_cells"]:
        if c["row"] == row and c["col"] == col:
            return c["start"], c["end"]
    raise SystemExit(f"找不到单元格 ({row},{col})")


def fill_cell(row, col, paras, align="both", fmt=None):
    start, end = cell_range(row, col)
    first = paras[0]["text"]
    if end > start:
        call("doc_replace_text", {"file_id": F, "ranges": [{"begin": start, "end": end}],
                                  "text": first})
    else:
        call("doc_insert_text", {"file_id": F, "idx": start, "text": first})

    f = dict(BLACK)
    if fmt:
        f.update(fmt)
    call("doc_update_text_property", {"file_id": F, "ranges": [
        {"begin": start, "end": start + len(first)}], **f})

    if len(paras) > 1:
        blocks = []
        for p in paras[1:]:
            tf = dict(BLACK)
            if p.get("bold"):
                tf["bold"] = True
            blocks.append({"block": "paragraph", "calls": [{
                "tool": "doc_insert_paragraph_with_text",
                "args": {"text": p["text"], "text_format": tf},
            }]})
        r = call("doc_batch_execute", {"file_id": F,
                                      "idx": start + len(first), "blocks": blocks})
        if r.get("blocks_executed") != len(blocks):
            raise SystemExit(f"({row},{col}) 段落写入不完整: {r}")

    if paras[0].get("bold"):
        call("doc_update_text_property", {"file_id": F, "bold": True, "ranges": [
            {"begin": start, "end": start + len(first)}]})

    # 对齐
    loc = call("doc_find", {"file_id": F, "text": first})
    if loc.get("locations"):
        pid = loc["locations"][0]["paragraph_id"]
        call("doc_modify_paragraph", {"file_id": F, "paragraph_id": pid, "jc": align})
    print(f"  ok ({row},{col}) {len(paras)} 段")


def P(text, bold=False):
    return {"text": text, "bold": bold}


NAME = "DSH 智课工坊——面向“岗课赛证研”一体化的 AI 课程建设与 5C 智能助学平台"

TECH = [
    P("模型服务：统一接入 OpenAI 兼容协议的大模型网关，支持多模型切换、SSE 流式输出、并发退避重试与显式降级；教材解析与知识库检索采用本地分块 + 向量索引（numpy + 文件化向量缓存），无需额外向量数据库。"),
    P("应用框架：前端 Vue 3 + Vite；后端 Python FastAPI + 异步 SQLAlchemy/asyncpg；PostgreSQL 存储课程包、班级、答题与学情数据；教材用 PyMuPDF 解析并回写 OCR 章节结构。"),
    P("开发与部署：以 AI 编程助手承担需求拆解、接口与页面骨架生成、缺陷定位与脚本化重构；系统部署于华为云 ECS（Ubuntu 22.04），systemd 托管后端服务、Nginx 反向代理前端。"),
    P("【请据实补充：本队使用华为云码道 CodeArts 智能体 / RDS / Redis 的具体环节与效果；未使用请删除本行】"),
]

INTRO = [
    P("一、方案的背景与价值", True),
    P("高校专业课建设长期存在三处断裂：教材内容、岗位能力标准与课堂任务彼此脱节；教师建一门课的隐性工作量极大——拆章抽知识点、写能力条目、逐题出卷、按班投放，几乎全靠个人经验；学生学习数据散落在多个平台，难以回流到课程改进。"),
    P("本作品把“建课”从个人经验变成一条可复用的四步流水线：导入教材后自动抽出“章—节—知识点”形成知识图谱；教师填写能力条目后，由 AI 提案把知识点挂接到能力下（逐条人工确认，可改权重与理由）；再把能力落成闯关任务与题库，每道题自动配 3 道变式，答错可“换题重做”；最后按“课、赛、证、研、岗”五个 5C 专区组织学习路径。教师端只保留“建课工作台”与“我的班级”两个域：课程包是唯一真源，班级只记录差异（隐藏关卡、开放/截止时间、顺序解锁、每关题量），同一门课可被不同班级以不同强度投放。"),
    P("价值：建课从“周”级压到“小时”级，教师从重复出题与排版中解放；学习过程沉淀为可解释的能力画像；学生可获得面向目标岗位、竞赛与考证的路径建议和模拟面试。"),
    P("二、“想法到应用”的开发实践与 AI 价值", True),
    P("1. 需求理解：以真实课程（寄生虫学、数据库等）作为验收样例，把模糊需求翻译成可执行的四步流程与接口契约。硬规则是“任何页面都必须能从空课程进入并给出下一步引导”，避免功能只在样例数据下成立；同时禁止把某门课的字段写死在代码里，学科差异全部由课程包与教材目录驱动。"),
    P("2. 代码生成：以课程包 schema 为唯一边界，让 AI 承担重复度高的部分——课程/班级增删改查、知识图谱画布的三层递归布局、答题页多题型渲染、后台变式题生成队列；人负责评分口径、边界与验收。生成前先产出文件级修改清单，禁止跨文件臆造字段。"),
    P("3. 项目构建：前端 Vue 3 + Vite 与后端 FastAPI 分离，开发期统一走 Vite 代理；课程包、班级策略、学情计算分层，业务规则不散落在接口里；所有改动以幂等脚本落地，可重放、可回滚。"),
    P("4. 问题修复：为“看起来对、其实是错的”缺陷补一条可重放探针（无头浏览器量真实 DOM、后端全链路脚本）。例如“换题重做点了没反应”最终定位为“没有备选题却仍渲染入口”；“成员进度条不显示”定位为通配选择器把填充元素也涂成了轨道色。修复以探针全绿为准，不靠肉眼截图。"),
    P("5. 部署上线：华为云 ECS 上以 systemd 托管后端、Nginx 反向代理前端，部署脚本幂等，端口、库名与服务名全部隔离，可与同机其它业务共存。"),
    P("AI 与云产品的实际价值：① 把“想法”变成“可点开的系统”的周期显著缩短，一门课的题库、画布、答题页与学情页可在数天内成型；② AI 能力统一走网关，模型可替换、可降级——实测模型服务返回 500/401 时，前端明确提示“服务暂不可用”并拒绝把结果写入缓存，而不是伪造回答，保护了学业数据的可信度；③ 生成式能力被约束在“提案”层：AI 只出变式题、能力挂接建议与报告初稿，落盘与判分始终由确定性代码与原题口径决定。"),
]

SCHEME = [
    P("1、整体技术方案", True),
    P("系统分四层：① 课程包层——用结构化课程包（stages 关卡 / task 任务 / items 题目）描述一门课，是课程内容的唯一真源；② 服务层——FastAPI 提供建课、投放、答题、学情与 5C 编排接口；③ 智能层——大模型网关 + 教材检索 + 后台任务队列（变式题生成）；④ 表现层——Vue 3 教师建课工作台与学生端。"),
    P("班级差异用 7 个字段表达（隐藏关卡、隐藏任务、开放时间、截止时间、顺序解锁、阶段上限、每关题量），统一在课程包层裁剪后再计算清单、进度、能力分与 5C，确保“学生看到的”与“判分用的”是同一份结果——这一点直接决定了班级能否正常通关。"),
    P("2、关键技术模块", True),
    P("模块1 教材导入与知识图谱：PyMuPDF 解析教材 PDF，OCR 结构回写“章—节—页码”，知识点与页码双向可回链，答题时可一键回到教材原文；OCR 章节与教师手编的能力图谱分表存放，互不覆盖。"),
    P("模块2 能力图谱与 AI 挂接：教师维护能力点，AI 只输出“章节归入哪个能力 + 权重 + 理由”的提案，前端弹窗逐条确认后才落盘；改挂时做防环校验（排除自身及后代）。画布支持“能力→章→知识点”三层递归布局。"),
    P("模块3 关卡任务与变式题生成：教师保存题目后，后台按内容指纹去重入队，串行 worker 在课程写锁之外调用模型生成 3 道变式，再用平台自己的判分器“自答自检”把关；通过后在锁内追加到题库并打 variant / from:原题 标签。学生答错后可“换题重做”，接口按单题换题并下发 has_variant，409 防止原地重答。"),
    P("模块4 5C 专家团：1 位主控 + 4 类专职子智能体（联网情报、学情分析、组卷评分、报告复核）× 5 团（课 / 赛 / 证 / 研 / 岗）共 20 席位。主控只做拆解、分派与汇总；情报与学情并行产出意见卡。全过程以 stage / thought / tool / handoff / debate / report 事件落库，前端可按时间回放；思考链用结构化事件而非模型裸推理，保证可解释。评审分独立口径，绝不写入能力分或成绩单。"),
    P("模块5 班级投放与学情：按班裁剪关卡与题量、时间窗与顺序解锁；能力分由后端按 4 项 rubric 分项重算，不采信模型自报总分；花名册以“工牌墙”呈现，点开即看进度、总分、名次与能力 Top3。"),
    P("3、方案最终达到的效果（可量化）", True),
    P("① 题库：一门课 170 道题一次性配齐备选题，变式重做链路自动化探针 25/25 通过；② 建课：所有页面均可从“空课程”进入，教师四步（知识图谱→能力图谱→关卡任务→5C）即可产出可投放课程；③ 判分一致性：班级裁剪与判分共用同一套裁剪函数，杜绝“清单少一关、分母仍按三关算”导致学生永远无法通关；④ 稳定性：模型异常时显式降级、不写缓存，不产生伪回答污染学情；⑤ 可解释性：5C 协作过程全量事件落盘可回放，报告逐条带来源链接。"),
]

SHOW = [
    P("在线演示地址：【待填，如 http://xxx.xxx.xxx.xxx:端口】（演示账号：【待填】／【待填】）"),
    P("附件：① 系统截图 6 张（教师建课工作台、知识图谱画布、关卡任务与题库、学生闯关页、5C 专家团协作流、班级学情与花名册）；② 3–5 分钟演示视频（单独作为附件打包上传）。"),
]


def main():
    fill_cell(2, 2, [P("【待填：学校全称】")], align="center")
    fill_cell(3, 2, [P("【待填：队伍名称】")], align="center")
    fill_cell(5, 2, [P("【待填：指导老师姓名】")], align="center")
    fill_cell(5, 3, [P("【待填：队长姓名】")], align="center")
    fill_cell(5, 4, [P("【待填：队员姓名】")], align="center")
    fill_cell(5, 5, [P("【待填：队员姓名】")], align="center")
    fill_cell(6, 2, [P("【待填：队长手机号】")], align="center")
    fill_cell(7, 2, [P("【待填：队长邮箱】")], align="center")
    fill_cell(8, 2, [P("（此处插入 1 张约 2MB 的团队合照）")], align="center",
              fmt={"color": "808080", "italic": True})
    fill_cell(11, 2, [P(NAME)], align="left")
    fill_cell(12, 2, [P("教育（行业应用）：高校与职业院校专业课的课程建设、人才培养方案落地、班级教学组织与学业评价；同一套建课模版可复用到企业岗前培训与岗位能力认证。")])

    # 技术方案单元格原带列表编号，先取消编号与缩进
    loc = call("doc_find", {"file_id": F, "text": "整体技术方案介绍"})
    pid = loc["locations"][0]["paragraph_id"]
    call("doc_modify_paragraph", {"file_id": F, "paragraph_id": pid, "numbering": "none"})
    call("doc_modify_paragraph", {"file_id": F, "paragraph_id": pid,
                                 "paragraph_style": "Normal",
                                 "left_indent": 0, "hanging_indent": 0})

    fill_cell(13, 2, TECH, align="left")
    fill_cell(14, 2, INTRO)
    fill_cell(15, 2, SCHEME)
    fill_cell(16, 2, SHOW, align="left")

    call("save_file", {"file_id": F, "file_path": F})
    print("SAVED")


if __name__ == "__main__":
    main()
