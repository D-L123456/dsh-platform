# -*- coding: utf-8 -*-
"""把 svg/ 下的图渲染成 2x PNG（贴进 Word 用）。"""
import glob
import os

from playwright.sync_api import sync_playwright

OUT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(OUT, "svg")
PNG = os.path.join(OUT, "png")
os.makedirs(PNG, exist_ok=True)

files = sorted(glob.glob(os.path.join(SRC, "*.svg")))
with sync_playwright() as p:
    b = p.chromium.launch()
    for f in files:
        html = open(f, encoding="utf-8").read()
        w = int(html.split('width="')[1].split('"')[0])
        h = int(html.split('height="')[1].split('"')[0])
        page = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=2)
        page.set_content('<html><body style="margin:0;background:#fff">' + html + "</body></html>")
        page.wait_for_timeout(120)
        out = os.path.join(PNG, os.path.basename(f).replace(".svg", ".png"))
        page.screenshot(path=out, clip={"x": 0, "y": 0, "width": w, "height": h})
        page.close()
        print("png", out, w, "x", h)
    b.close()
