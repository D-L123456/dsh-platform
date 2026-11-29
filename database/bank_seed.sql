-- 银行业务示例库：种子数据
--
-- 与 bank_schema.sql 配套，由学科包 env_templates.seed_sql 引用。
-- 可重复执行（幂等）：重复初始化不会报错、也不会产生重复行。

INSERT INTO customers (customer_id, name, id_card, phone)
SELECT 1, '张三', '110101199001011234', '13800138000'
WHERE NOT EXISTS (SELECT 1 FROM customers WHERE customer_id = 1);

INSERT INTO customers (customer_id, name, id_card, phone)
SELECT 2, '李四', '110101199202022345', '13900139000'
WHERE NOT EXISTS (SELECT 1 FROM customers WHERE customer_id = 2);

INSERT INTO customers (customer_id, name, id_card, phone)
SELECT 3, '王五', '110101199303033456', '13700137000'
WHERE NOT EXISTS (SELECT 1 FROM customers WHERE customer_id = 3);

INSERT INTO accounts (account_id, customer_id, account_no, balance, status, password)
SELECT 1, 1, '6225000100010001', 10000.00, 'active', '123456'
WHERE NOT EXISTS (SELECT 1 FROM accounts WHERE account_id = 1);

INSERT INTO accounts (account_id, customer_id, account_no, balance, status, password)
SELECT 2, 1, '6225000100010002', 5000.00, 'active', '123456'
WHERE NOT EXISTS (SELECT 1 FROM accounts WHERE account_id = 2);

INSERT INTO accounts (account_id, customer_id, account_no, balance, status, password)
SELECT 3, 2, '6225000100020001', 20000.00, 'active', '123456'
WHERE NOT EXISTS (SELECT 1 FROM accounts WHERE account_id = 3);

INSERT INTO accounts (account_id, customer_id, account_no, balance, status, password)
SELECT 4, 2, '6225000100020002', 3000.00, 'frozen', '123456'
WHERE NOT EXISTS (SELECT 1 FROM accounts WHERE account_id = 4);

INSERT INTO accounts (account_id, customer_id, account_no, balance, status, password)
SELECT 5, 3, '6225000100030001', 15000.00, 'active', '123456'
WHERE NOT EXISTS (SELECT 1 FROM accounts WHERE account_id = 5);
