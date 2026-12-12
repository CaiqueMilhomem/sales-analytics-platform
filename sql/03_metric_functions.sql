-- =============================================================================
-- 03_metric_functions.sql
-- Business metric routines. In PostgreSQL a routine that RETURNS a result set
-- is a FUNCTION (RETURNS TABLE + RETURN QUERY), queried with
-- SELECT * FROM name(...). CALL is reserved for PROCEDUREs, which do not return
-- rows this way, so the 4 routines below are functions.
--
-- Business rule shared by all of them: only orders with status = 'completed'
-- count (pending/cancelled orders are not real revenue).
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1) Sales summary for a period
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_sales_summary(
    p_start_date DATE,
    p_end_date   DATE
)
RETURNS TABLE (
    total_orders   BIGINT,
    total_revenue  NUMERIC,
    avg_ticket     NUMERIC,
    total_items    BIGINT
)
LANGUAGE plpgsql
AS $$
BEGIN
    IF p_start_date > p_end_date THEN
        RAISE EXCEPTION 'start_date (%) cannot be after end_date (%)', p_start_date, p_end_date;
    END IF;

    RETURN QUERY
    SELECT
        COUNT(DISTINCT o.id)::BIGINT,
        COALESCE(SUM(oi.quantity * oi.unit_price), 0)::NUMERIC,
        -- ROUND to 2 places: avg_ticket is a money value and the division is
        -- rarely exact (without it the JSON shows values like 778.2881481481481).
        ROUND(COALESCE(SUM(oi.quantity * oi.unit_price) / NULLIF(COUNT(DISTINCT o.id), 0), 0)::NUMERIC, 2),
        COALESCE(SUM(oi.quantity), 0)::BIGINT
    FROM orders o
    JOIN order_items oi ON oi.order_id = o.id
    WHERE o.status = 'completed'
      AND o.order_date::date BETWEEN p_start_date AND p_end_date;
END;
$$;

-- -----------------------------------------------------------------------------
-- 2) Top products by revenue for a period
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_top_products_by_revenue(
    p_start_date DATE,
    p_end_date   DATE,
    p_limit      INT DEFAULT 10
)
RETURNS TABLE (
    product_id     INT,
    product_name   VARCHAR,
    category       VARCHAR,
    quantity_sold  BIGINT,
    revenue        NUMERIC
)
LANGUAGE plpgsql
AS $$
BEGIN
    IF p_start_date > p_end_date THEN
        RAISE EXCEPTION 'start_date (%) cannot be after end_date (%)', p_start_date, p_end_date;
    END IF;

    IF p_limit <= 0 THEN
        RAISE EXCEPTION 'limit must be greater than zero (got: %)', p_limit;
    END IF;

    RETURN QUERY
    SELECT
        p.id,
        p.name,
        p.category,
        SUM(oi.quantity)::BIGINT,
        SUM(oi.quantity * oi.unit_price)::NUMERIC
    FROM order_items oi
    JOIN orders o   ON o.id = oi.order_id
    JOIN products p ON p.id = oi.product_id
    WHERE o.status = 'completed'
      AND o.order_date::date BETWEEN p_start_date AND p_end_date
    GROUP BY p.id, p.name, p.category
    ORDER BY SUM(oi.quantity * oi.unit_price) DESC
    LIMIT p_limit;
END;
$$;

-- -----------------------------------------------------------------------------
-- 3) Revenue and average ticket per customer (p_customer_id NULL = all)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_customer_revenue(
    p_start_date  DATE,
    p_end_date    DATE,
    p_customer_id INT DEFAULT NULL
)
RETURNS TABLE (
    customer_id    INT,
    customer_name  VARCHAR,
    total_orders   BIGINT,
    total_revenue  NUMERIC,
    avg_ticket     NUMERIC
)
LANGUAGE plpgsql
AS $$
BEGIN
    IF p_start_date > p_end_date THEN
        RAISE EXCEPTION 'start_date (%) cannot be after end_date (%)', p_start_date, p_end_date;
    END IF;

    IF p_customer_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM customers c WHERE c.id = p_customer_id) THEN
        RAISE EXCEPTION 'customer_id % not found', p_customer_id;
    END IF;

    RETURN QUERY
    SELECT
        c.id,
        c.name,
        COUNT(DISTINCT o.id)::BIGINT,
        COALESCE(SUM(oi.quantity * oi.unit_price), 0)::NUMERIC,
        ROUND(COALESCE(SUM(oi.quantity * oi.unit_price) / NULLIF(COUNT(DISTINCT o.id), 0), 0)::NUMERIC, 2)
    FROM customers c
    JOIN orders o       ON o.customer_id = c.id
    JOIN order_items oi ON oi.order_id = o.id
    WHERE o.status = 'completed'
      AND o.order_date::date BETWEEN p_start_date AND p_end_date
      AND (p_customer_id IS NULL OR c.id = p_customer_id)
    GROUP BY c.id, c.name
    ORDER BY SUM(oi.quantity * oi.unit_price) DESC;
END;
$$;

-- -----------------------------------------------------------------------------
-- 4) Revenue per category, ranked with a window function
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_category_revenue_ranking(
    p_start_date DATE,
    p_end_date   DATE
)
RETURNS TABLE (
    category       VARCHAR,
    total_revenue  NUMERIC,
    revenue_rank   BIGINT
)
LANGUAGE plpgsql
AS $$
BEGIN
    IF p_start_date > p_end_date THEN
        RAISE EXCEPTION 'start_date (%) cannot be after end_date (%)', p_start_date, p_end_date;
    END IF;

    RETURN QUERY
    SELECT
        cat.category,
        cat.total_revenue,
        RANK() OVER (ORDER BY cat.total_revenue DESC) AS revenue_rank
    FROM (
        SELECT
            p.category,
            SUM(oi.quantity * oi.unit_price)::NUMERIC AS total_revenue
        FROM order_items oi
        JOIN orders o   ON o.id = oi.order_id
        JOIN products p ON p.id = oi.product_id
        WHERE o.status = 'completed'
          AND o.order_date::date BETWEEN p_start_date AND p_end_date
        GROUP BY p.category
    ) cat
    ORDER BY revenue_rank;
END;
$$;

-- -----------------------------------------------------------------------------
-- Quick checks (run manually after creating the functions above)
-- -----------------------------------------------------------------------------
-- SELECT * FROM fn_sales_summary('2025-01-01', '2025-12-31');
-- SELECT * FROM fn_top_products_by_revenue('2025-01-01', '2025-12-31', 5);
-- SELECT * FROM fn_customer_revenue('2025-01-01', '2025-12-31');
-- SELECT * FROM fn_customer_revenue('2025-01-01', '2025-12-31', 1);
-- SELECT * FROM fn_category_revenue_ranking('2025-01-01', '2025-12-31');
-- SELECT * FROM fn_sales_summary('2025-12-31', '2025-01-01'); -- must raise an error
