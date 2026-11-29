# -*- coding: utf-8 -*-
"""探测 aigw 网关：LLM / VL / OCR / Embedding 四类是否真能跑。

用法：
    python tools/_probe_gw.py           # 全跑
    python tools/_probe_gw.py ocr       # 只测 OCR
    python tools/_probe_gw.py vl

注意：该网关**即使不传 stream 也返回 SSE**，必须按 `data:` 行解析；
Qwen3 系会先吐 `reasoning_content`（思维链），正文在 `content`。
"""
import base64
import json
import sys
import time

import httpx

BASE = "http://aigw.dlut.edu.cn/v1"
KEY = "sk-R9IVkHblKMNeRkGYu6gymZLDysNkbsIVPLZLG6sFLc7FHlav"
PDF = r"D:/电脑管家迁移文件/xwechat_files/wxid_prcl8pbhyy522_5e00/msg/file/2026-11/兽医寄生虫学_第4版.pdf"

H = {"Authorization": "Bearer " + KEY}
c = httpx.Client(timeout=600, trust_env=False)


def page_png(no: int, dpi: int = 150) -> bytes:
    import fitz

    d = fitz.open(PDF)
    png = d[no - 1].get_pixmap(dpi=dpi).tobytes("png")
    d.close()
    return png


def data_url(png: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(png).decode()


def stream_chat(model, content, max_tokens=800):
    """返回 (耗时, 正文, 错误)。正文不含思维链。"""
    body = {
        "model": model,
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": content}],
    }
    t0 = time.time()
    parts, think = [], []
    with c.stream("POST", BASE + "/chat/completions", headers=H, json=body) as r:
        if r.status_code != 200:
            r.read()
            return round(time.time() - t0, 1), None, f"{r.status_code} {r.text[:180]}"
        for line in r.iter_lines():
            if not line.startswith("data:"):
                continue
            raw = line[5:].strip()
            if not raw or raw == "[DONE]":
                continue
            try:
                j = json.loads(raw)
            except Exception:
                continue
            ch = (j.get("choices") or [{}])[0]
            d = ch.get("delta") or {}
            if d.get("reasoning_content"):
                think.append(d["reasoning_content"])
            if d.get("content"):
                parts.append(d["content"])
    return round(time.time() - t0, 1), "".join(parts), None


def show(tag, dt, txt, err):
    if err:
        print(f"  [{tag}] FAIL {err}")
        return txt
    body = " | ".join((txt or "").splitlines())
    print(f"  [{tag}] {dt}s {len(txt or '')}字  {body[:200]}")
    return txt


def test_llm():
    print("== 1) 文本 LLM ==")
    show("Qwen3-32B", *stream_chat("Qwen3-32B", "用一句话说明什么是寄生虫的宿主。", 150))


def test_vl(page=31):
    print(f"== 2) 视觉理解 VL（第 {page} 页扫描图）==")
    png = page_png(page)
    print(f"  页图 {len(png) // 1024}KB")
    for m in ["Qwen3-VL-32B-Instruct", "Qwen3-VL-8B-Instruct", "Qwen2-VL-72B-Instruct"]:
        show(
            m,
            *stream_chat(
                m,
                [
                    {"type": "image_url", "image_url": {"url": data_url(png)}},
                    {"type": "text", "text": "这一页讲了什么？两句话概括，并说出页面上有几个小标题。"},
                ],
                400,
            ),
        )


def test_ocr(page=31):
    print(f"== 3) OCR（第 {page} 页扫描图）==")
    png = page_png(page, dpi=170)
    url = data_url(png)
    cases = [
        ("DeepSeek-OCR", "<image>\n<|grounding|>Convert the document to markdown."),
        ("DeepSeek-OCR", "Free OCR."),
        ("PaddleOCR-VL-1.5", "OCR:"),
        ("PaddleOCR-VL-1.5", "请把这一页转成 markdown，保留标题层级。"),
    ]
    for m, prompt in cases:
        show(
            f"{m} {prompt[:24]}",
            *stream_chat(
                m,
                [
                    {"type": "image_url", "image_url": {"url": url}},
                    {"type": "text", "text": prompt},
                ],
                1200,
            ),
        )


def test_embed():
    print("== 4) Embedding ==")
    for m in ["bge-m3", "Qwen3-Embedding-8B"]:
        t0 = time.time()
        r = c.post(
            BASE + "/embeddings",
            headers=H,
            json={"model": m, "input": ["寄生虫的形态学鉴定", "宿主与寄生虫的关系"]},
        )
        dt = round(time.time() - t0, 1)
        if r.status_code != 200:
            print(f"  [{m}] FAIL {r.status_code} {r.text[:150]}")
            continue
        j = r.json()
        print(f"  [{m}] {dt}s 维度 {len(j['data'][0]['embedding'])} 条数 {len(j['data'])}")


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which in ("all", "llm"):
        test_llm()
    if which in ("all", "vl"):
        test_vl()
    if which in ("all", "ocr"):
        test_ocr()
    if which in ("all", "embed"):
        test_embed()
