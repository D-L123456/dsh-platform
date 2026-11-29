"""生成"文字版 PDF"测试夹具：不引第三方库，手写一个结构合法的最小 PDF。

为什么需要它：真实世界能拿到的 PDF 大多是子集字体/扫描版（抽不出可信文字，
解析器会**如实报错**）。要验证"文字版 PDF 能抽出来"，就得有一份我们确知内容的
标准文字层 PDF —— 这里手写：BT /F1 12 Tf / Td / Tj / ET，字体用 Helvetica（标准 14 字体之一）。
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Tuple


def _escape(s: str) -> str:
    return s.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")


def build_text_pdf(lines: List[Tuple[str, int]], *, title: str = "test") -> bytes:
    """lines = [(文本, 字号)]，按 14pt 行距往下排。返回 PDF 字节。"""
    content = ["BT", "/F1 12 Tf", "14 TL", "40 760 Td"]
    for text, size in lines:
        content.append("/F1 " + str(size) + " Tf")
        content.append("(" + _escape(text) + ") Tj")
        content.append("T*")
    content.append("ET")
    stream = "\n".join(content).encode("latin-1", errors="replace")

    objs: List[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]

    out = bytearray(b"%PDF-1.4\n")
    offsets: List[int] = []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += str(i).encode() + b" 0 obj\n" + body + b"\nendobj\n"
    xref_at = len(out)
    out += b"xref\n0 " + str(len(objs) + 1).encode() + b"\n"
    out += b"0000000000 65535 f \n"
    for off in offsets:
        out += ("%010d 00000 n \n" % off).encode()
    out += (
        b"trailer\n<< /Size " + str(len(objs) + 1).encode() + b" /Root 1 0 R /Title (" 
        + _escape(title).encode("latin-1", errors="replace") + b") >>\nstartxref\n"
        + str(xref_at).encode() + b"\n%%EOF\n"
    )
    return bytes(out)


def write_text_pdf(path, lines, **kw) -> Path:
    p = Path(path)
    p.write_bytes(build_text_pdf(lines, **kw))
    return p
