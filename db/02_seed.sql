USE bank;
-- Seed 1000 customers + 1 account each (10,000.00 EGP). Only runs when the table is empty.
INSERT INTO customers (full_name, email)
SELECT 'Customer ' || g::STRING, 'customer' || g::STRING || '@example.com'
FROM generate_series(1, 1000) AS g
WHERE NOT EXISTS (SELECT 1 FROM customers);

INSERT INTO accounts (customer_id, balance)
SELECT c.id, 10000.00 FROM customers c
WHERE NOT EXISTS (SELECT 1 FROM accounts);
