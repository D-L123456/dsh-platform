"""从 OCR 后的页文本里推出「篇 → 章 → 节」结构。

扫描版教材的难点在于：**章名会被当作眉题（running head）印在每一页顶部**，
所以"第X章 绪论"在几十页里反复出现。直接用正则逐行抓，会把同一章识别几十次。

处理办法：
1. 先判掉目录页（目录页里 `第X章 …… /261` 成片出现，会污染页码）；
2. 同一个标题只认**第一次出现**的页 —— 眉题重复时，第一次出现就是章节起点；
3. 定位不到 `第X节` 的章，退回用 `一、二、三、` 这类条目当小节，
   否则整章会变成一个大饼、图上看不出内部结构；
4. 最后可选交给 LLM 归一：模型擅长砍掉"参考文献/索引"这类噪声、
   把 OCR 认错的字改回来（`第—章` → `第一章`），但它只做**清洗**，
   不负责发现新章节 —— 位置信息必须来自原文页码，模型猜不出来。
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

#: 中文数字（含 OCR 常见误识：— 常被当成 一）
_NUM = r"[一二三四五六七八九十百千零\d—－]+"

_RE_PART = re.compile(rf"^\s*第\s*({_NUM})\s*篇\s*(.*)$")
_RE_CHAP = re.compile(rf"^\s*第\s*({_NUM})\s*章\s*(.*)$")
_RE_SEC = re.compile(rf"^\s*第\s*({_NUM})\s*节\s*(.*)$")
_RE_CN_ITEM = re.compile(r"^\s*([一二三四五六七八九十]+)\s*、\s*(.+)$")
_RE_NUM = re.compile(r"^\s*(\d{1,2})\.(\d{1,2})\s*[、.．]?\s*(\S.*)$")
#: 目录行：标题后面跟 "/261" 或 "……261"
_RE_TOC_LINE = re.compile(r"(.+?)\s*[/…\.·]{1,6}\s*(\d{1,4})\s*$")

#: 这些页里出现的"第X章"不算正文章节（前言、序、附录索引之类）
_NOISE_WORDS = ("参考文献", "索 引", "索引", "后记", "附录")


def _norm_title(t: str) -> str:
    """标题归一：去空格、全角空格、末尾标点。用于判重。"""
    s = re.sub(r"[\s\u3000]+", "", t or "")
    return s.strip("　 .,，。:：、-—")


def is_toc_page(md: str) -> bool:
    """判断是否目录页。

    两个信号任一成立即算：
    - 出现「目录 / CONTENTS / 目 录」字样；
    - 有三行以上「标题 …… /页码」的形态 —— 这是目录独有的版式。
    """
    if not md:
        return False
    head = md[:400]
    if re.search(r"(目\s*录|CONTENTS)", head, re.I):
        return True
    lines = [ln for ln in md.splitlines() if ln.strip()]
    toc_like = sum(1 for ln in lines if _RE_TOC_LINE.search(ln))
    if toc_like >= 3:
        return True
    # 半页目录（页码被 OCR 挤到下一行开头）时，行内匹配会失效；
    # 这时看"这一页出现了几个章/节标记 + 斜杠页码"，够多就是目录
    marks = len(re.findall(rf"第\s*{_NUM}\s*[章节篇]", md))
    slashes = len(re.findall(r"[/／]\s*\d{1,4}\b", md))
    return marks >= 3 and slashes >= 3


def toc_entries(pages: List[Tuple[int, str]]) -> List[Dict[str, Any]]:
    """从目录页里抽 [{'title','book_page'}]。

    目录常是**双栏**排版，OCR 会把一行读成
    `第二十章 绦虫和绦虫病 /261 第二十一章 线虫和线虫病 /298`，
    而左栏的页码有时还被挤到下一行开头（`/34 一、强毒虫苗 /51`）。

    所以不按行解析，而是**把整页拼成一串**，再用"标题 + 最近的页码"配对：
    双栏交错时，每个标题后面紧跟的 `/页码` 仍然是它自己的页码，
    这样左右栏串行也不会配错。
    """
    out: List[Dict[str, Any]] = []
    seen = set()
    pat = re.compile(
        rf"(第\s*{_NUM}\s*[章节篇][^/／]{{0,40}}?)\s*[/／…\.·]{{1,6}}\s*(\d{{1,4}})"
    )
    for _no, md in pages:
        if not is_toc_page(md):
            continue
        flat = " ".join(ln.strip() for ln in (md or "").splitlines() if ln.strip())
        flat = re.sub(r"\s+", " ", flat)
        for m in pat.finditer(flat):
            title = m.group(1).strip(" .·…-—　")
            # 标题里可能粘上前一行的页码残渣，切掉
            title = re.sub(r"^[\d/／\s]+", "", title)
            if len(title) < 3:
                continue
            key = _norm_title(title)
            if key in seen:
                continue
            seen.add(key)
            out.append({"title": title, "book_page": int(m.group(2))})
    return out


def detect_structure(pages: List[Tuple[int, str]]) -> Dict[str, Any]:
    """页文本 → {'parts':…, 'chapters':[…]}，每章带 sections。

    pages 是 [(页码, markdown)]，页码从 1 起。
    """
    chapters: List[Dict[str, Any]] = []
    seen_chap: Dict[str, Dict[str, Any]] = {}
    seen_sec: Dict[str, bool] = {}
    cur: Optional[Dict[str, Any]] = None
    cur_part = ""

    for no, md in pages:
        if not md or not md.strip():
            continue
        # 目录页整页跳过：里面的"第X章 …… /261"会把章节起点全拉到这里
        if is_toc_page(md):
            continue

        for raw in md.splitlines():
            line = raw.strip()
            if not line or len(line) > 60:
                continue
            # 去掉 OCR 常带的行内坐标（DeepSeek-OCR 的 grounding 输出）
            line = re.sub(r"^text\[\[.*?\]\]\s*", "", line)

            m_part = _RE_PART.match(line)
            if m_part and not m_part.group(2).strip():
                cur_part = f"第{m_part.group(1)}篇"
                continue
            if m_part and len(m_part.group(2)) <= 12:
                cur_part = f"第{m_part.group(1)}篇 {m_part.group(2).strip()}"
                continue

            m_chap = _RE_CHAP.match(line)
            if m_chap:
                rest = m_chap.group(2).strip()
                # 「如第三章所述」「第五章中介绍」——正文里引用别的章，不是标题
                if re.match(r"^(所述|中|里|的|所讲|介绍|内容|开始|提到|讨论)", rest):
                    continue
                if rest.endswith(("。", "，", "；")) or len(rest) > 20:
                    continue
                # 「第一章 绪 论」→ rest="绪 论"；纯"第一章"也算
                title = f"第{m_chap.group(1)}章" + (f" {rest}" if rest else "")
                key = _norm_title(title)
                if key in seen_chap:
                    # 眉题重复，说明还是同一章；把当前章指针拨回去，
                    # 免得后续小节被挂到错误章下
                    cur = seen_chap[key]
                    continue
                cur = {
                    "title": title,
                    "page": no,
                    "part": cur_part,
                    "sections": [],
                }
                seen_chap[key] = cur
                chapters.append(cur)
                continue

            m_sec = _RE_SEC.match(line)
            if m_sec and cur is not None:
                rest = m_sec.group(2).strip()
                if len(rest) > 40:      # 太长的是正文句子，不是标题
                    continue
                title = f"第{m_sec.group(1)}节" + (f" {rest}" if rest else "")
                key = _norm_title(title)
                if key in seen_sec:
                    continue
                seen_sec[key] = True
                cur["sections"].append({"title": title, "page": no})
                continue

            # 有「第X节」的章，不再用「一、」当小节（否则层级会翻倍）
            if cur is not None and not cur["sections"]:
                m_item = _RE_CN_ITEM.match(line) or _RE_NUM.match(line)
                if m_item:
                    title = line if len(line) <= 40 else line[:40]
                    key = _norm_title(title)
                    if key not in seen_sec:
                        seen_sec[key] = True
                        cur["sections"].append({"title": title, "page": no})

    # 砍掉噪声章（参考文献、索引之类）与被 OCR 认残的
    clean = [c for c in chapters if not any(w in c["title"] for w in _NOISE_WORDS)]
    return {"chapters": clean, "toc": toc_entries(pages)}


def summarize_structure(struct: Dict[str, Any]) -> str:
    """给 LLM 看的紧凑清单：每行「页码 | 章/节 | 标题」。"""
    lines: List[str] = []
    for c in struct.get("chapters", []):
        lines.append(f'{c["page"]}\t章\t{c["title"]}')
        for s in c.get("sections", [])[:40]:
            lines.append(f'{s["page"]}\t节\t{s["title"]}')
    return "\n".join(lines)


CLEAN_PROMPT = """下面是一本扫描教材经 OCR 后自动识别出的目录结构，每行是「页码\t层级\t标题」。

OCR 会有三类错误，请你修正：
1. 把眉题（每页顶部重复出现的章名）误判成新章节 —— 同一章出现多次时只保留第一次；
2. 标题里有 OCR 认错的字符（如「第—章」应为「第一章」、「绪 论」多余空格）；
3. 混进了正文句子当标题（明显是长句、或以句号结尾的，删掉）。

要求：
- **不要新增原文里没有的章节**，也不要改页码；
- 保留原有层级（章/节）；如果某章下没有任何节，可以保持为空；
- 输出 JSON 数组，每个元素形如：
  {"title": "第一章 绪论", "page": 27, "sections": [{"title": "第一节 概论", "page": 28}]}

原始结构：
"""


def clean_with_llm(struct: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """交给模型清洗一遍。失败就返回 None，调用方沿用规则结果。"""
    from app.services import gateway

    if not gateway.enabled() or not struct.get("chapters"):
        return None
    body = summarize_structure(struct)
    if len(body) > 12000:      # 太长就截断，避免把上下文打满
        body = body[:12000]

    try:
        raw = gateway.text(CLEAN_PROMPT + body, max_tokens=6000)
    except Exception:
        return None
    data = gateway.parse_json(raw)
    if not isinstance(data, list) or not data:
        return None

    out: List[Dict[str, Any]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        try:
            page = int(item.get("page") or 0)
        except Exception:
            page = 0
        secs = []
        for s in (item.get("sections") or []):
            if not isinstance(s, dict):
                continue
            st = str(s.get("title") or "").strip()
            if not st:
                continue
            try:
                sp = int(s.get("page") or page)
            except Exception:
                sp = page
            secs.append({"title": st, "page": sp})
        out.append({"title": title, "page": page, "sections": secs, "part": ""})

    # 模型偶尔会把章节顺序打乱，按页码重排更稳
    out.sort(key=lambda x: x["page"] or 10 ** 6)
    return {"chapters": out} if out else None


# --------------------------------------------------------------------------
# 目录骨架 + 正文定页码（主路径）
#
# 为什么以目录为主：
#   正文里章名是**眉题**，只在奇数页出现，还常被 OCR 认成"第一章 绪 论"这种带空格的样子；
#   靠"首次出现"定位会漏章、会被正文里引用的"如第三章所述"带偏。
#   而目录页是作者给的权威清单，顺序和标题都准，只是页码是**书内页码**，
#   和 PDF 页序差一个常量偏移。
#
# 所以：拿目录当骨架 → 到正文里找每个标题第一次出现的位置 → 用已匹配项求偏移
#      → 没匹配上的用"书内页码 + 偏移"补位。全程确定性，不依赖模型。
# --------------------------------------------------------------------------
def _page_line_index(pages: List[Tuple[int, str]]) -> Dict[str, int]:
    """归一化标题 → 首次出现的 PDF 页码。

    **必须跳过目录页**：目录里也有"第二十章 绦虫和绦虫病"，而且比正文早得多。
    不跳的话，所有章的"首次出现"都会落到目录页（实测 p19/p22 变成了两个假章）。
    """
    idx: Dict[str, int] = {}
    for no, md in pages:
        if not md or is_toc_page(md):
            continue
        for raw in md.splitlines():
            line = re.sub(r"^text\[\[.*?\]\]\s*", "", raw.strip())
            if not line or len(line) > 60:
                continue
            key = _norm_title(line)
            if key and key not in idx:
                idx[key] = no
    return idx


def _fuzzy_find(key: str, idx: Dict[str, int], lo: int, hi: int) -> Optional[int]:
    """在页码区间内做模糊匹配，容忍 OCR 错字（"第一章"↔"第—章"）。"""
    import difflib

    best: Tuple[float, Optional[int]] = (0.0, None)
    for k, no in idx.items():
        if no < lo or no > hi:
            continue
        if abs(len(k) - len(key)) > 4:
            continue
        r = difflib.SequenceMatcher(None, key, k).ratio()
        if r > best[0]:
            best = (r, no)
    return best[1] if best[0] >= 0.82 else None


def structure_from_toc(pages: List[Tuple[int, str]]) -> Optional[Dict[str, Any]]:
    """目录骨架 + 正文页码 → 章节树。没有目录时返回 None。"""
    toc = toc_entries(pages)
    chaps = [e for e in toc if re.match(rf"^第\s*{_NUM}\s*[章篇]", e["title"])]
    if len(chaps) < 2:
        return None

    idx = _page_line_index(pages)
    total = max((no for no, _ in pages), default=0)

    # 1) 精确匹配
    matched: Dict[str, int] = {}
    offsets: List[int] = []
    for e in toc:
        key = _norm_title(e["title"])
        no = idx.get(key)
        if no:
            matched[key] = no
            offsets.append(no - e["book_page"])

    # 2) 偏移：取中位数，抗个别错配
    offset = 0
    if offsets:
        offsets.sort()
        offset = offsets[len(offsets) // 2]

    # 3) 没匹配上的：先按偏移估计页附近模糊找，再退回估计值
    for e in toc:
        key = _norm_title(e["title"])
        if key in matched:
            continue
        guess = e["book_page"] + offset
        near = _fuzzy_find(key, idx, max(1, guess - 6), min(total, guess + 6))
        matched[key] = near or max(1, min(total, guess))

    # 4) 按目录顺序组装层级
    out: List[Dict[str, Any]] = []
    cur: Optional[Dict[str, Any]] = None
    for e in toc:
        key = _norm_title(e["title"])
        page = matched.get(key) or e["book_page"] + offset
        title = e["title"]
        if re.match(rf"^第\s*{_NUM}\s*[章篇]", title):
            # 「第七章 虫媒性寄生虫传播的疫病概述」这类目录里可能只写"第七章"，
            # 正文首次出现的行往往带全名，取更长的那个当标题
            full = next((k for k in idx if _norm_title(title) in k and abs(idx[k] - page) <= 2), "")
            cur = {"title": full or title, "page": page, "part": "", "sections": []}
            out.append(cur)
        elif cur is not None:
            if any(w in title for w in _NOISE_WORDS):
                continue
            cur["sections"].append({"title": title, "page": page})

    # 按页码顺序兜底排一遍（目录偶尔跨页错序）
    out.sort(key=lambda c: c["page"])
    return {"chapters": out, "toc": toc, "offset": offset, "source": "toc"}


def merge_toc(chapters: List[Dict[str, Any]], pages: List[Tuple[int, str]]) -> Dict[str, Any]:
    """正文识别结果 + 目录，互相补位。

    为什么不用"目录当骨架"：这本书的目录是**双栏排版**，OCR 会把左右栏交错读出来
    （`第二十章 绦虫和绦虫病 /261 第二十一章 线虫和线虫病 /298`），
    按行拆出来的顺序是乱的，拿它当骨架会把章节顺序搞错。

    正确做法是各取所长：
    - **页码与顺序**取正文（页序天然有序，眉题首现即章节起点，误差 ≤1 页）；
    - **标题文字**取目录（作者写的，没有 OCR 空格和形近字）；
    - **正文漏掉的章**（眉题被裁掉、或标题太长被 OCR 拆行）用目录补，
      页码 = 书内页码 + 偏移（偏移由已匹配项的中位数得到）；
    - 目录里的小节同样处理：先到正文找真实页，找不到就用偏移估计，
      然后挂到"起始页 ≤ 本节页"的最后一章下 —— 这样双栏乱序也不影响归属。
    """
    toc = toc_entries(pages)
    if not toc:
        return {"chapters": chapters, "toc": [], "source": "headings"}

    idx = _page_line_index(pages)
    offset = 0
    offs: List[int] = []
    for c in chapters:
        key = _norm_title(c["title"])
        for e in toc:
            if _norm_title(e["title"]) == key:
                offs.append(c["page"] - e["book_page"])
                break
    if not offs:
        # 一个都对不上（通常是只识别了局部页），补位只会造出"一堆章挤在同一页"的假结构
        return {"chapters": chapters, "toc": toc, "source": "headings"}
    offs.sort()
    offset = offs[len(offs) // 2]

    total = max((no for no, _ in pages), default=0)
    lo = min((no for no, _ in pages), default=1)
    # 目录章节 → 页码估计
    toc_chaps = []
    for e in toc:
        t = e["title"]
        if not re.match(rf"^第\s*{_NUM}\s*[章篇]", t):
            continue
        # 目录双栏交错时会粘出「第二节 xxx 一、寄生虫因素 二、宿主因素」这种大杂烩，
        # 标题里再出现第二个"第X节/一、"就说明是粘连，丢掉
        if len(t) > 40 or re.search(r"[一二三四五六七八九十]+、", t) or t.count("第") > 1:
            continue
        key = _norm_title(t)
        page = idx.get(key)
        if not page:
            guess = e["book_page"] + offset
            if guess < lo or guess > total:
                continue        # 这本书没识别到这一页，别硬塞
            page = _fuzzy_find(key, idx, max(1, guess - 5), min(total, guess + 5))
            if page is None:
                continue        # 正文里找不到实据，宁缺勿滥
        toc_chaps.append({"title": t, "page": page, "sections": [], "part": ""})

    # 标题择优：同一页上，目录里更长/更完整的写法胜出
    def better(a: str, b: str) -> str:
        na, nb = _norm_title(a), _norm_title(b)
        if na in nb:
            return b
        if nb in na:
            return a
        return a if len(na) >= len(nb) else b

    by_page: Dict[int, Dict[str, Any]] = {}
    for c in chapters:
        by_page.setdefault(c["page"], c)
    # 页码相差 1 内视为同一章（眉题只在奇数页，首现已偏 1 页）
    for tc in toc_chaps:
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
    # 同一章被 ±1 页容差匹配两次（p470 与 p471 都是"第二十四章"），
    # 只留最早那页，小节并过去
    def chap_no(t: str) -> str:
        m = re.match(rf"^第\s*({_NUM})\s*[章篇]", _norm_title(t))
        return m.group(1) if m else ""

    dedup: List[Dict[str, Any]] = []
    for c in merged:
        prev = dedup[-1] if dedup else None
        same_no = prev and chap_no(prev["title"]) and chap_no(prev["title"]) == chap_no(c["title"])
        if prev and same_no and c["page"] - prev["page"] <= 2:
            # 同一章被相邻两页各命中一次（"蝉/蜱"这种 OCR 形近字标题不同），
            # 保留先出现的那页，标题取更长的写法
            if len(c["title"]) > len(prev["title"]):
                prev["title"] = c["title"]
            prev["sections"].extend(c["sections"])
            continue
        dedup.append(c)
    merged = dedup

    # 目录小节补位
    for e in toc:
        t = e["title"]
        if re.match(rf"^第\s*{_NUM}\s*[章篇]", t):
            continue
        if any(w in t for w in _NOISE_WORDS):
            continue
        if len(t) > 40 or re.search(r"[一二三四五六七八九十]+、", t) or t.count("第") > 1:
            continue
        key = _norm_title(t)
        page = idx.get(key)
        if not page:
            guess = e["book_page"] + offset
            if guess < lo or guess > total:
                continue
            page = _fuzzy_find(key, idx, max(1, guess - 5), min(total, guess + 5))
            if page is None:
                continue
        owner = None
        for c in merged:
            if c["page"] <= page:
                owner = c
        if owner is None:
            continue
        if any(_norm_title(s["title"]) == key for s in owner["sections"]):
            continue
        owner["sections"].append({"title": t, "page": page})

    for c in merged:
        c["sections"].sort(key=lambda s: s["page"])

    # 「第十二章 彩图」这类整页图版不是知识单元，按章建图会在图上多出十几个空点
    merged = [c for c in merged if "彩图" not in c["title"] and "图版" not in c["title"]]

    return {"chapters": merged, "toc": toc, "offset": offset, "source": "body+toc"}


def build_structure(pages: List[Tuple[int, str]]) -> Dict[str, Any]:
    """对外入口：正文定页、目录补标题与漏章。"""
    body = detect_structure(pages)
    out = merge_toc(body.get("chapters") or [], pages)
    out.setdefault("toc", body.get("toc") or [])
    return out


POLISH_PROMPT = """下面是从扫描教材 OCR 结果里拿到的章节标题列表，一行一个。

OCR 常见错误：把「第一章」认成「第—章」、汉字之间多插空格、把页眉页码混进标题、
个别字认错（形近字）。请只修正这些**字符级错误**。

硬要求：
- **输出条数必须和输入完全相同**，顺序不变，不要合并、不要拆分、不要新增、不要删除；
- 只输出 JSON 字符串数组，元素是修正后的标题；
- 拿不准的保持原样。

输入：
"""


def polish_titles(chapters: List[Dict[str, Any]], batch: int = 40) -> int:
    """批量修标题错字。**只改字符串，不动结构**，避免模型把章节弄丢。

    返回修正条数。模型不可用或条数对不上就当没改。
    """
    from app.services import gateway

    if not gateway.enabled() or not chapters:
        return 0

    flat: List[Tuple[int, int, str]] = []      # (章下标, 节下标 or -1, 标题)
    for i, c in enumerate(chapters):
        flat.append((i, -1, c["title"]))
        for j, s in enumerate(c.get("sections") or []):
            flat.append((i, j, s["title"]))

    fixed = 0
    for b0 in range(0, len(flat), batch):
        part = flat[b0:b0 + batch]
        body = "\n".join(f"{k + 1}. {t}" for k, (_i, _j, t) in enumerate(part))
        try:
            raw = gateway.text(POLISH_PROMPT + body, max_tokens=2500)
        except Exception:
            return fixed
        data = gateway.parse_json(raw)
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
