"""LLM 客户端 —— 所有智能体共用的模型接入层。

- OpenAI 兼容接口（/v2/chat/completions）
- 支持 JSON 模式并做健壮的 JSON 抽取（模型偶尔会包 ```json 或加前后缀）
- 未配置 API Key 时全部方法优雅返回 None / 抛 LLMUnavailable，调用方负责降级
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any, AsyncGenerator, Dict, List, Optional

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


class LLMUnavailable(RuntimeError):
    """未配置模型或调用失败。"""


_JSON_BLOCK = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)


def extract_json(text: str) -> Any:
    """从模型输出里健壮地抽出 JSON。"""
    if not text:
        raise ValueError("空输出")
    t = text.strip()

    # 1) 直接解析
    try:
        return json.loads(t)
    except Exception:
        pass

    # 2) ```json ... ``` 代码块
    m = _JSON_BLOCK.search(t)
    if m:
        try:
            return json.loads(m.group(1).strip())
        except Exception:
            pass

    # 3) 截取第一个 { 或 [ 到最后一个 } 或 ]
    for open_ch, close_ch in (("{", "}"), ("[", "]")):
        s = t.find(open_ch)
        e = t.rfind(close_ch)
        if s >= 0 and e > s:
            cand = t[s : e + 1]
            try:
                return json.loads(cand)
            except Exception:
                # 4) 尝试修复尾随逗号
                fixed = re.sub(r",\s*([}\]])", r"\1", cand)
                try:
                    return json.loads(fixed)
                except Exception:
                    continue
    raise ValueError(f"无法从模型输出解析 JSON：{t[:300]}")


class LLMClient:
    def __init__(
        self,
        api_url: Optional[str] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout: float = 180.0,
        enable_thinking: bool = False,
    ):
        self.api_url = api_url or settings.LLM_API_URL
        self.api_key = api_key if api_key is not None else settings.LLM_API_KEY
        self.model = model or settings.LLM_MODEL
        self.timeout = timeout
        #: qwen3 等推理模型的思维链会吃掉 token 并导致 content 为空，
        #: 默认关闭思考模式（对本平台的 JSON 抽取类任务更稳、更快）。
        self.enable_thinking = enable_thinking

    @property
    def available(self) -> bool:
        return bool(self._targets())

    def _targets(self) -> List[tuple]:
        """调用目标：主模型优先；模型下线 / 密钥白名单不含它时退到校内网关文本模型。

        实测 modelarts 的 qwen3-32b 已下线（404 Invalid model），而同一把 key 的
        白名单不含新模型（401 rejected by api key model allowlist）。校内网关的
        DeepSeek-V3.1-W8A8 同时支持普通与流式调用，正好顶上；
        主模型恢复后仍然优先走主模型，这里不影响任何既有配置。
        """
        out: List[tuple] = []
        if self.api_key and self.api_url:
            out.append((self.api_url, self.api_key, self.model))
        gw_url = settings.GATEWAY_BASE_URL.rstrip("/") + "/chat/completions"
        if settings.GATEWAY_API_KEY and gw_url != self.api_url:
            out.append((gw_url, settings.GATEWAY_API_KEY, settings.GATEWAY_TEXT_MODEL))
        return out

    # ------------------------------------------------------------------
    # 基础调用
    # ------------------------------------------------------------------

    async def chat(
        self,
        messages: List[Dict[str, str]],
        *,
        temperature: float = 0.3,
        max_tokens: int = 8192,
        json_mode: bool = False,
        retries: int = 2,
    ) -> str:
        if not self.available:
            raise LLMUnavailable("未配置 LLM_API_KEY / LLM_API_URL")

        targets = self._targets()
        target_idx = 0
        last_exc: Optional[Exception] = None
        for attempt in range(retries + 1):
            url, key, model = targets[target_idx]
            payload: Dict[str, Any] = {
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                # 校内网关在未指定 stream 时默认返回 text/event-stream，
                # 不显式关掉会让 resp.json() 直接炸掉（全站 JSON 类 AI 任务都走这里）。
                "stream": False,
            }
            if json_mode:
                payload["response_format"] = {"type": "json_object"}
            if not self.enable_thinking:
                payload["chat_template_kwargs"] = {"enable_thinking": False}

            headers = {
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            }
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    resp = await client.post(url, json=payload, headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    choice = (data.get("choices") or [{}])[0]
                    msg = choice.get("message") or {}
                    content = msg.get("content") or ""
                    if not content.strip():
                        # 推理模型可能把内容全用在 reasoning 上；加倍预算重试一次
                        reason = msg.get("reasoning_content") or ""
                        logger.warning(
                            "模型返回空 content（finish=%s, reasoning=%d 字符），提高 token 预算重试",
                            choice.get("finish_reason"), len(reason),
                        )
                        if attempt < retries and max_tokens < 32768:
                            max_tokens = min(32768, max_tokens * 3)
                            payload["max_tokens"] = max_tokens
                            continue
                        raise LLMUnavailable(
                            f"模型输出为空（finish_reason={choice.get('finish_reason')}）。"
                            "若为推理模型，请确认已关闭思考模式或提高 max_tokens。"
                        )
                    return content
                # 401/404：模型下线或不在密钥白名单里，换下一个可用端点再试
                if resp.status_code in (401, 404) and target_idx + 1 < len(targets):
                    logger.warning("模型 %s 不可用（HTTP %s），切换备用文本模型", model, resp.status_code)
                    target_idx += 1
                    continue
                # 400 常见于不支持 response_format / chat_template_kwargs，逐个降级重试
                if resp.status_code in (429, 500, 502, 503) and attempt < retries:
                    logger.warning(
                        "模型 %s 网关繁忙（HTTP %s），退避重试：%s",
                        model, resp.status_code, resp.text[:120],
                    )
                    await asyncio.sleep(1.2 * (attempt + 1))
                    last_exc = LLMUnavailable(f"HTTP {resp.status_code}: {resp.text[:200]}")
                    continue
                if resp.status_code == 400:
                    text = resp.text[:300]
                    if "response_format" in payload:
                        logger.warning("JSON 模式不被支持，降级：%s", text)
                        payload.pop("response_format", None)
                        json_mode = False
                        continue
                    if "chat_template_kwargs" in payload:
                        logger.warning("不支持 chat_template_kwargs，降级：%s", text)
                        payload.pop("chat_template_kwargs", None)
                        self.enable_thinking = True
                        continue
                raise LLMUnavailable(f"HTTP {resp.status_code}: {resp.text[:300]}")
            except LLMUnavailable:
                raise
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                if attempt < retries:
                    await asyncio.sleep(1.5 * (attempt + 1))
        raise LLMUnavailable(f"LLM 调用失败：{last_exc}")

    async def chat_stream(
        self,
        messages: List[Dict[str, str]],
        *,
        temperature: float = 0.6,
        max_tokens: int = 2048,
        retries: int = 1,
    ) -> AsyncGenerator[str, None]:
        """OpenAI 兼容流式输出：逐段 yield 正文增量。

        与 chat() 的区别：一旦已经吐出内容就不再重试，否则学生端会看到
        半句重复；推理模型的 reasoning_content 一律丢弃。
        """
        if not self.available:
            raise LLMUnavailable("未配置 LLM_API_KEY / LLM_API_URL")

        targets = self._targets()
        target_idx = 0
        emitted = False
        last_exc: Optional[Exception] = None
        for attempt in range(retries + 1):
            url, key, model = targets[target_idx]
            payload: Dict[str, Any] = {
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "stream": True,
            }
            if not self.enable_thinking:
                payload["chat_template_kwargs"] = {"enable_thinking": False}

            headers = {
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            }
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    async with client.stream("POST", url, json=payload, headers=headers) as resp:
                        if resp.status_code in (401, 404) and target_idx + 1 < len(targets):
                            logger.warning("流式模型 %s 不可用（HTTP %s），切换备用文本模型", model, resp.status_code)
                            target_idx += 1
                            continue
                        if resp.status_code != 200:
                            raw = (await resp.aread()).decode("utf-8", "replace")[:300]
                            if resp.status_code == 400 and "chat_template_kwargs" in payload:
                                logger.warning("流式参数 chat_template_kwargs 不被支持，降级重试：%s", raw)
                                payload.pop("chat_template_kwargs", None)
                                continue
                            # 校内网关并发一高就回 500 upstream error（实测连发 25 个请求全挂，
                            # 间隔 10s 再发就正常）。还没吐出内容时退避重试一次，
                            # 学生端只会多等一两秒，而不是直接看到"AI 不可用"。
                            if resp.status_code in (429, 500, 502, 503) and attempt < retries and not emitted:
                                logger.warning(
                                    "流式模型 %s 网关繁忙（HTTP %s），退避重试：%s",
                                    model, resp.status_code, raw[:120],
                                )
                                await asyncio.sleep(1.2 * (attempt + 1))
                                continue
                            raise LLMUnavailable(f"HTTP {resp.status_code}: {raw}")
                        async for line in resp.aiter_lines():
                            if not line.startswith("data:"):
                                continue
                            data_str = line[5:].strip()
                            if data_str == "[DONE]":
                                return
                            try:
                                data = json.loads(data_str)
                                delta = (data.get("choices") or [{}])[0].get("delta") or {}
                                content = delta.get("content") or ""
                                if delta.get("reasoning_content") and not content:
                                    continue
                                if content:
                                    emitted = True
                                    yield content
                            except (ValueError, KeyError, IndexError, TypeError):
                                continue
                return
            except LLMUnavailable:
                raise
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                # 已经输出过内容就不能重来，否则前后两段会拼重复
                if emitted or attempt >= retries:
                    break
                await asyncio.sleep(1.0)
        if not emitted:
            raise LLMUnavailable(f"LLM 流式调用失败：{last_exc}")

    async def chat_json(
        self,
        messages: List[Dict[str, str]],
        *,
        temperature: float = 0.2,
        max_tokens: int = 8192,
        retries: int = 2,
    ) -> Any:
        text = await self.chat(
            messages, temperature=temperature, max_tokens=max_tokens,
            json_mode=True, retries=retries,
        )
        return extract_json(text)

    # ------------------------------------------------------------------
    # 主观题批改（ShortAnswer 插件调用）
    # ------------------------------------------------------------------

    async def grade_rubric(
        self,
        *,
        stem: str,
        reference: str,
        rubric: List[Dict[str, Any]],
        answer: str,
        keywords: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        rubric_txt = "\n".join(
            f"{i+1}. {r.get('point')}（{r.get('score')}分）" for i, r in enumerate(rubric)
        )
        sys_prompt = (
            "你是一位严谨的课程阅卷老师。请依据评分点逐条判断学生作答是否达标，"
            "并按评分点给分。只输出 JSON，不要任何解释文字。"
        )
        user_prompt = f"""【题目】
{stem}

【参考答案】
{reference or '（未提供）'}

【评分点】
{rubric_txt}

【学生作答】
{answer}

请严格输出如下 JSON：
{{
  "points": [{{"index": 1, "hit": true, "score": 5, "comment": "简短理由"}}],
  "total_score": 5,
  "feedback": "给学生的整体反馈，2-3 句，指出优点与不足，语气鼓励"
}}
要求：
- points 必须覆盖每一个评分点，顺序与上面一致
- 每个评分点的 score 不得超过其分值
- total_score 等于各评分点得分之和
- 不要因为表述方式与学生不同就扣分，只要意思正确即可给分"""
        if keywords:
            user_prompt += f"\n- 以下关键词必须出现才给对应分：{', '.join(keywords)}"

        try:
            data = await self.chat_json(
                [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_prompt}]
            )
            if isinstance(data, dict) and "points" in data:
                return data
            raise ValueError("返回结构不符合要求")
        except Exception as exc:  # noqa: BLE001
            logger.warning("LLM 批改失败，降级为关键词匹配：%s", exc)
            # 降级：关键词覆盖度
            kws = keywords or [r.get("point", "") for r in rubric]
            hit = [k for k in kws if k and k in answer]
            total = sum(float(r.get("score", 0)) for r in rubric) or 1.0
            got = total * (len(hit) / len(kws)) if kws else 0
            return {
                "points": [
                    {"index": i + 1, "hit": (r.get("point", "") in answer),
                     "score": float(r.get("score", 0)) if r.get("point", "") in answer else 0,
                     "comment": "关键词匹配降级判定"}
                    for i, r in enumerate(rubric)
                ],
                "total_score": round(got, 1),
                "feedback": f"（智能批改服务暂时不可用，已按关键词覆盖度折算）命中 {len(hit)}/{len(kws)} 个要点。",
            }


_client: Optional[LLMClient] = None


def get_llm() -> LLMClient:
    global _client
    if _client is None:
        _client = LLMClient()
    return _client
