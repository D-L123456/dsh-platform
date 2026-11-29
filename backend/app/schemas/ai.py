from pydantic import BaseModel
from typing import List, Optional


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: List[ChatMessage]
    user_id: int = 1
    stream: bool = True
    # 学科无关：带上当前学科包 id / 任务 id，AI 才会按这门课、这个任务回答。
    # 都不带时退回旧的数据库口径（/challenge/:lv/:idx 那套老页面仍在用）。
    course_id: Optional[str] = None
    task_id: Optional[str] = None
    # 客户端已知的当前任务/题目上下文（学科包下发的题目原文等）
    context: Optional[str] = None