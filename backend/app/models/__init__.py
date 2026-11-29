"""模型聚合导入 —— 确保 Base.metadata 能识别全部表。"""

from app.models.base import (  # noqa: F401
    Achievement,
    ChallengeReport,
    Class,
    ClassMember,
    DocumentChunk,
    KnowledgeNode,
    LearningResource,
    Task,
    TextbookChapter,
    TextbookImage,
    TextbookSection,
    User,
    UserAchievement,
    UserStageAnswer,
    UserTask,
)
from app.models.learning import (  # noqa: F401
    AgentJob,
    CourseEnrollment,
    StageSubmission,
    TaskCompletion,
)
from app.models.course import (  # noqa: F401
    ClassContentPolicy,
    Course,
    CourseAccessRequest,
    CourseGrant,
)
from app.models.swarm import (  # noqa: F401
    SwarmEvent,
    SwarmReport,
    SwarmSession,
)

__all__ = [
    "Achievement",
    "ChallengeReport",
    "Class",
    "ClassMember",
    "DocumentChunk",
    "KnowledgeNode",
    "LearningResource",
    "Task",
    "TextbookChapter",
    "TextbookImage",
    "TextbookSection",
    "User",
    "UserAchievement",
    "UserStageAnswer",
    "UserTask",
    "AgentJob",
    "CourseEnrollment",
    "StageSubmission",
    "TaskCompletion",
    "ClassContentPolicy",
    "Course",
    "CourseAccessRequest",
    "CourseGrant",
    "SwarmSession",
    "SwarmEvent",
    "SwarmReport",
]
