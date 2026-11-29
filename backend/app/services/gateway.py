"""校内模型网关客户端（OCR / 视觉理解 / 纯文本抽取）。

为什么要单独一个客户端，不复用 `services/llm.py`：

1. **网关即使不传 `stream` 也返回 SSE**（`content-type: text/event-stream`）。
   现有 LLM 客户端按 JSON 解析，直接拿这份网关会抛 JSONDecodeError。
2. **Qwen3 系会先吐思维链**（`delta.reasoning_content`），正文在 `delta.content`；
   若 `max_tokens` 给小了，思维链能把额度吃干净、正文是空字符串（实测踩过）。
3. 教材 OCR 是**高并发、大图片**的调用，需要独立的并发控制和重试策略，
   不能和"老师点一次 AI 分析"共用同一个超时。

对外只暴露三个函数：`ocr_page` / `vision` / `text`，都返回纯字符串。
"""

from __future__ import annotations

import base64
import json
import threading
import time
from typing import Any, Dict, List, Optional

from app.core.config import settings

#: 网关是共享资源，本机不要一次打太多连接
_sem = threading.Semaphore(max(1, settings.OCR_CONCURRENCY))

#: 单次请求最长等待（秒）。584 页的书单页 OCR 实测 1.7~2.5s，
#: 留足余量给网关排队，但不能无限等 —— 卡住要能失败重试。
_TIMEOUT = 180


def enabled() -> bool:
    return bool(settings.GATEWAY_API_KEY)


def _headers() -> Dict[str, str]:
    return {"Authorization": "Bearer " + settings.GATEWAY_API_KEY}


def _data_url(image: bytes, mime: str = "image/png") -> str:
    """图片转 data URL。

    扫描版教材的页图本来就是 PDF 里嵌好的 JPEG，直接透传即可；
    只有渲染出来的页（多图/无内嵌图）才是 PNG。
    """
    return f"data:{mime};base64," + base64.b64encode(image).decode()


def chat(
    model: str,
    content: Any,
    *,
    max_tokens: int = 1200,
    temperature: float = 0.0,
    retries: int = 2,
) -> str:
    """调一次 chat/completions，返回正文（不含思维链）。

    网关只吐 SSE，所以这里始终按流读取再拼接。失败按指数退避重试；
    最后一次仍失败就抛 RuntimeError，让上层决定是跳过这一页还是整体中止。
    """
    if not enabled():
        raise RuntimeError("没有配置校内模型网关的 key（GATEWAY_API_KEY）")

    import httpx

    body = {
        "model": model,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "messages": [{"role": "user", "content": content}],
    }
    url = settings.GATEWAY_BASE_URL.rstrip("/") + "/chat/completions"

    last = ""
    for attempt in range(retries + 1):
        try:
            with _sem:
                with httpx.Client(timeout=_TIMEOUT, trust_env=False) as c:
                    with c.stream("POST", url, headers=_headers(), json=body) as r:
                        if r.status_code != 200:
                            r.read()
                            last = f"{r.status_code} {r.text[:160]}"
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
                                ch = (j.get("choices") or [{}])[0]
                                d = ch.get("delta") or {}
                                # 只取 content，reasoning_content 是思维链，不要
                                if d.get("content"):
                                    parts.append(d["content"])
                            text = "".join(parts)
                            if text.strip():
                                return text
                            last = "空响应（可能是思维链吃光了 max_tokens）"
        except Exception as exc:  # noqa: BLE001
            last = f"{type(exc).__name__}: {str(exc)[:120]}"

        if attempt < retries:
            time.sleep(1.5 * (attempt + 1))

    raise RuntimeError(f"{model} 调用失败：{last}")


# --------------------------------------------------------------------------
# 三个具体任务
# --------------------------------------------------------------------------
def ocr_image(image: bytes, mime: str = "image/png") -> str:
    """整页 OCR → Markdown（可指定图片 MIME）。"""
    return chat(
        settings.GATEWAY_OCR_MODEL,
        [
            {"type": "image_url", "image_url": {"url": _data_url(image, mime)}},
            {"type": "text", "text": "OCR:"},
        ],
        max_tokens=4000,
    )


def ocr_page(image: bytes) -> str:
    """整页 OCR → Markdown。

    提示词是试出来的：`OCR:` 这个纯指令能让 PaddleOCR-VL 保留
    "第一章 绪论" 这类标题行；换成"请转成 markdown，保留标题层级"反而
    更好看但偶发丢行。两者都实测过，取稳定的那个。
    """
    return chat(
        settings.GATEWAY_OCR_MODEL,
        [
            {"type": "image_url", "image_url": {"url": _data_url(image)}},
            {"type": "text", "text": "OCR:"},
        ],
        max_tokens=4000,
    )


def vision(image: bytes, prompt: str, *, max_tokens: int = 1000) -> str:
    """看一眼这一页并回答问题（判断是否目录页、读图注、读表格）。"""
    return chat(
        settings.GATEWAY_VL_MODEL,
        [
            {"type": "image_url", "image_url": {"url": _data_url(image)}},
            {"type": "text", "text": prompt},
        ],
        max_tokens=max_tokens,
    )


def text(prompt: str, *, max_tokens: int = 4000, json_mode: bool = True) -> str:
    """纯文本任务。json_mode 只是提示词层面的约束（网关不支持 response_format 时也能用）。"""
    if json_mode:
        prompt = prompt + "\n\n只输出 JSON，不要任何解释、不要 markdown 代码围栏。"
    return chat(settings.GATEWAY_TEXT_MODEL, prompt, max_tokens=max_tokens)


def parse_json(raw: str) -> Optional[Any]:
    """从模型输出里抠出 JSON。模型常带 ```json 围栏或前后废话。"""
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
    # 退一步：找第一个 [ 或 { 到最后一个 ] 或 }
    for a, b in (("[", "]"), ("{", "}")):
        i, j = s.find(a), s.rfind(b)
        if i != -1 and j > i:
            try:
                return json.loads(s[i:j + 1])
            except Exception:
                continue
    return None
