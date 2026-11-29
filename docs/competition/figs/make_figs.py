# -*- coding: utf-8 -*-
"""生成技术方案配图（SVG -> PNG @2x）。纯手写坐标，不依赖绘图库。"""
import os
import subprocess
import sys

OUT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(OUT, "svg")
os.makedirs(SRC, exist_ok=True)

INK = "#1b2430"
SUB = "#5b6a78"
LINE = "#c6d0d9"
TEAL = "#0c8599"
TEALBG = "#e8f3f5"
BRASS = "#a8842f"
BRASSBG = "#f8f1e1"
GRAY = "#f4f6f7"
WARN = "#b4544c"
WARNBG = "#f9e9e7"
GREEN = "#2c7a5a"
GREENBG = "#e7f3ec"
BLUE = "#3c5a8a"
BLUEBG = "#eef2f8"
PURPLE = "#6b4f8a"
PURPLEBG = "#f1ecf6"
FONT = "Microsoft YaHei, PingFang SC, Source Han Sans SC, sans-serif"
MONO = "Consolas, Cascadia Mono, Microsoft YaHei, monospace"


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def T(x, y, s, size=13, fill=INK, anchor="middle", weight="400", op=1.0, ls=0, mono=False):
    fam = MONO if mono else FONT
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{fam}" font-size="{size}" '
            f'fill="{fill}" text-anchor="{anchor}" font-weight="{weight}" '
            f'opacity="{op}" letter-spacing="{ls}">{esc(s)}</text>')


def R(x, y, w, h, fill="#ffffff", stroke=LINE, rx=9, sw=1.2, dash=None, op=1.0):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}" opacity="{op}"{d}/>')


def BOX(x, y, w, h, title, lines=(), fill="#ffffff", stroke=LINE, rx=9, ts=14, lsz=11.5,
        tfill=INK, lfill=SUB, dash=None, sw=1.2, tweight="600"):
    out = [R(x, y, w, h, fill, stroke, rx, sw, dash)]
    total = ts * 1.1 + len(lines) * lsz * 1.55
    top = y + (h - total) / 2
    ty = top + ts * 0.92
    out.append(T(x + w / 2, ty, title, ts, tfill, weight=tweight))
    ly = ty + lsz * 1.55
    for ln in lines:
        out.append(T(x + w / 2, ly, ln, lsz, lfill))
        ly += lsz * 1.55
    return "".join(out)


def LBOX(x, y, w, h, name, sub="", fill=GRAY):
    """层标签（左栏）"""
    out = [R(x, y, w, h, fill, LINE, 8)]
    out.append(T(x + w / 2, y + h / 2 - (2 if sub else -4), name, 14 if len(name) > 4 else 15, INK, weight="600"))
    if sub:
        out.append(T(x + w / 2, y + h / 2 + 15, sub, 10.5, SUB))
    return "".join(out)


def arrow(x1, y1, x2, y2, color=SUB, sw=1.5, dash=None, head=8):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" '
            f'stroke-width="{sw}" marker-end="url(#ah)"{d}/>')


def hline(x1, x2, y, color=SUB, sw=1.5, dash=None, head=False):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    m = ' marker-end="url(#ah)"' if head else ""
    return (f'<line x1="{x1:.1f}" y1="{y:.1f}" x2="{x2:.1f}" y2="{y:.1f}" stroke="{color}" '
            f'stroke-width="{sw}"{m}{d}/>')


def vline(x, y1, y2, color=SUB, sw=1.5, dash=None, head=True):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    m = ' marker-end="url(#ah)"' if head else ""
    return (f'<line x1="{x:.1f}" y1="{y1:.1f}" x2="{x:.1f}" y2="{y2:.1f}" stroke="{color}" '
            f'stroke-width="{sw}"{m}{d}/>')


def path(d, color=TEAL, sw=1.6, dash=None, head=True, fill="none"):
    ds = f' stroke-dasharray="{dash}"' if dash else ""
    m = ' marker-end="url(#ah)"' if head else ""
    return (f'<path d="{d}" fill="{fill}" stroke="{color}" stroke-width="{sw}" '
            f'stroke-linecap="round"{m}{ds}/>')


def chip(x, y, w, h, text, fill=TEALBG, stroke=TEAL, color=TEAL, size=11.5, rx=13):
    return (R(x, y, w, h, fill, stroke, rx, 1.0) +
            T(x + w / 2, y + h / 2 + size * 0.36, text, size, color, weight="600"))


def num(x, y, n, r=15, fill=BRASS, color="#ffffff", size=14):
    return (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}"/>' +
            T(x, y + size * 0.36, n, size, color, weight="700"))


def svg_open(w, h, title, center=False, tsize=19):
    tx, ta = (w / 2, "middle") if center else (40, "start")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}">'
            f'<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
            f'markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="{SUB}"/></marker>'
            f'<marker id="ahT" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
            f'markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="{TEAL}"/></marker>'
            f'</defs>'
            f'<rect width="{w}" height="{h}" fill="#ffffff"/>'
            + T(tx, 48, title, tsize, INK, anchor=ta, weight="700"))


def caption(w, h, s):
    return T(40, h - 18, s, 11.5, SUB, anchor="start", op=0.9)


# ---------------------------------------------------------------- 图 1 总体架构
def fig1():
    W, H = 1200, 800
    s = [svg_open(W, H, "总体技术架构", center=True, tsize=22)]
    lx, lw = 40, 104

    # 云产品图例
    s.append(R(972, 84, 188, 612, "#fbfcfc", LINE, 10, 1.0, "5 4"))
    s.append(T(1066, 112, "华为云产品映射", 13, TEAL, weight="700"))
    cloud = ["CodeArts 码道", "ModelArts MaaS", "ECS + systemd", "RDS for PostgreSQL",
             "DCS Redis", "OBS 对象存储", "LTS · APM · CES", "IAM · KMS"]
    cy = 138
    for c in cloud:
        s.append(chip(984, cy, 164, 38, c, "#ffffff", LINE, INK, 12, 10))
        cy += 60
    s.append(T(1066, 624, "模型 qwen3-32b", 11, SUB))
    s.append(T(1066, 648, "嵌入 bge-m3 · 1024 维", 11, SUB))
    s.append(T(1066, 672, "推理可迁昇腾 910B", 11, SUB))

    # 呈现层
    s.append(LBOX(lx, 84, lw, 56, "呈现层"))
    s.append(BOX(160, 84, 180, 56, "Vue 3 + Vite", ["浏览器端 SPA · TypeScript"], "#ffffff", TEAL, 9, 15.5, 10.2, TEAL, "#2a6b77"))
    s.append(vline(250, 142, 184, SUB, 1.5))

    # 接入层
    s.append(LBOX(lx, 172, lw, 96, "接入层", "同源 · 单向下发"))
    s.append(BOX(160, 190, 180, 64, "Nginx", ["TLS 终止 · 反向代理 · 静态直出"], "#ffffff", LINE, 9, 15.5, 10.2, TEAL, "#2a6b77"))
    s.append(BOX(390, 190, 240, 64, "FastAPI", ["uvicorn :3333 · REST + SSE 同源"], "#ffffff", LINE, 9, 15.5, 10.2, TEAL, "#2a6b77"))
    s.append(BOX(690, 190, 260, 64, "同源部署", ["一个域名、一套证书、无跨域"], GRAY, LINE, 9, 13, 10.2))
    s.append(arrow(344, 222, 386, 222, TEAL, 1.6))

    # 编排层
    s.append(LBOX(lx, 300, lw, 112, "智能体编排层", "配置驱动 · 20 席位"))
    s.append(BOX(160, 318, 190, 64, "DGM 自进化", ["变式队列·适应度·精英档案"], "#ffffff", LINE, 9, 14, 9.8))
    s.append(BOX(390, 318, 240, 64, "5C 专家团编排引擎", ["Lead + 4 专职 × 4 团 = 20 席位"], "#ffffff", TEAL, 9.5, 14.5, 9.8))
    s.append(BOX(700, 318, 250, 64, "模型网关", ["OpenAI 兼容 · 多模型 · 退避重试"], "#ffffff", LINE, 9, 14.5, 9.8))
    s.append(arrow(634, 350, 696, 350, TEAL, 1.6))
    s.append(T(665, 342, "调用", 9.5, TEAL))
    s.append(arrow(386, 350, 352, 350, BRASS, 1.4, "5 4"))
    s.append(T(369, 342, "回流", 9.5, BRASS))
    s.append(vline(510, 258, 314, SUB, 1.6))

    # 领域服务层（服务总线进入）
    s.append(LBOX(lx, 452, lw, 108, "领域服务层", "全部确定性代码"))
    doms = [("课程包与版本", "YAML / JSON · 版本号"), ("能力与判分", "4 项 rubric 重算"),
            ("班级投放策略", "7 字段差异裁剪"), ("知识库检索", "NumPy 余弦 + 关键词"), ("5C 缺口计算", "gap_plan 排序")]
    for i, (d, sub) in enumerate(doms):
        s.append(BOX(157 + i * 164, 470, 150, 68, d, [sub], "#ffffff", LINE, 9, 13.5, 9.6))
    s.append(vline(510, 384, 436, SUB, 1.4, head=False))
    s.append(hline(232, 888, 436, SUB, 1.4))
    for cx in (232, 396, 560, 724, 888):
        s.append(vline(cx, 436, 466, SUB, 1.4))

    # 数据层
    s.append(LBOX(lx, 588, lw, 108, "数据层", "云托管 · 幂等"))
    data = [("RDS for PostgreSQL", "课程包 / 答题 / 学情 / 事件"), ("DCS Redis", "会话 / 事件缓冲 / 幂等锁"),
            ("OBS", "教材 / 页图 / 导出报告"), ("向量索引（文件）", "chunks + 向量缓存")]
    for i, (d, sub) in enumerate(data):
        s.append(BOX(156 + i * 206, 606, 190, 68, d, [sub], "#ffffff", LINE, 9, 14, 9.6))
    s.append(vline(560, 540, 572, SUB, 1.4, head=False))
    s.append(hline(251, 869, 572, SUB, 1.4))
    for cx in (251, 457, 663, 869):
        s.append(vline(cx, 572, 602, SUB, 1.4))

    # 底部工程保障
    s.append(R(40, 716, 1120, 48, BRASSBG, "#e2d3ad", 10))
    s.append(T(56, 746, "工程保障：可重放探针（无头浏览器量真实 DOM · 后端全链脚本）· 幂等迁移 · 灰度开关 · "
                        "模型异常显式降级（degraded=true）· 事件全量落库、刷新即回放",
               11.5, "#7a5f24", anchor="start", weight="600"))
    s.append(caption(W, H, "注：技术栈名称以青色标注；服务层与数据层为总线式连接，同层各服务各自读写、不逐条连线。"))
    s.append("</svg>")
    return "".join(s)


# ---------------------------------------------------------------- 图 2 部署拓扑
def fig2():
    W, H = 1200, 600
    s = [svg_open(W, H, "云上部署拓扑（华为云 ECS + RDS + DCS + OBS）")]
    s.append(T(40, 68, "单机可跑、可横向扩展；端口 / 库名 / 服务名与同机其它业务隔离，互不干扰",
               12, SUB, anchor="start"))

    # 顶部 CodeArts
    s.append(R(180, 90, 720, 56, BLUEBG, "#bccde2", 10))
    s.append(T(540, 116, "CodeArts 码道：需求理解 → 代码生成 → 代码检查 → 构建 → 部署（流水线）",
               13, BLUE, weight="700"))
    s.append(T(540, 136, "仓库与变更记录同源；生成前先出文件级改动清单", 10.5, "#4b6b96"))

    # 浏览器
    s.append(BOX(40, 210, 110, 86, "浏览器", ["教师 / 学生", "SPA + SSE"], "#ffffff", LINE, 9, 13, 10.5))
    s.append(arrow(152, 253, 186, 253))

    # VPC
    s.append(R(186, 176, 760, 288, "#fbfcfc", LINE, 12, 1.2, "6 4"))
    s.append(T(200, 196, "华为云 VPC · ECS（Ubuntu 22.04）", 11, SUB, anchor="start", weight="600"))
    s.append(BOX(196, 212, 160, 78, "Nginx", ["TLS 443", "静态 + 反向代理"], "#ffffff", LINE, 9, 14, 10.5))
    s.append(BOX(378, 212, 190, 78, "dsh-backend :3333", ["systemd 托管", "uvicorn · FastAPI"], TEALBG, TEAL, 9, 13.5, 10.5, INK, "#2a6b77"))
    s.append(arrow(358, 251, 374, 251))
    s.append(BOX(592, 212, 200, 78, "ModelArts MaaS", ["qwen3-32b · bge-m3", "OpenAI 兼容"], "#ffffff", LINE, 9, 13.5, 10.5))
    s.append(arrow(570, 251, 588, 251, TEAL, 1.5, "4 3"))
    s.append(BOX(816, 212, 116, 78, "昇腾 910B", ["vLLM 自建", "（规划）"], "#ffffff", LINE, 9, 12, 10))
    s.append(T(792, 302, "可切换", 9.5, SUB))

    # 数据服务（从后端一根总线扇出）
    s.append(BOX(196, 326, 190, 76, "RDS for PostgreSQL", ["主备 · 自动备份", "库 dsh"], "#ffffff", LINE, 9, 13, 10.5))
    s.append(BOX(410, 326, 170, 76, "DCS Redis", ["会话 / 事件缓冲", "幂等锁 · 限流"], "#ffffff", LINE, 9, 13, 10.5))
    s.append(BOX(604, 326, 160, 76, "OBS", ["教材原件 / 页图", "导出报告"], "#ffffff", LINE, 9, 14, 10.5))
    s.append(BOX(788, 326, 144, 76, "向量缓存", ["文件化 · 冷启动", "加载进内存"], "#ffffff", LINE, 9, 12.5, 10))
    s.append(vline(473, 292, 308, head=False))
    s.append(hline(291, 860, 308, head=False))
    for x in (291, 495, 684, 860):
        s.append(vline(x, 308, 324))
    s.append(T(473, 432, "全部走内网地址，不暴露公网；连接串与密钥由 IAM / KMS 托管", 10.5, SUB))

    # 运维
    s.append(R(40, 480, 906, 46, GRAY, LINE, 10))
    s.append(T(60, 508, "观测：LTS 结构化日志　·　APM 接口链路　·　CES 指标告警（错误率 / P95 / 队列积压）", 11.5, SUB, anchor="start"))
    s.append(R(972, 90, 188, 426, "#fbfcfc", LINE, 10, 1.0, "5 4"))
    s.append(T(1066, 116, "部署要点", 12.5, TEAL, weight="700"))
    tips = ["端口 3333，与 8000/80/443 隔离", "库名 dsh，不碰同机其它库", "服务名 dsh-backend.service",
            "部署脚本幂等，可重复执行", "前端产物由 Nginx 直出", "SSE 关闭代理缓冲"]
    ty = 142
    for t in tips:
        s.append(f'<circle cx="990" cy="{ty - 4}" r="2.6" fill="{TEAL}"/>')
        s.append(T(1002, ty, t, 10.8, SUB, anchor="start"))
        ty += 34
    s.append(T(1066, 372, "一机双业务共存", 11, INK, weight="600"))
    s.append(T(1066, 392, "验证：/health 探活 +", 10, SUB))
    s.append(T(1066, 410, "探针全绿才切流量", 10, SUB))
    s.append(caption(W, H, "注：GPU 推理当前走 MaaS；规模上来后可按同一网关协议切到自建 vLLM，业务代码无需改动。"))
    s.append("</svg>")
    return "".join(s)


# ---------------------------------------------------------------- 图 3 教材抽取
def fig3():
    W, H = 1200, 630
    s = [svg_open(W, H, "模块 1：教材知识抽取与知识图谱构建")]
    s.append(T(40, 68, "扫描件与电子版同一套流水线；结构不确定就进人工校对队列，绝不静默入库",
               12, SUB, anchor="start"))
    stages = [("PyMuPDF 解析", ["文本层优先", "无文本层 → 页图渲染"]),
              ("版面识别 + OCR", ["标题层级 / 页码", "VLM 识别公式图表"]),
              ("章-节-知识点树", ["三层结构", "structure.json"]),
              ("节级切块", ["按知识点打标", "去页眉页脚"]),
              ("向量索引", ["bge-m3 · 1024 维", "缓存文件化"]),]
    x0, w, gap, y = 58, 196, 26, 112
    for i, (t, lines) in enumerate(stages):
        x = x0 + i * (w + gap)
        s.append(BOX(x, y, w, 84, t, lines, "#ffffff"))
        s.append(num(x + 15, y - 12, str(i + 1), 12, BRASS, "#ffffff", 12))
        if i < 4:
            s.append(arrow(x + w + 3, y + 42, x + w + gap - 3, y + 42, TEAL, 1.6))
    # 产物
    s.append(R(52, 224, 1096, 62, TEALBG, "#b7d8de", 10))
    s.append(T(68, 250, "产物", 11.5, TEAL, anchor="start", weight="700"))
    arts = ["structure.json（章/节/知识点）", "chunks.json（节级分块+标签）",
            "kb_vectors.json（1024 维）", "置信度报告（低置信页）"]
    ax = 118
    for a in arts:
        s.append(chip(ax, 240, 246, 30, a, "#ffffff", "#b7d8de", "#1f6d7a", 10.2, 8))
        ax += 254
    # 两张卡
    s.append(R(52, 306, 540, 96, "#ffffff", LINE, 10))
    s.append(T(72, 330, "质量闸门", 13, INK, anchor="start", weight="700"))
    s.append(T(72, 354, "① 结构置信度低于阈值 → 进人工校对队列，教师确认后才写课程包；", 11.2, SUB, anchor="start"))
    s.append(T(72, 376, "② 重导入按内容指纹增量更新，已挂接的能力关系不被覆盖；", 11.2, SUB, anchor="start"))
    s.append(T(72, 396, "③ OCR 走独立并发与重试，不占用教师端交互调用的配额。", 11.2, SUB, anchor="start"))
    s.append(R(608, 306, 540, 96, "#ffffff", LINE, 10))
    s.append(T(628, 330, "实测性能", 13, INK, anchor="start", weight="700"))
    s.append(T(628, 354, "单页 OCR 1.7 – 2.5 s；并发 4 时 584 页整本教材 ≤ 8 min；", 11.2, SUB, anchor="start"))
    s.append(T(628, 376, "同书二次导入走指纹比对，增量更新耗时 < 20 s；", 11.2, SUB, anchor="start"))
    s.append(T(628, 396, "整本教材向量缓存冷启动在秒级，内存余弦检索毫秒级返回。", 11.2, SUB, anchor="start"))
    # 代码
    s.append(R(52, 416, 1096, 146, "#f8f9fa", "#dde3e8", 10))
    code = ["def parse_textbook(pdf_path, cid):",
            "    doc = fitz.open(pdf_path)",
            "    for page in doc:                       # ① 文本层优先",
            "        text = page.get_text(\"text\")",
            "        if len(text.strip()) < 40:          # ② 无文本层 → 页图回退",
            "            img = page.get_pixmap(dpi=200).tobytes(\"png\")",
            "            text = gateway.ocr_page(img)     # 信号量 + 超时 + 重试",
            "        nodes += build_outline(text)        # ③ 标题层级 → 章/节/知识点",
            "    return write_structure(cid, nodes)      # ④ 置信度低于阈值 → 待校对"]
    cy = 442
    for ln in code:
        s.append(T(70, cy, ln, 11, "#33414f", anchor="start", mono=True))
        cy += 13.6
    s.append(caption(W, H, "注：解析、OCR、建图三步均可单独重跑，产物落 structure.json，与教师手编的能力图谱分表存放、互不写入。"))
    s.append("</svg>")
    return "".join(s)


# ---------------------------------------------------------------- 图 4 能力挂接
def fig4():
    W, H = 1200, 600
    s = [svg_open(W, H, "模块 2：能力图谱与三段挂接（AI 只提案，教师逐条确认）")]
    s.append(T(40, 68, "能力口径就是评分口径，模型自报不可信 —— 所以提案与落盘严格分离", 12, SUB, anchor="start"))

    # 左：章节树
    s.append(R(52, 96, 250, 300, "#ffffff", LINE, 10))
    s.append(T(68, 122, "教材章节树（只读）", 12.5, INK, anchor="start", weight="700"))
    tree = [("第 3 章　寄生虫学总论", 0), ("3.1　形态与生活史", 1), ("3.2　感染途径与宿主", 1),
            ("3.3　免疫应答", 1), ("第 4 章　常见寄生虫检验", 0), ("4.1　粪便检查", 1),
            ("4.2　血液检查", 1), ("4.3　免疫学诊断", 1)]
    ty = 150
    for t, d in tree:
        s.append(f'<circle cx="{82 + d * 14}" cy="{ty - 4}" r="2.6" fill="{TEAL if d else BRASS}"/>')
        s.append(T(94 + d * 14, ty, t, 11, SUB if d else INK, anchor="start", weight="400" if d else "600"))
        ty += 29

    # 中：AI 提案
    s.append(R(340, 96, 300, 300, "#ffffff", TEAL, 10, 1.4))
    s.append(T(358, 122, "AI 提案 · 只提案不落盘", 12.5, TEAL, anchor="start", weight="700"))
    props = ['{', '  "chapter": "3.2",', '  "ability": "病案分析",', '  "weight": 0.35,',
             '  "reason": "感染途径直接决定', '             鉴别诊断顺序",', '  "confidence": 0.78', '}']
    py = 150
    for p_ in props:
        s.append(T(358, py, p_, 10.5, "#2f4a55", anchor="start", mono=True))
        py += 18
    s.append(T(358, 320, "同一批次输出 12 条，覆盖 41 个知识点", 10.5, SUB, anchor="start"))
    s.append(T(358, 340, "schema 校验不过 → 整批退回重生成", 10.5, SUB, anchor="start"))
    s.append(T(358, 366, "模型异常时给“保守提案”，标 degraded", 10.5, WARN, anchor="start"))

    # 右：教师确认
    s.append(R(678, 96, 250, 300, "#ffffff", LINE, 10))
    s.append(T(694, 122, "教师逐条确认", 12.5, INK, anchor="start", weight="700"))
    rows = [("3.1 → 形态与生活史", "✓ 采纳", GREEN), ("3.2 → 病案分析 w .35", "✎ 改权重", BRASS),
            ("3.3 → 免疫与检验", "✓ 采纳", GREEN), ("4.2 → 病案分析 w .20", "✗ 驳回", WARN),
            ("4.3 → 免疫与检验", "✓ 采纳", GREEN)]
    ry = 152
    for t, act, c in rows:
        s.append(R(694, ry - 16, 218, 30, "#fbfcfc", "#e3e8ec", 6))
        s.append(T(704, ry + 4, t, 10.5, INK, anchor="start"))
        s.append(T(902, ry + 4, act, 10, c, anchor="end", weight="600"))
        ry += 38
    s.append(T(803, 380, "未确认的提案不进评分口径", 10.5, SUB))

    # 落盘
    s.append(R(966, 96, 182, 300, BRASSBG, "#e2d3ad", 10))
    s.append(T(1057, 122, "落盘与回流", 12.5, "#7a5f24", weight="700"))
    s.append(BOX(982, 140, 150, 66, "pack.knowledge", ["版本号 + 操作人"], "#ffffff", "#e2d3ad", 8, 12, 10))
    s.append(vline(1057, 208, 228, "#b08d3f"))
    s.append(BOX(982, 232, 150, 66, "能力分变化", ["下一次作答即生效"], "#ffffff", "#e2d3ad", 8, 12, 10))
    s.append(vline(1057, 300, 320, "#b08d3f"))
    s.append(BOX(982, 324, 150, 56, "下一轮提案先验", ["DGM 能力层"], "#ffffff", "#e2d3ad", 8, 12, 10))

    # 箭头
    s.append(arrow(304, 246, 336, 246, TEAL, 1.6))
    s.append(arrow(642, 246, 674, 246, TEAL, 1.6))
    s.append(T(320, 236, "章节", 10, SUB))
    s.append(T(658, 236, "提案", 10, SUB))
    s.append(arrow(930, 246, 964, 246, BRASS, 1.6))
    s.append(T(947, 236, "确认", 10, BRASS))

    # 底部两张卡
    s.append(R(52, 436, 540, 84, "#ffffff", LINE, 10))
    s.append(T(72, 462, "防环校验", 12.5, INK, anchor="start", weight="700"))
    s.append(T(72, 486, "改挂能力时排除自身及全部后代（DFS），前端拦截 + 后端二次校验；", 11.2, SUB, anchor="start"))
    s.append(T(72, 506, "避免能力树自包含导致的权重循环与判分死锁。", 11.2, SUB, anchor="start"))
    s.append(R(608, 436, 540, 84, "#ffffff", LINE, 10))
    s.append(T(628, 462, "覆盖与权重自检", 12.5, INK, anchor="start", weight="700"))
    s.append(T(628, 486, "每个知识点至少挂 1 个能力、每个能力至少挂 1 个知识点、Σw = 1；", 11.2, SUB, anchor="start"))
    s.append(T(628, 506, "不满足的批次标红提示，但不阻断保存（教师可先存草稿）。", 11.2, SUB, anchor="start"))

    # 回流虚线：能力分变化 → 下一轮提案先验
    s.append(path("M 1057 380 L 1057 414 L 500 414 L 500 400", BRASS, 1.4, "5 4"))
    s.append(caption(W, H, "注：提案层可替换模型，落盘层与判分层不依赖模型；换模型不影响历史能力分的可复算性。"))
    s.append("</svg>")
    return "".join(s)


# ---------------------------------------------------------------- 图 5 5C 出口
def fig5():
    W, H = 1200, 640
    s = [svg_open(W, H, "模块 3：5C 出口映射与缺口导航")]
    s.append(T(40, 68, "五个出口不是五个标签页，而是同一条能力刻度上的五组目标条目", 12, SUB, anchor="start"))

    # 能力刻度面板
    s.append(R(52, 90, 1096, 196, "#ffffff", LINE, 10))
    s.append(T(68, 114, "能力刻度（同一把尺子）", 12.5, INK, anchor="start", weight="700"))
    abil = [("环境与部署", 72, 60), ("数据建模", 58, 60), ("SQL 与查询", 81, 65),
            ("程序封装", 46, 55), ("性能与安全", 39, 50)]
    by = 140
    for name, score, gate in abil:
        s.append(T(68, by + 14, name, 11, SUB, anchor="start"))
        s.append(R(160, by + 4, 460, 14, "#eef1f3", "#e2e8ec", 4, 0.8))
        s.append(R(160, by + 4, 460 * score / 100, 14, TEAL if score >= gate else WARN, "none", 4, 0))
        s.append(f'<line x1="{160 + 460 * gate / 100}" y1="{by}" x2="{160 + 460 * gate / 100}" '
                 f'y2="{by + 22}" stroke="{BRASS}" stroke-width="1.6" stroke-dasharray="3 3"/>')
        s.append(T(636, by + 15, f"{score}", 11, INK, anchor="end", weight="700"))
        s.append(T(654, by + 15, f"门槛 {gate}", 10.5, BRASS, anchor="start"))
        by += 27
    s.append(T(760, 156, "能力分 = 4 项 rubric 分项求和后加权", 11, SUB, anchor="start"))
    s.append(T(760, 184, "由后端重算，不采信模型自报总分；", 11, SUB, anchor="start"))
    s.append(T(760, 212, "班级裁剪与判分共用同一套函数，", 11, SUB, anchor="start"))
    s.append(T(760, 240, "口径不会随页面口径漂移。", 11, SUB, anchor="start"))

    # 五个出口
    exits = [("课", "course", "12", "68%", "3 个知识点未覆盖", "关卡 2 → 4"),
             ("赛", "competition", "10", "52%", "算法题失分集中", "关卡 3 + 真题 2 套"),
             ("证", "certificate", "8", "74%", "考纲第 5 章缺失", "关卡 4 → 5"),
             ("研", "research", "7", "41%", "文献方法缺口", "5C 研 · 专家团"),
             ("岗", "position", "8", "63%", "岗位要求差 2 项", "关卡 1 → 2 → 5")]
    x0, w, gap, y = 52, 210, 13, 300
    for i, (cname, key, total, cov, gap_, route) in enumerate(exits):
        x = x0 + i * (w + gap)
        fill = TEALBG if cname == "岗" else "#ffffff"
        s.append(R(x, y, w, 178, fill, TEAL if cname == "岗" else LINE, 10, 1.5 if cname == "岗" else 1.2))
        s.append(num(x + w / 2, y + 26, cname, 15, BRASS if cname == "岗" else "#cfd8df",
                     "#ffffff" if cname == "岗" else INK, 13))
        s.append(T(x + w / 2, y + 58, f"目标条目 {total} 条", 11, SUB))
        s.append(T(x + w / 2, y + 84, cov, 22, INK, weight="700"))
        s.append(T(x + w / 2, y + 104, "覆盖度", 9.5, SUB))
        s.append(R(x + 20, y + 116, w - 40, 8, "#eef1f3", "#e2e8ec", 4, 0.8))
        s.append(R(x + 20, y + 116, (w - 40) * int(cov[:-1]) / 100, 8, TEAL, "none", 4, 0))
        s.append(T(x + w / 2, y + 142, gap_, 10.2, WARN))
        s.append(T(x + w / 2, y + 162, "补齐：" + route, 10.2, SUB))
    # 底部
    s.append(R(52, 496, 540, 96, "#ffffff", LINE, 10))
    s.append(T(72, 522, "两类数据严格分栏", 12.5, INK, anchor="start", weight="700"))
    s.append(T(72, 546, "平台学情（实线）：真实能力分、闯关进度、作答记录；", 11.2, SUB, anchor="start"))
    s.append(T(72, 568, "联网情报（虚线）：岗位需求 / 赛制 / 考纲 / 文献，逐条带来源链接。", 11.2, SUB, anchor="start"))
    s.append(R(608, 496, 540, 96, WARNBG, "#e8c9c5", 10))
    s.append(T(628, 522, "禁止项（写进每个角色的硬约束）", 12.5, WARN, anchor="start", weight="700"))
    s.append(T(628, 546, "不得编造“本校 / 本班就业率、薪资承诺”等库里不存在的字段；", 11.2, "#8a443e", anchor="start"))
    s.append(T(628, 568, "检索不到就明说“暂无可靠公开资料”，并标记 online = false。", 11.2, "#8a443e", anchor="start"))
    s.append(caption(W, H, "注：缺口 = 目标门槛 − 当前能力分，按缺口降序给出“该补哪几关、预计提升多少”，可复算、可解释；图中覆盖度为示例数据。"))
    s.append("</svg>")
    return "".join(s)


# ---------------------------------------------------------------- 图 6 专家团
def fig6():
    W, H = 1200, 660
    s = [svg_open(W, H, "模块 4：5C 专家团编排（1 Lead + 4 专职 × 4 团 = 20 席位）")]
    s.append(T(40, 68, "一套编排引擎 + 一份角色配置；新增方向只改配置，不改前端", 12, SUB, anchor="start"))

    s.append(BOX(340, 96, 240, 60, "Lead 主控（host）", ["拆解 → 派单 → 汇总 → 对外发言"], "#ffffff", TEAL, 10, 13.5, 10.5))
    s.append(vline(460, 156, 168, TEAL, 1.4))
    s.append(BOX(340, 172, 240, 46, "压缩上下文", ["_compact_snapshot / _compact_briefing"], TEALBG, "#b7d8de", 8, 11.5, 9.2))

    kids = [("scout", "联网情报", "只收公开情报，逐条带来源"), ("analyst", "学情分析", "只读平台学情，不联网"),
            ("examiner", "组卷评分", "逐题评分，独立量规"), ("judge", "报告复核", "只出报告与证据链")]
    # 派单总线
    s.append(vline(460, 218, 232, SUB, 1.3, head=False))
    s.append(hline(142, 682, 232, SUB, 1.3, head=False))
    s.append(T(150, 228, "派单 delegate（下行）", 9.4, SUB, anchor="start"))
    s.append(T(674, 228, "意见卡 opinion（上行）", 9.4, TEAL, anchor="end"))
    for i, (k, cn, ln) in enumerate(kids):
        x = 60 + i * 180
        s.append(BOX(x, 240, 164, 72, f"{k} · {cn}", [ln], "#ffffff", LINE, 9, 12.2, 9.4))
        s.append(vline(x + 82, 232, 238, SUB, 1.3))

    # 四方向
    dirs = ["岗 position", "赛 competition", "证 certificate", "研 research"]
    for i, d in enumerate(dirs):
        s.append(chip(60 + i * 180, 326, 164, 28, d, "#ffffff", "#cfd8df", INK, 10.2, 8))
    s.append(T(52, 376, "同一份编排 × 4 个方向 = 20 席位；“课”由闯关与能力图谱承担，不设团", 10.8, SUB, anchor="start"))

    # 时间轴
    s.append(T(52, 408, "一次会诊的时间轴（事件全量落库，刷新可回放）", 12, INK, anchor="start", weight="700"))
    steps = [("boot", "5 席位签到 · 阶段时间轴"), ("delegate", "主控派单"), ("opinion", "并行意见卡"),
             ("merge", "汇总去重"), ("report", "报告 + 量规评分")]
    sx = 52
    for i, (k, d) in enumerate(steps):
        s.append(R(sx, 422, 132, 62, "#ffffff", LINE, 8))
        s.append(T(sx + 66, 442, k, 11.5, TEAL, weight="700", mono=True))
        s.append(T(sx + 66, 462, d, 9.6, SUB))
        if i < 4:
            s.append(arrow(sx + 133, 453, sx + 141, 453, SUB, 1.3))
        sx += 142

    # 底部两张
    s.append(R(52, 508, 344, 84, "#ffffff", LINE, 10))
    s.append(T(70, 532, "真并行，不是假协作", 12, INK, anchor="start", weight="700"))
    s.append(T(70, 554, "asyncio.gather 同时跑 scout 与 analyst，", 10.8, SUB, anchor="start"))
    s.append(T(70, 574, "各自 emit delegate / opinion 后由 Lead 汇总。", 10.8, SUB, anchor="start"))
    s.append(R(410, 508, 342, 84, "#ffffff", LINE, 10))
    s.append(T(428, 532, "等待期不靠 SSE 驱动", 12, INK, anchor="start", weight="700"))
    s.append(T(428, 554, "检索期可能 20–30 s 无事件，入场页自带", 10.8, SUB, anchor="start"))
    s.append(T(428, 574, "计时器与持续动效，避免“卡死”错觉。", 10.8, SUB, anchor="start"))

    # 右面板
    s.append(R(790, 96, 358, 496, "#fbfcfc", LINE, 10, 1.0, "5 4"))
    s.append(T(808, 120, "事件协议（SSE 单向下发）", 12.5, TEAL, anchor="start", weight="700"))
    evs = ["stage", "thought", "tool", "handoff", "debate", "opinion", "delegate", "merge",
           "message", "report", "error"]
    ex, ey = 808, 142
    for i, e in enumerate(evs):
        cx = ex + (i % 4) * 84
        cy2 = ey + (i // 4) * 32
        s.append(chip(cx, cy2, 78, 24, e, "#ffffff", "#cfd8df", "#2f4a55", 9.8, 6))
    s.append(T(808, 268, "除 message_delta 外全部落 swarm_events；", 10.6, SUB, anchor="start"))
    s.append(T(808, 288, "断线后 GET /sessions/{sid} 回放，不依赖内存。", 10.6, SUB, anchor="start"))
    s.append(f'<line x1="808" y1="308" x2="1130" y2="308" stroke="#e3e8ec" stroke-width="1"/>')
    s.append(T(808, 330, "评审分独立口径", 12, INK, anchor="start", weight="700"))
    s.append(T(808, 352, "4 项 rubric：能力准备度 25 / 认知清晰度 25 /", 10.6, SUB, anchor="start"))
    s.append(T(808, 372, "路径可行性 25 / 表达与证据 25；", 10.6, SUB, anchor="start"))
    s.append(T(808, 392, "面试模式另有 30/25/25/20 量规，总分后端重算。", 10.6, SUB, anchor="start"))
    s.append(T(808, 414, "只在本模块展示，绝不写进能力分或成绩单。", 10.6, WARN, anchor="start"))
    s.append(f'<line x1="808" y1="434" x2="1130" y2="434" stroke="#e3e8ec" stroke-width="1"/>')
    s.append(T(808, 456, "降级可见", 12, INK, anchor="start", weight="700"))
    s.append(T(808, 478, "检索失败标 online=false；模型异常标 degraded=true；", 10.6, SUB, anchor="start"))
    s.append(T(808, 498, "不写缓存、不伪造回答，宁可少答不可编答。", 10.6, SUB, anchor="start"))
    s.append(T(808, 526, "实测：20/20 席位可入场，5 个方向全开", 10.6, BRASS, anchor="start", weight="600"))
    s.append(caption(W, H, "注：席位 = 角色配置（persona + 检索式 + 量规侧重），不是 20 份实现；换课、换方向只改配置。"))
    s.append("</svg>")
    return "".join(s)


# ---------------------------------------------------------------- 图 7 DGM
def fig7():
    W, H = 1200, 620
    s = [svg_open(W, H, "模块 5：DGM 自进化（变异只发生在候选侧）")]
    s.append(T(40, 68, "生成 → 自检 → 择优 → 留档；只保留实测更好的版本，且没有任何自动改写判分口径的路径",
               12, SUB, anchor="start"))

    layers = [
        ("题目层", "已上线", [("教师保存题目", "内容指纹去重"), ("变式队列 × 3", "单 worker 串行"),
                              ("自答自检", "用平台判分器判一遍"), ("入库 / 拒收", "打 variant·from 标签")]),
        ("适应度层", "已上线", [("作答聚合", "按 item_id 统计"), ("分带", "阈值 5 / 0.9 / 0.3"),
                                ("too_easy 0.5", "降权淡出"), ("too_hard 0.6", "触发更简单变式")]),
        ("专家层", "迭代中", [("检索式·权重·拓扑", "当作可变异“基因”"), ("候选变体", "同方向并行试跑"),
                              ("哥德尔门", "未降级且 ≥ 60 分"), ("精英档案", "留 20 条，入场注入 top3")]),
    ]
    for li, (name, tag, boxes) in enumerate(layers):
        y = 96 + li * 132
        s.append(R(52, y, 118, 108, GRAY, LINE, 9))
        s.append(T(111, y + 40, name, 13, INK, weight="700"))
        s.append(T(111, y + 62, tag, 10, TEAL if tag == "已上线" else BRASS))
        if li < 2:
            s.append(T(111, y + 84, "全覆盖", 9.5, SUB))
        for bi, (t, d) in enumerate(boxes):
            x = 186 + bi * 192
            s.append(BOX(x, y + 22, 176, 64, t, [d], "#ffffff", LINE, 8, 12, 9.8))
            if bi < 3:
                s.append(arrow(x + 177, y + 54, x + 190, y + 54, TEAL, 1.4))


    # 安全边界
    s.append(R(950, 96, 198, 344, BRASSBG, "#e2d3ad", 10))
    s.append(T(1049, 122, "安全边界", 12.5, "#7a5f24", weight="700"))
    notes = ["变异只作用于“候选”", "判分与落盘口径不变", "每个变体可回滚、可留档", "档案不含学生个人信息",
             "模型异常即放弃本轮"]
    ny = 152
    for n in notes:
        s.append(f'<circle cx="972" cy="{ny - 4}" r="2.8" fill="#b08d3f"/>')
        s.append(T(984, ny, n, 10.2, "#7a5f24", anchor="start"))
        ny += 40
    s.append(T(1049, 372, "为什么不会失控", 10.5, "#7a5f24", weight="700"))
    s.append(T(1049, 392, "没有任何路径能让", 9.8, "#8a6f33"))
    s.append(T(1049, 408, "模型改判分函数", 9.8, "#8a6f33"))

    # 底部实测
    s.append(R(52, 508, 1096, 52, TEALBG, "#b7d8de", 10))
    s.append(T(68, 532, "实测", 11.5, TEAL, anchor="start", weight="700"))
    s.append(T(112, 532, "一门课 170 道题一次性导齐备选题（每错一题都有另一道同知识点变式）；"
                         "变式重做链路探针 25 / 25 通过；判不对的变式由自答自检直接拒收、不入库。",
               11, "#1f6d7a", anchor="start"))
    s.append(caption(W, H, "注：适应度阈值（最少 5 次作答、正确率 > 0.9 判过易、< 0.3 判过难）为模块级常量，可调参不写死。"))
    s.append("</svg>")
    return "".join(s)


# ---------------------------------------------------------------- 图 8 判分同源
def fig8():
    W, H = 1200, 600
    s = [svg_open(W, H, "模块 6：确定性判分与班级投放（同一函数裁剪，清单 = 分母）")]
    s.append(T(40, 68, "课程包是唯一真源，班级只存 7 个差异字段；看得见的与算得分的必须是同一份", 12, SUB, anchor="start"))

    s.append(BOX(390, 92, 420, 58, "课程包 · 唯一真源", ["关卡 / 任务 / 题目 / 能力 / 5C 目标 · 带版本号"], "#ffffff", TEAL, 10, 14, 10.5))
    fields = ["hidden_levels", "hidden_tasks", "open_at", "due_at", "sequential", "stage_limit", "items_per_stage"]
    s.append(vline(600, 150, 166, SUB, 1.3, head=False))          # 先画线，后被 chip 遮住
    for i, f in enumerate(fields):
        s.append(chip(44 + i * 158, 168, 150, 26, f, "#ffffff", "#cfd8df", "#2f4a55", 10.2, 7))
    s.append(T(1160, 210, "班级差异：只有这 7 个字段", 10.5, SUB, anchor="end"))

    s.append(BOX(400, 224, 400, 56, "pack_for_policy(pack, class)", ["在 Pack 层裁剪，再往下算一切"], TEALBG, TEAL, 10, 13, 10.4))
    s.append(vline(600, 196, 220, TEAL, 1.4))
    s.append(path("M 500 282 L 380 282 L 380 306", TEAL, 1.4))
    s.append(path("M 700 282 L 820 282 L 820 306", TEAL, 1.4))

    s.append(BOX(230, 312, 300, 66, "① 视图侧：清单 / 进度 / 5C", ["隐藏的关卡与任务不出现在清单"], "#ffffff", LINE, 9, 12.5, 10))
    s.append(BOX(670, 312, 300, 66, "② 提交侧：判分分母 live_stages", ["先裁剪，再算分母与解锁"], "#ffffff", LINE, 9, 12.5, 10))

    s.append(arrow(380, 380, 380, 418, SUB, 1.4))
    s.append(arrow(820, 380, 820, 418, SUB, 1.4))

    s.append(BOX(230, 424, 300, 62, "学生作答 / 阶段提交", ["时间窗 · 任务开放 · 阶段上限 · 顺序解锁"], "#ffffff", LINE, 9, 12, 9.8))
    s.append(BOX(670, 424, 300, 62, "能力分（4 项 rubric）", ["后端重算 · 不采信模型 total"], "#ffffff", LINE, 9, 12, 9.8))
    s.append(arrow(532, 455, 666, 455, TEAL, 1.5))
    s.append(T(599, 445, "判分", 10, TEAL))

    s.append(R(52, 500, 528, 62, WARNBG, "#e8c9c5", 10))
    s.append(T(70, 524, "✗ 反例（曾发生）", 11.5, WARN, anchor="start", weight="700"))
    s.append(T(70, 546, "只裁清单不裁判分：3 关变 2 关，分母仍按 3 算 → 学生满分 67 分、永久锁关。", 10.6, "#8a443e", anchor="start"))
    s.append(R(608, 500, 540, 62, GREENBG, "#bfdccd", 10))
    s.append(T(626, 524, "✓ 现方案", 11.5, GREEN, anchor="start", weight="700"))
    s.append(T(626, 546, "两处调用同一个函数：看得见的 = 算得分的；已固化为回归用例，不靠人眼守。", 10.6, "#2a6b52", anchor="start"))
    s.append(caption(W, H, "注：库内时间统一 naive UTC，前端 datetime-local 提交前转 ISO，展示按本地时区格式化，避免跨时区误判截止。"))
    s.append("</svg>")
    return "".join(s)


ALL = {"01-总体技术架构": fig1, "02-云上部署拓扑": fig2, "03-教材知识抽取": fig3,
       "04-能力图谱挂接": fig4, "05-5C出口与缺口": fig5, "06-专家团编排": fig6,
       "07-DGM自进化": fig7, "08-判分与投放": fig8}

if __name__ == "__main__":
    for name, fn in ALL.items():
        svg = fn()
        p = os.path.join(SRC, name + ".svg")
        with open(p, "w", encoding="utf-8") as f:
            f.write(svg)
        print("wrote", p, len(svg))
