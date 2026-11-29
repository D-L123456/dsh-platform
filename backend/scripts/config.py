CHAPTER_NODE_MAP = {
    1: [],
    2: ["1.1"],
    3: ["1.2.1", "1.2.2", "1.3.1", "1.3.2", "1.3.3", "1.3.4"],
    4: ["1.4.1", "1.4.2", "1.4.3", "1.4.4", "1.4.5"],
    5: ["2.1.1", "2.1.2", "2.2.1"],
    6: ["2.2.2", "2.2.3"],
    7: ["3.1", "3.2", "3.3", "3.4"],
    8: ["4.1", "4.2.1", "4.2.2", "4.2.3"],
    9: ["5.1", "5.2", "5.3", "5.4", "5.5", "6.1", "6.2", "6.3", "6.4", "6.5", "6.6", "6.7"],
    10: ["7.1", "7.2", "7.3"],
    11: ["8.1", "8.2", "8.3"],
}

CHAPTER_FILES = {
    1: "第1章 数据库概论.docx",
    2: "第2章 openGauss概述.docx",
    3: "第3章openGauss数据表管理.docx",
    4: "第4章 openGauss SQL语法.docx",
    5: "第5章 视图、索引和事务.docx",
    6: "第6章 存储过程、触发器和游标.docx",
    7: "第7章 openGauss数据库设计.docx",
    8: "第8章 openGauss数据库开发.docx",
    9: "第9章 openGauss迁移工具和性能调优.docx",
    10: "第10章 openGauss高阶特性.docx",
    11: "第11章 场景综合实验.docx",
}

EMBEDDING_API_URL = "https://api.modelarts-maas.com/v1/embeddings"
EMBEDDING_API_KEY = "biarewhS1veX0Af_8emS9FngADsGgm3Y8XLr3umL2k5_wddpVWKlhOfy3l8K2se8KvW3TBxUIqppgwVl98CfhQ"
EMBEDDING_MODEL = "bge-m3"

LLM_API_URL = "https://api.modelarts-maas.com/v2/chat/completions"
LLM_API_KEY = "0kxl7-eNIK8chfpLQbpte91_c0M6scqrlrFWvQYlKg3ixfoXMEFCpeM5ABmJEnrzsixGrjNZxjsk2sw5Hzyy1Q"
LLM_MODEL = "openpangu-2.0-flash"

DATABASE_URL = "postgresql://postgres:postgres@localhost:5432/opengauss_training"

TEXTBOOK_DIR = r"d:\codearts\codearts_projects\open2\教材文稿"
IMAGE_OUTPUT_DIR = r"d:\codearts\codearts_projects\open2\backend\static\images"

CHUNK_SIZE = 500
CHUNK_OVERLAP = 50