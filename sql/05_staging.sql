-- =============================================================================
-- 05_staging.sql
-- Staging (landing) table: receives the raw rows of an external load, one row
-- per order line, with no business rule applied. On purpose there is no
-- FOREIGN KEY to customers/products/orders here. Deciding what to do with each
-- row (create a new customer/product, update an existing order, or flag an
-- error) is the job of the reconciliation function (06_reconciliation.sql),
-- not of this table.
-- =============================================================================

CREATE TABLE stg_orders (
    id                 BIGSERIAL PRIMARY KEY,

    -- order/line identification at the source (natural keys)
    order_number       VARCHAR(20)    NOT NULL,
    line_number        INT            NOT NULL,

    -- order header data, repeated on every line of the same order, as it
    -- usually comes in a "flattened" extract/CSV from an external system
    -- (one row per item, no separate tables)
    order_date         TIMESTAMP      NOT NULL,
    status             VARCHAR(20)    NOT NULL,

    -- customer data as received from the source: may be incomplete; only the
    -- tax id (the lookup key) is required here
    customer_tax_id    CHAR(11)       NOT NULL,
    customer_name      VARCHAR(150),
    customer_email     VARCHAR(150),
    customer_city      VARCHAR(100),
    customer_state     CHAR(2),

    -- product data as received from the source: same idea, only the SKU is required
    product_sku        VARCHAR(30)    NOT NULL,
    product_name       VARCHAR(150),
    product_category   VARCHAR(80),

    quantity           INTEGER        NOT NULL,
    unit_price         NUMERIC(10, 2) NOT NULL,

    -- ingestion process control (technical metadata, not business data)
    loaded_at          TIMESTAMP      NOT NULL DEFAULT NOW(),
    processed_at       TIMESTAMP,
    processing_status  VARCHAR(20)    NOT NULL DEFAULT 'pending'
                       CHECK (processing_status IN ('pending', 'processed', 'error')),
    error_message      TEXT
);

CREATE INDEX idx_stg_orders_order_status ON stg_orders (order_number, processing_status);
