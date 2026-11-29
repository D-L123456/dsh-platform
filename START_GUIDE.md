# 快速启动指南

## 前提条件

1. PostgreSQL 已安装并运行
2. Python 3.9+ 已安装
3. Node.js 18+ 已安装

## 步骤1：初始化数据库（5分钟）

```bash
# Windows PowerShell

# 1. 创建数据库
psql -U postgres -c "CREATE DATABASE opengauss_training;"

# 2. 执行初始化脚本
psql -U postgres -d opengauss_training -f database\init.sql

# 3. 导入种子数据
psql -U postgres -d opengauss_training -f database\seed.sql
```

**验证：**
```bash
psql -U postgres -d opengauss_training -c "SELECT * FROM users;"
```

应该看到用户数据。

## 步骤2：启动后端（5分钟）

```bash
# 进入后端目录
cd backend

# 创建虚拟环境
python -m venv venv

# 激活虚拟环境（Windows）
.\venv\Scripts\activate

# 安装依赖
pip install -r requirements.txt

# 启动服务
uvicorn app.main:app --reload --port 8000
```

**验证：**
- 访问 http://localhost:8000/docs
- 应该看到 FastAPI 自动文档页面
- 测试 GET /api/v1/user/1 接口

## 步骤3：启动前端（5分钟）

**新开一个终端：**

```bash
# 进入前端目录
cd frontend

# 安装依赖
npm install

# 启动开发服务器
npm run dev
```

**验证：**
- 访问 http://localhost:5173
- 应该看到主页面（虽然组件是占位符）

## 步骤4：验证前后端连接

1. 打开浏览器开发者工具（F12）
2. 查看 Network 标签
3. 刷新页面
4. 应该看到对 `/api/v1/user/1` 等接口的请求
5. 请求应该返回 200 状态码

## 当前状态

### 已完成
- ✅ 后端 API 框架
- ✅ 数据库模型
- ✅ 前端项目框架
- ✅ 基础组件（占位符）

### 待完成
- ⏳ 思维导图组件（从 index.html 迁移）
- ⏳ 实验进阶组件
- ⏳ 闯关页面
- ⏳ 知识点学习页面
- ⏳ 学习画像页面

## 下一步

**选择以下方案之一：**

### 方案A：继续开发组件
逐个从 index.html 迁移组件代码，保持一比一还原。

### 方案B：先验证功能
测试当前占位组件是否正常工作，确保前后端连接无误。

### 方案C：优先核心功能
优先迁移最核心的组件：
1. MindMap（思维导图）
2. TaskList（实验进阶）
3. ChallengeView（闯关页面）

## 常见问题

### Q: 后端启动失败
**A:** 检查 PostgreSQL 是否运行，检查 .env 中的数据库连接字符串

### Q: 前端启动失败
**A:** 检查 Node.js 版本（需要 18+），删除 node_modules 重新安装

### Q: API 请求失败
**A:** 检查后端是否启动，检查 CORS 配置，检查代理配置

### Q: 数据库连接失败
**A:** 检查 PostgreSQL 用户名密码，检查数据库是否创建

## 开发建议

1. **先跑起来，再优化**
   - 先让项目能运行
   - 再逐步完善组件

2. **逐个迁移**
   - 从简单组件开始
   - 每完成一个就测试

3. **保持样式一致**
   - 严格从 index.html 提取样式
   - 不要随意修改颜色、间距

4. **使用开发工具**
   - Vue DevTools 浏览器插件
   - Postman 测试 API