-- Zippto Night Owl: cleaning + 12 questions (SQLite dialect)
-- Raw tables loaded as TEXT from CSV: orders_raw, stores, experiment_assignment, cost_rider_by_hour
-- Night = 00:00-03:59 IST. Since launch = ts_ist >= 2026-09-28 00:00 IST.

-- CLEANING VIEW: dedupe by order_id (prefer app/IST copy), normalise city, convert UTC->IST, drop test
CREATE VIEW cleaned AS
WITH ranked AS (
  SELECT *,
    ROW_NUMBER() OVER (PARTITION BY order_id
      ORDER BY CASE WHEN source_system='app' THEN 0 ELSE 1 END) AS rn
  FROM orders_raw
)
SELECT
  order_id, customer_id, store_id, rider_id,
  CASE LOWER(TRIM(city))
    WHEN 'bengaluru' THEN 'Bengaluru' WHEN 'bangalore' THEN 'Bengaluru' WHEN 'blr' THEN 'Bengaluru'
    WHEN 'mumbai' THEN 'Mumbai' WHEN 'bombay' THEN 'Mumbai'
    WHEN 'gurugram' THEN 'Gurugram' WHEN 'gurgaon' THEN 'Gurugram'
    WHEN 'hyderabad' THEN 'Hyderabad' WHEN 'hyd' THEN 'Hyderabad'
  END AS city,
  CASE WHEN created_at LIKE '%Z'
       THEN datetime(REPLACE(REPLACE(created_at,'T',' '),'Z',''), '+5 hours', '+30 minutes')
       ELSE created_at END AS ts_ist,
  source_system, status,
  CAST(gmv AS REAL) AS gmv, CAST(discount AS REAL) AS discount,
  CAST(delivery_fee AS REAL) AS delivery_fee, promo_code,
  CAST(promised_minutes AS REAL) AS promised_minutes,
  CAST(delivered_minutes AS REAL) AS delivered_minutes
FROM ranked
WHERE rn = 1 AND is_test = 'False';

CREATE VIEW delivered AS SELECT *,
  CASE WHEN CAST(strftime('%H', ts_ist) AS INTEGER) BETWEEN 0 AND 3 THEN 1 ELSE 0 END AS is_night,
  CASE WHEN ts_ist >= '2026-09-28 00:00:00' THEN 1 ELSE 0 END AS since_launch,
  CAST(strftime('%H', ts_ist) AS INTEGER) AS hour_ist
FROM cleaned WHERE status = 'DELIVERED';

-- Refunds attributed to the ORIGINAL order (refund row is +6h, id = original || '-R')
CREATE VIEW refunds_linked AS
SELECT r.order_id AS refund_id, r.gmv AS refund_gmv, d.*
FROM cleaned r JOIN delivered d ON d.order_id = REPLACE(r.order_id, '-R', '')
WHERE r.status = 'REFUNDED';

-- Q1 delivered orders after cleaning, all 16 weeks
SELECT COUNT(*) AS q1_delivered_orders FROM delivered;

-- Q2 net GMV by city since launch (GMV of orders since launch + linked refunds, refunds are negative)
SELECT d.city, ROUND(SUM(d.gmv) + COALESCE(SUM(r.refund_gmv),0), 2) AS net_gmv
FROM delivered d
LEFT JOIN (SELECT order_id, SUM(refund_gmv) AS refund_gmv FROM refunds_linked GROUP BY order_id) r
  ON r.order_id = d.order_id
WHERE d.since_launch = 1
GROUP BY d.city ORDER BY net_gmv DESC;

-- Q3 share night since launch
SELECT ROUND(100.0 * AVG(is_night), 4) AS q3_night_share_pct
FROM delivered WHERE since_launch = 1;

-- Q4 AOV night vs day since launch
SELECT is_night, COUNT(*) AS orders, ROUND(AVG(gmv),2) AS aov
FROM delivered WHERE since_launch = 1 GROUP BY is_night;

-- Q5 on-time % night vs day since launch
SELECT is_night, ROUND(100.0 * AVG(delivered_minutes <= promised_minutes),4) AS on_time_pct
FROM delivered WHERE since_launch = 1 GROUP BY is_night;

-- Q6 contribution margin per order night vs day since launch
-- net revenue = 0.22*(gmv-discount)+delivery_fee; minus rider (by IST hour), packaging 7,
-- minus night store cost: 2300 * night-enabled stores * nights since launch (incl. zero-order store-nights)
WITH params AS (
  SELECT (SELECT COUNT(*) FROM stores WHERE night_enabled='True') AS night_stores,
         CAST(julianday(MAX(date(ts_ist))) - julianday('2026-09-28') + 1 AS INTEGER) AS nights
  FROM delivered WHERE since_launch=1
)
SELECT d.is_night, COUNT(*) AS orders,
  ROUND((SUM(0.22*(d.gmv-d.discount)+d.delivery_fee - c.rider_cost_per_order - 7)
         - CASE WHEN d.is_night=1 THEN 2300.0*(SELECT night_stores FROM params)*(SELECT nights FROM params) ELSE 0 END)
        / COUNT(*), 2) AS margin_per_order
FROM delivered d JOIN cost_rider_by_hour c ON c.hour = d.hour_ist
WHERE d.since_launch=1 GROUP BY d.is_night;

-- Q7 city with most negative margin per night order (4 night stores per city x nights)
WITH params AS (
  SELECT CAST(julianday(MAX(date(ts_ist))) - julianday('2026-09-28') + 1 AS INTEGER) AS nights
  FROM delivered WHERE since_launch=1
)
SELECT d.city, COUNT(*) AS night_orders,
  ROUND((SUM(0.22*(d.gmv-d.discount)+d.delivery_fee - c.rider_cost_per_order - 7)
         - 2300.0*4*(SELECT nights FROM params)) / COUNT(*), 2) AS margin_per_night_order
FROM delivered d JOIN cost_rider_by_hour c ON c.hour = d.hour_ist
WHERE d.since_launch=1 AND d.is_night=1
GROUP BY d.city ORDER BY margin_per_night_order ASC;

-- Q8 night repeat rate since launch
WITH per_customer AS (
  SELECT customer_id, COUNT(*) AS n FROM delivered
  WHERE since_launch=1 AND is_night=1 GROUP BY customer_id
)
SELECT COUNT(*) AS night_customers,
       SUM(n>=2) AS repeat_customers,
       ROUND(100.0*AVG(n>=2),4) AS repeat_pct
FROM per_customer;

-- Q9 refund rate (refunded GMV as % of GMV) night vs day, refunds linked to original order
SELECT d.is_night,
  ROUND(-100.0 * COALESCE(SUM(r.refund_gmv),0) / SUM(d.gmv), 4) AS refund_rate_pct
FROM delivered d
LEFT JOIN (SELECT order_id, SUM(refund_gmv) AS refund_gmv FROM refunds_linked GROUP BY order_id) r
  ON r.order_id = d.order_id
WHERE d.since_launch=1 GROUP BY d.is_night;

-- Q10 duplicate order rows removed (raw rows - unique order_id)
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS q10_duplicate_rows FROM orders_raw;

-- Q11 raw rows with UTC timestamps
SELECT COUNT(*) AS q11_utc_rows FROM orders_raw WHERE created_at LIKE '%Z';

-- Q12 experiment: night orders per assigned user since launch, by group, and lift
WITH per_user AS (
  SELECT e.customer_id, e.experiment_group, COUNT(d.order_id) AS night_orders
  FROM experiment_assignment e
  LEFT JOIN delivered d
    ON d.customer_id = e.customer_id AND d.since_launch=1 AND d.is_night=1
  GROUP BY e.customer_id, e.experiment_group
)
SELECT experiment_group, COUNT(*) AS assigned_users, SUM(night_orders) AS night_orders,
       ROUND(AVG(night_orders),6) AS night_orders_per_user
FROM per_user GROUP BY experiment_group;
-- lift % = 100*(free_delivery_per_user/control_per_user - 1)
