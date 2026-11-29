"""在中国水墨风底图上叠加准确的中文标签，生成岗位胜任力·五团托举概念图。
底图由 ImageGen 生成（无文字），本脚本只叠加文字与弧段互引箭头。
"""
from PIL import Image, ImageDraw, ImageFont

SRC = r'D:/DSH/.shots/A_traditional_Chinese_ink_wash_2026-11-24T10-01-42.png'
DST = r'D:/DSH/.shots/岗位胜任力-五团托举-水墨概念图.png'
KAI = 'C:/Windows/Fonts/simkai.ttf'
KAI_B = 'C:/Windows/Fonts/STKAITI.TTF'

INK = (43, 43, 43)        # 深墨
WHITE = (255, 252, 240)   # 米白
GOLD = (176, 92, 26)      # 赭石/朱砂

im = Image.open(SRC).convert('RGBA')
d = ImageDraw.Draw(im)


def font(size, bold=False):
    return ImageFont.truetype(KAI_B if bold else KAI, size)


def text_xy(xy, s, f, fill, anchor='mm', stroke=0, stroke_fill=None):
    d.text(xy, s, font=f, fill=fill, anchor=anchor,
           stroke_width=stroke, stroke_fill=stroke_fill)


# ---------- 标题 ----------
text_xy((768, 52), '岗位胜任力 · 五团托举模型', font(46, True), INK)
text_xy((768, 114), '以岗位胜任力为核 · 五团共托 · 四域互通', font(20), (70, 58, 48), stroke=2, stroke_fill=(247, 240, 224))

# ---------- 中心金球下方说明 ----------
text_xy((768, 250), '岗位胜任力模型', font(30, True), (150, 62, 20), stroke=3, stroke_fill=(250, 240, 220))
text_xy((768, 280), '能力维度 · 权重 · 达成度口径', font(17), INK, stroke=2, stroke_fill=(250, 240, 220))
text_xy((768, 302), '岗位画像 / 能力门槛 / 人岗匹配', font(14), (92, 78, 66), stroke=2, stroke_fill=(250, 240, 220))

# ---------- 四段弧标签（沿弧方向倾斜） ----------
# (中心x,y,文字,旋转角度)
arcs = [
    (300, 500, '课程', -54),
    (610, 218, '竞赛', -14),
    (1070, 218, '科研', 14),
    (1320, 462, '证书', 54),
]
for cx, cy, label, ang in arcs:
    f = font(34, True)
    layer = Image.new('RGBA', (200, 90), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.text((100, 45), label, font=f, fill=WHITE, anchor='mm',
            stroke_width=3, stroke_fill=(60, 50, 40))
    rot = layer.rotate(ang, resample=Image.BICUBIC, expand=True)
    im.alpha_composite(rot, (cx - rot.width // 2, cy - rot.height // 2))
d = ImageDraw.Draw(im)

# ---------- 五个专家团名（人物腰部，米白字深墨描边） ----------
roles = [
    (500, 590, '证书团'),
    (648, 590, '竞赛团'),
    (790, 590, '科研团'),
    (932, 590, '课程团'),
    (1070, 590, '岗位团'),
]
for x, y, s in roles:
    text_xy((x, y), s, font(24, True), WHITE, stroke=3, stroke_fill=(70, 55, 40))

# ---------- 圆柱底座六门 ICT 课程 ----------
courses = [
    (378, 868, 'openGauss数据库'),
    (545, 874, '数据结构'),
    (690, 878, '算法设计与分析'),
    (900, 878, 'openEuler操作系统'),
    (1070, 874, '计算机网络'),
    (1230, 862, '软件工程'),
]
for x, y, s in courses:
    # 在墨色底座上加淡色衬垫，保证课程名清晰
    f = font(21, True) if len(s) > 8 else font(25, True)
    bbox = d.textbbox((x, y), s, font=f, anchor='mm')
    pad = 8
    d.rounded_rectangle([bbox[0]-pad, bbox[1]-4, bbox[2]+pad, bbox[3]+4],
                        radius=6, fill=(238, 230, 210, 210), outline=(150, 138, 118), width=1)
    text_xy((x, y), s, f, (35, 30, 25))

# ---------- 弧段之间互引箭头（淡墨虚线） ----------
def dashed_arrow(p0, p1, color=(90, 74, 60, 210), width=3, dash=14, gap=9, head=12):
    import math
    x0, y0 = p0; x1, y1 = p1
    dist = math.hypot(x1 - x0, y1 - y0)
    ux, uy = (x1 - x0) / dist, (y1 - y0) / dist
    pos = 0.0
    draw_on = True
    while pos < dist - head:
        seg = dash if draw_on else gap
        end = min(pos + seg, dist - head)
        d.line([(x0 + ux * pos, y0 + uy * pos), (x0 + ux * end, y0 + uy * end)],
               fill=color, width=width)
        pos = end
        draw_on = not draw_on
    # 箭头头部
    ang = math.atan2(uy, ux)
    a1 = ang + math.pi - 0.45
    a2 = ang + math.pi + 0.45
    d.polygon([(x1, y1),
               (x1 + head * math.cos(a1), y1 + head * math.sin(a1)),
               (x1 + head * math.cos(a2), y1 + head * math.sin(a2))], fill=color)


# 相邻弧之间：课程→竞赛、竞赛→科研、科研→证书、证书→课程（回路）
dashed_arrow((470, 330), (556, 268))
dashed_arrow((760, 268), (930, 300))
dashed_arrow((1130, 330), (1200, 372))

# 底部点题
text_xy((700, 1000), '底座课程 → 五团托举 → 四域弧环 → 岗位胜任力核心',
        font(20), (96, 84, 72))

im.convert('RGB').save(DST, quality=96)
print('wrote', DST, im.size)
