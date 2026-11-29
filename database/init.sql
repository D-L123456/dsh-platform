-- openGauss 数据库实训平台 - 数据库初始化脚本

-- 创建数据库
CREATE DATABASE IF NOT EXISTS opengauss_training;

\c opengauss_training;

-- 1. 用户表
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    name VARCHAR(50) NOT NULL,
    class VARCHAR(100),
    direction VARCHAR(50) DEFAULT '数据库开发',
    progress INTEGER DEFAULT 0,
    stars INTEGER DEFAULT 0,
    total_study_time INTEGER DEFAULT 0,
    consecutive_days INTEGER DEFAULT 0,
    last_study_date DATE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. 任务表
CREATE TABLE IF NOT EXISTS tasks (
    id VARCHAR(10) PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    level INTEGER NOT NULL,
    description TEXT,
    hint TEXT,
    knowledge_points TEXT[],
    template TEXT,
    stars INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 3. 用户任务完成记录
CREATE TABLE IF NOT EXISTS user_tasks (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    task_id VARCHAR(10) REFERENCES tasks(id) ON DELETE CASCADE,
    sql_code TEXT,
    is_correct BOOLEAN DEFAULT false,
    completed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, task_id)
);

-- 4. 知识点表
CREATE TABLE IF NOT EXISTS knowledge_nodes (
    id VARCHAR(10) PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    level INTEGER NOT NULL,
    stars INTEGER DEFAULT 1,
    prerequisite VARCHAR(200),
    description TEXT,
    content TEXT,
    goal TEXT,
    parent_id VARCHAR(10),
    branch_id INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 5. 成就表
CREATE TABLE IF NOT EXISTS achievements (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    description TEXT,
    icon VARCHAR(10),
    condition_type VARCHAR(50),
    condition_value INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 6. 用户成就
CREATE TABLE IF NOT EXISTS user_achievements (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    achievement_id INTEGER REFERENCES achievements(id) ON DELETE CASCADE,
    unlocked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, achievement_id)
);

-- 7. 学习资源表
CREATE TABLE IF NOT EXISTS learning_resources (
    id SERIAL PRIMARY KEY,
    knowledge_id VARCHAR(10) REFERENCES knowledge_nodes(id) ON DELETE CASCADE,
    resource_type VARCHAR(20) NOT NULL,
    title VARCHAR(200) NOT NULL,
    url TEXT,
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 创建索引
CREATE INDEX IF NOT EXISTS idx_user_tasks_user_id ON user_tasks(user_id);
CREATE INDEX IF NOT EXISTS idx_user_tasks_task_id ON user_tasks(task_id);
CREATE INDEX IF NOT EXISTS idx_user_achievements_user_id ON user_achievements(user_id);
CREATE INDEX IF NOT EXISTS idx_knowledge_nodes_parent_id ON knowledge_nodes(parent_id);
CREATE INDEX IF NOT EXISTS idx_learning_resources_knowledge_id ON learning_resources(knowledge_id);

-- 排行榜视图
CREATE OR REPLACE VIEW leaderboard AS
SELECT 
    u.id,
    u.name,
    COALESCE(COUNT(ut.id) * 10, 0) as score,
    COALESCE(MAX(t.level), 0) as max_level,
    u.stars
FROM users u
LEFT JOIN user_tasks ut ON u.id = ut.user_id
LEFT JOIN tasks t ON ut.task_id = t.id
GROUP BY u.id, u.name, u.stars
ORDER BY score DESC;