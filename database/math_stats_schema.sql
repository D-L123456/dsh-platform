-- 高一数学：成绩统计实验数据（表结构）
--
-- 约定：不写 CREATE SCHEMA，表会建到每个学生自己的工作区。
-- 由 packs/math-g1.yaml 的 env_templates(math-stats).schema_sql 引用。

CREATE TABLE IF NOT EXISTS students (
    sid VARCHAR(10) PRIMARY KEY,
    name VARCHAR(30) NOT NULL,
    class_name VARCHAR(20) NOT NULL
);

CREATE TABLE IF NOT EXISTS scores (
    id SERIAL PRIMARY KEY,
    sid VARCHAR(10) NOT NULL REFERENCES students(sid),
    subject VARCHAR(20) NOT NULL,
    score INTEGER NOT NULL,
    exam_no INTEGER NOT NULL DEFAULT 1
);
