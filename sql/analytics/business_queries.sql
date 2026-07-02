-- Analytics queries against the star schema.
-- Demonstrates CTEs, window functions, cohort analysis, and funnel logic.
-- Written for SQLite (runs against data/warehouse.db); Postgres-compatible
-- notes included where syntax differs.

---------------------------------------------------------------------------
-- 1. Monthly revenue with month-over-month growth (window functions)
---------------------------------------------------------------------------
WITH monthly AS (
    SELECT
        d.year,
        d.month,
        ROUND(SUM(f.line_amount), 2) AS revenue
    FROM fact_orders f
    JOIN dim_date d ON d.date_key = f.date_key
    WHERE f.status = 'completed'
    GROUP BY d.year, d.month
)
SELECT
    year,
    month,
    revenue,
    LAG(revenue) OVER (ORDER BY year, month)                       AS prev_month,
    ROUND(100.0 * (revenue - LAG(revenue) OVER (ORDER BY year, month))
          / LAG(revenue) OVER (ORDER BY year, month), 1)           AS mom_growth_pct
FROM monthly
ORDER BY year, month;

---------------------------------------------------------------------------
-- 2. Top 3 products per category by revenue (ranking window)
---------------------------------------------------------------------------
WITH product_revenue AS (
    SELECT
        p.category,
        p.product_name,
        ROUND(SUM(f.line_amount), 2) AS revenue,
        RANK() OVER (PARTITION BY p.category
                     ORDER BY SUM(f.line_amount) DESC) AS rnk
    FROM fact_orders f
    JOIN dim_product p ON p.product_key = f.product_key
    WHERE f.status = 'completed'
    GROUP BY p.category, p.product_name
)
SELECT category, product_name, revenue
FROM product_revenue
WHERE rnk <= 3
ORDER BY category, revenue DESC;

---------------------------------------------------------------------------
-- 3. Customer signup cohort retention (do cohorts keep buying?)
---------------------------------------------------------------------------
WITH cohorts AS (
    SELECT
        customer_key,
        STRFTIME('%Y-%m', signup_date) AS cohort_month
        -- Postgres: TO_CHAR(signup_date, 'YYYY-MM')
    FROM dim_customer
    WHERE signup_date IS NOT NULL
),
orders_by_month AS (
    SELECT DISTINCT
        f.customer_key,
        STRFTIME('%Y-%m', f.order_ts) AS order_month
    FROM fact_orders f
    WHERE f.status = 'completed'
)
SELECT
    c.cohort_month,
    COUNT(DISTINCT c.customer_key)                       AS cohort_size,
    COUNT(DISTINCT o.customer_key)                       AS ever_purchased,
    ROUND(100.0 * COUNT(DISTINCT o.customer_key)
          / COUNT(DISTINCT c.customer_key), 1)           AS purchase_rate_pct
FROM cohorts c
LEFT JOIN orders_by_month o ON o.customer_key = c.customer_key
GROUP BY c.cohort_month
ORDER BY c.cohort_month;

---------------------------------------------------------------------------
-- 4. Clickstream conversion funnel by device
---------------------------------------------------------------------------
SELECT
    device,
    SUM(CASE WHEN event_type = 'page_view'      THEN 1 ELSE 0 END) AS page_views,
    SUM(CASE WHEN event_type = 'add_to_cart'    THEN 1 ELSE 0 END) AS add_to_carts,
    SUM(CASE WHEN event_type = 'checkout_start' THEN 1 ELSE 0 END) AS checkouts,
    SUM(CASE WHEN event_type = 'purchase'       THEN 1 ELSE 0 END) AS purchases,
    ROUND(100.0 * SUM(CASE WHEN event_type = 'purchase' THEN 1 ELSE 0 END)
          / NULLIF(SUM(CASE WHEN event_type = 'page_view' THEN 1 ELSE 0 END), 0), 2)
        AS view_to_purchase_pct
FROM fact_web_events
GROUP BY device
ORDER BY purchases DESC;

---------------------------------------------------------------------------
-- 5. RFM-style customer value segments (nested CTEs + NTILE)
---------------------------------------------------------------------------
WITH customer_stats AS (
    SELECT
        f.customer_key,
        MAX(f.order_ts)                    AS last_order_ts,
        COUNT(DISTINCT f.order_id)         AS order_count,
        ROUND(SUM(f.line_amount), 2)       AS total_spend
    FROM fact_orders f
    WHERE f.status = 'completed'
    GROUP BY f.customer_key
),
scored AS (
    SELECT *,
        NTILE(4) OVER (ORDER BY total_spend) AS spend_quartile
    FROM customer_stats
)
SELECT
    c.full_name,
    c.country,
    s.order_count,
    s.total_spend,
    CASE s.spend_quartile
        WHEN 4 THEN 'VIP'
        WHEN 3 THEN 'High value'
        WHEN 2 THEN 'Mid value'
        ELSE 'Low value'
    END AS segment
FROM scored s
JOIN dim_customer c ON c.customer_key = s.customer_key
ORDER BY s.total_spend DESC
LIMIT 20;
