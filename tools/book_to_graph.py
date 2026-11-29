#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
book_to_graph.py — 一本（扫描版）教材 PDF → 章节结构 + 可直接打开的知识图谱

单文件、不依赖任何私有项目，只用到两个常见库：
    pip install pymupdf httpx

它做四件事：
    1. 逐页识别（扫描版走 OCR 模型；有文字层的 PDF 直接抽文本，秒出）
    2. 从页文本里推出「篇 → 章 → 节」，页码用正文定位、标题用目录补全
    3. 让模型只做"标题错字修正"（可选，--no-llm 关掉）
    4. 生成 graph.html：离线可看的径向知识图谱，双击就能给别人看

用法：
    set GATEWAY_API_KEY=sk-xxxx                            (Windows)
    export GATEWAY_API_KEY=sk-xxxx                         (macOS / Linux)
    python book_to_graph.py 教材.pdf                       # 输出到 教材_graph/
    python book_to_graph.py 教材.pdf --out result          # 指定目录
    python book_to_graph.py 教材.pdf --pages 1-60          # 先试前 60 页
    python book_to_graph.py 教材.pdf --workers 6           # 并发（默认 4）

断点续跑：每页识别完立刻写 pages/0001.md，中断后重跑会跳过已完成的页。
只想用已识别的页重新出图：--offline
"""

from __future__ import annotations

import argparse
import base64
import difflib
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# --------------------------------------------------------------------------
# 默认配置（都可以用命令行参数或环境变量覆盖）
# --------------------------------------------------------------------------
DEFAULT_BASE_URL = os.environ.get("GATEWAY_BASE_URL", "https://aigw.dlut.edu.cn/v1")
DEFAULT_OCR_MODEL = os.environ.get("GATEWAY_OCR_MODEL", "PaddleOCR-VL-1.5")
DEFAULT_TEXT_MODEL = os.environ.get("GATEWAY_TEXT_MODEL", "DeepSeek-V3.1-W8A8")

#: 单页请求最长等多久。扫描页 OCR 正常 1.5~3 秒，留足排队余量但不能无限等
TIMEOUT = 180
#: 一页渲染出来的 PNG 至少这么多宽才算"够清楚"，不够就重新渲染
MIN_IMG_WIDTH = 900


def die(msg: str, code: int = 2) -> None:
    print("\n[错误] " + msg, file=sys.stderr)
    raise SystemExit(code)


def need(mod: str, hint: str) -> Any:
    try:
        return __import__(mod)
    except ImportError:
        die(f"缺少依赖 {mod}，请先执行：{hint}")


# --------------------------------------------------------------------------
# 网关客户端：这个网关**即使不传 stream 也返回 SSE**，必须按 data: 行解析
# --------------------------------------------------------------------------
class Gateway:
    def __init__(self, key: str, base_url: str, ocr_model: str, text_model: str,
                 workers: int, proxy: str = "", no_proxy: bool = False):
        if not key:
            die(
                "没有 API key。请设置环境变量 GATEWAY_API_KEY，或用 --key 传入。\n"
                "        （key 就是调用 OCR 模型的凭据，找给你这个脚本的人要）"
            )
        self.key = key
        self.base_url = base_url.rstrip("/")
        self.ocr_model = ocr_model
        self.text_model = text_model
        self.sem = threading.Semaphore(max(1, workers))
        self.httpx = need("httpx", "pip install httpx")
        # 默认沿用系统的 HTTP(S)_PROXY 设置：校内网关多数要直连，单位的机器又要走代理，
        # 交给 --no-proxy / --proxy 定，比写死一种更不容易在别人电脑上炸。
        self.client_kw: Dict[str, Any] = {"trust_env": not no_proxy}
        if proxy:
            self.client_kw["proxy"] = proxy
            self.client_kw["trust_env"] = False
        self.client_kw["timeout"] = self.httpx.Timeout(TIMEOUT, connect=20)

    # -- 底层 ------------------------------------------------------------
    def chat(self, model: str, content: Any, *, max_tokens: int = 4000, retries: int = 2) -> str:
        body = {
            "model": model,
            "max_tokens": max_tokens,
            "temperature": 0.0,
            "messages": [{"role": "user", "content": content}],
        }
        url = self.base_url + "/chat/completions"
        headers = {"Authorization": "Bearer " + self.key}
        last = ""
        for attempt in range(retries + 1):
            try:
                with self.sem:
                    with self.httpx.Client(**self.client_kw) as c:
                        with c.stream("POST", url, headers=headers, json=body) as r:
                            if r.status_code != 200:
                                r.read()
                                last = f"HTTP {r.status_code} {r.text[:160]}"
                            else:
                                parts: List[str] = []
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
                                    d = ((j.get("choices") or [{}])[0]).get("delta") or {}
                                    # 只取 content：reasoning_content 是思维链，混进去会污染 OCR 结果
                                    if d.get("content"):
                                        parts.append(d["content"])
                                text = "".join(parts)
                                if text.strip():
                                    return text
                                last = "空响应（可能是思维链吃光了 max_tokens）"
            except Exception as exc:  # noqa: BLE001
                last = f"{type(exc).__name__}: {str(exc)[:120]}（连的是 {url}）"
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
        raise RuntimeError(last or "调用失败")

    def ocr(self, image: bytes, mime: str) -> str:
        url = "data:%s;base64,%s" % (mime, base64.b64encode(image).decode())
        # 提示词就是 "OCR:" 三个字，实测最稳：能保留「第一章 绪论」这类标题行
        return self.chat(self.ocr_model, [
            {"type": "image_url", "image_url": {"url": url}},
            {"type": "text", "text": "OCR:"},
        ])

    def text(self, prompt: str, *, max_tokens: int = 3000) -> str:
        return self.chat(self.text_model, prompt + "\n\n只输出 JSON，不要解释、不要 markdown 围栏。",
                          max_tokens=max_tokens)


def parse_json(raw: str) -> Optional[Any]:
    """模型输出常带 ```json 围栏或前后废话，这里把 JSON 抠出来。"""
    s = (raw or "").strip()
    if s.startswith("```"):
        s = s.split("```", 2)[1] if s.count("```") >= 2 else s
        if s.startswith("json"):
            s = s[4:]
    s = s.strip()
    try:
        return json.loads(s)
    except Exception:
        pass
    for a, b in (("[", "]"), ("{", "}")):
        i, j = s.find(a), s.rfind(b)
        if i != -1 and j > i:
            try:
                return json.loads(s[i:j + 1])
            except Exception:
                continue
    return None


# --------------------------------------------------------------------------
# PDF：取页图 / 取页文本
#
# ⚠ 关键：扫描版 PDF 的一页就是**一张嵌进去的原始 JPEG**。直接 extract_image 是 0.00 秒；
#   走 get_pixmap 重新渲染是 4 秒（584 页要 40 分钟）。所以优先抽原图。
# --------------------------------------------------------------------------
_local = threading.local()


def doc_for(pdf: Path):
    fitz = need("fitz", "pip install pymupdf")
    doc = getattr(_local, "doc", None)
    if doc is None or getattr(_local, "path", None) != str(pdf):
        doc = fitz.open(str(pdf))
        _local.doc = doc
        _local.path = str(pdf)
    return doc


def page_image(pdf: Path, page: int, dpi: int) -> Tuple[bytes, str]:
    doc = doc_for(pdf)
    p = doc[page - 1]
    imgs = p.get_images(full=True)
    if len(imgs) == 1:
        try:
            info = doc.extract_image(imgs[0][0])
        except Exception:
            info = None
        if info and info.get("image") and (info.get("width") or 0) >= MIN_IMG_WIDTH:
            ext = (info.get("ext") or "png").lower()
            if ext in ("jpeg", "jpg", "png"):
                return info["image"], ("image/jpeg" if ext in ("jpeg", "jpg") else "image/png")
    pix = p.get_pixmap(dpi=min(dpi, 150))
    return pix.tobytes("png"), "image/png"


def page_text(pdf: Path, page: int) -> str:
    doc = doc_for(pdf)
    try:
        return doc[page - 1].get_text("text") or ""
    except Exception:
        return ""


# --------------------------------------------------------------------------
# 结构识别：页文本 → 篇/章/节
#
# 难点：章名被印成**眉题**（每页顶部重复），直接正则会把同一章识别几十次。
# 办法：先判掉目录页 → 同一标题只认首次出现 → 定位不到「第X节」时退回「一、二、三、」。
# 页码以正文为准，标题由目录补全（双栏目录按行解析会乱，所以拼接整页再配对）。
# --------------------------------------------------------------------------
NUM = r"[一二三四五六七八九十百千零\d—－]+"
RE_PART = re.compile(r"^\s*第\s*(%s)\s*篇\s*(.*)$" % NUM)
RE_CHAP = re.compile(r"^\s*第\s*(%s)\s*章\s*(.*)$" % NUM)
RE_SEC = re.compile(r"^\s*第\s*(%s)\s*节\s*(.*)$" % NUM)
RE_CN_ITEM = re.compile(r"^\s*([一二三四五六七八九十]+)\s*、\s*(.+)$")
RE_NUM_ITEM = re.compile(r"^\s*(\d{1,2})\.(\d{1,2})\s*[、.．]?\s*(\S.*)$")
RE_TOC_LINE = re.compile(r"(.+?)\s*[/…\.·]{1,6}\s*(\d{1,4})\s*$")
NOISE_WORDS = ("参考文献", "索 引", "索引", "后记", "附录")


def norm_title(t: str) -> str:
    s = re.sub(r"[\s\u3000]+", "", t or "")
    return s.strip("　 .,，。:：、-—")


def is_toc_page(md: str) -> bool:
    if not md:
        return False
    head = md[:400]
    if re.search(r"(目\s*录|CONTENTS)", head, re.I):
        return True
    lines = [ln for ln in md.splitlines() if ln.strip()]
    if sum(1 for ln in lines if RE_TOC_LINE.search(ln)) >= 3:
        return True
    marks = len(re.findall(r"第\s*%s\s*[章节篇]" % NUM, md))
    slashes = len(re.findall(r"[/／]\s*\d{1,4}\b", md))
    return marks >= 3 and slashes >= 3


def toc_entries(pages: List[Tuple[int, str]]) -> List[Dict[str, Any]]:
    """目录页 → [{title, book_page}]。

    目录常是双栏，OCR 会把一行读成「第二十章 …／261 第二十一章 …／298」，
    所以不按行解析，而是把整页拼成一串，再用"标题 + 紧跟的页码"配对。
    """
    out: List[Dict[str, Any]] = []
    seen = set()
    pat = re.compile(r"(第\s*%s\s*[章节篇][^/／]{0,40}?)\s*[/／…\.·]{1,6}\s*(\d{1,4})" % NUM)
    for _no, md in pages:
        if not is_toc_page(md):
            continue
        flat = " ".join(ln.strip() for ln in (md or "").splitlines() if ln.strip())
        flat = re.sub(r"\s+", " ", flat)
        for m in pat.finditer(flat):
            title = re.sub(r"^[\d/／\s]+", "", m.group(1).strip(" .·…-—　"))
            if len(title) < 3:
                continue
            key = norm_title(title)
            if key in seen:
                continue
            seen.add(key)
            out.append({"title": title, "book_page": int(m.group(2))})
    return out


def detect_structure(pages: List[Tuple[int, str]]) -> Dict[str, Any]:
    chapters: List[Dict[str, Any]] = []
    seen_chap: Dict[str, Dict[str, Any]] = {}
    seen_sec: Dict[str, bool] = {}
    cur: Optional[Dict[str, Any]] = None
    cur_part = ""

    for no, md in pages:
        if not md or not md.strip() or is_toc_page(md):
            continue
        for raw in md.splitlines():
            line = raw.strip()
            if not line or len(line) > 60:
                continue
            line = re.sub(r"^text\[\[.*?\]\]\s*", "", line)

            m_part = RE_PART.match(line)
            if m_part and not m_part.group(2).strip():
                cur_part = "第%s篇" % m_part.group(1)
                continue
            if m_part and len(m_part.group(2)) <= 12:
                cur_part = "第%s篇 %s" % (m_part.group(1), m_part.group(2).strip())
                continue

            m_chap = RE_CHAP.match(line)
            if m_chap:
                rest = m_chap.group(2).strip()
                # 「如第三章所述」是正文引用，不是标题
                if re.match(r"^(所述|中|里|的|所讲|介绍|内容|开始|提到|讨论)", rest):
                    continue
                if rest.endswith(("。", "，", "；")) or len(rest) > 20:
                    continue
                title = "第%s章" % m_chap.group(1) + ((" " + rest) if rest else "")
                key = norm_title(title)
                if key in seen_chap:      # 眉题重复，指针拨回原章
                    cur = seen_chap[key]
                    continue
                cur = {"title": title, "page": no, "part": cur_part, "sections": []}
                seen_chap[key] = cur
                chapters.append(cur)
                continue

            m_sec = RE_SEC.match(line)
            if m_sec and cur is not None:
                rest = m_sec.group(2).strip()
                if len(rest) > 40:
                    continue
                title = "第%s节" % m_sec.group(1) + ((" " + rest) if rest else "")
                key = norm_title(title)
                if key in seen_sec:
                    continue
                seen_sec[key] = True
                cur["sections"].append({"title": title, "page": no})
                continue

            # 已经有「第X节」的章就不再收「一、」，否则层级会翻倍
            if cur is not None and not cur["sections"]:
                if RE_CN_ITEM.match(line) or RE_NUM_ITEM.match(line):
                    key = norm_title(line)
                    if key not in seen_sec:
                        seen_sec[key] = True
                        cur["sections"].append({"title": line[:40], "page": no})

    clean = [c for c in chapters if not any(w in c["title"] for w in NOISE_WORDS)]
    return {"chapters": clean}


def page_line_index(pages: List[Tuple[int, str]]) -> Dict[str, int]:
    """归一化标题 → 首次出现的 PDF 页码。必须跳过目录页，否则所有章都落到目录那几页。"""
    idx: Dict[str, int] = {}
    for no, md in pages:
        if not md or is_toc_page(md):
            continue
        for raw in md.splitlines():
            line = re.sub(r"^text\[\[.*?\]\]\s*", "", raw.strip())
            if not line or len(line) > 60:
                continue
            key = norm_title(line)
            if key and key not in idx:
                idx[key] = no
    return idx


def fuzzy_find(key: str, idx: Dict[str, int], lo: int, hi: int) -> Optional[int]:
    best = (0.0, None)
    for k, no in idx.items():
        if no < lo or no > hi or abs(len(k) - len(key)) > 4:
            continue
        r = difflib.SequenceMatcher(None, key, k).ratio()
        if r > best[0]:
            best = (r, no)
    return best[1] if best[0] >= 0.82 else None


def merge_toc(chapters: List[Dict[str, Any]], pages: List[Tuple[int, str]]) -> Dict[str, Any]:
    """正文定页码与顺序，目录补标题与漏章。"""
    toc = toc_entries(pages)
    if not toc:
        return {"chapters": chapters, "toc": [], "source": "headings"}

    idx = page_line_index(pages)
    offs: List[int] = []
    for c in chapters:
        k = norm_title(c["title"])
        for e in toc:
            if norm_title(e["title"]) == k:
                offs.append(c["page"] - e["book_page"])
                break
    if not offs:
        return {"chapters": chapters, "toc": toc, "source": "headings"}
    offs.sort()
    offset = offs[len(offs) // 2]

    total = max((no for no, _ in pages), default=0)
    lo = min((no for no, _ in pages), default=1)

    toc_chaps: List[Dict[str, Any]] = []
    for e in toc:
        t = e["title"]
        if not re.match(r"^第\s*%s\s*[章篇]" % NUM, t):
            continue
        # 双栏交错会粘出「第二节 xxx 一、寄生虫因素 二、宿主因素」这种大杂烩
        if len(t) > 40 or re.search(r"[一二三四五六七八九十]+、", t) or t.count("第") > 1:
            continue
        key = norm_title(t)
        page = idx.get(key)
        if not page:
            guess = e["book_page"] + offset
            if guess < lo or guess > total:
                continue
            page = fuzzy_find(key, idx, max(1, guess - 5), min(total, guess + 5))
            if page is None:
                continue
        toc_chaps.append({"title": t, "page": page, "sections": [], "part": ""})

    def better(a: str, b: str) -> str:
        na, nb = norm_title(a), norm_title(b)
        if na in nb:
            return b
        if nb in na:
            return a
        return a if len(na) >= len(nb) else b

    by_page: Dict[int, Dict[str, Any]] = {}
    for c in chapters:
        by_page.setdefault(c["page"], c)
    for tc in toc_chaps:                      # 眉题只在奇数页，首现可能差 1 页
        hit = None
        for p0 in (tc["page"], tc["page"] - 1, tc["page"] + 1):
            if p0 in by_page:
                hit = by_page[p0]
                break
        if hit:
            hit["title"] = better(hit["title"], tc["title"])
        else:
            by_page[tc["page"]] = tc

    merged = sorted(by_page.values(), key=lambda c: c["page"])

    def chap_no(t: str) -> str:
        m = re.match(r"^第\s*(%s)\s*[章篇]" % NUM, norm_title(t))
        return m.group(1) if m else ""

    dedup: List[Dict[str, Any]] = []
    for c in merged:
        prev = dedup[-1] if dedup else None
        same = prev and chap_no(prev["title"]) and chap_no(prev["title"]) == chap_no(c["title"])
        if prev and same and c["page"] - prev["page"] <= 2:
            if len(c["title"]) > len(prev["title"]):
                prev["title"] = c["title"]
            prev["sections"].extend(c["sections"])
            continue
        dedup.append(c)
    merged = dedup

    for e in toc:                              # 目录里的小节补位
        t = e["title"]
        if re.match(r"^第\s*%s\s*[章篇]" % NUM, t):
            continue
        if any(w in t for w in NOISE_WORDS):
            continue
        if len(t) > 40 or re.search(r"[一二三四五六七八九十]+、", t) or t.count("第") > 1:
            continue
        key = norm_title(t)
        page = idx.get(key)
        if not page:
            guess = e["book_page"] + offset
            if guess < lo or guess > total:
                continue
            page = fuzzy_find(key, idx, max(1, guess - 5), min(total, guess + 5))
            if page is None:
                continue
        owner = None
        for c in merged:
            if c["page"] <= page:
                owner = c
        if owner is None:
            continue
        if any(norm_title(s["title"]) == key for s in owner["sections"]):
            continue
        owner["sections"].append({"title": t, "page": page})

    for c in merged:
        c["sections"].sort(key=lambda s: s["page"])

    # 「第十二章 彩图」这类整页图版不是知识单元
    merged = [c for c in merged if "彩图" not in c["title"] and "图版" not in c["title"]]
    return {"chapters": merged, "toc": toc, "offset": offset, "source": "body+toc"}


def build_structure(pages: List[Tuple[int, str]]) -> Dict[str, Any]:
    out = merge_toc(detect_structure(pages).get("chapters") or [], pages)
    out.setdefault("toc", toc_entries(pages))
    return out


POLISH_PROMPT = """下面是一本扫描书经 OCR 后的章节标题，一行一个。

OCR 常见错误：把「第一章」认成「第—章」、汉字之间多插空格、页眉页码混进标题、形近字认错。
请**只修正这些字符级错误**。

硬要求：
- 输出条数必须和输入完全相同，顺序不变，不合并、不拆分、不新增、不删除；
- 只输出 JSON 字符串数组；
- 拿不准的保持原样。

输入：
"""


def polish_titles(gw: Gateway, chapters: List[Dict[str, Any]], batch: int = 40) -> int:
    """只改标题字符串，不动结构（让模型重排整棵树实测会吃掉后面的章）。"""
    flat: List[Tuple[int, int, str]] = []
    for i, c in enumerate(chapters):
        flat.append((i, -1, c["title"]))
        for j, s in enumerate(c.get("sections") or []):
            flat.append((i, j, s["title"]))

    fixed = 0
    for b0 in range(0, len(flat), batch):
        part = flat[b0:b0 + batch]
        body = "\n".join("%d. %s" % (k + 1, t) for k, (_i, _j, t) in enumerate(part))
        try:
            raw = gw.text(POLISH_PROMPT + body, max_tokens=2500)
        except Exception as exc:  # noqa: BLE001
            print("  标题校正跳过：%s" % str(exc)[:80])
            return fixed
        data = parse_json(raw)
        if not isinstance(data, list) or len(data) != len(part):
            continue
        for (i, j, old), new in zip(part, data):
            new = str(new or "").strip()
            if not new or new == old or len(new) > 60:
                continue
            if j < 0:
                chapters[i]["title"] = new
            else:
                chapters[i]["sections"][j]["title"] = new
            fixed += 1
    return fixed


# --------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------
def parse_pages(spec: str, total: int) -> List[int]:
    if not spec:
        return list(range(1, total + 1))
    out: List[int] = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, _, b = part.partition("-")
            lo, hi = int(a), int(b)
            out.extend(range(max(1, lo), min(total, hi) + 1))
        else:
            n = int(part)
            if 1 <= n <= total:
                out.append(n)
    return sorted(set(out))


def main() -> None:
    ap = argparse.ArgumentParser(description="PDF 教材 → 章节结构 + 知识图谱 HTML（单文件工具）")
    ap.add_argument("pdf", help="教材 PDF 路径")
    ap.add_argument("--out", default="", help="输出目录（默认：<文件名>_graph）")
    ap.add_argument("--title", default="", help="图谱中心显示的课程名（默认用文件名）")
    ap.add_argument("--pages", default="", help="只处理这些页，如 1-60 或 3,7,10-20")
    ap.add_argument("--workers", type=int, default=4, help="并发数（默认 4）")
    ap.add_argument("--dpi", type=int, default=120, help="抽不到原图时的渲染精度（默认 120）")
    ap.add_argument("--key", default=os.environ.get("GATEWAY_API_KEY", ""), help="模型网关 key")
    ap.add_argument("--base-url", default=DEFAULT_BASE_URL, help="网关地址")
    ap.add_argument("--model", default=DEFAULT_OCR_MODEL, help="OCR 模型名")
    ap.add_argument("--text-model", default=DEFAULT_TEXT_MODEL, help="标题校正用的文本模型")
    ap.add_argument("--proxy", default="", help="走代理访问网关，如 http://127.0.0.1:7890")
    ap.add_argument("--no-proxy", action="store_true", help="忽略系统代理设置，直连网关")
    ap.add_argument("--no-llm", action="store_true", help="不做标题错字校正（省一次调用）")
    ap.add_argument("--offline", action="store_true", help="跳过识别，只用 pages/ 里已有的文本重新出图")
    args = ap.parse_args()

    pdf = Path(args.pdf).expanduser().resolve()
    if not pdf.exists():
        die("找不到文件：%s" % pdf)
    out = Path(args.out).expanduser().resolve() if args.out else pdf.with_name(pdf.stem + "_graph")
    pages_dir = out / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)

    fitz = need("fitz", "pip install pymupdf")
    doc = fitz.open(str(pdf))
    total = doc.page_count
    has_text = sum(1 for i in range(min(total, 12)) if (doc[i].get_text("text") or "").strip())
    doc.close()

    target = parse_pages(args.pages, total)
    print("=" * 62)
    print(" 教材：%s" % pdf.name)
    print(" 页数：%d，本次处理 %d 页" % (total, len(target)))
    print(" 类型：%s" % ("有文字层（直接抽文本，不用 OCR）" if has_text >= min(total, 12) * 0.6
                         else "扫描版（走 OCR 模型）"))
    print(" 输出：%s" % out)
    print("=" * 62)

    gw: Optional[Gateway] = None
    if not args.offline:
        gw = Gateway(args.key, args.base_url, args.model, args.text_model, args.workers,
                     proxy=args.proxy, no_proxy=args.no_proxy)

    # ---- 第一步：逐页拿文本 ----
    t0 = time.time()
    done = skipped = failed = 0
    failures: List[str] = []
    lock = threading.Lock()

    def one(page: int) -> Tuple[int, str]:
        f = pages_dir / ("%04d.md" % page)
        if f.exists():
            return page, "skip"
        if args.offline:
            return page, "missing"
        try:
            if has_text >= min(total, 12) * 0.6:
                text = page_text(pdf, page)          # 有文字层，直接抽
            else:
                img, mime = page_image(pdf, page, args.dpi)
                text = gw.ocr(img, mime)             # 扫描页，走模型
            f.write_text(text or "", encoding="utf-8")
            return page, "ok"
        except Exception as exc:  # noqa: BLE001
            return page, "%s: %s" % (type(exc).__name__, str(exc)[:100])

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        for page, st in ex.map(one, target):
            with lock:
                if st in ("ok",):
                    done += 1
                elif st == "skip":
                    skipped += 1
                elif st == "missing":
                    pass
                else:
                    failed += 1
                    if len(failures) < 8:
                        failures.append("第 %d 页：%s" % (page, st))
                finished = done + skipped + failed
                el = max(0.1, time.time() - t0)
                speed = finished / el
                left = (len(target) - finished) / speed if speed > 0 else 0
                if finished % 10 == 0 or finished == len(target):
                    print("  识别 %d/%d  已用 %d 秒  约剩 %d 秒"
                          % (finished, len(target), int(el), int(left)), flush=True)

    print("  完成：新识别 %d 页，复用 %d 页，失败 %d 页，耗时 %d 秒"
          % (done, skipped, failed, time.time() - t0))
    for f in failures:
        print("   - " + f)

    if failed and done + skipped == 0:
        die(
            "所有页面都识别失败了，先排查网络/凭据再重跑（已识别的页不会丢）：\n"
            "   1) key 是否正确：--key sk-xxx 或环境变量 GATEWAY_API_KEY\n"
            "   2) 网关地址通不通：先 curl %s/chat/completions 看看\n"
            "   3) 公司网络需要代理：加 --proxy http://127.0.0.1:端口；\n"
            "      校内网被代理挡住：加 --no-proxy" % args.base_url.rstrip("/")
        )

    # ---- 第二步：组装结构 ----
    pages_md: List[Tuple[int, str]] = []
    for p in range(1, total + 1):
        f = pages_dir / ("%04d.md" % p)
        pages_md.append((p, f.read_text(encoding="utf-8") if f.exists() else ""))

    if not any(md.strip() for _no, md in pages_md):
        die("一页文本都没有，无法生成结构。先去掉 --offline 跑一次识别。")

    print("正在识别章节结构…")
    struct = build_structure(pages_md)
    chapters = struct.get("chapters") or []
    print("  得到 %d 章 / %d 节（来源：%s）"
          % (len(chapters), sum(len(c.get("sections") or []) for c in chapters),
             struct.get("source", "?")))

    if gw and chapters and not args.no_llm:
        print("正在校正标题错字…")
        fixed = polish_titles(gw, chapters)
        struct["title_fixed"] = fixed
        print("  修正 %d 个标题" % fixed)

    struct["book"] = args.title.strip() or pdf.stem
    struct["pages_total"] = total
    (out / "structure.json").write_text(
        json.dumps(struct, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- 第三步：出图 ----
    html = render_html(struct, struct["book"])
    (out / "graph.html").write_text(html, encoding="utf-8")

    print("")
    print("完成 ✔")
    print("  结构：%s" % (out / "structure.json"))
    print("  图谱：%s   ← 双击用浏览器打开" % (out / "graph.html"))
    print("  原文：%s（每页一个 .md，可断点续跑）" % pages_dir)


# --------------------------------------------------------------------------
# 知识图谱 HTML（离线单文件，不依赖任何 CDN）
# --------------------------------------------------------------------------
HTML_TEMPLATE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__ · 知识图谱</title>
<style>
  :root{
    --paper:#f4f4ef; --card:#fffdf8; --ink:#1a1f29; --ink2:#4a5260; --ink3:#8a8f99;
    --line:#d8d3c6; --brand:#1d3557; --accent:#9a6b22;
  }
  *{box-sizing:border-box}
  html,body{height:100%;margin:0}
  body{background:var(--paper);color:var(--ink);
       font:13px/1.6 -apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}
  header{display:flex;align-items:center;gap:14px;padding:12px 20px;
         background:var(--card);border-bottom:1px solid var(--line)}
  h1{margin:0;font-size:16px;font-weight:600}
  .sub{color:var(--ink3);font-size:12px}
  .search{margin-left:auto;position:relative}
  .search input{width:240px;height:30px;padding:0 10px;border:1px solid var(--line);
    border-radius:2px;background:var(--card);font:inherit;font-size:12.5px;outline:none}
  .search input:focus{border-color:var(--brand)}
  .dd{position:absolute;top:34px;left:0;right:0;max-height:280px;overflow:auto;
    background:var(--card);border:1px solid var(--line);border-radius:2px;
    box-shadow:0 8px 22px rgba(26,31,41,.10);z-index:20;display:none}
  .dd.on{display:block}
  .dd button{display:flex;gap:8px;width:100%;padding:7px 10px;border:0;border-bottom:1px solid #eee8dc;
    background:none;text-align:left;font:inherit;font-size:12.5px;cursor:pointer}
  .dd button:hover{background:#f0ede3}
  .dd button span{margin-left:auto;color:var(--ink3);font-size:11px}
  main{position:relative;height:calc(100% - 57px)}
  svg{width:100%;height:100%;display:block;cursor:grab}
  svg.panning{cursor:grabbing}
  .node{cursor:pointer;transition:opacity .25s}
  .node.dim{opacity:.08;filter:blur(1.2px)}
  .node.dim:hover{opacity:.6;filter:none}
  .node text{font-family:inherit;pointer-events:none}
  .hud{position:absolute;left:14px;bottom:14px;display:flex;align-items:center;gap:2px;
    padding:4px;background:var(--card);border:1px solid var(--line);border-radius:2px;
    box-shadow:0 6px 16px rgba(26,31,41,.08)}
  .hud button{min-width:26px;height:24px;border:0;background:none;border-radius:2px;
    font:inherit;font-size:13px;cursor:pointer;color:var(--ink2)}
  .hud button:hover{background:#f0ede3;color:var(--brand)}
  .hud .pct{min-width:44px;text-align:center;font-size:11.5px;color:var(--ink3)}
  .hud i{width:1px;height:16px;background:var(--line);margin:0 3px}
  .lost{position:absolute;left:14px;bottom:60px;padding:5px 11px;border:1px solid var(--accent);
    border-radius:2px;background:var(--card);color:var(--accent);font:inherit;font-size:11.5px;
    cursor:pointer;box-shadow:0 6px 16px rgba(26,31,41,.08)}
  .empty{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;color:var(--ink3)}
</style>
</head>
<body>
<header>
  <div>
    <h1>__TITLE__ · 知识图谱</h1>
    <div class="sub" id="sub"></div>
  </div>
  <div class="search">
    <input id="q" placeholder="搜索章 / 节，回车直达" autocomplete="off">
    <div class="dd" id="dd"></div>
  </div>
</header>
<main id="stage">
  <svg id="svg" preserveAspectRatio="xMidYMid meet">
    <g id="guides"></g>
    <g id="links"></g>
    <g id="nodes"></g>
    <g id="center"></g>
  </svg>
  <div class="hud">
    <button id="zin" title="放大">+</button>
    <span class="pct" id="pct">100%</span>
    <button id="zout" title="缩小">−</button>
    <i></i>
    <button id="fit" title="回到全书">全书</button>
  </div>
  <button class="lost" id="lost" hidden>放大到看不见节点了 · 点这里回到全书</button>
</main>
<script>
const DATA = __DATA__;
const W = 1600, H = 900, CX = W/2, CY = H/2;
const PRINT = [
  {s:'#3b6ea5',f:'#e9f1f8'},{s:'#4f8a5b',f:'#ecf3ed'},{s:'#a8763e',f:'#f6efe3'},
  {s:'#6b5b95',f:'#efeaf6'},{s:'#a5544b',f:'#f6ebe9'},{s:'#3f7d7a',f:'#e8f1f1'}
];
const INK='#1d3557', AMBER='#9a6b22';
const NS='http://www.w3.org/2000/svg';
const $ = (id)=>document.getElementById(id);
const el = (n,attrs)=>{const e=document.createElementNS(NS,n);for(const k in attrs)e.setAttribute(k,attrs[k]);return e;};

const chapters = (DATA.chapters||[]).map((c,i)=>({
  id:'c'+i, idx:i, title:c.title, page:c.page||0,
  part:c.part||'', sections:(c.sections||[]).map((s,j)=>({id:'c'+i+'s'+j,title:s.title,page:s.page||0})),
  color:PRINT[i%PRINT.length], open:false
}));
$('sub').textContent = chapters.length+' 章 · '+chapters.reduce((n,c)=>n+c.sections.length,0)+' 节 · 点击章展开';

// ---------- 视口 ----------
let vx=0, vy=0, vw=W, vh=H;
const svg=$('svg');
function applyView(){ svg.setAttribute('viewBox', `${vx} ${vy} ${vw} ${vh}`); $('pct').textContent = Math.round(W/vw*100)+'%'; }
function clamp(){
  const s = W/vw;
  vw = Math.min(Math.max(vw, W/3), W/0.4); vh = vw*(H/W);
  vx = Math.min(Math.max(vx, -W*0.5), W*0.5 + W);
  vy = Math.min(Math.max(vy, -H*0.5), H*0.5 + H);
  return s;
}
function zoomAt(px,py,k){
  const s=W/vw, kk=Math.min(3/s, Math.max(0.4/s, k)); if(kk===1)return;
  vx = px-(px-vx)/kk; vy = py-(py-vy)/kk; vw/=kk; clamp(); applyView(); draw();
}
function fit(){ vx=0;vy=0;vw=W;vh=H; applyView(); chapters.forEach(c=>c.open=false); draw(); }

// ---------- 布局 ----------
const RX = Math.min(W*0.5-190, 620), RY = Math.min(H*0.5-130, 360);
function ringR(m){ return m<=1 ? {rx:210,ry:150} : {rx:Math.min(430,285+m*10), ry:Math.min(210,148+m*5)}; }
function fanSpan(m){ return m<=1?0:Math.min(Math.PI*2*0.72, Math.max(Math.PI*0.6,(m-1)*0.42)); }

let placed=[];
function layout(){
  placed=[];
  const n=chapters.length;
  chapters.forEach((c,i)=>{
    const ang=-Math.PI/2 + (i/n)*Math.PI*2;
    const x=CX+Math.cos(ang)*RX, y=CY+Math.sin(ang)*RY;
    const r=Math.min(34, 22+Math.sqrt(c.sections.length||0)*1.7);
    placed.push({...c, x, y, r, depth:0, root:c.id});
    if(!c.open) return;
    const m=c.sections.length; if(!m) return;
    const {rx,ry}=ringR(m), span=fanSpan(m);
    c.sections.forEach((s,j)=>{
      const a = m===1?ang:ang-span/2+(j*span)/(m-1);
      const sx=x+Math.cos(a)*rx, sy=y+Math.sin(a)*ry;
      placed.push({...s, x:sx, y:sy, r:20, depth:1, root:c.id, color:c.color});
    });
  });
  return placed;
}
function labelPos(px,py,x,y,r,open,tier){
  if(open) return {ax:'middle', lx:x, ly:y+r+17};
  const dx=x-px, dy=y-py, L=Math.hypot(dx,dy)||1, ux=dx/L, uy=dy/L;
  const ax = ux>0.35?'start':(ux<-0.35?'end':'middle');
  // 上下两端的标签最容易撞在一起：按角度奇偶交替多推 34，等于分两层
  const off = ax==='middle'? r+16+(tier?34:0) : r+14;
  return {ax, lx:x+ux*off, ly:y+uy*off};
}

// ---------- 绘制 ----------
let picked=null;
function draw(){
  const gL=$('links'), gN=$('nodes'), gC=$('center'), gG=$('guides');
  gL.textContent=''; gN.textContent=''; gC.textContent=''; gG.textContent='';
  gG.appendChild(el('ellipse',{cx:CX,cy:CY,rx:RX,ry:RY,fill:'none',stroke:'#e7e9ef','stroke-dasharray':'2 6'}));
  gG.appendChild(el('ellipse',{cx:CX,cy:CY,rx:RX*0.55,ry:RY*0.55,fill:'none',stroke:'#e7e9ef','stroke-dasharray':'2 6'}));

  const anyOpen = chapters.some(c=>c.open);
  const nodes = layout();
  // 章标签按角度排序，奇偶分两层（否则上下两端的名字会叠在一起）
  const angOf = (p)=>Math.atan2(p.y-CY, p.x-CX);
  const tier = new Map();
  nodes.filter(p=>p.depth===0).slice().sort((a,b)=>angOf(a)-angOf(b))
       .forEach((p,i)=>tier.set(p.id, i%2));

  nodes.forEach(p=>{
    const dim = anyOpen && !chapters.find(c=>c.id===p.root)?.open && p.depth===0;
    const parent = p.depth===0 ? {x:CX,y:CY} : nodes.find(q=>q.id===p.id.slice(0,p.id.lastIndexOf('s')));
    const d = p.depth===0
      ? `M ${CX} ${CY} Q ${(CX+p.x)/2+(p.y-CY)*0.1} ${(CY+p.y)/2-(p.x-CX)*0.1} ${p.x} ${p.y}`
      : (()=>{const a=parent||{x:CX,y:CY}; const fx=(a.x+p.x)/2, fy=(a.y+p.y)/2;
              return `M ${a.x} ${a.y} Q ${fx-(p.y-a.y)*0.12} ${fy+(p.x-a.x)*0.12} ${p.x} ${p.y}`;})();
    const path = el('path',{d, fill:'none', stroke:p.color.s, 'stroke-width':p.depth?1.2:1.6,
      'stroke-dasharray':p.depth?'4 4':'none', opacity:dim?0.03:(p.depth?0.45:0.38)});
    gL.appendChild(path);
  });

  nodes.forEach(p=>{
    const col = p.color || PRINT[0];
    const dim = anyOpen && !chapters.find(c=>c.id===p.root)?.open && p.depth===0;
    const g = el('g',{class:'node'+(dim?' dim':''), 'data-id':p.id});
    const r = p.r;
    const c1 = el('circle',{cx:p.x, cy:p.y, r, fill:col.f, stroke:col.s, 'stroke-width':(picked===p.id?2.6:1.8)});
    g.appendChild(c1);
    const num = String(p.depth===0 ? (p.idx+1) : (Number(p.id.slice(p.id.lastIndexOf('s')+1))+1)).padStart(2,'0');
    const t1 = el('text',{x:p.x, y:p.y+(r>=26?5.5:4.5), 'text-anchor':'middle', 'font-size':r>=26?14:12,
      'font-weight':500, fill:picked===p.id?AMBER:col.s});
    t1.textContent = num; g.appendChild(t1);

    const nm = p.title.replace(/^第\s*[一二三四五六七八九十百零\d]+\s*[节章]\s*/,'') || p.title;
    // 标签沿"父节点 → 本节点"的射线往外放；展开中的章把名字收到内圈空位，免得被自己的节压住
    const anchorPt = p.depth===0 ? {x:CX,y:CY,open:chapters[p.idx]&&chapters[p.idx].open}
                                 : (nodes.find(q=>q.id===p.id.slice(0,p.id.lastIndexOf('s')))||{x:CX,y:CY,open:false});
    const q = labelPos(anchorPt.x, anchorPt.y, p.x, p.y, r, !!anchorPt.open,
                       p.depth===0 ? tier.get(p.id)===1 : false);
    const ax=q.ax, lx=q.lx, ly=q.ly;
    const t2 = el('text',{x:lx, y:ly+3, 'text-anchor':ax, 'font-size':p.depth===0?13:12.5,
      'font-weight':500, fill:'#1a1f29'});
    t2.textContent = nm.length>(p.depth===0?18:16) ? nm.slice(0,(p.depth===0?17:15))+'…' : nm;
    g.appendChild(t2);
    if(p.page){
      const t3 = el('text',{x:lx, y:ly+19, 'text-anchor':ax, 'font-size':10.5, fill:AMBER, opacity:.9});
      t3.textContent = 'p'+p.page; g.appendChild(t3);
    }
    if(dim) g.setAttribute('opacity','0.08');
    g.addEventListener('click',(ev)=>{ev.stopPropagation(); if(p.depth===0) toggle(p.id); else {picked=p.id; draw();}});
    gN.appendChild(g);
  });

  // 书心
  gC.appendChild(el('circle',{cx:CX,cy:CY,r:64,fill:'none',stroke:INK,'stroke-width':1,opacity:.25}));
  gC.appendChild(el('circle',{cx:CX,cy:CY,r:54,fill:INK, opacity: anyOpen?0.14:1}));
  const name = (DATA.book||'教材').slice(0,10);
  const t = el('text',{x:CX,y:CY+5,'text-anchor':'middle','font-size':13.5,'font-weight':500,fill:'#fff', opacity:anyOpen?0.14:1});
  t.textContent = name; gC.appendChild(t);

  $('lost').hidden = nodes.length===0 || nodes.some(p=>p.x+p.r>vx && p.x-p.r<vx+vw && p.y+p.r>vy && p.y-p.r<vy+vh);
}

function toggle(id){
  const c = chapters.find(x=>x.id===id); if(!c) return;
  const willOpen = !c.open;
  chapters.forEach(x=>{x.open=false});
  c.open = willOpen;
  draw();
  if(willOpen){ centerOn(id); } else { fit(); }
}
function centerOn(id){
  const p = placed.find(q=>q.id===id); if(!p) return;
  const m = chapters.find(c=>c.id===id).sections.length;
  let halfW=210, halfH=150;
  if(m){ const {rx,ry}=ringR(m); halfW=rx+p.r+100; halfH=ry+p.r+62; }
  const ar=H/W, tw=Math.max(halfW*2, (halfH*2)/ar);
  animate(p.x-tw/2, p.y-(tw*ar)/2, tw);
}
let raf=0;
function animate(tx,ty,tw0){
  cancelAnimationFrame(raf);
  const tw=Math.min(Math.max(tw0,W/3),W), th=tw*(H/W);
  const s={x:vx,y:vy,w:vw}, t0=performance.now();
  const step=(t)=>{const k=Math.min(1,(t-t0)/460), e=1-Math.pow(1-k,3);
    vx=s.x+(tx-s.x)*e; vy=s.y+(ty-s.y)*e; vw=s.w+(tw-s.w)*e; vh=vw*(H/W);
    applyView(); draw();
    if(k<1) raf=requestAnimationFrame(step); else clamp();};
  raf=requestAnimationFrame(step);
}

// ---------- 交互 ----------
let panning=false, ps=null;
svg.addEventListener('pointerdown',(e)=>{ if(e.button!==0||e.target.closest('.node'))return;
  panning=true; ps={x:e.clientX,y:e.clientY,vx,vy}; svg.setPointerCapture(e.pointerId); svg.classList.add('panning'); });
svg.addEventListener('pointermove',(e)=>{ if(!panning)return; const r=svg.getBoundingClientRect();
  vx=ps.vx-(e.clientX-ps.x)*vw/r.width; vy=ps.vy-(e.clientY-ps.y)*vh/r.height; clamp(); applyView(); draw(); });
svg.addEventListener('pointerup',()=>{panning=false; svg.classList.remove('panning');});
svg.addEventListener('dblclick',fit);
svg.addEventListener('wheel',(e)=>{ if(!e.ctrlKey&&!e.metaKey)return; e.preventDefault();
  const r=svg.getBoundingClientRect();
  const px=vx+(e.clientX-r.left)/r.width*vw, py=vy+(e.clientY-r.top)/r.height*vh;
  zoomAt(px,py,e.deltaY>0?0.88:1.14); },{passive:false});
$('zin').onclick=()=>zoomAt(CX,CY,1.18);
$('zout').onclick=()=>zoomAt(CX,CY,0.85);
$('fit').onclick=fit;
$('lost').onclick=fit;

// ---------- 搜索 ----------
const q=$('q'), dd=$('dd');
const flat=[];
chapters.forEach(c=>{ flat.push({id:c.id, name:c.title, where:'第 '+(c.idx+1)+' 章'}); 
  c.sections.forEach(s=>flat.push({id:c.id, name:s.title, where:c.title})); });
function search(k){
  if(!k) return [];
  const key=k.trim(); if(!key) return [];
  return flat.filter(x=>x.name.includes(key)).slice(0,10);
}
q.addEventListener('input',()=>{
  const rs=search(q.value);
  dd.innerHTML='';
  if(!rs.length){ dd.classList.remove('on'); return; }
  rs.forEach(r=>{ const b=document.createElement('button');
    b.innerHTML='<b></b><span></span>'; b.querySelector('b').textContent=r.name;
    b.querySelector('span').textContent=r.where;
    b.onclick=()=>{ q.value=''; dd.classList.remove('on'); focusNode(r.id); };
    dd.appendChild(b); });
  dd.classList.add('on');
});
q.addEventListener('keydown',(e)=>{ if(e.key==='Enter'){ const rs=search(q.value); if(rs.length) rs[0] && (q.value='',dd.classList.remove('on'),focusNode(rs[0].id)); }
  if(e.key==='Escape'){q.value='';dd.classList.remove('on');} });
document.addEventListener('click',()=>dd.classList.remove('on'));

function focusNode(id){
  const m = /^c(\d+)(?:s(\d+))?$/.exec(id); if(!m) return;
  const ci=Number(m[1]);
  chapters.forEach((c,i)=>{ c.open = (i===ci && Number(m[2])>=0); });
  if(m[2]!==undefined){ chapters[ci].open=true; }
  picked=id; draw();
  const p=placed.find(x=>x.id===id);
  if(p){ const ar=H/W; animate(p.x-320, p.y-(640*ar)/2, 640); }
}

applyView();
draw();
if(!chapters.length){
  document.getElementById('stage').insertAdjacentHTML('beforeend','<div class="empty">结构为空：这本 PDF 没能识别出章节标题</div>');
}
</script>
</body>
</html>
"""


def render_html(struct: Dict[str, Any], title: str) -> str:
    data = {
        "book": title,
        "chapters": [
            {
                "title": c.get("title", ""),
                "page": c.get("page", 0),
                "part": c.get("part", ""),
                "sections": [{"title": s.get("title", ""), "page": s.get("page", 0)}
                             for s in (c.get("sections") or [])],
            }
            for c in (struct.get("chapters") or [])
        ],
    }
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return (HTML_TEMPLATE
            .replace("__TITLE__", title.replace("<", "&lt;"))
            .replace("__DATA__", payload))


if __name__ == "__main__":
    main()
