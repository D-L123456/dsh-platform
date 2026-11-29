# 数据库初始化说明

## PostgreSQL 未检测到

当前系统未检测到 PostgreSQL 命令行工具（psql）。

## 解决方案

### 方案1：使用 pgAdmin 图形界面（推荐）

1. **打开 pgAdmin**
   - 从开始菜单找到 pgAdmin 并打开

2. **创建数据库**
   - 右键点击 "Databases"
   - 选择 "Create" -> "Database"
   - 输入数据库名：`opengauss_training`
   - 点击 "Save"

3. **执行初始化脚本**
   - 选择 `opengauss_training` 数据库
   - 点击工具栏的 "Query Tool"
   - 打开 `database/init.sql` 文件
   - 点击 "Execute"（F5）
   - 打开 `database/seed.sql` 文件
   - 点击 "Execute"（F5）

### 方案2：使用命令行

1. **找到 PostgreSQL 安装路径**
   - 通常在：`C:\Program Files\PostgreSQL\14\bin\`
   - 或：`C:\Program Files (x86)\PostgreSQL\14\bin\`

2. **添加到 PATH（临时）**
   ```powershell
   $env:Path += ";C:\Program Files\PostgreSQL\14\bin"
   ```

3. **执行初始化**
   ```powershell
   psql -U postgres -c "CREATE DATABASE opengauss_training;"
   psql -U postgres -d opengauss_training -f database\init.sql
   psql -U postgres -d opengauss_training -f database\seed.sql
   ```

### 方案3：使用 Docker（如果已安装）

```powershell
# 启动 PostgreSQL 容器
docker run -d --name postgres -e POSTGRES_PASSWORD=postgres -p 5432:5432 postgres:14

# 等待启动（约10秒）
Start-Sleep -Seconds 10

# 执行初始化
docker exec -i postgres psql -U postgres -c "CREATE DATABASE opengauss_training;"
docker exec -i postgres psql -U postgres -d opengauss_training < database\init.sql
docker exec -i postgres psql -U postgres -d opengauss_training < database\seed.sql
```

## 验证数据库

使用 pgAdmin 或其他工具连接数据库，检查以下表是否存在：
- users
- tasks
- user_tasks
- knowledge_nodes
- achievements
- user_achievements
- learning_resources

检查 users 表是否有数据：
```sql
SELECT * FROM users;
```

应该看到 15 条用户记录。

## 后端配置

数据库初始化完成后，修改 `backend\.env` 文件：

```env
DATABASE_URL=postgresql+asyncpg://postgres:你的密码@localhost:5432/opengauss_training
```

默认密码是 `postgres`，如果你设置了其他密码，请修改。

## 下一步

数据库初始化完成后：

1. 启动后端
2. 启动前端
3. 验证连接