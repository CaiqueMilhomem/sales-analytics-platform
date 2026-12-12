-- =============================================================================
-- 07_staging_sample.sql
-- Sample load to exercise the reconciliation (06_reconciliation.sql). It covers
-- the three paths the function has to handle:
--
--   ORD-STG-0001: customer and products ALREADY in the catalog
--                 -> pure lookup path, nothing new is created.
--   ORD-STG-0002: NEW customer and product, with complete data
--                 -> automatic customer/product creation.
--   ORD-STG-0003: NEW customer WITHOUT a name
--                 -> incomplete on purpose, exercises the error bucket.
--
-- Not applied automatically by docker-compose. See the README for the test
-- steps, including the idempotency test (loading this same file twice).
-- =============================================================================

INSERT INTO stg_orders
    (order_number, line_number, order_date, status,
     customer_tax_id, customer_name, customer_email, customer_city, customer_state,
     product_sku, product_name, product_category, quantity, unit_price)
VALUES
    -- ORD-STG-0001: customer id=1 (tax_id '00000000001') and products id=1 and
    -- id=6, all present since the seed.
    ('ORD-STG-0001', 1, NOW(), 'completed',
     '00000000001', 'Existing Customer One', 'customer1@email.com', 'Sao Paulo', 'SP',
     'SKU-000001', 'Galaxy A54 Smartphone', 'Electronics', 1, 1899.90),
    ('ORD-STG-0001', 2, NOW(), 'completed',
     '00000000001', 'Existing Customer One', 'customer1@email.com', 'Sao Paulo', 'SP',
     'SKU-000006', '15" Laptop i5 8GB', 'Computers', 1, 3299.00),

    -- ORD-STG-0002: new customer and product with complete data; the
    -- reconciliation must create both automatically.
    ('ORD-STG-0002', 1, NOW(), 'completed',
     '11122233344', 'New Customer Two', 'newcustomer2@email.com', 'Curitiba', 'PR',
     'SKU-NEW001', 'New Test Product', 'Electronics', 2, 99.90),

    -- ORD-STG-0003: new customer WITHOUT a name; must land in the error bucket
    -- without creating any customer, order or item.
    ('ORD-STG-0003', 1, NOW(), 'completed',
     '99988877766', NULL, NULL, NULL, NULL,
     'SKU-000002', 'Bluetooth Headphones', 'Electronics', 1, 149.90);
