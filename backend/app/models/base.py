from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime, Date, ARRAY, ForeignKey, UniqueConstraint, JSON
from sqlalchemy.orm import relationship
from app.core.database import Base


class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True)
    name = Column(String(50), nullable=False)
    password_hash = Column(String(255), default="e10adc3949ba59abbe56e057f20f883e")
    class_name = Column("class", String(100))
    direction = Column(String(50), default="数据库开发")
    role = Column(String(10), default="student")
    #: 会话版本号。签发 token 时写进 payload，校验时与库里的值比对。
    #: 改密码 / 强制下线时 +1，所有旧 token 立即失效（否则 JWT 只能等自然过期）。
    token_version = Column(Integer, nullable=False, default=0, server_default="0")
    progress = Column(Integer, default=0)
    stars = Column(Integer, default=0)
    total_study_time = Column(Integer, default=0)
    consecutive_days = Column(Integer, default=0)
    last_study_date = Column(Date)
    sql_exec_count = Column(Integer, default=0)
    growth_data = Column(Text, default="[]")
    ai_recommend_cache = Column(Text, default="")
    ai_name = Column(String(50), default="AI 学习助手")
    ai_avatar = Column(String(500), default="/ai-avatar.png")
    guide_done = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    tasks = relationship("UserTask", back_populates="user", cascade="all, delete-orphan")
    achievements = relationship("UserAchievement", back_populates="user", cascade="all, delete-orphan")
    reports = relationship("ChallengeReport", back_populates="user", cascade="all, delete-orphan")


class Task(Base):
    __tablename__ = "tasks"
    
    id = Column(String(10), primary_key=True)
    name = Column(String(100), nullable=False)
    level = Column(Integer, nullable=False)
    description = Column(Text)
    hint = Column(Text)
    knowledge_points = Column(ARRAY(Text))
    template = Column(Text)
    stars = Column(Integer, default=1)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    user_tasks = relationship("UserTask", back_populates="task", cascade="all, delete-orphan")


class UserTask(Base):
    __tablename__ = "user_tasks"
    __table_args__ = (UniqueConstraint("user_id", "task_id", name="uq_user_task"),)
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    task_id = Column(String(10), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False)
    sql_code = Column(Text)
    is_correct = Column(Boolean, default=False)
    completed_at = Column(DateTime, default=datetime.utcnow)
    
    user = relationship("User", back_populates="tasks")
    task = relationship("Task", back_populates="user_tasks")


class UserStageAnswer(Base):
    __tablename__ = "user_stage_answers"
    __table_args__ = (UniqueConstraint("user_id", "task_id", "stage", name="uq_user_task_stage"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    task_id = Column(String(10), nullable=False)
    stage = Column(Integer, default=0)
    sql_code = Column(Text)
    is_correct = Column(Boolean, default=False)
    attempt_count = Column(Integer, default=1)
    completed_at = Column(DateTime, default=datetime.utcnow)


class ChallengeReport(Base):
    __tablename__ = "challenge_reports"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    task_id = Column(String(10), nullable=False)
    time_cost = Column(Integer, default=0)
    stage_times = Column(JSON, default=dict)
    mistakes = Column(Integer, default=0)
    stage_mistakes = Column(JSON, default=dict)
    score = Column(Integer, default=0)
    report_text = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="reports")


class KnowledgeNode(Base):
    __tablename__ = "knowledge_nodes"
    
    id = Column(String(10), primary_key=True)
    name = Column(String(100), nullable=False)
    level = Column(Integer, nullable=False)
    stars = Column(Integer, default=1)
    prerequisite = Column(String(200))
    description = Column(Text)
    content = Column(Text)
    goal = Column(Text)
    parent_id = Column(String(10))
    branch_id = Column(Integer)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    resources = relationship("LearningResource", back_populates="knowledge", cascade="all, delete-orphan")


class Achievement(Base):
    __tablename__ = "achievements"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    description = Column(Text)
    icon = Column(String(10))
    condition_type = Column(String(50))
    condition_value = Column(Integer)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    user_achievements = relationship("UserAchievement", back_populates="achievement", cascade="all, delete-orphan")


class UserAchievement(Base):
    __tablename__ = "user_achievements"
    __table_args__ = (UniqueConstraint("user_id", "achievement_id", name="uq_user_achievement"),)
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    achievement_id = Column(Integer, ForeignKey("achievements.id", ondelete="CASCADE"), nullable=False)
    unlocked_at = Column(DateTime, default=datetime.utcnow)
    
    user = relationship("User", back_populates="achievements")
    achievement = relationship("Achievement", back_populates="user_achievements")


class LearningResource(Base):
    __tablename__ = "learning_resources"
    
    id = Column(Integer, primary_key=True, index=True)
    knowledge_id = Column(String(10), ForeignKey("knowledge_nodes.id", ondelete="CASCADE"), nullable=False)
    resource_type = Column(String(20), nullable=False)
    title = Column(String(200), nullable=False)
    url = Column(Text)
    description = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    knowledge = relationship("KnowledgeNode", back_populates="resources")


class TextbookChapter(Base):
    __tablename__ = "textbook_chapters"
    
    id = Column(Integer, primary_key=True, index=True)
    chapter_number = Column(Integer, nullable=False)
    title = Column(Text, nullable=False)
    content_md = Column(Text, default="")
    node_ids = Column(ARRAY(Text), default=[])
    source_file = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    images = relationship("TextbookImage", back_populates="chapter", cascade="all, delete-orphan")
    chunks = relationship("DocumentChunk", back_populates="chapter", cascade="all, delete-orphan")
    sections = relationship("TextbookSection", back_populates="chapter", cascade="all, delete-orphan")


class TextbookSection(Base):
    __tablename__ = "textbook_sections"

    id = Column(Integer, primary_key=True, index=True)
    chapter_id = Column(Integer, ForeignKey("textbook_chapters.id", ondelete="CASCADE"), nullable=False)
    section_number = Column(Text, nullable=False)
    title = Column(Text, nullable=False)
    content_md = Column(Text, default="")
    node_ids = Column(ARRAY(Text), default=[])
    position_index = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

    chapter = relationship("TextbookChapter", back_populates="sections")


class TextbookImage(Base):
    __tablename__ = "textbook_images"
    
    id = Column(Integer, primary_key=True, index=True)
    chapter_id = Column(Integer, ForeignKey("textbook_chapters.id", ondelete="CASCADE"), nullable=False)
    image_key = Column(Text, nullable=False)
    caption = Column(Text)
    position_index = Column(Integer)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    chapter = relationship("TextbookChapter", back_populates="images")


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    
    id = Column(Integer, primary_key=True, index=True)
    chapter_id = Column(Integer, ForeignKey("textbook_chapters.id", ondelete="CASCADE"), nullable=False)
    node_id = Column(Text)
    chunk_text = Column(Text, nullable=False)
    chunk_index = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    chapter = relationship("TextbookChapter", back_populates="chunks")


class Class(Base):
    __tablename__ = "classes"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    code = Column(String(6), unique=True, nullable=False)
    teacher_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    #: 班级绑定的课程（学科包 id）。存量班级可能为空 —— 空表示"无法确定归属"，
    #: 权限判定里一律不给额外授权，由老师在后台补绑。
    course_id = Column(String(64), nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    teacher = relationship("User")
    members = relationship("ClassMember", back_populates="cls", cascade="all, delete-orphan")


class ClassMember(Base):
    __tablename__ = "class_members"
    __table_args__ = (UniqueConstraint("class_id", "user_id", name="uq_class_user"),)

    id = Column(Integer, primary_key=True, index=True)
    class_id = Column(Integer, ForeignKey("classes.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    joined_at = Column(DateTime, default=datetime.utcnow)

    cls = relationship("Class", back_populates="members")
    user = relationship("User")