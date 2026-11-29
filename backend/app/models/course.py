"""课程归属与数据授权。

设计要点（对应 docs/方案-课程数据隔离与课程中心.md）：

- 课程内容仍然放在 `packs/<id>.yaml`，这里只存**归属与可见性**。
  即：DB 是"谁能看/谁能改"的唯一真相，YAML 是"课程内容"的唯一真相。
- `courses.id` 与文件名强绑定（`packs/<id>.yaml`），避免两套 id 对不上。
- 老师 B 要看老师 A 的课程数据，必须有一条 `course_grants`（A 批准）；
  申请过程记录在 `course_access_requests`，保留审批痕迹。
"""
from datetime import datetime

from sqlalchemy import (
    JSON, Boolean, Column, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


class Course(Base):
    """课程（学科包）的归属与生命周期。"""

    __tablename__ = "courses"

    #: 与 packs/<id>.yaml 的文件名一致
    id = Column(String(64), primary_key=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    name = Column(String(200), nullable=False)
    direction = Column(String(50), default="")
    #: draft（老师还在编）| published（可在选课中心被选）| archived（下架）
    status = Column(String(16), nullable=False, default="published", server_default="published")
    #: 相对项目根，如 packs/math-g1.yaml
    source_path = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    owner = relationship("User")

    __table_args__ = (
        Index("ix_courses_owner_status", "owner_id", "status"),
    )


class CourseGrant(Base):
    """老师 A 授权给老师 B。

    scope:
      - content_read  可以读关卡与题目
      - content_edit  可以改课程内容
      - student_data  可以看这门课的学生作答/成绩/报告
    """

    __tablename__ = "course_grants"

    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(String(64), ForeignKey("courses.id", ondelete="CASCADE"),
                       nullable=False, index=True)
    grantee_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"),
                        nullable=False, index=True)
    scope = Column(String(24), nullable=False)
    granted_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    #: NULL = 长期有效
    expires_at = Column(DateTime, nullable=True)
    revoked_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("course_id", "grantee_id", "scope", name="uq_course_grant"),
    )


class CourseAccessRequest(Base):
    """跨教师数据访问申请（B 向 A 要权限）。"""

    __tablename__ = "course_access_requests"

    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(String(64), ForeignKey("courses.id", ondelete="CASCADE"),
                       nullable=False, index=True)
    requester_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"),
                          nullable=False, index=True)
    scope = Column(String(24), nullable=False)
    reason = Column(Text, nullable=False, default="")
    #: pending | approved | rejected | cancelled
    status = Column(String(16), nullable=False, default="pending", server_default="pending")
    decided_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    decided_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    #: 同一人对同一课程同一权限，只允许一条待审记录
    __table_args__ = (
        Index(
            "uq_access_pending",
            "course_id", "requester_id", "scope",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )


class ClassContentPolicy(Base):
    """班级内容投放策略 —— 同一个课程包，不同班怎么上。

    课程包（packs/<id>.yaml）是内容的唯一真源；这里**只存差异**，不复制课程包、
    不产生第二份题目。一个班最多一条记录（class_id 唯一），老师改开关就是改这一行。

    三类规则对应用户在「我的班级 → 动态调整内容」看到的三个分区：
      1. 开放内容：hidden_levels / hidden_tasks
      2. 节奏与解锁：open_at / due_at / sequential
      3. 差异化难度：stage_limit（做几个阶段）/ items_per_stage（每阶段几道题）
    """

    __tablename__ = "class_content_policies"

    id = Column(Integer, primary_key=True, index=True)
    class_id = Column(Integer, ForeignKey("classes.id", ondelete="CASCADE"),
                      nullable=False, unique=True, index=True)
    course_id = Column(String(64), nullable=False, index=True)

    #: 本班不开放的关卡号（如 [4, 5]）
    hidden_levels = Column(JSON, default=list)
    #: 本班不开放的任务 id（如 ["2.3"]）
    hidden_tasks = Column(JSON, default=list)

    #: 开放时间窗；为空表示不限制
    open_at = Column(DateTime, nullable=True)
    due_at = Column(DateTime, nullable=True)
    #: 顺序解锁：必须按关卡顺序推进（上一关全部完成才能进下一关）
    sequential = Column(Boolean, default=False, server_default=text("false"))

    #: 本班只做每个任务的前 N 个阶段（1 基础 / 2 标准 / 3 挑战），为空 = 跟随课程包
    stage_limit = Column(Integer, nullable=True)
    #: 每个阶段只出前 N 道题（按课程包顺序），为空 = 全部
    items_per_stage = Column(Integer, nullable=True)

    updated_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
