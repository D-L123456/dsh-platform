# 闯关标准答案清单

> 每个子任务含 3 个 stage：**基础 / 进阶 / 挑战**。基础/进阶多为拼图、排序、连线、选择题；挑战 stage 为 SQL 终端实战，判定逻辑为检查 SQL 是否包含特定关键字（状态在多次执行间累积，无需单条 SQL 同时满足全部）。

---

## 1.1 建库

### Stage 0 基础 — 拼图：组装建库语句
- **判定**：拖拽 5 张卡片填入模板，必须等于 `['DATABASE', 'OWNER', "'UTF8'", 'CONNECTION', 'LIMIT']`
- **答案**：`CREATE DATABASE bank_system WITH OWNER = postgres ENCODING = 'UTF8' CONNECTION LIMIT = 100;`

### Stage 1 进阶 — 挑错修复
- 3 道单选：a→B（改为 postgres）、b→C（改为 'UTF8'）、c→B（保持 pg_default）
- **修复后**：`CREATE DATABASE bank_system OWNER = postgres ENCODING = 'UTF8' TABLESPACE = pg_default;`

### Stage 2 挑战 — 实战建库
- **判定**：含 `CREATE DATABASE` + `CREATE SCHEMA` + `CREATE TABLE` + `INSERT INTO`
```sql
CREATE DATABASE bank_system;
CREATE SCHEMA bank_schema;
CREATE TABLE bank_schema.sys_config (config_key VARCHAR(50) PRIMARY KEY, config_value TEXT, updated_at TIMESTAMP);
INSERT INTO bank_schema.sys_config VALUES ('k1','v1','2024-01-01');
INSERT INTO bank_schema.sys_config VALUES ('k2','v2','2024-01-01');
```

---

## 1.2 建模式

### Stage 0 基础 — 语句排序
- **判定**：排序等于 `['CREATE SCHEMA', 'bank_schema', 'AUTHORIZATION', 'postgres', ';']`
- **答案**：`CREATE SCHEMA bank_schema AUTHORIZATION postgres ;`

### Stage 1 进阶 — 挑错修复
- 3 道单选：a→B（改为 AUTHORIZATION postgres）、b→C（删除 WITH PUBLIC）、c→A（改为 audit_logs）

### Stage 2 挑战 — 多模式实战
- **判定**：含 `CREATE SCHEMA BANK_SCHEMA` / `CREATE SCHEMA AUDIT_LOG` / `CREATE SCHEMA ARCHIVE`，且各自模式下有 `CREATE TABLE`（**有顺序依赖，先建模式再建表**）
```sql
CREATE SCHEMA bank_schema;
CREATE TABLE bank_schema.customers (customer_id INT PRIMARY KEY, name VARCHAR(50));
CREATE SCHEMA audit_log;
CREATE TABLE audit_log.audit_logs (log_id SERIAL PRIMARY KEY, msg TEXT);
CREATE SCHEMA archive;
CREATE TABLE archive.old_tx (tx_id INT PRIMARY KEY, amount DECIMAL);
```

---

## 1.3 建表

### Stage 0 基础 — 连线匹配
- customer_id→INTEGER、name→VARCHAR(50)、id_card→VARCHAR(18)、phone→VARCHAR(15)

### Stage 1 进阶 — 挑错修复
- 3 道单选：a→C（改为 INTEGER PRIMARY KEY）、b→A（改为 VARCHAR(50) NOT NULL）、c→B（改为 DECIMAL(12,2)）

### Stage 2 挑战 — 实战建表
- **判定**：含 `CREATE TABLE` + `INSERT INTO`
```sql
CREATE TABLE bank_schema.customers (customer_id INT PRIMARY KEY, name VARCHAR(50), id_card VARCHAR(18), phone VARCHAR(15), balance DECIMAL(12,2));
INSERT INTO bank_schema.customers VALUES (1,'张三','110101199001011234','13800138000',1000.00);
INSERT INTO bank_schema.customers VALUES (2,'李四','110101199002021234','13900139000',2000.00);
```

---

## 1.4 约束

### Stage 0 基础 — 场景选择
- 4 个场景全选第 1 项：PRIMARY KEY / FOREIGN KEY / UNIQUE / CHECK

### Stage 1 进阶 — 挑错修复
- 3 道单选：a→A（改为 CHECK(balance >= 0)）、b→B（改为 FOREIGN KEY(customer_id)）、c→C（改为 UNIQUE(id_card)）

### Stage 2 挑战 — 约束实战
- **判定**：含 `PRIMARY KEY` + (`FOREIGN KEY` 或 `REFERENCES`) + `UNIQUE` + `CHECK`
```sql
ALTER TABLE bank_schema.customers ADD PRIMARY KEY (customer_id);
ALTER TABLE bank_schema.accounts ADD FOREIGN KEY (customer_id) REFERENCES bank_schema.customers(customer_id);
ALTER TABLE bank_schema.customers ADD UNIQUE (id_card);
ALTER TABLE bank_schema.accounts ADD CHECK (balance >= 0);
```

---

## 2.1 ER 关系与建表

### Stage 0 基础 — 连线匹配
- customers→customer_id+name+id_card｜1:1 cust→id_card
- accounts→account_id+balance｜1:N cust→account
- transactions→tx_id+amount｜1:N account→tx

### Stage 1 进阶 — 挑错修复
- 3 道单选：a→C（REFERENCES accounts(account_id)）、b→A（TIMESTAMP DEFAULT CURRENT_TIMESTAMP）、c→B（SERIAL PRIMARY KEY）

### Stage 2 挑战 — 银行系统建表
- **判定**：含 `TABLE`+`CUSTOMERS` + `TABLE`+`ACCOUNTS` + `TABLE`+`TRANSACTIONS`
```sql
CREATE TABLE customers (customer_id INT PRIMARY KEY, name VARCHAR(50), id_card VARCHAR(18));
CREATE TABLE accounts (account_id INT PRIMARY KEY, customer_id INT REFERENCES customers(customer_id), balance DECIMAL(12,2));
CREATE TABLE transactions (tx_id SERIAL PRIMARY KEY, account_id INT REFERENCES accounts(account_id), amount DECIMAL(12,2));
```

---

## 2.2 安全 SQL

### Stage 0 基础 — 排序
- `验证旧密码 / 输入新密码 / 确认新密码 / 更新密码并记录审计日志`

### Stage 1 进阶 — 挑错修复
- 3 道单选：a→B（先 SELECT 验证旧密码再 UPDATE）、b→C（改为 WHERE status='frozen'）、c→A（使用参数化查询）

### Stage 2 挑战 — 安全脚本实战
- **判定**：含 `PROCEDURE`+`PASSWORD` + `PROCEDURE`+(`FREEZE` 或 `FROZEN`)
```sql
CREATE PROCEDURE change_password(p_account_id INT, p_old_pwd VARCHAR, p_new_pwd VARCHAR) AS BEGIN UPDATE accounts SET password = p_new_pwd WHERE account_id = p_account_id AND password = p_old_pwd; END;
CREATE PROCEDURE freeze_account(p_account_id INT) AS BEGIN UPDATE accounts SET status = 'frozen' WHERE account_id = p_account_id; END;
```

---

## 2.3 数据迁移

### Stage 0 基础 — 拼图
- 填 `branch` / `VARCHAR(20)`
- **答案**：`ALTER TABLE accounts ADD COLUMN branch VARCHAR(20);`

### Stage 1 进阶 — 挑错修复
- 3 道单选：a→A（ADD COLUMN branch VARCHAR(20) NOT NULL）、b→B（先 BEGIN 再 UPDATE）、c→C（先 CREATE TABLE backup AS SELECT 再 DELETE）

### Stage 2 挑战 — 数据迁移实战
- **判定**：含 `ALTER`+`ADD` + `UPDATE` + `CREATE`+`BACKUP`
```sql
ALTER TABLE accounts ADD COLUMN branch VARCHAR(20) NOT NULL;
CREATE TABLE backup_accounts AS SELECT * FROM accounts;
UPDATE accounts SET balance = balance * 1.05 WHERE status = 'active';
```

---

## 3.1 视图

### Stage 0 基础 — 连线匹配
- 客户余额视图→SUM+GROUP BY｜报表统计
- 交易明细视图→JOIN 多表｜明细查询
- 活跃账户视图→WHERE 过滤｜监控筛选

### Stage 1 进阶 — 挑错修复
- 3 道单选：a→C（SUM(a.balance) AS total）、b→A（INNER JOIN）、c→B（去掉 GROUP BY 直接查询）

### Stage 2 挑战 — 视图创建实战
- **判定**：含 `CREATE`+`VIEW` + `SELECT`+`FROM`+`V_`
```sql
CREATE VIEW v_customer_balance AS SELECT c.name, SUM(a.balance) AS total FROM customers c INNER JOIN accounts a ON c.id = a.customer_id GROUP BY c.name;
SELECT * FROM v_customer_balance;
```

---

## 3.2 存储过程

### Stage 0 基础 — 排序
- `验证付款方余额 / 开启事务BEGIN / 扣款UPDATE付款方 / 收款UPDATE收款方 / COMMIT提交`

### Stage 1 进阶 — 挑错修复
- 3 道单选：a→C（先 SELECT 查余额再 BEGIN）、b→B（先 ROLLBACK ON ERROR 再 COMMIT）、c→A（先 INSERT 日志再 END）

### Stage 2 挑战 — 存储过程实战
- **判定**：含 `CREATE`+`PROCEDURE` + `SELECT`+`BALANCE` + `INSERT`+`LOG`（一条即可同时满足）
```sql
CREATE PROCEDURE transfer(from_id INT, to_id INT, amt DECIMAL) AS
BEGIN
  SELECT balance FROM accounts WHERE id = from_id;
  UPDATE accounts SET balance = balance - amt WHERE id = from_id;
  UPDATE accounts SET balance = balance + amt WHERE id = to_id;
  INSERT INTO transfer_log (log_id, from_id, to_id, amt) VALUES (1, from_id, to_id, amt);
END;
```

---

## 3.3 触发器

### Stage 0 基础 — 连线匹配
- 余额变更审计→BEFORE UPDATE｜INSERT 日志表
- 删除前备份→BEFORE DELETE｜INSERT 备份表
- 插入时补全→AFTER INSERT｜UPDATE 补字段

### Stage 1 进阶 — 挑错修复
- 3 道单选：a→B（AFTER UPDATE）、b→C（FOR EACH ROW）、c→A（EXECUTE PROCEDURE func()）

### Stage 2 挑战 — 触发器实战
- **判定**：含 `CREATE`+`TRIGGER` + `CREATE`+`FUNCTION`
```sql
CREATE FUNCTION log_func() RETURNS TRIGGER AS BEGIN INSERT INTO audit_log (log_id, table_name, old_val, new_val) VALUES (1, 'accounts', OLD.balance, NEW.balance); RETURN NEW; END;
CREATE TRIGGER audit_log AFTER UPDATE ON accounts FOR EACH ROW EXECUTE PROCEDURE log_func();
```

---

## 3.4 事务

### Stage 0 基础 — 排序
- `START TRANSACTION / UPDATE扣款 / SAVEPOINT sp1 / UPDATE收款 / ROLLBACK TO sp1 / COMMIT`

### Stage 1 进阶 — 挑错修复
- 3 道单选：a→C（START TRANSACTION）、b→A（SAVEPOINT 在 UPDATE 后）、c→B（ROLLBACK TO sp1）

### Stage 2 挑战 — 事务实战
- **判定**：含 `START`+`TRANSACTION` + `SAVEPOINT` + `COMMIT`
```sql
START TRANSACTION;
UPDATE accounts SET balance = balance - 100 WHERE id = 1;
SAVEPOINT sp1;
UPDATE accounts SET balance = balance + 100 WHERE id = 2;
ROLLBACK TO sp1;
COMMIT;
```

---

## 4.1 全密态加密

### Stage 0 基础 — 连线匹配
- 身份证号加密→CEIL_GROUP｜确定性查询
- 手机号加密→DET｜范围查询
- 余额同态加密→HOMO_ADD｜密文加法

### Stage 1 进阶 — 挑错修复
- 3 道单选：a→A（INT ENCRYPTED）、b→B（VARCHAR(50) ENCRYPTED WITH DET）、c→C（VARCHAR(18) ENCRYPTED WITH CEIL_GROUP）

### Stage 2 挑战 — 全密态建表实战
- **判定**：含 `CREATE`+`ENCRYPT` + `SELECT`+`FROM`
```sql
CREATE TABLE sec_users (id INT ENCRYPTED WITH DET PRIMARY KEY, name VARCHAR(50) ENCRYPTED WITH DET, id_card VARCHAR(18) ENCRYPTED WITH CEIL_GROUP);
SELECT * FROM sec_users;
```

---

## 4.2 DB4AI 机器学习

### Stage 0 基础 — 连线匹配
- 客户流失预测→逻辑回归 LR｜回归预测
- 信用评分分类→XGBoost 分类｜二分类监督
- 交易异常检测→K-Means 聚类｜无监督聚类

### Stage 1 进阶 — 挑错修复
- 3 道单选：a→C（CREATE MODEL）、b→B（USING xgboost）、c→A（FROM customer_data）

### Stage 2 挑战 — DB4AI 实战
- **判定**：含 `CREATE`+`MODEL` + `MODEL`+`PREDICT`
```sql
CREATE MODEL churn_model USING xgboost FEATURES age, balance, tx_count TARGET churn_label FROM customer_data;
SELECT MODEL churn_model PREDICT churn_label FROM customer_data;
```

---

## 5.1 查询优化

### Stage 0 基础 — 选择
- 慢查询 1（全表扫描）→A（CREATE INDEX ON name）
- 慢查询 2（多条件）→B（复合索引(status,balance)）
- 慢查询 3（JOIN 慢）→C（两个表都建索引）

### Stage 1 进阶 — 挑错修复
- 3 道单选：a→A（DROP 该索引改位图扫描）、b→B（DROP 单列建复合）、c→C（(status,name,balance) 按选择性）

### Stage 2 挑战 — 性能优化实战
- **判定**：含 `CREATE`+`INDEX` + `EXPLAIN`
```sql
CREATE INDEX idx_status_balance ON accounts (status, balance);
EXPLAIN SELECT * FROM accounts WHERE status = 'active' AND balance > 1000;
```

---

## 5.2 开源贡献

### Stage 0 基础 — 排序
- `Fork社区仓库 / Clone到本地 / 创建特性分支 / 编写代码并测试 / Commit并Push / 提交Pull Request / 回应Review评论 / 合并入主分支`

### Stage 1 进阶 — 挑错修复
- 3 道单选：a→C（列出具体列名）、b→B（p_amt 或 v_amt）、c→A（改为 TRUNCATE）

### Stage 2 挑战 — 贡献 SQL 实战
- **判定**：含注释（`--` 或 `/*`，用原始大小写判定）+ (`SELECT` 或 `CREATE`)
```sql
-- 查询账户余额：明确列名符合社区规范
SELECT account_id, balance FROM accounts WHERE balance > 0;
```

---

## 速查表

| 子任务 | 基础 | 进阶（单选） | 挑战（SQL 关键字判定） |
|---|---|---|---|
| 1.1 | 拼图 5 词 | B/C/B | CREATE DATABASE + SCHEMA + TABLE + INSERT |
| 1.2 | 排序 5 段 | B/C/A | CREATE SCHEMA×3 + 各模式 CREATE TABLE |
| 1.3 | 连线 4 组 | C/A/B | CREATE TABLE + INSERT |
| 1.4 | 4 场景选 | A/B/C | PRIMARY KEY + REFERENCES + UNIQUE + CHECK |
| 2.1 | 连线 3 组 | C/A/B | TABLE+CUSTOMERS/ACCOUNTS/TRANSACTIONS |
| 2.2 | 排序 4 步 | B/C/A | PROCEDURE+PASSWORD + PROCEDURE+FREEZE |
| 2.3 | 拼图 2 词 | A/B/C | ALTER+ADD + UPDATE + CREATE+BACKUP |
| 3.1 | 连线 3 组 | C/A/B | CREATE+VIEW + SELECT+FROM+V_ |
| 3.2 | 排序 5 步 | C/B/A | CREATE+PROCEDURE + SELECT+BALANCE + INSERT+LOG |
| 3.3 | 连线 3 组 | B/C/A | CREATE+TRIGGER + CREATE+FUNCTION |
| 3.4 | 排序 6 步 | C/A/B | START+TRANSACTION + SAVEPOINT + COMMIT |
| 4.1 | 连线 3 组 | A/B/C | CREATE+ENCRYPT + SELECT+FROM |
| 4.2 | 连线 3 组 | C/B/A | CREATE+MODEL + MODEL+PREDICT |
| 5.1 | 3 查询选 | A/B/C | CREATE+INDEX + EXPLAIN |
| 5.2 | 排序 8 步 | C/B/A | (--或/*) + (SELECT或CREATE) |

---

## 注意事项

1. **挑战 stage 的判定状态在多次执行间累积**，无需单条 SQL 同时满足全部关键字，分多次执行即可。
2. **1.2 挑战有顺序依赖**：必须先执行 `CREATE SCHEMA` 让 s1/s2/s3 置 true，再执行对应 `CREATE TABLE` 才能让 t1/t2/t3 置 true。
3. **5.2 挑战的注释判定用原始大小写** `sql.includes('--')`，与其它 stage 用 `sql.toUpperCase()` 不同。
4. **3.2 挑战**三个判定可由一条同时含 `CREATE PROCEDURE`、`SELECT balance`、`INSERT ... log` 的存储过程体一次通过。