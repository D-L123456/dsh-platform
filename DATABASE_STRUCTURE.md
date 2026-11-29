# 数据库结构文档（`opengauss_training`）

> PostgreSQL 17，共 15 张表，5 个模块

## 一、总览

| 模块 | 表名 | 行数 | 说明 |
|------|------|------|------|
| 用户 | `users` | 104 | 用户（100 学生 + 4 教师/管理员） |
| 用户 | `classes` | 3 | 班级 |
| 用户 | `class_members` | 100 | 班级成员 |
| 任务 | `tasks` | 15 | 15 个闯关任务（1.1~5.2） |
| 任务 | `user_tasks` | 642 | 用户任务完成记录 |
| 任务 | `user_stage_answers` | 5 | 阶段答案保存 |
| 任务 | `challenge_reports` | 2 | 闯关报告（含 AI 评语） |
| 成就 | `achievements` | 6 | 6 个成就定义 |
| 成就 | `user_achievements` | 0 | 用户解锁记录 |
| 知识 | `knowledge_nodes` | 57 | 57 个知识节点 |
| 知识 | `learning_resources` | 0 | 学习资源 |
| 教材 | `textbook_chapters` | 11 | 11 个章节 |
| 教材 | `textbook_sections` | 46 | 46 个小节 |
| 教材 | `textbook_images` | 333 | 333 张教材图片 |
| 教材 | `document_chunks` | 769 | 769 个向量化文本块 |

---

## 二、用户模块

### 2.1 `users`（20 列）

| 列名 | 类型 | 可空 | 默认值 | 说明 |
|------|------|------|--------|------|
| `id` | INTEGER | NO | 自增序列 | 主键 |
| `name` | VARCHAR(50) | NO | — | 显示名称 |
| `username` | VARCHAR(50) | YES | — | 登录用户名 |
| `password_hash` | VARCHAR(255) | YES | md5('123456') | 密码哈希 |
| `class` | VARCHAR(100) | YES | — | 班级名称 |
| `direction` | VARCHAR(50) | YES | '数据库开发' | 学习方向 |
| `role` | VARCHAR(10) | YES | 'student' | 角色（student/teacher/admin） |
| `progress` | INTEGER | YES | 0 | 能力值（0-100） |
| `stars` | INTEGER | YES | 0 | 总星数 |
| `total_study_time` | INTEGER | YES | 0 | 总学习时长（秒） |
| `consecutive_days` | INTEGER | YES | 0 | 连续学习天数 |
| `last_study_date` | DATE | YES | — | 最后学习日期 |
| `sql_exec_count` | INTEGER | YES | 0 | SQL 执行次数 |
| `growth_data` | TEXT | YES | '[]' | 成长数据 JSON |
| `ai_recommend_cache` | TEXT | YES | '' | AI 推荐缓存 |
| `ai_name` | VARCHAR(50) | YES | 'AI Assistant' | AI 助手名称 |
| `ai_avatar` | VARCHAR(500) | YES | '/ai-avatar.png' | AI 头像路径 |
| `guide_done` | BOOLEAN | YES | false | 是否完成新手引导 |
| `created_at` | TIMESTAMP | YES | CURRENT_TIMESTAMP | 创建时间 |
| `updated_at` | TIMESTAMP | YES | CURRENT_TIMESTAMP | 更新时间 |

### 2.2 `classes`（5 列）

| 列名 | 类型 | 可空 | 说明 |
|------|------|------|------|
| `id` | INTEGER | NO | 主键 |
| `name` | VARCHAR(100) | NO | 班级名称 |
| `code` | VARCHAR(6) | NO | 班级码 |
| `teacher_id` | INTEGER | NO | 教师 ID（FK → users.id） |
| `created_at` | TIMESTAMP | YES | 创建时间 |

### 2.3 `class_members`（4 列）

| 列名 | 类型 | 可空 | 说明 |
|------|------|------|------|
| `id` | INTEGER | NO | 主键 |
| `class_id` | INTEGER | NO | 班级 ID（FK → classes.id） |
| `user_id` | INTEGER | NO | 用户 ID（FK → users.id） |
| `joined_at` | TIMESTAMP | YES | 加入时间 |

---

## 三、任务模块

### 3.1 `tasks`（9 列）

| 列名 | 类型 | 可空 | 说明 |
|------|------|------|------|
| `id` | VARCHAR(10) | NO | 任务 ID（如 "1.1"） |
| `name` | VARCHAR(100) | NO | 任务名称 |
| `level` | INTEGER | NO | 关卡 1-5 |
| `description` | TEXT | YES | 题目描述 |
| `hint` | TEXT | YES | 提示 |
| `knowledge_points` | TEXT[] | YES | 知识点数组 |
| `template` | TEXT | YES | SQL 参考模板 |
| `stars` | INTEGER | YES | 难度星级（1-5） |
| `created_at` | TIMESTAMP | YES | 创建时间 |

### 3.2 `user_tasks`（6 列）

| 列名 | 类型 | 可空 | 说明 |
|------|------|------|------|
| `id` | INTEGER | NO | 主键 |
| `user_id` | INTEGER | YES | 用户 ID |
| `task_id` | VARCHAR(10) | YES | 任务 ID |
| `sql_code` | TEXT | YES | 用户提交的 SQL |
| `is_correct` | BOOLEAN | YES | 是否正确 |
| `completed_at` | TIMESTAMP | YES | 完成时间 |

### 3.3 `user_stage_answers`（8 列）

| 列名 | 类型 | 可空 | 说明 |
|------|------|------|------|
| `id` | INTEGER | NO | 主键 |
| `user_id` | INTEGER | NO | 用户 ID |
| `task_id` | VARCHAR(10) | NO | 任务 ID |
| `stage` | INTEGER | NO | 阶段序号（0/1/2） |
| `sql_code` | TEXT | YES | SQL 代码 |
| `is_correct` | BOOLEAN | YES | 是否正确 |
| `completed_at` | TIMESTAMP | YES | 完成时间 |
| `attempt_count` | INTEGER | YES | 尝试次数 |

### 3.4 `challenge_reports`（10 列）

| 列名 | 类型 | 可空 | 默认值 | 说明 |
|------|------|------|--------|------|
| `id` | INTEGER | NO | 自增序列 | 主键 |
| `user_id` | INTEGER | NO | — | 用户 ID |
| `task_id` | VARCHAR(10) | NO | — | 任务 ID |
| `time_cost` | INTEGER | YES | 0 | 耗时（秒） |
| `stage_times` | JSON | YES | '{}' | 各阶段耗时 |
| `mistakes` | INTEGER | YES | 0 | 错误次数 |
| `stage_mistakes` | JSON | YES | '{}' | 各阶段错误数 |
| `score` | INTEGER | YES | 0 | 得分（公式计算） |
| `report_text` | TEXT | YES | '' | AI 评语 |
| `created_at` | TIMESTAMP | YES | now() | 创建时间 |

**得分公式**：`score = min(100, 60 + 时间奖励(0~30) + 准确度奖励(0~10))`

---

## 四、成就模块

### 4.1 `achievements`（7 列）

| 列名 | 类型 | 可空 | 说明 |
|------|------|------|------|
| `id` | INTEGER | NO | 主键 |
| `name` | VARCHAR(100) | NO | 成就名称 |
| `description` | TEXT | YES | 描述 |
| `icon` | VARCHAR(10) | YES | 图标 |
| `condition_type` | VARCHAR(50) | YES | 条件类型 |
| `condition_value` | INTEGER | YES | 条件值 |
| `created_at` | TIMESTAMP | YES | 创建时间 |

### 4.2 `user_achievements`（4 列）

| 列名 | 类型 | 可空 | 说明 |
|------|------|------|------|
| `id` | INTEGER | NO | 主键 |
| `user_id` | INTEGER | YES | 用户 ID |
| `achievement_id` | INTEGER | YES | 成就 ID |
| `unlocked_at` | TIMESTAMP | YES | 解锁时间 |

---

## 五、知识图谱模块

### 5.1 `knowledge_nodes`（11 列）

| 列名 | 类型 | 可空 | 说明 |
|------|------|------|------|
| `id` | VARCHAR(10) | NO | 节点 ID |
| `name` | VARCHAR(100) | NO | 节点名称 |
| `level` | INTEGER | NO | 层级 |
| `stars` | INTEGER | YES | 星级 |
| `prerequisite` | VARCHAR(200) | YES | 前置节点 |
| `description` | TEXT | YES | 描述 |
| `content` | TEXT | YES | 内容 |
| `goal` | TEXT | YES | 学习目标 |
| `parent_id` | VARCHAR(10) | YES | 父节点 ID |
| `branch_id` | INTEGER | YES | 分支 ID |
| `created_at` | TIMESTAMP | YES | 创建时间 |

### 5.2 `learning_resources`（7 列）

| 列名 | 类型 | 可空 | 说明 |
|------|------|------|------|
| `id` | INTEGER | NO | 主键 |
| `knowledge_id` | VARCHAR(10) | YES | 知识节点 ID |
| `resource_type` | VARCHAR(20) | NO | 资源类型 |
| `title` | VARCHAR(200) | NO | 标题 |
| `url` | TEXT | YES | 链接 |
| `description` | TEXT | YES | 描述 |
| `created_at` | TIMESTAMP | YES | 创建时间 |

---

## 六、教材模块

### 6.1 `textbook_chapters`（7 列）

| 列名 | 类型 | 可空 | 默认值 | 说明 |
|------|------|------|--------|------|
| `id` | INTEGER | NO | 自增序列 | 主键 |
| `chapter_number` | INTEGER | NO | — | 章节序号 |
| `title` | TEXT | NO | — | 章节标题 |
| `content_md` | TEXT | NO | '' | Markdown 内容 |
| `node_ids` | TEXT[] | YES | '{}' | 关联知识节点 |
| `source_file` | TEXT | YES | — | 源文件名 |
| `created_at` | TIMESTAMP | YES | now() | 创建时间 |

### 6.2 `textbook_sections`（8 列）

| 列名 | 类型 | 可空 | 说明 |
|------|------|------|------|
| `id` | INTEGER | NO | 主键 |
| `chapter_id` | INTEGER | YES | 章节 ID |
| `section_number` | TEXT | NO | 小节编号 |
| `title` | TEXT | NO | 小节标题 |
| `content_md` | TEXT | NO | Markdown 内容 |
| `node_ids` | TEXT[] | YES | 关联知识节点 |
| `position_index` | INTEGER | NO | 排序位置 |
| `created_at` | TIMESTAMP | YES | 创建时间 |

### 6.3 `textbook_images`（6 列）

| 列名 | 类型 | 可空 | 说明 |
|------|------|------|------|
| `id` | INTEGER | NO | 主键 |
| `chapter_id` | INTEGER | YES | 章节 ID |
| `image_key` | TEXT | NO | 图片存储键 |
| `caption` | TEXT | YES | 图片说明 |
| `position_index` | INTEGER | YES | 排序位置 |
| `created_at` | TIMESTAMP | YES | 创建时间 |

### 6.4 `document_chunks`（7 列）

| 列名 | 类型 | 可空 | 说明 |
|------|------|------|------|
| `id` | INTEGER | NO | 主键 |
| `chapter_id` | INTEGER | YES | 章节 ID |
| `node_id` | TEXT | YES | 知识节点 ID |
| `chunk_text` | TEXT | NO | 文本块内容 |
| `chunk_index` | INTEGER | NO | 块序号 |
| `embedding` | VECTOR | YES | 向量嵌入（语义检索） |
| `created_at` | TIMESTAMP | YES | 创建时间 |

---

## 七、ER 关系图

```
┌──────────┐     ┌──────────────┐     ┌──────┐
│  users   │─────│  user_tasks  │─────│ tasks│
│          │     └──────────────┘     └──────┘
│          │     ┌────────────────────┐
│          │─────│ challenge_reports  │
│          │     └────────────────────┘
│          │     ┌────────────────────┐
│          │─────│ user_stage_answers │
│          │     └────────────────────┘
│          │     ┌──────────────────┐     ┌──────────────┐
│          │─────│ user_achievements│─────│ achievements │
│          │     └──────────────────┘     └──────────────┘
│          │     ┌──────────────┐     ┌────────┐
│          │─────│ class_members│─────│ classes│
└──────────┘     └──────────────┘     └────────┘

┌──────────────────┐     ┌──────────────────┐
│ textbook_chapters│─────│ textbook_sections │
│                  │─────│ textbook_images   │
│                  │─────│ document_chunks   │
└──────────────────┘     └──────────────────┘

┌────────────────┐     ┌───────────────────┐
│ knowledge_nodes│─────│ learning_resources │
└────────────────┘     └───────────────────┘
```

---

## 八、关键业务逻辑

### 8.1 任务 ID 编码

| 关卡 | 任务 ID | 任务名称 |
|------|---------|----------|
| 1 | 1.1, 1.2, 1.3, 1.4 | 建库、建模式、建表、建约束 |
| 2 | 2.1, 2.2, 2.3 | 数据录入、数据修改、数据迁移 |
| 3 | 3.1, 3.2, 3.3, 3.4 | 视图、存储过程、触发器、事务 |
| 4 | 4.1, 4.2, 4.3 | SQL注入防御、权限控制、审计 |
| 5 | 5.1, 5.2 | 性能调优、社区贡献 |

### 8.2 能力值计算

```
能力值 = Σ(任务得分率 × 关卡权重) / Σ(全部任务权重) × 100
关卡权重: {1:1.0, 2:1.5, 3:2.0, 4:2.5, 5:3.0}
```

### 8.3 得分公式

```
得分 = min(100, 60 + 时间奖励 + 准确度奖励)
时间奖励 = f(实际用时 / 420秒)，范围 0~30
准确度奖励 = max(0, 10 - 错误次数 × 2)
```