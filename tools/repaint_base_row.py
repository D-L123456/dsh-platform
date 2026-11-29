"""在 1-总体技术架构 PNG 上只重绘「课程基座」一行：换成 ICT 课程、去掉青色块。
精确复用原图其余像素；格子边界由像素扫描确定（3000x2290，2x 缩放）。
"""
from PIL import Image, ImageDraw, ImageFont
import sys

CELLS = [
    ("数据库原理与应用", (302, 1932, 716, 2046)),
    ("数据结构",         (740, 1932, 1152, 2046)),
    ("算法设计与分析",   (1176, 1932, 1590, 2046)),
    ("操作系统",         (1614, 1932, 2028, 2046)),
    ("计算机网络",       (2050, 1932, 2466, 2046)),
    ("软件工程",         (2486, 1932, 2904, 2046)),
]
# 原图浅蓝格：填充 #eef4fd，描边 #b9cdee；文字 #28486f，2x 下约 28px
FILL = (238, 244, 253)
LINE = (185, 205, 238)
TEXT = (40, 72, 111)
FONT = "C:/Windows/Fonts/msyh.ttc"


def repaint(src, dst):
    im = Image.open(src).convert("RGB")
    d = ImageDraw.Draw(im)
    for label, (x0, y0, x1, y1) in CELLS:
        d.rounded_rectangle([x0, y0, x1, y1], radius=12, fill=FILL, outline=LINE, width=3)
        font = ImageFont.truetype(FONT, 28)
        bbox = d.textbbox((0, 0), label, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        d.text(((x0 + x1 - tw) / 2 - bbox[0], (y0 + y1 - th) / 2 - bbox[1]),
               label, font=font, fill=TEXT)
    im.save(dst)
    print("wrote", dst, im.size)


if __name__ == "__main__":
    base = "D:/DSH/docs/competition-figures/final"
    repaint(f"{base}/png/1-总体技术架构.png", f"{base}/png/1-总体技术架构.png")
    repaint(f"{base}/png-v2/1-总体技术架构.png", f"{base}/png-v2/1-总体技术架构.png")
