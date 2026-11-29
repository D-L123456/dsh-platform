# -*- coding: utf-8 -*-
"""生成「岗位胜任力架构图 V3 · 清新风终稿」SVG。
浅青白背景 / 奶油白圆柱基座 / 五人格化托举 / 四色玻璃弧环 /
数字孪生成长曲线（里程碑）/ 浅蓝玻璃中心盘（6 模块 + 岗位族）。
所有文字精确可控，SVG 由脚本生成便于调整。
"""
import math

W, H = 1440, 1080
out = []

# 配色
BG1, BG2 = '#F7FBFA', '#EAF6F3'
COURSE, COMP, RESEARCH, CERT, POSITION = '#4CC2B4', '#F59A57', '#9B7FD4', '#E3B341', '#5BAE8A'
CREAM, TOP = '#FDFBF5', '#D9EFEA'
TEXT, TEXT2 = '#2A4446', '#5A7578'

# 半环
CX, CY, RO, RI = 720, 650, 420, 295
RMID = (RO + RI) / 2


def pt(cx, cy, r, ang):
    a = math.radians(ang)
    return cx + r * math.cos(a), cy - r * math.sin(a)


def f(v):
    return f'{v:.1f}'


# 段定义: (名称, 起角, 止角, 颜色, 渐变id, 三张卡片)
SEGMENTS = [
    ('课程', 180, 135, COURSE, 'gCourse', ['课程包构建', '关卡任务编排', '学情测评']),
    ('竞赛', 135, 90, COMP, 'gComp', ['赛制情报', '赛题拆解', '模拟演练']),
    ('科研', 90, 45, RESEARCH, 'gResearch', ['文献情报', '课题拆解', '研究产出']),
    ('证书', 45, 0, CERT, 'gCert', ['考纲情报', '考点拆解', '模拟考试']),
]

out.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">')
out.append('<defs>')
out.append(f'''<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
<stop offset="0" stop-color="{BG1}"/><stop offset="1" stop-color="{BG2}"/></linearGradient>''')
out.append(f'''<linearGradient id="baseSide" x1="0" y1="0" x2="0" y2="1">
<stop offset="0" stop-color="{CREAM}"/><stop offset="1" stop-color="#E4EFEC"/></linearGradient>''')
out.append(f'<linearGradient id="baseTop" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#E8F7F3"/><stop offset="1" stop-color="{TOP}"/></linearGradient>')
for name, _, _, color, gid, _ in SEGMENTS:
    out.append(f'<linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{color}" stop-opacity="0.9"/><stop offset="1" stop-color="{color}" stop-opacity="0.55"/></linearGradient>')
# 成长曲线四色渐变
out.append(f'''<linearGradient id="growth" gradientUnits="userSpaceOnUse" x1="220" y1="0" x2="1060" y2="0">
<stop offset="0" stop-color="{COURSE}"/><stop offset="0.34" stop-color="{COMP}"/><stop offset="0.68" stop-color="{RESEARCH}"/><stop offset="1" stop-color="{CERT}"/></linearGradient>''')
out.append('<radialGradient id="coreGlow" cx="0.5" cy="0.45"><stop offset="0" stop-color="#EAF6FF"/><stop offset="0.75" stop-color="#DCEEFA"/><stop offset="1" stop-color="#C6E2F2"/></radialGradient>')
out.append('<filter id="soft" x="-40%" y="-40%" width="180%" height="180%"><feDropShadow dx="0" dy="5" stdDeviation="7" flood-color="#6FA79B" flood-opacity="0.28"/></filter>')
out.append('<filter id="glow" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="7"/></filter>')
out.append('<filter id="partGlow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="3"/></filter>')
out.append('<style>text{font-family:"Microsoft YaHei","微软雅黑",sans-serif}</style>')
out.append('</defs>')

# ===== 背景 =====
out.append(f'<rect width="{W}" height="{H}" fill="url(#bg)"/>')
# 浅色几何装饰
import random
random.seed(7)
for _ in range(26):
    x, y = random.randint(40, W - 40), random.randint(120, H - 60)
    r = random.randint(6, 26)
    if random.random() < 0.5:
        out.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="#BFE3DA" opacity="0.16"/>')
    else:
        out.append(f'<rect x="{x}" y="{y}" width="{r*1.6:.0f}" height="{r*1.6:.0f}" rx="4" fill="#D8C9EC" opacity="0.12" transform="rotate({random.randint(0,90)} {x} {y})"/>')

# ===== 标题 =====
out.append(f'<text x="{CX}" y="62" text-anchor="middle" font-size="40" font-weight="800" fill="#244A48" letter-spacing="2">岗位胜任力架构图 · 五团托举模型</text>')
out.append(f'<text x="{CX}" y="98" text-anchor="middle" font-size="18" fill="#5A7578" letter-spacing="1">清新风 · 数字孪生成长轨迹 · 四域互通</text>')

# ===== 圆柱基座 =====
BX, BY, BRX, BRY = CX, 812, 520, 56
out.append('<g filter="url(#soft)">')
out.append(f'<path d="M{BX-BRX} {BY} L{BX-BRX} {BY+92} A{BRX} {BRY} 0 0 0 {BX+BRX} {BY+92} L{BX+BRX} {BY} Z" fill="url(#baseSide)" stroke="#BFD9D2" stroke-width="2"/>')
out.append(f'<ellipse cx="{BX}" cy="{BY}" rx="{BRX}" ry="{BRY}" fill="url(#baseTop)" stroke="#A9D3C6" stroke-width="2"/>')
out.append(f'<ellipse cx="{BX}" cy="{BY}" rx="{BRX-16}" ry="{BRY-8}" fill="none" stroke="#BFE0D6" stroke-width="1.5"/>')
out.append('</g>')

# 底座铭牌：白底浮雕 + 淡青描边
courses = ['openGauss 数据库', '数据结构', '算法设计与分析', 'openEuler 操作系统', '计算机网络']
n = len(courses)
gap = 250
for i, c in enumerate(courses):
    x = CX + (i - (n - 1) / 2) * gap
    y = 878
    w, h = 232, 40
    out.append(f'<rect x="{f(x-w/2)}" y="{y-h/2}" width="{w}" height="{h}" rx="8" fill="#FFFFFF" fill-opacity="0.92" stroke="#7FC9B8" stroke-width="1.8" filter="url(#soft)"/>')
    fs = 19 if len(c) > 8 else 22
    out.append(f'<text x="{f(x)}" y="{y+1}" text-anchor="middle" dominant-baseline="central" font-size="{fs}" font-weight="700" fill="#2A5C55">{c}</text>')

# ===== 半环四段 =====
for name, a1, a2, color, gid, cards in SEGMENTS:
    ox1, oy1 = pt(CX, CY, RO, a1)
    ox2, oy2 = pt(CX, CY, RO, a2)
    ix1, iy1 = pt(CX, CY, RI, a1)
    ix2, iy2 = pt(CX, CY, RI, a2)
    out.append(f'<path d="M{f(ox1)} {f(oy1)} A{RO} {RO} 0 0 1 {f(ox2)} {f(oy2)} L{f(ix2)} {f(iy2)} A{RI} {RI} 0 0 0 {f(ix1)} {f(iy1)} Z" fill="url(#{gid})" stroke="{color}" stroke-width="1.5" filter="url(#soft)"/>')
# 弧段名（外侧）
seg_names = [(SEGMENTS[0], 172), (SEGMENTS[1], 128), (SEGMENTS[2], 52), (SEGMENTS[3], 8)]
for (name, a1, a2, color, gid, cards), ang in seg_names:
    x, y = pt(CX, CY, RO + 34, ang)
    rot = 90 - ang
    out.append(f'<text x="{f(x)}" y="{f(y)}" text-anchor="middle" dominant-baseline="central" font-size="24" font-weight="800" fill="{color}" transform="rotate({f(rot)} {f(x)} {f(y)})">{name}</text>')

# 每段 3 个玻璃卡片（沿弧排布，随切线旋转）
for name, a1, a2, color, gid, cards in SEGMENTS:
    for i, label in enumerate(cards):
        ang = a1 - (i + 0.5) / 3 * (a1 - a2)
        # 顶部两段（竞赛/科研）的卡片半径外推，避免挤在中心盘标题处
        r_card = RMID + 26 if 45 < ang < 135 else RMID
        x, y = pt(CX, CY, r_card, ang)
        w, h = 104, 30
        out.append('<g>')
        out.append(f'<rect x="{f(x-w/2)}" y="{f(y-h/2)}" width="{w}" height="{h}" rx="7" fill="#FFFFFF" fill-opacity="0.94" stroke="{color}" stroke-width="1.8" filter="url(#soft)"/>')
        out.append(f'<text x="{f(x)}" y="{f(y+1)}" text-anchor="middle" dominant-baseline="central" font-size="15" font-weight="700" fill="#2A4446">{label}</text>')
        out.append('</g>')

# 段间双向渐变箭头
def arrow(x1, y1, x2, y2, color, dash=False):
    import math
    ang = math.degrees(math.atan2(y2 - y1, x2 - x1))
    da = ' stroke-dasharray="6 4"' if dash else ''
    out.append(f'<line x1="{f(x1)}" y1="{f(y1)}" x2="{f(x2)}" y2="{f(y2)}" stroke="{color}" stroke-width="2.6"{da} marker-end="url(#ar_{color[1:]})"/>')

# 定义各色箭头 marker
for color in [COURSE, COMP, RESEARCH, CERT]:
    cid = 'ar_' + color[1:]
    out.append(f'<marker id="{cid}" markerWidth="8" markerHeight="8" refX="6" refY="3" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L6,3 L0,6 Z" fill="{color}"/></marker>')

# 段间箭头（相邻分段交界处，双向）
pairs = [((448, 360), (500, 300), COURSE), ((640, 250), (700, 232), COMP),
         ((760, 232), (820, 250), RESEARCH), ((940, 300), (992, 360), CERT)]
for (p1, p2, color) in pairs:
    arrow(*p1, *p2, color)
    arrow(*p2, *p1, color)

# ===== 五个人物（柔和哑光 + 掌心粒子飘带） =====
people = [
    (420, COURSE, '课程团'),
    (570, COMP, '竞赛团'),
    (720, POSITION, '岗位团'),
    (870, RESEARCH, '科研团'),
    (1020, CERT, '证书团'),
]
for px, color, label in people:
    fy = 800   # 脚底
    hy = 648   # 头中心
    out.append('<g>')
    # 柔光外描边
    out.append(f'<circle cx="{px}" cy="{hy}" r="17" fill="{color}" opacity="0.18" filter="url(#partGlow)"/>')
    # 头
    out.append(f'<circle cx="{px}" cy="{hy}" r="13" fill="#F3E2D0" stroke="{color}" stroke-width="2"/>')
    # 身体（哑光袍子）
    out.append(f'<path d="M{px-18} {hy+18} Q{px} {hy+8} {px+18} {hy+18} L{px+30} {fy} Q{px} {fy+14} {px-30} {fy} Z" fill="{color}" fill-opacity="0.82" stroke="{color}" stroke-width="2"/>')
    # 双臂上举
    out.append(f'<path d="M{px-14} {hy+24} L{px-34} {hy-26}" stroke="{color}" stroke-width="9" stroke-linecap="round" opacity="0.9"/>')
    out.append(f'<path d="M{px+14} {hy+24} L{px+34} {hy-26}" stroke="{color}" stroke-width="9" stroke-linecap="round" opacity="0.9"/>')
    # 掌心粒子飘带
    for k in range(4):
        out.append(f'<circle cx="{px-34-6*k}" cy="{hy-30-9*k}" r="{3.4-k*0.4}" fill="{color}" opacity="{0.55-k*0.1}"/>')
        out.append(f'<circle cx="{px+34+6*k}" cy="{hy-30-9*k}" r="{3.4-k*0.4}" fill="{color}" opacity="{0.55-k*0.1}"/>')
    # 团名
    out.append(f'<rect x="{px-40}" y="{fy-16}" width="80" height="26" rx="6" fill="#FFFFFF" fill-opacity="0.92" stroke="{color}" stroke-width="1.5"/>')
    out.append(f'<text x="{px}" y="{fy-1}" text-anchor="middle" dominant-baseline="central" font-size="16" font-weight="700" fill="#2A4446">{label}</text>')
    out.append('</g>')

# ===== 中心玻璃圆盘 + 6 模块 =====
CCX, CCY, CR = CX, 470, 176
out.append(f'<circle cx="{CCX}" cy="{CCY}" r="{CR+16}" fill="#BFE0F2" opacity="0.35" filter="url(#glow)"/>')
out.append(f'<circle cx="{CCX}" cy="{CCY}" r="{CR}" fill="url(#coreGlow)" fill-opacity="0.9" stroke="#8FC4E4" stroke-width="2.5" filter="url(#soft)"/>')
out.append(f'<circle cx="{CCX}" cy="{CCY}" r="{CR-10}" fill="none" stroke="#FFFFFF" stroke-width="2" opacity="0.7"/>')
out.append(f'<text x="{CCX}" y="{CCY-CR+30}" text-anchor="middle" font-size="21" font-weight="800" fill="#27506B">岗位胜任力模型</text>')

# 岗位画像大卡（首行，内含岗位族标签）
out.append(f'<rect x="{CCX-150}" y="{CCY-92}" width="300" height="82" rx="9" fill="#FFFFFF" fill-opacity="0.95" stroke="{POSITION}" stroke-width="2" filter="url(#soft)"/>')
out.append(f'<text x="{CCX}" y="{CCY-77}" text-anchor="middle" font-size="16" font-weight="800" fill="#2A5C55">岗位画像 · 岗位族</text>')
jobs = ['数据库运维工程师', 'ICT 应用开发工程师', 'openGauss 认证工程师']
for i, j in enumerate(jobs):
    jy = CCY - 58 + i * 21
    out.append(f'<rect x="{CCX-128}" y="{jy-10}" width="256" height="20" rx="5" fill="#EAF7F2" stroke="{POSITION}" stroke-width="0.8"/>')
    out.append(f'<text x="{CCX}" y="{jy}" text-anchor="middle" dominant-baseline="central" font-size="12.5" font-weight="600" fill="#2A5C55">{j}</text>')

# 第二行 3 卡
row2 = ['能力维度库', '权重引擎', '达成度三态判定']
for i, label in enumerate(row2):
    x = CCX + (i - 1) * 100
    y = CCY + 34
    out.append(f'<rect x="{f(x-48)}" y="{y-19}" width="96" height="38" rx="7" fill="#FFFFFF" fill-opacity="0.95" stroke="#7FB6DA" stroke-width="1.8" filter="url(#soft)"/>')
    out.append(f'<text x="{f(x)}" y="{y+1}" text-anchor="middle" dominant-baseline="central" font-size="13" font-weight="700" fill="#2A4446">{label}</text>')
# 第三行 2 卡
row3 = ['能力证据仓', '模型校准回路']
for i, label in enumerate(row3):
    x = CCX + (i - 0.5) * 150
    y = CCY + 82
    out.append(f'<rect x="{f(x-70)}" y="{y-18}" width="140" height="36" rx="7" fill="#FFFFFF" fill-opacity="0.95" stroke="#7FB6DA" stroke-width="1.8" filter="url(#soft)"/>')
    out.append(f'<text x="{f(x)}" y="{y+1}" text-anchor="middle" dominant-baseline="central" font-size="13" font-weight="700" fill="#2A4446">{label}</text>')

# ===== 数字孪生成长曲线（在环之上，穿过各段） =====
# 里程碑点
miles = [
    (228, 828, '入学启航', COURSE, 0, 30),
    (288, 470, '首课通关', COURSE, 0, -22),
    (546, 218, '首次参赛', COMP, 0, -22),
    (894, 218, '首篇产出', RESEARCH, 0, -22),
    (1152, 470, '首证获取', CERT, 0, -22),
    (CCX, CCY + CR + 14, '岗位就绪', POSITION, 0, 26),
]
path_d = ('M228 828 C230 700 250 560 288 470 '
          'C350 350 450 250 546 218 '
          'C650 186 790 186 894 218 '
          'C990 250 1090 350 1152 470 '
          f'C1120 580 950 600 {CCX} {CCY+CR+14}')
# 柔光晕
out.append(f'<path d="{path_d}" fill="none" stroke="url(#growth)" stroke-width="14" opacity="0.32" filter="url(#glow)"/>')
# 主线
out.append(f'<path d="{path_d}" fill="none" stroke="url(#growth)" stroke-width="4.5" stroke-linecap="round"/>')
# 里程碑光点 + 标签
for i, (mx, my, lab, color, dx, dy) in enumerate(miles):
    out.append(f'<circle cx="{mx}" cy="{my}" r="11" fill="{color}" opacity="0.3" filter="url(#partGlow)"/>')
    out.append(f'<circle cx="{mx}" cy="{my}" r="6.5" fill="#FFFFFF" stroke="{color}" stroke-width="3"/>')
    out.append(f'<text x="{mx+dx}" y="{my+dy}" text-anchor="middle" font-size="14" font-weight="700" fill="#33484A" paint-order="stroke" stroke="#FFFFFF" stroke-width="3">{lab}</text>')

# 图例说明
out.append(f'<rect x="40" y="1000" width="1360" height="52" rx="10" fill="#FFFFFF" fill-opacity="0.7" stroke="#BFD9D2" stroke-width="1.5"/>')
out.append(f'<text x="{CX}" y="1030" text-anchor="middle" dominant-baseline="central" font-size="16" fill="#3C5C5A">数字孪生曲线 = 单个学生从入学到岗位就绪的成长轨迹 · 四域不是孤岛，而是同一条路上的驿站</text>')

out.append('</svg>')

svg = '\n'.join(out)
with open(r'D:/DSH/.shots/岗位胜任力架构图-V3-清新风.svg', 'w', encoding='utf-8') as fp:
    fp.write(svg)
print('SVG written, length', len(svg))
