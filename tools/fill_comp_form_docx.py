# -*- coding: utf-8 -*-
"""用 python-docx 按 DSH 项目内容填写创新赛作品信息收集表。

叙事主线：学生面对成百上千知识点很迷茫 → 能力化成刻度 → 5C 五出口 →
专家团陪跑 → DGM 自进化让路径越走越准。
从原始模板读取，写出到工作副本；可重复执行。
"""
from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

SRC = r"C:/Users/11523/Downloads/【赛题1-模板1】创新赛-作品信息收集表-学校-队名-队长姓名-手机号 （初赛阶段） (1).docx"
DST = r"C:/Users/11523/Downloads/赛题1-作品信息收集表-DSH智课工坊.docx"
FONT = "微软雅黑"
ALIGN = {"center": WD_ALIGN_PARAGRAPH.CENTER,
         "left": WD_ALIGN_PARAGRAPH.LEFT,
         "both": WD_ALIGN_PARAGRAPH.JUSTIFY}


def set_run(run, size=12, bold=False, color="000000", italic=False):
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = RGBColor.from_string(color)
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = rPr.makeelement(qn("w:rFonts"), {})
        rPr.append(rFonts)
    rFonts.set(qn("w:eastAsia"), FONT)
    rFonts.set(qn("w:ascii"), FONT)
    rFonts.set(qn("w:hAnsi"), FONT)


def reset_paragraph(p):
    """清空段落内容与列表/缩进残留。"""
    for r in list(p.runs):
        r._element.getparent().remove(r._element)
    pPr = p._element.pPr
    if pPr is not None:
        for tag in ("w:numPr", "w:ind", "w:jc", "w:spacing", "w:rPr", "w:snapToGrid"):
            for el in pPr.findall(qn(tag)):
                pPr.remove(el)
        # 关闭中文文档网格对齐，避免行距被 15.6pt 网格撑大
        snap = pPr.makeelement(qn("w:snapToGrid"), {qn("w:val"): "0"})
        pPr.append(snap)
    return p


def fill(cell, paras, align="both", color="000000", italic=False, spacing=1.25):
    """paras: list of (text, bold) 或 str"""
    # 删除多余段落，保留第一段
    for p in cell.paragraphs[1:]:
        p._element.getparent().remove(p._element)
    items = [(p, False) if isinstance(p, str) else p for p in paras]
    for i, (text, bold) in enumerate(items):
        p = cell.paragraphs[0] if i == 0 else cell.add_paragraph()
        reset_paragraph(p)
        p.alignment = ALIGN[align]
        pf = p.paragraph_format
        pf.space_before = Pt(0)
        pf.space_after = Pt(2)
        pf.line_spacing = spacing
        run = p.add_run(text)
        set_run(run, bold=bold, color=color, italic=italic)


def set_cell_margins(cell, twips=96):
    """给单元格加左右内边距，避免文字贴住表格线。"""
    tcPr = cell._tc.get_or_add_tcPr()
    for el in tcPr.findall(qn("w:tcMar")):
        tcPr.remove(el)
    mar = tcPr.makeelement(qn("w:tcMar"), {})
    for side in ("left", "right"):
        el = mar.makeelement(qn("w:" + side), {qn("w:w"): str(twips), qn("w:type"): "dxa"})
        mar.append(el)
    tcPr.append(mar)


NAME = "DSH 智课工坊——5C 专家团驱动的能力化学习路径平台"

DOMAIN = ("教育（行业应用）：面向高校与职业院校的专业课学习与人才培养。"
          "解决学生“学了很多课，却说不清能做什么、还差什么”的问题——把课堂知识点直接挂到"
          "岗位能力、竞赛赛点、证书考纲与科研方向上，形成一条可走的路；"
          "同一套建课模版可复用到企业岗前培训与岗位能力认证。")

TECH = [
    "模型与智能体：统一接入 OpenAI 兼容协议的大模型网关，支持多模型切换、SSE 流式输出、并发退避重试与显式降级；专家团为配置驱动的多智能体编排（20 席位 = 1 主控 + 4 类专职 × 5 个方向），新增方向只改配置不改前端。",
    "应用框架：前端 Vue 3 + Vite；后端 Python FastAPI + 异步 SQLAlchemy/asyncpg；PostgreSQL 存储课程包、班级、答题与学情；教材用 PyMuPDF 解析并回写 OCR 章节结构；知识库为本地分块 + 向量索引（numpy + 文件化向量缓存），无需额外向量数据库。",
    "开发方式：全程使用华为云码道 CodeArts 智能体完成编码——需求拆解为文件级改动清单、生成前端页面与后端接口骨架、代码检查与缺陷定位、脚本化重构；代码托管与变更记录均在 CodeArts 仓库，人工只负责能力分口径、评审分与成绩分分离、落盘确定性三处复核。",
    "部署：华为云 ECS（Ubuntu 22.04），systemd 托管后端服务、Nginx 反向代理前端；部署脚本幂等，端口 / 库名 / 服务名与同机其它业务隔离，可共存。",
]

INTRO = [
    ("一、一个学生的困惑，和我们的答案", True),
    "一个学生打开培养方案，三四十门课、上千个知识点，却答不上三个问题：学完能做什么？我现在会多少？离目标岗位还差什么？课程按学期排、教材按章节写、岗位按能力提要求，三套语言互不相通，只能靠师兄师姐的经验猜路。",
    "我们让“能力”成为三者的公共语言。教师导入教材后自动抽出“章—节—知识点”形成知识图谱；再写能力条目，由 AI 提案把知识点挂到能力下、教师逐条确认。于是同一张能力图谱同时连着课堂知识点、岗位要求、竞赛赛点、证书考纲与研究方向——课堂、就业、研究第一次挂在同一根轴上。每次闯关、每道错题、每份 5C 报告都回到这根轴上，变成“我会什么、缺什么”的证据。",
    "5C 专区（课/赛/证/研/岗）是五个出口，不是五个标签页：选“岗”看到目标岗位的能力差距与补齐顺序，选“赛”看到赛点对应的知识点与真题式训练，“证”“研”同理。专家团是陪跑者——1 主控 + 4 类专职子智能体（联网情报、学情分析、组卷评分、报告复核）× 5 方向共 20 席位，围绕学生自选目标并行出意见、给路径、做模拟面试。DGM 自进化让这条路越走越准：题目、能力挂接、专家策略按“生成—自检—择优—留档”循环，只保留实测更好的版本。",
    ("二、“想法到应用”的开发实践与 AI 价值", True),
    "1. 需求理解：我们先做“学生画像”，不做功能列表。以真实课程（寄生虫学、数据库等）为验收样例，把学生的四类困惑翻译成四个可验证的命题：能力要有刻度（能力分）、出口要可导航（5C）、陪跑要可解释（专家团事件流）、路径要能自我修正（DGM 循环）。硬规则：任何页面都必须能从“空课程”进入并给出下一步；禁止把某门课的字段写死，学科差异全部由课程包与教材目录驱动。",
    "2. 代码生成：全程在华为云码道 CodeArts 上完成，以课程包 schema 为唯一边界，由 CodeArts 智能体生成重复度最高的四块——知识图谱三层递归画布、5C 五出口的页面骨架、专家团 20 席位的编排与事件协议、后台变式题队列。人只守三件事：能力分口径、评审分与成绩分分离、落盘必须确定。生成前先出文件级修改清单，禁止跨文件臆造字段。",
    "3. 项目构建：前端 Vue 3 + Vite，后端 FastAPI + 异步 SQLAlchemy，PostgreSQL 存课程包 / 答题 / 学情；专家团用 SSE 单向下发 stage、thought、tool、handoff、debate、report 事件，除 token 增量外全部落库，刷新可回放——这是“可解释”的工程前提。",
    "4. 问题修复：先由 CodeArts 读堆栈与调用链定位，再为“看起来对、其实是错的”缺陷补一条可重放探针。典型两例：学生点“换题重做”没反应，根因是“没有备选题却仍渲染入口”；班级成员进度条不显示，根因是通配选择器把填充元素也涂成了轨道色。修复以探针全绿为准，不靠肉眼截图。",
    "5. 部署上线：CodeArts 生成部署配置与幂等脚本，落到华为云 ECS：systemd 托管后端、Nginx 反向代理前端，端口 / 库名 / 服务名隔离，可与同机其它业务共存。",
    "AI 与云的价值：① 20 个席位的“人格 + 检索式”做成配置而非代码，新增一个方向不用改前端；② 生成能力被约束在“提案层”：变式题、能力挂接、报告初稿由 AI 出，落盘与判分由确定性代码决定——实测模型 500/401 时前端明确标“降级”而不是伪造回答；③ 依托 CodeArts，一门课的题库、画布、答题页与学情页可在数天内成型，“想法到可点开的系统”的周期被压到天级。",
]

SCHEME = [
    ("1、一条主线：把“学什么”变成“差什么”", True),
    "设计目标只有一句：让学生从“我该学什么”走到“我离目标还差什么”，而且能自己看见。主线是能力图谱——教材知识点（自动抽取）、能力条目（教师定义）、出口（5C 五个方向）三段挂接；学生每一次作答都折算成能力刻度上的增量，错题不再只是“错了”，而是“这项能力还缺哪一块”。",
    ("2、四个创新点", True),
    "模块1 能力化——统一刻度。教师写能力，AI 只出“章节归入哪个能力 + 权重 + 理由”的提案，教师逐条确认后才落盘，改挂做防环校验（排除自身及后代）。能力分由后端按 4 项 rubric 分项重算，不采信模型自报总分；班级裁剪与判分共用同一套函数，杜绝“清单少一关、分母仍按三关算”导致学生永远通不了关。",
    "模块2 5C 五出口——课、赛、证、研、岗不是五个标签页，而是五条从课堂到出口的映射：选“岗”看岗位能力差距与补齐顺序，选“赛”看赛点对应知识点与真题式训练，选“证”看考纲覆盖，选“研”看文献与方法缺口。平台学情与联网情报分开标注，情报逐条带来源链接，绝不编造“本校就业率”这类库里不存在的数字。",
    "模块3 专家团——陪跑而不是答题。1 位主控 + 4 类专职子智能体（联网情报 / 学情分析 / 组卷评分 / 报告复核）× 5 个方向 = 20 席位；主控只做拆解、分派与汇总，情报与学情并行产出意见卡；入场有 5 席位签到与阶段时间轴，过程以 stage / thought / tool / handoff / debate / report 事件落库，刷新可回放。面试模式用独立 4 项量规（30/25/25/20），总分后端重算；评审分只在本模块展示，绝不写进能力分或成绩单。",
    "模块4 DGM 自进化——让路径自己变准。按 Darwin Gödel Machine（达尔文·哥德尔机）的“自我改写—实测验证—档案留存”范式落三层：① 题目层（已落地）：教师保存题目即入队，生成 3 道变式，用平台自己的判分器自答自检，通过才入库并打 variant / from:原题 标签，学生答错可换题重做；② 能力层（已落地）：AI 提案挂接 → 教师确认 → 能力分变化回流，成为下一轮提案的先验；③ 专家层（迭代中）：把专家团的检索式、量规权重与协作拓扑当作可变异“基因”，任务结束后用真实评分与学生反馈做适应度，只保留更优变体并留档。",
    ("3、工程底座（决定上面能不能跑住）", True),
    "课程包是唯一真源：关卡、任务、题目全部描述在结构化课程包里，班级只存 7 个差异字段（隐藏关卡、隐藏任务、开放时间、截止时间、顺序解锁、阶段上限、每关题量），同一门课可被不同班级以不同强度投放。题库生成走后台串行队列，按内容指纹去重，模型调用在课程写锁之外进行，避免“生成时锁死整门课”。全链路有可重放探针（无头浏览器量真实 DOM、后端全链脚本），修复以探针全绿为准。",
    ("4、最终效果（可量化）", True),
    "① 题库自进化：一门课 170 道题一次性配齐备选题，变式重做链路探针 25/25 通过；② 能力刻度：能力分 100% 由后端 rubric 重算，与班级裁剪同源，杜绝“永不通关”；③ 5C 与专家团可用性：20 席位全部可入场、5 个方向全部开放，过程事件 100% 落盘可回放；④ 稳定性：模型异常时显式降级、不写缓存，不产生伪回答污染学情；⑤ 建课效率：四步（知识图谱→能力图谱→关卡任务→5C）即可产出可投放课程，“空课程”也给出下一步引导。",
]

SHOW = [
    "在线演示地址：【待填，如 http://xxx.xxx.xxx.xxx:端口】（演示账号：【待填】／【待填】）",
    "附件：① 系统截图（教师建课工作台、知识图谱画布、5C 专区五出口、专家团协作流与模拟面试、班级学情与花名册）；② 3–5 分钟演示视频（单独作为附件打包上传）。",
]


def main():
    doc = Document(SRC)
    t = doc.tables[0]

    def C(row, col):
        return t.cell(row - 1, col - 1)

    jobs = [
        ((2, 2), ["【待填：学校全称】"], "center", "000000", False),
        ((3, 2), ["【待填：队伍名称】"], "center", "000000", False),
        ((5, 2), ["【待填】"], "center", "000000", False),
        ((5, 3), ["【待填】"], "center", "000000", False),
        ((5, 4), ["【待填】"], "center", "000000", False),
        ((5, 5), ["【待填】"], "center", "000000", False),
        ((6, 2), ["【待填：队长手机号】"], "center", "000000", False),
        ((7, 2), ["【待填：队长邮箱】"], "center", "000000", False),
        ((8, 2), ["（此处插入 1 张约 2MB 的团队合照）"], "center", "808080", True),
        ((11, 2), [NAME], "left", "000000", False),
        ((12, 2), [DOMAIN], "both", "000000", False),
        ((13, 2), TECH, "left", "000000", False),
        ((14, 2), INTRO, "both", "000000", False),
        ((15, 2), SCHEME, "both", "000000", False),
        ((16, 2), SHOW, "left", "000000", False),
    ]

    for (row, col), paras, align, color, italic in jobs:
        cell = C(row, col)
        fill(cell, paras, align=align, color=color, italic=italic)
        set_cell_margins(cell, 96)
        if row in (13, 14, 15, 16):
            cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP

    # 表格后的收尾段落压到 1pt，避免多出一张空白页
    last = doc.paragraphs[-1]
    last.paragraph_format.space_before = Pt(0)
    last.paragraph_format.space_after = Pt(0)
    last.paragraph_format.line_spacing = 1.0
    if not last.runs:
        last.add_run("")
    for r in last.runs:
        r.font.size = Pt(1)

    doc.save(DST)

    # 字数校验
    i1 = next(i for i, p in enumerate(INTRO) if isinstance(p, tuple) and p[0].startswith("二"))
    part1 = sum(len(p) for p in INTRO[1:i1])
    part2 = sum(len(p) for p in INTRO[i1 + 1:])
    print(f"作品介绍：段一 {part1} 字（限 500），段二 {part2} 字（限 1000）")

    d2 = Document(DST)
    for r in range(1, 17):
        txt = d2.tables[0].cell(r - 1, 1).text.replace("\n", " / ")
        print(r, "|", txt[:70])
    print("SAVED", DST)


if __name__ == "__main__":
    main()
