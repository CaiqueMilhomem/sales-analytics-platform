-- =============================================================================
-- 04_natural_keys.sql
-- Adds business natural keys to the existing tables, needed to reconcile an
-- external load without duplicating records.
--
-- The tables already hold data (seed), so each column is added WITHOUT
-- NOT NULL, filled with a backfill value, and only then gets its constraint:
-- that is how you add a mandatory column to a table already in use without
-- breaking what is there.
-- =============================================================================

-- ---- products.sku ----
ALTER TABLE products ADD COLUMN sku VARCHAR(30);

UPDATE products
SET sku = 'SKU-' || LPAD(id::text, 6, '0')
WHERE sku IS NULL;

ALTER TABLE products ALTER COLUMN sku SET NOT NULL;
ALTER TABLE products ADD CONSTRAINT uq_products_sku UNIQUE (sku);

-- ---- customers.tax_id ----
-- Brazilian individual taxpayer id (CPF, 11 digits). The backfill value below
-- (id left-padded with zeros) is just a unique sample identifier, not a real
-- CPF and it does not pass the check-digit validation. In a production load
-- the tax id would come from the source system; here it only gives the table
-- a business natural key.
ALTER TABLE customers ADD COLUMN tax_id CHAR(11);

UPDATE customers
SET tax_id = LPAD(id::text, 11, '0')
WHERE tax_id IS NULL;

ALTER TABLE customers ALTER COLUMN tax_id SET NOT NULL;
ALTER TABLE customers ADD CONSTRAINT uq_customers_tax_id UNIQUE (tax_id);

-- ---- orders.order_number ----
ALTER TABLE orders ADD COLUMN order_number VARCHAR(20);

UPDATE orders
SET order_number = 'ORD-' || LPAD(id::text, 8, '0')
WHERE order_number IS NULL;

ALTER TABLE orders ALTER COLUMN order_number SET NOT NULL;
ALTER TABLE orders ADD CONSTRAINT uq_orders_order_number UNIQUE (order_number);

-- ---- order_items.line_number (unique per order, not globally) ----
ALTER TABLE order_items ADD COLUMN line_number INT;

-- Numbers the existing lines of each order in insertion order (ROW_NUMBER
-- partitioned by order_id), giving a valid line_number to items that existed
-- before this column did.
WITH numbered AS (
    SELECT id, ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY id) AS line
    FROM order_items
)
UPDATE order_items oi
SET line_number = numbered.line
FROM numbered
WHERE oi.id = numbered.id;

ALTER TABLE order_items ALTER COLUMN line_number SET NOT NULL;
ALTER TABLE order_items ADD CONSTRAINT uq_order_items_line_number UNIQUE (order_id, line_number);

-- Quick check (run manually after the script):
-- SELECT id, sku FROM products ORDER BY id LIMIT 5;
-- SELECT id, tax_id FROM customers ORDER BY id LIMIT 5;
-- SELECT id, order_number FROM orders ORDER BY id LIMIT 5;
-- SELECT order_id, line_number FROM order_items ORDER BY order_id, line_number LIMIT 5;
