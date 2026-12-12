-- =============================================================================
-- 06_reconciliation.sql
-- Reconciliation function: reads the pending rows of stg_orders and applies
-- the business rules to write customers/products/orders/order_items, one order
-- at a time.
--
-- Idempotent: running the same load twice does not duplicate anything in
-- orders/order_items. The natural keys (order_number / order_id + line_number)
-- guarantee that through INSERT ... ON CONFLICT ... DO UPDATE.
--
-- Each order runs inside its own BEGIN/EXCEPTION block: if anything in it fails
-- (new customer without a name, new product without a price, ...), only that
-- order is rolled back (PL/pgSQL implicit savepoint) and flagged as an error
-- in staging; the other orders of the load keep being processed.
-- =============================================================================

CREATE OR REPLACE FUNCTION fn_reconcile_staging()
RETURNS TABLE (
    inserted INT,
    updated  INT,
    skipped  INT,
    errors   INT
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_inserted        INT := 0;
    v_updated         INT := 0;
    v_skipped         INT := 0;
    v_errors          INT := 0;

    v_order           RECORD;
    v_line            RECORD;
    v_touched_orders  TEXT[] := ARRAY[]::TEXT[];

    v_customer_tax_id CHAR(11);
    v_customer_name   VARCHAR(150);
    v_customer_email  VARCHAR(150);
    v_customer_city   VARCHAR(100);
    v_customer_state  CHAR(2);
    v_order_date      TIMESTAMP;
    v_order_status    VARCHAR(20);

    v_customer_id     INT;
    v_product_id      INT;
    v_order_id        INT;
    v_order_existed   BOOLEAN;
BEGIN
    FOR v_order IN
        SELECT DISTINCT order_number
        FROM stg_orders
        WHERE processing_status = 'pending'
    LOOP
        -- mark the order as "touched" by this run before processing it, so it
        -- is not counted again as skipped further down (an older 'processed'
        -- row of the same order_number must not inflate the skipped counter
        -- when the order was just reprocessed now).
        v_touched_orders := array_append(v_touched_orders, v_order.order_number);

        BEGIN
            -- order header data: taken from the first pending line
            SELECT customer_tax_id, customer_name, customer_email, customer_city,
                   customer_state, order_date, status
            INTO v_customer_tax_id, v_customer_name, v_customer_email, v_customer_city,
                 v_customer_state, v_order_date, v_order_status
            FROM stg_orders
            WHERE order_number = v_order.order_number
              AND processing_status = 'pending'
            ORDER BY line_number
            LIMIT 1;

            -- 1) customer: lookup by tax id (natural key). Created if missing
            -- and there is enough data; without a name, flagged for review.
            SELECT id INTO v_customer_id FROM customers WHERE tax_id = v_customer_tax_id;

            IF v_customer_id IS NULL THEN
                IF v_customer_name IS NULL OR trim(v_customer_name) = '' THEN
                    RAISE EXCEPTION
                        'new customer (tax_id %) without a name, requires manual review',
                        v_customer_tax_id;
                END IF;

                INSERT INTO customers (name, email, city, state, tax_id)
                VALUES (v_customer_name, v_customer_email, v_customer_city, v_customer_state, v_customer_tax_id)
                RETURNING id INTO v_customer_id;
            END IF;

            -- 2) order header: idempotent upsert on the natural key
            -- order_number. v_order_existed only feeds the inserted vs updated
            -- counters; idempotency itself comes from the ON CONFLICT below.
            SELECT EXISTS (
                SELECT 1 FROM orders WHERE order_number = v_order.order_number
            ) INTO v_order_existed;

            INSERT INTO orders (order_number, customer_id, order_date, status)
            VALUES (v_order.order_number, v_customer_id, v_order_date, v_order_status)
            ON CONFLICT (order_number) DO UPDATE
                SET customer_id = EXCLUDED.customer_id,
                    order_date  = EXCLUDED.order_date,
                    status      = EXCLUDED.status
            RETURNING id INTO v_order_id;

            -- 3) order lines: each line resolves its product (same lookup-or-
            -- create logic as the customer) and upserts the item.
            FOR v_line IN
                SELECT *
                FROM stg_orders
                WHERE order_number = v_order.order_number
                  AND processing_status = 'pending'
            LOOP
                SELECT id INTO v_product_id FROM products WHERE sku = v_line.product_sku;

                IF v_product_id IS NULL THEN
                    IF v_line.product_name IS NULL OR v_line.unit_price IS NULL THEN
                        RAISE EXCEPTION
                            'unknown product sku % without enough data to create it',
                            v_line.product_sku;
                    END IF;

                    INSERT INTO products (name, category, unit_price, sku)
                    VALUES (
                        v_line.product_name,
                        COALESCE(v_line.product_category, 'Uncategorized'),
                        v_line.unit_price,
                        v_line.product_sku
                    )
                    RETURNING id INTO v_product_id;
                END IF;

                INSERT INTO order_items (order_id, product_id, quantity, unit_price, line_number)
                VALUES (v_order_id, v_product_id, v_line.quantity, v_line.unit_price, v_line.line_number)
                ON CONFLICT (order_id, line_number) DO UPDATE
                    SET product_id = EXCLUDED.product_id,
                        quantity   = EXCLUDED.quantity,
                        unit_price = EXCLUDED.unit_price;
            END LOOP;

            -- 4) close the order: mark staging as processed and bump the right counter
            UPDATE stg_orders
            SET processing_status = 'processed',
                processed_at = NOW(),
                error_message = NULL
            WHERE order_number = v_order.order_number
              AND processing_status = 'pending';

            IF v_order_existed THEN
                v_updated := v_updated + 1;
            ELSE
                v_inserted := v_inserted + 1;
            END IF;

        EXCEPTION WHEN OTHERS THEN
            -- Rolls back any partial write of this order (new customer/product,
            -- order, items) through the PL/pgSQL implicit savepoint and moves on
            -- to the next order: one bad record must not block the whole load.
            UPDATE stg_orders
            SET processing_status = 'error',
                error_message = SQLERRM,
                processed_at = NOW()
            WHERE order_number = v_order.order_number
              AND processing_status = 'pending';

            v_errors := v_errors + 1;
        END;
    END LOOP;

    -- Orders already processed by a previous call that this run did not touch
    -- (nothing pending for them). That is the case of running the
    -- reconciliation again without reloading staging: nothing changes, and it
    -- shows up here, not as an error. The "<> ALL (touched)" filter excludes
    -- the orders THIS call just reprocessed, so an order is never counted as
    -- skipped and updated at the same time.
    SELECT COUNT(DISTINCT order_number) INTO v_skipped
    FROM stg_orders
    WHERE processing_status = 'processed'
      AND order_number <> ALL (v_touched_orders);

    RETURN QUERY SELECT v_inserted, v_updated, v_skipped, v_errors;
END;
$$;

-- Quick check (run manually after loading staging, see 07_staging_sample.sql):
-- SELECT * FROM fn_reconcile_staging();
