"""学科通用平台的数据模型。

与旧表并存、互不影响：
- `stage_submissions` 取代 `user_stage_answers.sql_code`（单一字符串），
  用 `answer_payload` (JSON) 承载**任意题型**的作答。
- `task_completions` 按 (user, course, task) 维度记录完成情况与星级。
"""

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


class StageSubmission(Base):
    """单个题目的一次作答记录（题型无关）。"""

    __tablename__ = "stage_submissions"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "course_id", "task_id", "stage", "item_id", name="uq_submission_item"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    course_id = Column(String(64), nullable=False, index=True)
    task_id = Column(String(32), nullable=False, index=True)
    stage = Column(Integer, default=0)
    item_id = Column(String(64), nullable=False)
    item_type = Column(String(32), default="")

    #: 作答内容（任意题型，JSON）
    answer_payload = Column(JSON, default=dict)
    #: 判题结果
    score = Column(Integer, default=0)
    is_correct = Column(Boolean, default=False)
    feedback = Column(Text, default="")
    detail = Column(JSON, default=dict)

    attempt_count = Column(Integer, default=1)
    elapsed_ms = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User")


class TaskCompletion(Base):
    """任务完成记录（按学科包维度隔离）。"""

    __tablename__ = "task_completions"
    __table_args__ = (
        UniqueConstraint("user_id", "course_id", "task_id", name="uq_task_completion"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    course_id = Column(String(64), nullable=False, index=True)
    task_id = Column(String(32), nullable=False, index=True)

    score = Column(Integer, default=100)      # 0-100
    stars = Column(Integer, default=0)        # 获得的星数
    attempts = Column(Integer, default=1)
    time_spent = Column(Integer, default=0)   # 秒
    completed_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User")


class TaskReport(Base):
    """AI 闯关报告（按学科包隔离）。

    老的 `challenge_reports` 没有 course_id、唯一键是 (user_id, task_id) ——
    离散数学的 "1.1" 和数据库的 "1.1" 会互相覆盖，所以另起一张表。
    """

    __tablename__ = "task_reports"
    __table_args__ = (UniqueConstraint("user_id", "course_id", "task_id", name="uq_task_report"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    course_id = Column(String(64), nullable=False, index=True)
    task_id = Column(String(32), nullable=False, index=True)

    score = Column(Integer, default=0)      # 本次任务得分（0-100，取不到就 0）
    answered = Column(Integer, default=0)   # 已答题数
    total = Column(Integer, default=0)      # 题目总数
    stage_scores = Column(JSON, default=dict)
    report_text = Column(Text, default="")

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User")


class CourseEnrollment(Base):
    """学生选课记录 —— 平台支持多学科后，用户与课程是多对多。"""

    __tablename__ = "course_enrollments"
    __table_args__ = (UniqueConstraint("user_id", "course_id", name="uq_enrollment"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    course_id = Column(String(64), nullable=False, index=True)
    role = Column(String(16), default="student")   # student | teacher | assistant
    active = Column(Boolean, default=True)
    #: 选课来源：self（自主学习）| class_code（凭班级码入班）| teacher_add（老师添加）
    source = Column(String(16), default="self", server_default="self")
    #: 该学生在这门课里所属的班级（自主学习时为空）
    class_id = Column(Integer, ForeignKey("classes.id", ondelete="SET NULL"), nullable=True)
    enrolled_at = Column(DateTime, default=datetime.utcnow)


class AgentJob(Base):
    """智能体任务记录（能力拆分 / 5C 探查 / 出题 / 批改）。"""

    __tablename__ = "agent_jobs"

    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(String(64), nullable=False, index=True)
    kind = Column(String(32), nullable=False)        # ability_split | outcome_research | item_gen | grade
    status = Column(String(16), default="pending")   # pending|running|done|failed|reviewed
    params = Column(JSON, default=dict)
    result = Column(JSON, default=dict)
    error = Column(Text, default="")
    reviewer_id = Column(Integer, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
