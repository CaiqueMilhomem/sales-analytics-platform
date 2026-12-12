-- =============================================================================
-- 01_schema.sql
-- Sales data model: customers, products, orders and order_items.
-- Runs once on an empty database (automatically by docker-compose). To start
-- over, drop the tables in reverse dependency order
-- (order_items -> orders -> products -> customers) or recreate the volume.
--
-- This file is the "day 1 snapshot" of the schema, not its current state.
-- Columns added later (natural keys: sku, tax_id, order_number, line_number)
-- live in sql/04_natural_keys.sql, applied on top of this one. That is on
-- purpose: a DDL already applied in production is not rewritten, it evolves
-- through a new migration script (see the header of 04_natural_keys.sql).
-- =============================================================================

-- Uncomment to rebuild the database from scratch (careful: deletes everything)
-- DROP TABLE IF EXISTS order_items CASCADE;
-- DROP TABLE IF EXISTS orders CASCADE;
-- DROP TABLE IF EXISTS products CASCADE;
-- DROP TABLE IF EXISTS customers CASCADE;

CREATE TABLE customers (
    id           SERIAL PRIMARY KEY,
    name         VARCHAR(150) NOT NULL,
    email        VARCHAR(150) NOT NULL UNIQUE,
    city         VARCHAR(100),
    state        CHAR(2),
    signup_date  DATE NOT NULL DEFAULT CURRENT_DATE
);

CREATE TABLE products (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(150) NOT NULL,
    category    VARCHAR(80) NOT NULL,
    unit_price  NUMERIC(10, 2) NOT NULL CHECK (unit_price > 0),
    active      BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE orders (
    id           SERIAL PRIMARY KEY,
    customer_id  INTEGER NOT NULL REFERENCES customers(id),
    order_date   TIMESTAMP NOT NULL DEFAULT NOW(),
    status       VARCHAR(20) NOT NULL DEFAULT 'completed'
                 CHECK (status IN ('completed', 'pending', 'cancelled'))
);

-- unit_price here is the price charged ON THE ORDER (a snapshot), separate from
-- products.unit_price, which is the current catalog price. This keeps a future
-- price change from distorting historical revenue.
CREATE TABLE order_items (
    id          SERIAL PRIMARY KEY,
    order_id    INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    product_id  INTEGER NOT NULL REFERENCES products(id),
    quantity    INTEGER NOT NULL CHECK (quantity > 0),
    unit_price  NUMERIC(10, 2) NOT NULL CHECK (unit_price > 0)
);

-- Indexes for the most common access paths: filtering by period, aggregating
-- by customer/product and joining orders with order_items.
CREATE INDEX idx_orders_order_date ON orders (order_date);
CREATE INDEX idx_orders_customer_id ON orders (customer_id);
CREATE INDEX idx_order_items_order_id ON order_items (order_id);
CREATE INDEX idx_order_items_product_id ON order_items (product_id);
