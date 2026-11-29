"""5C 专家团（蜂群协作）数据模型。

三条不能破的口径约定
--------------------
1. `SwarmReport.score` 是**专家团主观评审分**，只在本模块内展示，
   绝不写进 `compute_mastery` / 能力分 / 成绩单，避免污染逐题证据后验。
2. 外部情报（`briefing.sources` 的 url）与学生学情（能力分、问答）分开存，
   报告里每条结论必须标来源类型，不许互相冒充。
3. 会话全过程以 `SwarmEvent` 逐条落库，刷新页面可从 DB 完整回放思考链，
   不依赖前端内存或进程内队列。
"""

from datetime import datetime

from sqlalchemy import (
    JSON,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)

from app.core.database import Base


class SwarmSession(Base):
    """一次「专家团会诊」会话（学生 × 课程 × 5C 分类）。"""

    __tablename__ = "swarm_sessions"

    id = Column(Integer, primary_key=True, index=True)
    #: 对外暴露的短 id，避免把自增主键写进 URL
    sid = Column(String(32), nullable=False, unique=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    course_id = Column(String(64), nullable=False, index=True)
    category = Column(String(24), nullable=False, index=True)
    #: booting | ready | chatting | reported | failed
    status = Column(String(16), default="booting", index=True)
    #: 入场探查简报：{online, sources[], findings[], summary, degraded, generated_at}
    briefing = Column(JSON, default=dict)
    #: 学生学情快照（会话创建时的能力分 / 5C 目标），报告据此复现证据链
    student_snapshot = Column(JSON, default=dict)
    meta = Column(JSON, default=dict)
    error = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class SwarmEvent(Base):
    """会话事件流：思考链、工具调用、agent 交接、正式发言。

    `message_delta` 只走 SSE 不落库（逐 token 存库没有意义），
    正式 `message` 在发言结束时落一条完整文本。
    """

    __tablename__ = "swarm_events"
    __table_args__ = (
        Index("ix_swarm_event_sid_seq", "sid", "seq"),
        Index("ix_swarm_event_sid_type", "sid", "type"),
    )

    id = Column(Integer, primary_key=True, index=True)
    sid = Column(String(32), nullable=False, index=True)
    seq = Column(Integer, default=0, nullable=False)
    #: stage | thought | tool | handoff | debate | message | report | error
    type = Column(String(20), nullable=False)
    agent = Column(String(24), default="")
    to_agent = Column(String(24), default="")
    text = Column(Text, default="")
    payload = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)


class SwarmReport(Base):
    """专家团评审报告。分数独立口径，不参与课程能力分计算。"""

    __tablename__ = "swarm_reports"

    id = Column(Integer, primary_key=True, index=True)
    sid = Column(String(32), nullable=False, unique=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    course_id = Column(String(64), nullable=False, index=True)
    category = Column(String(24), nullable=False, index=True)
    #: 0-100，等于 rubric 各分项之和（后端重算，不采信模型给的 total）
    score = Column(Integer, default=0)
    #: [{key, label, score, max, reason, evidence}]
    rubric = Column(JSON, default=list)
    content = Column(Text, default="")
    strengths = Column(JSON, default=list)
    gaps = Column(JSON, default=list)
    actions = Column(JSON, default=list)
    evidence = Column(JSON, default=list)
    confidence = Column(String(12), default="medium")
    degraded = Column(Integer, default=0)
    disclaimer = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class SwarmElite(Base):
    """精英档案：高分评审场次沉淀的策略要点（DGM 第二件）。

    score 沿用 SwarmReport 的「专家团评审分」口径，仅用于哥德尔门判定与档案
    排序，不参与能力分 / 成绩单计算；highlights 只含策略要点，不含学生个人数据。
    """

    __tablename__ = "swarm_elites"

    id = Column(Integer, primary_key=True, index=True)
    category = Column(String(24), nullable=False, index=True)
    course_id = Column(String(64), nullable=False, default="")
    #: 来源会话短 id，同 sid 重评时覆盖
    sid = Column(String(32), nullable=False, unique=True, index=True)
    target = Column(String(120), default="")
    #: 专家团评审分（0-100），只用于档案排序与注入，不进课程能力分
    score = Column(Integer, default=0)
    #: ["策略要点", ...]（strengths + actions 各前 2 条截断）
    highlights = Column(JSON, default=list)
    created_at = Column(DateTime, default=datetime.utcnow)
