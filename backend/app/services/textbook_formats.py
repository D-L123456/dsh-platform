"""教材文件解析器（.md / .txt / .docx / .pdf）—— 与「把教材挂到知识点」分开的两件事。

为什么单独一个模块：textbook.py 管的是**学科语义**（知识点映射、资产落盘、资源挂载），
"怎么把一个文件读成小节"是纯粹的**格式问题**，零依赖、可单独测。放一起只会让两边都难读。

设计取舍：
- 只用标准库（zipfile / ElementTree / zlib / re），不引入 pypdf 之类依赖 ——
  跟 §8「别引重依赖」一致：这些格式的文字层提取，几百行标准库代码够用。
- **扫描版 PDF 不做 OCR**：抽不到文字就如实报错，让老师先 OCR，而不是悄悄导入一堆空白。
- PDF 按**字体**分别取 ToUnicode 映射：不同字体的码位空间会重叠，
  合并成一张表必然串字（第一版就是这么错的，抽出来全是"数数数数"）。
"""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from xml.etree import ElementTree as ET

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_BACKTICK = chr(0x60)


def _new_section(**kw: Any):
    """延迟导入 TextbookSection：本模块只做格式解析，模型定义留在 textbook.py。"""
    from app.services.textbook import TextbookSection

    return TextbookSection(**kw)


def _slug(text: str) -> str:
    from app.services.textbook import slug

    return slug(text)


# --------------------------------------------------------------------------
# 中文标题启发式（md / docx / pdf 三条通路共用）
#
# 为什么需要：真实教材极少用规范排版。Word 里没用标题样式、txt 里没有 #，
# 绝大多数老师写的是「一、细胞学说」「1.1 元素」「§1.2 水」「第2节」这类行。
# 只认 # 和「第N章」会把整章内容糊成一小节（实测：5 个标题只切出 2 节）。
#
# 防误切（正文里的数字不能变成标题，实测踩过：「8.5 克的糖溶解在水中」）：
# - 以句读结尾 / 行内含逗号冒号 → 正文
# - 编号后紧跟单位量词（克/ml/年…，见 _unit_like）→ 测量值
# --------------------------------------------------------------------------

_CN_NUM = "〇零一二三四五六七八九十百千"
_RE_CHAPTER = re.compile(r"^第\s*[" + _CN_NUM + r"0-9]+\s*章")
_RE_CHAPTER_EN = re.compile(r"^Chapter\s+\d+", re.I)
_RE_SECTION_CN = re.compile(r"^第\s*[" + _CN_NUM + r"0-9]+\s*节")
_RE_CN_ENUM = re.compile(r"^[" + _CN_NUM + r"]{1,3}\s*[、.．]\s*\S")
_RE_PARA = re.compile(r"^§\s*\d+(?:\.\d+)*\s*\S")
_RE_SEC_NUM = re.compile(r"^\d{1,2}(?:\.\d{1,2}){0,2}\s*[、.．\s]\s*\S")
_RE_TRAIL_PUNCT = re.compile(r"[。？！；…：]$")

#: 编号后紧跟这些单位词的是测量值正文，不是标题。
#: 注意两点（都是实测/真实教材里会踩的坑）：
#: - 不含「元」（否则「1.1 元素」「1.1 原则」被误杀），也不含 时/分/个/人/倍/题/度
#:   （会误杀「时间复杂度」「人体」「倍数」「题解」这类真实标题开头词）
#: - 汉字单位后若紧跟**其他汉字**（分层/年度/毫升→无），视为词的一部分放行
_UNITS_EN = ("ml", "mm", "cm", "km", "kg", "mg", "mb", "gb", "kb")
_UNITS_CN = ("千克", "公斤", "毫克", "厘米", "毫米", "微米", "毫升", "克", "升", "米", "吨",
             "年", "月", "日", "秒", "度", "分", "时", "倍", "％", "%")


def _unit_like(rest_low: str) -> bool:
    """编号后的第一个词像不像「数字 + 单位」的量词用法。

    汉字单位后紧跟**普通汉字**（分层/年度/时间/倍数）时是词的一部分，放行 ——
    「3.2.1 分层抽样」「1.1 时间复杂度」都是真实标题；紧跟「的/之/多/左右」
    或空格/数字/标点时才是量词（「45 度的角」「8.5 克 糖」）。
    """
    for u in _UNITS_EN:
        if rest_low.startswith(u):
            after = rest_low[len(u):]
            return not (after and after[0].isalpha())  # ml 后紧跟字母 → 多半是词，放行
    for u in _UNITS_CN:
        if rest_low.startswith(u):
            after = rest_low[len(u):]
            if after and "\u4e00" <= after[0] <= "\u9fff" and after[0] not in "的之多左右":
                return False
            return True
    return False


def _numbered_title_ok(t: str) -> bool:
    """数字编号行是不是标题：拦截测量值（8.5 克）、句读结尾、含逗号的正文。"""
    if _RE_TRAIL_PUNCT.search(t):
        return False
    if any(ch in t for ch in "，。；？！：,;?!:"):
        return False
    m = re.match(r"^\d{1,2}(?:\.\d{1,2}){0,2}\s*[、.．\s]\s*(\S+)", t)
    rest = (m.group(1) if m else "").lower()
    if not rest:
        return False
    if rest[0].isdigit():
        return False
    if _unit_like(rest):
        return False
    return True


def heading_level(text: str, *, max_len: int = 40, numbered: bool = True) -> int:
    """识别中文教材常见标题写法。返回 0=非标题，1=章，2=节。

    认的写法：第1章/第一章/Chapter 1 → 章；第2节、一、、1.1/1、、§1.2 → 节。
    ``numbered=False`` 时不认纯数字编号（1.1 / 1、）—— markdown 正文里的有序
    列表 ``1. xxx`` 和数字标题无法从字形上区分，.md 通路靠 # 表达层级，
    数字编号识别只对 .txt（无任何标记）开启。
    """
    t = (text or "").strip()
    if not t or len(t) > max_len:
        return 0
    if _RE_CHAPTER.match(t) or _RE_CHAPTER_EN.match(t):
        return 1
    if _RE_SECTION_CN.match(t):
        return 2
    if _RE_CN_ENUM.match(t):
        return 2
    if _RE_PARA.match(t):
        return 2
    if numbered and _RE_SEC_NUM.match(t) and _numbered_title_ok(t):
        return 2
    return 0


# --------------------------------------------------------------------------
# .md / .markdown / .txt
# --------------------------------------------------------------------------

def _md_clean(line: str) -> str:
    """去掉行内标记，只留文字（列表符号保留成 -，方便老师对照原文档）。"""
    text = line
    text = re.sub(_BACKTICK + "([^" + _BACKTICK + "]*)" + _BACKTICK, r"\1", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"\1", text)
    text = re.sub(r"^\s*>\s?", "", text)
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"[图]\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"^\s*[-*+]\s+", "- ", text)
    text = re.sub(r"^\s*(\d+)[.、)]\s+", r"\1. ", text)
    return text.rstrip()


def _doc_title_line(lines: List[str], fence: str) -> Optional[int]:
    """md 文档主标题识别：首个 ``#`` 一级标题若不匹配章模式（第N章/Chapter N）
    且其后还存在别的 ``#`` 一级标题，则它是文档主标题（如「# 高一数学知识库」）
    而非第一章 —— 返回其行号，主循环会跳过它，避免它被建成顶层知识点、
    把全部章号挤后一位。只有单一 ``#`` 时仍按章名处理（甩单标题讲义的场景）。
    """
    hits: List[Tuple[int, str]] = []
    in_fence = False
    for i, ln in enumerate(lines):
        if ln.lstrip().startswith(fence):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = re.match(r"^#\s+(.+?)\s*#*$", ln)
        if m:
            hits.append((i, m.group(1).strip()))
    if len(hits) >= 2:
        first = hits[0][1]
        if not (_RE_CHAPTER.match(first) or _RE_CHAPTER_EN.match(first)):
            return hits[0][0]
    return None


def parse_markdown(path) -> List[Any]:
    """把 .md / .txt 按标题层级切成教材小节。

    标题规则：# → 章；## / ### / … → 小节；没有 # 的行用中文标题启发式兜底
    （「一、」「1.1」「§1.2」「第N节」，见 heading_level —— 只对 .txt 开启数字
    编号识别，.md 里 ``1. xxx`` 多半是有序列表而不是标题）；一个标题都没有时
    整篇作一节、标题取文件名 —— 老师随手甩一份没排版的资料过来，也能挂到知识点上。
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError("找不到文件：" + str(path))
    raw = path.read_text(encoding="utf-8", errors="replace")

    numbered = path.suffix.lower() in (".txt",)
    sections: List[Any] = []
    chapter = ""
    cur: Optional[Any] = None
    buf: List[str] = []
    in_fence = False
    fence = _BACKTICK * 3

    lines = raw.splitlines()
    doc_title = _doc_title_line(lines, fence)

    def flush() -> None:
        nonlocal cur, buf
        if cur is not None:
            cur.content = "\n".join(x for x in buf if x.strip()).strip()
            if cur.content or cur.title:
                sections.append(cur)
        cur = None
        buf = []

    for line_no, line in enumerate(lines):
        if line.lstrip().startswith(fence):
            in_fence = not in_fence
            continue
        if in_fence:
            buf.append(line)
            continue
        m = re.match(r"^(#{1,6})\s*(.+?)\s*#*$", line)
        if m:
            level, text = len(m.group(1)), m.group(2).strip()
            if line_no == doc_title:
                # 文档主标题（# 高一数学知识库…）：不当章名，否则会被建成
                # 顶层知识点并把后续章号整体挤后一位
                flush()
                chapter = ""
                continue
        else:
            text = line.strip()
            level = heading_level(text, numbered=numbered)
        if level == 1:
            flush()
            chapter = text
            continue
        if level >= 2:
            flush()
            cur = _new_section(id="", title=text, chapter=chapter)
            continue
        cleaned_line = _md_clean(line)
        if cleaned_line.strip() and cur is None:
            # 第一个小标题之前常有"本章导读/说明"，别把它丢掉（docx 通路也是这么做的）
            if doc_title is not None and not chapter:
                # 文档主标题下的前言（拼接使用说明等）→ 归入结构词「说明」，
                # divide 时如实进未归属，而不是拿文件名建游离顶层知识点
                cur = _new_section(id="", title="说明", chapter=chapter)
            else:
                cur = _new_section(id="", title=(chapter or path.stem), chapter=chapter)
        buf.append(cleaned_line)
    flush()

    for i, sec in enumerate(sections):
        label = sec.chapter if sec.title == sec.chapter else (sec.chapter + "-" + sec.title)
        sec.id = _slug(label) or ("sec-" + str(i + 1))
    return sections


# --------------------------------------------------------------------------
# .docx（标准库解析，零依赖）
# --------------------------------------------------------------------------

def _para_text(p: ET.Element) -> str:
    return "".join(t.text or "" for t in p.iter(_W + "t"))


def _para_style(p: ET.Element) -> str:
    pr = p.find(_W + "pPr")
    if pr is None:
        return ""
    st = pr.find(_W + "pStyle")
    return (st.get(_W + "val") or "") if st is not None else ""


def parse_docx(path) -> List[Any]:
    """把 .docx 按「标题段落」切成教材小节（只用 zipfile + ElementTree）。"""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError("找不到 docx：" + str(path))
    with zipfile.ZipFile(path) as z:
        if "word/document.xml" not in z.namelist():
            raise ValueError("不是合法的 .docx（缺少 word/document.xml）：" + str(path))
        root = ET.fromstring(z.read("word/document.xml"))

    body = root.find(_W + "body")
    if body is None:
        return []

    sections: List[Any] = []
    chapter = ""
    cur: Optional[Any] = None
    buf: List[str] = []

    def flush() -> None:
        nonlocal cur, buf
        if cur is not None:
            cur.content = "\n".join(x for x in buf if x.strip()).strip()
            sections.append(cur)
        cur = None
        buf = []

    for p in body.iter(_W + "p"):
        text = _para_text(p).strip()
        style = (_para_style(p) or "").lower()
        level = 0
        m = re.search(r"(\d+)", style)
        if style.startswith("heading") or style.startswith("标题") or style.startswith("title"):
            level = int(m.group(1)) if m else 1
        else:
            # 老师没用标题样式（Word 里手动排的编号）时靠中文标题启发式兜底：
            # 「一、细胞学说」「1.1 元素」「§1.2 水」「第2节」都能切出来
            level = heading_level(text)

        if level == 1:
            flush()
            chapter = text
            continue
        if level >= 2:
            flush()
            cur = _new_section(id="", title=text, chapter=chapter)
            continue
        if text:
            if cur is None:
                cur = _new_section(id="", title=(chapter or path.stem), chapter=chapter)
            buf.append(text)
    flush()

    for i, sec in enumerate(sections):
        label = sec.chapter if sec.title == sec.chapter else (sec.chapter + "-" + sec.title)
        sec.id = _slug(label) or ("sec-" + str(i + 1))
    return sections


# --------------------------------------------------------------------------
# .pdf（文字层，标准库零依赖；扫描版不内置 OCR）
# --------------------------------------------------------------------------

_PDF_STREAM = re.compile(rb"stream\r?\n(.*?)endstream", re.S)
_PDF_OP = re.compile(
    rb"(?P<num>[-+]?\d+(?:\.\d+)?)|(?P<name>/[A-Za-z0-9#_.+-]+)"
    rb"|(?P<str>\((?:[^()\\]|\\.)*\)|<[0-9A-Fa-f\s]*>)"
    rb"|(?P<op>[A-Za-z][A-Za-z*'\x22]*)"
)


def _pdf_unescape(raw: bytes) -> bytes:
    r"""解 PDF 字面量字符串的转义：\( \) \n \r \t \b \f \\ 与三位以内八进制。"""
    out = bytearray()
    i = 0
    while i < len(raw):
        c = raw[i]
        if c != 0x5C or i + 1 >= len(raw):
            out.append(c)
            i += 1
            continue
        nxt = raw[i + 1]
        if nxt == 0x6E:
            out.append(0x0A)
            i += 2
        elif nxt == 0x72:
            out.append(0x0D)
            i += 2
        elif nxt == 0x74:
            out.append(0x09)
            i += 2
        elif nxt in (0x62, 0x66):
            i += 2
        elif 0x30 <= nxt <= 0x37:
            j = i + 1
            digits = b""
            while j < len(raw) and len(digits) < 3 and 0x30 <= raw[j] <= 0x37:
                digits += raw[j : j + 1]
                j += 1
            out.append(int(digits, 8) & 0xFF)
            i = j
        else:
            out.append(nxt)
            i += 2
    return bytes(out)


def _pdf_decompress(chunk: bytes) -> bytes:
    import zlib

    for cand in (chunk, chunk.strip(), chunk.lstrip(b"\r\n"), chunk.strip(b"\r\n\t ")):
        try:
            return zlib.decompress(cand)
        except Exception:  # noqa: BLE001
            continue
    return b""


def _pdf_objects(blob: bytes) -> Dict[int, bytes]:
    """把 PDF 拆成 obj 号 → 正文（够用就好：只为找字体与 ToUnicode）。"""
    objs: Dict[int, bytes] = {}
    marks = list(re.finditer(rb"(?m)^\s*(\d+)\s+0\s+obj\b", blob))
    for i, m in enumerate(marks):
        num = int(m.group(1))
        start = m.end()
        end = marks[i + 1].start() if i + 1 < len(marks) else len(blob)
        objs[num] = blob[start:end]
    return objs


def _inflate_any(body: bytes) -> bytes:
    """取对象里的流内容：能解压就解压，**解不开就用原始字节**（未压缩的文字流也很常见）。"""
    m = _PDF_STREAM.search(body)
    if not m:
        return b""
    raw = m.group(1)
    return _pdf_decompress(raw) or raw


def _pdf_to_unicode(blob: bytes) -> Dict[int, str]:
    """读 ToUnicode CMap 的 码点→字符 映射（中文 PDF 想抽对字全靠它）。"""
    table: Dict[int, str] = {}
    text = blob.decode("latin-1", errors="replace")
    for block in re.findall(r"beginbfchar(.*?)endbfchar", text, re.S):
        for src, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block):
            try:
                table[int(src, 16)] = bytes.fromhex(dst).decode("utf-16-be", errors="replace")
            except Exception:  # noqa: BLE001
                continue
    for block in re.findall(r"beginbfrange(.*?)endbfrange", text, re.S):
        for lo, hi, dst in re.findall(
            r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block
        ):
            try:
                start, end = int(lo, 16), int(hi, 16)
                base = bytes.fromhex(dst).decode("utf-16-be", errors="replace")
                for k in range(start, min(end, start + 1024) + 1):
                    table[k] = base[: max(0, len(base) - 1)] + chr(ord(base[-1]) + (k - start))
            except Exception:  # noqa: BLE001
                continue
    return table


def _font_cmap(body: bytes, objs: Dict[int, bytes]) -> Tuple[Dict[int, str], bool]:
    """从字体对象的正文里取 (ToUnicode 映射, 是否双字节)。"""
    two_byte = b"/Identity-H" in body or b"/Type0" in body
    cmap: Dict[int, str] = {}
    tu = re.search(rb"/ToUnicode\s+(\d+)\s+0\s+R", body)
    if tu:
        cmap = _pdf_to_unicode(_inflate_any(objs.get(int(tu.group(1)), b"")))
    return cmap, two_byte


def _pdf_fonts(
    objs: Dict[int, bytes]
) -> Tuple[Dict[str, Tuple[Dict[int, str], bool]], List[Tuple[Dict[int, str], bool]]]:
    """返回 (资源名 → 映射表, 兜底映射表列表)。

    - 资源名映射：/Font 后面直接跟 <<…>>，或跟一个间接引用（对象里才是 <<…>>），两种都认。
    - 兜底表：有些 PDF（浏览器/办公软件"打印成 PDF"）的子集字体只有几个码位，
      资源字典又藏在对象流里解析不出来；这时按"哪个映射表能把这段码解释得最通顺"来选。
    按字体分别取映射的原因：不同字体的码位空间会重叠，合并成一张表必然串字。
    """
    font_nums = {num for num, body in objs.items() if b"/BaseFont" in body}
    refs: Dict[str, int] = {}
    for body in objs.values():
        for fm in re.finditer(rb"/Font\s*<<(.*?)>>", body, re.S):
            for name, num in re.findall(rb"/([A-Za-z0-9#_.+-]+)\s+(\d+)\s+0\s+R", fm.group(1)):
                refs["/" + name.decode("latin-1")] = int(num)
        for m in re.finditer(rb"/Font\s+(\d+)\s+0\s+R", body):
            sub = objs.get(int(m.group(1)), b"")
            for name, num in re.findall(rb"/([A-Za-z0-9#_.+-]+)\s+(\d+)\s+0\s+R", sub):
                refs.setdefault("/" + name.decode("latin-1"), int(num))

    fonts: Dict[str, Tuple[Dict[int, str], bool]] = {}
    for name, num in refs.items():
        if num in font_nums or objs.get(num):
            fonts[name] = _font_cmap(objs.get(num, b""), objs)

    fallbacks: List[Tuple[Dict[int, str], bool]] = []
    for num in font_nums:
        cmap, two = _font_cmap(objs[num], objs)
        if cmap:
            fallbacks.append((cmap, two))
    if not fonts and fallbacks:
        fonts["*"] = fallbacks[0]
    return fonts, fallbacks


def _pdf_decode(data: bytes, cmap: Dict[int, str], two_byte: bool) -> str:
    if not cmap:
        return data.decode("cp1252", errors="replace")
    if two_byte:
        codes = [int.from_bytes(data[i : i + 2], "big") for i in range(0, len(data) - 1, 2)]
    else:
        codes = list(data)
    return "".join(cmap.get(c, "") for c in codes)


def _looks_readable(text: str) -> float:
    """可读字符占比：中文/可打印字符算好，控制字符与替换符算坏。"""
    if not text:
        return 0.0
    good = sum(
        1
        for ch in text
        if ch.isprintable() or "\u4e00" <= ch <= "\u9fff" or ch in "\u3000-\u303f\uff00-\uffef"
    )
    return good / len(text)


def _suspicious_text(text: str) -> str:
    """判断抽出来的文字像不像"串字串出来的假文字"，返回原因（空字符串 = 看着正常）。

    为什么要这道闸：有些 PDF（"打印成 PDF"、子集字体、缺 ToUnicode）能抽出**字符**，
    但每个码都被映射成同一个字（实测满屏"数"）。这种乱码比抽不出来更糟 ——
    它会安安静静变成"教材"，老师还以为导进去了。
    """
    body = re.sub(r"\s", "", text)
    if len(body) < 120:
        return ""
    cjk = [ch for ch in body if "\u4e00" <= ch <= "\u9fff"]
    if len(cjk) < 30:
        return ""
    top = max(cjk.count(ch) for ch in set(cjk))
    if top / len(cjk) > 0.30:
        ch = max(set(cjk), key=lambda c: cjk.count(c))
        return "同一个字「" + ch + "」占了 " + str(int(100 * top / len(cjk))) + "%，明显是字体映射串字"
    return ""


def _pick_cmap(
    data: bytes,
    cur: Tuple[Dict[int, str], bool],
    fallbacks: List[Tuple[Dict[int, str], bool]],
) -> Tuple[Dict[int, str], bool]:
    """选一个能把这段编码解释得最通顺的映射表（当前字体的优先，但不够好就换）。"""
    def coverage(pair: Tuple[Dict[int, str], bool]) -> float:
        cmap, two = pair
        if not cmap:
            return 0.0
        codes = (
            [int.from_bytes(data[i : i + 2], "big") for i in range(0, len(data) - 1, 2)]
            if two
            else list(data)
        )
        if not codes:
            return 0.0
        hit = sum(1 for c in codes if c in cmap)
        text = "".join(cmap.get(c, "") for c in codes)
        if not text:
            return 0.0
        # 只看"命中率"会选到"把每个码都映射成同一个字"的坏表（实测过：满屏"数"），
        # 所以再乘一个多样性因子：字符种类越少，越可疑。
        import math

        distinct = len(set(text)) / len(text)
        return (hit / len(codes)) * _looks_readable(text) * (0.35 + 0.65 * min(1.0, distinct * 3))

    best, best_score = cur, coverage(cur)
    for cand in fallbacks:
        score = coverage(cand)
        if score > best_score + 0.05:
            best, best_score = cand, score
    return best


def _pdf_stream_text(
    content: bytes,
    fonts: Dict[str, Tuple[Dict[int, str], bool]],
    fallbacks: Optional[List[Tuple[Dict[int, str], bool]]] = None,
) -> str:
    """抽一个内容流里的文本：认 Tj / TJ / ' / "，换行认 Td / TD / T*。

    TJ 数组里的大负值（<-120）代表一个明显空格，补上它，否则英文单词会粘成一坨。
    """
    fallbacks = fallbacks or []
    out: List[str] = []
    texts: List[bytes] = []
    cmap: Dict[int, str] = {}
    two_byte = False
    last_name = ""
    gap = False
    for m in _PDF_OP.finditer(content):
        num = m.group("num")
        if num is not None:
            try:
                gap = float(num) < -120
            except ValueError:
                gap = False
            continue
        name = m.group("name")
        if name is not None:
            last_name = name.decode("latin-1")
            continue
        raw = m.group("str")
        if raw is not None:
            if gap and texts:
                texts.append(b"\x00\x20" if two_byte else b" ")
                gap = False
            texts.append(raw)
            continue
        op = m.group("op").decode("latin-1") if m.group("op") is not None else ""
        if op == "Tf":
            cmap, two_byte = fonts.get(last_name, ({}, False))
        elif op in ("Tj", "TJ", "'", "\x22"):
            for item in texts:
                if item.startswith(b"<"):
                    hexs = re.sub(rb"[^0-9A-Fa-f]", b"", item)
                    if len(hexs) % 2:
                        hexs += b"0"
                    data = bytes.fromhex(hexs.decode("ascii", errors="ignore"))
                else:
                    data = _pdf_unescape(item[1:-1])
                use = _pick_cmap(data, (cmap, two_byte), fallbacks)
                out.append(_pdf_decode(data, use[0], use[1]))
            texts = []
        elif op in ("Td", "TD", "T*"):
            out.append("\n")
            texts = []
        else:
            texts = []
    return "".join(out)


def pdf_text(path) -> str:
    """抽出 PDF 的文字层（无第三方依赖）。抽不到就抛**带原因**的 ValueError。"""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError("找不到 pdf：" + str(path))
    blob = path.read_bytes()
    if not blob.startswith(b"%PDF"):
        raise ValueError("不是合法的 PDF（缺少 %PDF 头）：" + str(path))
    if b"/Encrypt" in blob:
        raise ValueError("这个 PDF 有加密，请先解密再导入：" + str(path))

    objs = _pdf_objects(blob)
    fonts, fallbacks = _pdf_fonts(objs)

    # 内容流：优先按页面对象的 /Contents 找，找不到就把所有能解压的流都试一遍
    contents: List[bytes] = []
    for body in objs.values():
        for ref in re.findall(rb"/Contents\s+(\d+)\s+0\s+R", body):
            st = _inflate_any(objs.get(int(ref), b""))
            if st and (b"Tj" in st or b"TJ" in st):
                contents.append(st)
            elif objs.get(int(ref)):
                inner = re.findall(rb"(\d+)\s+0\s+R", objs.get(int(ref), b""))
                for n in inner:
                    st2 = _inflate_any(objs.get(int(n), b""))
                    if st2 and (b"Tj" in st2 or b"TJ" in st2):
                        contents.append(st2)
    if not contents:
        contents = [
            st
            for st in (_pdf_decompress(m.group(1)) for m in _PDF_STREAM.finditer(blob))
            if st and (b"Tj" in st or b"TJ" in st)
        ]

    text = "".join(_pdf_stream_text(st, fonts, fallbacks) for st in contents).replace("\r", "\n")
    cleaned: List[str] = []
    for ln in text.split("\n"):
        ln = re.sub(r"[ \t]{2,}", " ", ln.strip())
        if ln:
            cleaned.append(ln)
        elif cleaned and cleaned[-1] != "":
            cleaned.append("")
    body_text = "\n".join(cleaned).strip()
    if len(re.sub(r"\s", "", body_text)) < 20:
        raise ValueError(
            "这个 PDF 里没有可提取的文字层（多半是扫描版/纯图片）。先 OCR 成文本或 docx 再导入："
            + str(path)
        )
    # 抽出来一堆乱码比抽不出来更糟：宁可报错让人去 OCR，也不能把乱码当教材导进去
    if _looks_readable(body_text) < 0.75:
        raise ValueError(
            "这个 PDF 的字体没带可用的 ToUnicode 映射，抽出来的文字不可信（会串字）。"
            "请用「另存为文本/Word」或先 OCR 再导入：" + str(path)
        )
    why = _suspicious_text(body_text)
    if why:
        raise ValueError(
            "这个 PDF 的文字层不可信（" + why + "）。请用「另存为文本/Word」或先 OCR 再导入：" + str(path)
        )
    return body_text


def parse_pdf(path) -> List[Any]:
    """把 PDF 文字层按「标题行」切成小节。

    标题行用中文标题启发式（heading_level）：「第4章」「4.2 数据查询」「一、」
    「§1.2」都认；同时拦截测量值正文（「8.5 克的糖」不会变成标题）。
    认不出标题时整篇作一节（标题取文件名）—— 宁可粗一点，也别把正文丢了。
    """
    path = Path(path)
    body = pdf_text(path)
    sections: List[Any] = []
    chapter = ""
    cur: Optional[Any] = None
    buf: List[str] = []

    def flush() -> None:
        nonlocal cur, buf
        if cur is not None:
            cur.content = "\n".join(x for x in buf if x.strip()).strip()
            sections.append(cur)
        cur = None
        buf = []

    for ln in body.split("\n"):
        t = ln.strip()
        level = heading_level(t)
        if level == 1:
            flush()
            chapter = t
            continue
        if level == 2:
            flush()
            cur = _new_section(id="", title=t, chapter=chapter)
            continue
        buf.append(ln)
    flush()

    if not sections and body.strip():
        sections = [_new_section(id="", title=path.stem, content=body.strip())]
    for i, sec in enumerate(sections):
        label = sec.chapter if sec.title == sec.chapter else (sec.chapter + "-" + sec.title)
        sec.id = _slug(label) or ("sec-" + str(i + 1))
    return sections


#: 后缀 → 解析器：老师丢一个文件过来，按后缀自动选通路
PARSERS = {
    ".md": parse_markdown,
    ".markdown": parse_markdown,
    ".txt": parse_markdown,
    ".docx": parse_docx,
    ".pdf": parse_pdf,
}


def parse_any(path) -> List[Any]:
    """按后缀自动选解析器；不认识的类型如实报错，不硬猜。"""
    path = Path(path)
    fn = PARSERS.get(path.suffix.lower())
    if fn is None:
        raise ValueError(
            "不支持的教材格式：" + (path.suffix or "(无后缀)")
            + "；支持 " + "、".join(sorted(PARSERS))
        )
    return fn(path)
