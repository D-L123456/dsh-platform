-- 银行业务示例库：表结构
--
-- 这是 demo 学科包（packs/database.yaml 的 pg-bank 模板）使用的实验数据。
-- 约定：
--   1. 不要写 CREATE SCHEMA —— 这些表会被建到每个学生自己的隔离 schema（user_{id}）里。
--   2. 只用不带 schema 前缀的表名，由执行时的 search_path 决定落到谁的 schema。
--   3. 文件名通过学科的 env_templates.schema_sql 引用，平台代码不感知本文件内容。
--
-- 换成图书管理、医院管理，只需要复制一份改表结构，并在学科包里指向新文件。

CREATE TABLE IF NOT EXISTS customers (
    customer_id INTEGER PRIMARY KEY,
    name VARCHAR(50) NOT NULL,
    id_card VARCHAR(18) NOT NULL,
    phone VARCHAR(15)
);

CREATE TABLE IF NOT EXISTS accounts (
    account_id INTEGER PRIMARY KEY,
    customer_id INTEGER REFERENCES customers(customer_id),
    account_no VARCHAR(20) NOT NULL,
    balance DECIMAL(12,2) DEFAULT 0,
    status VARCHAR(10) DEFAULT 'active',
    password VARCHAR(50) DEFAULT '123456',
    frozen_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS transactions (
    tx_id SERIAL PRIMARY KEY,
    account_id INTEGER REFERENCES accounts(account_id),
    type VARCHAR(10) NOT NULL,
    amount DECIMAL(12,2) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS password_log (
    log_id SERIAL PRIMARY KEY,
    account_id INTEGER,
    old_pwd VARCHAR(50),
    new_pwd VARCHAR(50),
    changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS freeze_log (
    log_id SERIAL PRIMARY KEY,
    account_id INTEGER,
    reason VARCHAR(100),
    frozen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
