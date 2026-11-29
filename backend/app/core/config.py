from pathlib import Path
from pydantic_settings import BaseSettings
from typing import List

#: .env 位于 backend/ 目录下；用绝对路径，保证从任意工作目录启动都能读到
_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    PROJECT_NAME: str = "闯关学习平台"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"

    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/opengauss_training"

    #: 平台自身表（users / classes / task_completions …）所在的 schema。
    #: 默认 public —— 通用模板不该带任何学科色彩。
    #: 存量部署若表还在 bank_schema 里，在 .env 里设 DB_SCHEMA=bank_schema 即可，
    #: 不用改代码（启动时会打印实际使用值，便于确认）。
    DB_SCHEMA: str = "public"

    CORS_ORIGINS: List[str] = ["http://localhost:5173", "http://localhost:3000", "http://127.0.0.1:5173"]

    JWT_SECRET: str = "change-me-in-production-please-use-a-strong-random-secret"
    ACCESS_TOKEN_EXPIRE_HOURS: int = 24

    # ---- 教材导入：AI 兜底 ----
    #: 规则匹配不上的小节，是否交给 LLM 做语义映射（只对未匹配的调用，成本可控）
    INGEST_AI_MAP: bool = True
    #: LLM 一次处理多少个小节（批量调用，减少往返）
    INGEST_AI_BATCH: int = 8
    #: 采纳阈值：模型的置信度低于此值就不挂，避免"乱挂"
    INGEST_AI_MIN_CONF: float = 0.55

    LLM_API_URL: str = "https://api.modelarts-maas.com/v2/chat/completions"
    LLM_API_KEY: str = ""
    LLM_MODEL: str = "qwen3-32b"

    EMBEDDING_API_URL: str = "https://api.modelarts-maas.com/v1/embeddings"
    EMBEDDING_API_KEY: str = ""
    EMBEDDING_MODEL: str = "bge-m3"

    # ---- 校内模型网关（教材 OCR / 版面理解 / 章节抽取）----
    # 与上面的 LLM/EMBEDDING 分开配：网关是按校内白名单授权的，
    # 教材流水线用的模型（OCR、VL）在 modelarts 上没开通，不能混用。
    #: 网关根地址，代码会自动拼 /chat/completions 或 /embeddings
    GATEWAY_BASE_URL: str = "http://aigw.dlut.edu.cn/v1"
    GATEWAY_API_KEY: str = ""
    #: 扫描页 OCR：实测 PaddleOCR-VL 能正确读出"第一章 绪论"这类标题，
    #: DeepSeek-OCR 更快但会把标题并进正文，分章质量差一档。
    GATEWAY_OCR_MODEL: str = "PaddleOCR-VL-1.5"
    #: 版面理解（判断哪几页是目录、图注是什么、表格结构）
    GATEWAY_VL_MODEL: str = "Qwen3-VL-32B-Instruct"
    #: 纯文本任务（章节树整理、概念抽取）：选非思考模型，快一个数量级
    GATEWAY_TEXT_MODEL: str = "DeepSeek-V3.1-W8A8"
    #: OCR 并发数。网关是共享资源，默认保守值，可用环境变量调
    OCR_CONCURRENCY: int = 6
    #: OCR 渲染分辨率。140 dpi 下正文小四字号约 22px，够识别；
    #: 再高只是让请求变慢（170dpi 单页 2.2s，140dpi 约 1.7s）
    OCR_DPI: int = 140

    #: 是否允许真正执行学生代码（编程题）。保留为兼容旧配置：
    #: 新部署请用 RUNTIME_BACKEND，本项仅在 RUNTIME_BACKEND 未设置时作为兼容开关。
    ENABLE_CODE_RUNTIME: bool = False
    #: 代码执行后端（通用模板的核心开关之一：信任模型应由采纳方决定）
    #:   off                —— 不执行任何代码（默认，最安全）
    #:   local_teacher_only —— 只有老师"试跑参考解法"时执行，学生提交只存不判
    #:   local              —— 学生提交也执行（本机子进程，无沙箱，仅限可信内网）
    #: 容器后端（docker）尚未接入。
    RUNTIME_BACKEND: str = "off"
    #: 单次代码执行的最长墙钟时间（秒）
    RUNTIME_MAX_SECONDS: int = 15

    #: SQL 沙箱：是否把 public schema 放进学生的 search_path。
    #: 默认 False —— public / bank_schema 里是平台自身的表（users 等），学生不该看到。
    #: 若某门课的题目依赖 public 下的对象，临时置 true（不推荐）。
    SQL_SANDBOX_INCLUDE_PUBLIC: bool = False
    #: 单条语句超时（毫秒），防止笛卡尔积/大表扫描占满连接
    SQL_STATEMENT_TIMEOUT_MS: int = 5000
    #: 单次查询最多返回行数，超出即截断（避免 fetchall 把内存打满）
    SQL_MAX_ROWS: int = 1000

    #: 联网搜索（5C 实时探查用）——三者配任意一个即可，按 tavily → serper → bocha 顺序尝试
    TAVILY_API_KEY: str = ""
    SERPER_API_KEY: str = ""
    BOCHA_API_KEY: str = ""

    class Config:
        env_file = str(_ENV_FILE)
        env_file_encoding = "utf-8"
        case_sensitive = True
        extra = "ignore"


settings = Settings()
