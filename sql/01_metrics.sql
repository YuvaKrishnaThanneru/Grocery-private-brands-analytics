-- Private brands reporting layer. Daily facts roll up to the weekly business review (weeks end Saturday).

CREATE OR REPLACE VIEW v_daily AS
SELECT date, store_id, region, channel, category, perishable, brand_type, supplier,
       units_received, units_sold, units_shrink,
       units_sold * unit_price                      AS sales,
       units_sold * (unit_price - unit_cost)        AS margin,
       units_shrink * unit_cost                     AS shrink_cost,
       CASE WHEN in_stock THEN 1 ELSE 0 END         AS in_stock_day
FROM daily_item_sales;

CREATE OR REPLACE VIEW v_weekly_category AS
SELECT CAST(date + ((6 - (DAYOFWEEK(date))) % 7) * INTERVAL 1 DAY AS DATE) AS week_end,
       category, perishable,
       SUM(CASE WHEN brand_type = 'Private brand' THEN units_sold END) * 1.0 / SUM(units_sold) AS pb_unit_share,
       SUM(CASE WHEN brand_type = 'Private brand' THEN sales END)                             AS pb_sales,
       SUM(sales)                                                                            AS total_sales,
       SUM(CASE WHEN brand_type = 'Private brand' THEN margin END)
         / NULLIF(SUM(CASE WHEN brand_type = 'Private brand' THEN sales END), 0)            AS pb_margin_rate,
       SUM(CASE WHEN brand_type = 'Private brand' THEN shrink_cost END)
         / NULLIF(SUM(CASE WHEN brand_type = 'Private brand' THEN sales END), 0)            AS pb_shrink_pct_sales,
       AVG(CASE WHEN brand_type = 'Private brand' THEN in_stock_day END)                     AS pb_in_stock
FROM v_daily
GROUP BY ALL;

-- Store-level private-brand shrink by category, to find where ordering runs ahead of sales.
CREATE OR REPLACE VIEW v_store_shrink AS
SELECT store_id, region, category,
       SUM(units_received) * 1.0 / NULLIF(SUM(units_sold), 0) AS receive_to_sell_ratio,
       SUM(shrink_cost) / NULLIF(SUM(sales), 0)               AS shrink_pct_sales,
       SUM(shrink_cost)                                      AS shrink_cost
FROM v_daily
WHERE brand_type = 'Private brand' AND perishable
GROUP BY ALL;

-- Supplier view for private-brand perishables.
CREATE OR REPLACE VIEW v_supplier_shrink AS
SELECT supplier, category,
       SUM(shrink_cost) / NULLIF(SUM(sales), 0) AS shrink_pct_sales,
       SUM(shrink_cost)                       AS shrink_cost
FROM v_daily
WHERE brand_type = 'Private brand' AND perishable
GROUP BY ALL;

-- Daily in-stock by region, channel and category (private brand), for pain-point alerts.
CREATE OR REPLACE VIEW v_daily_in_stock AS
SELECT date, region, channel, category, AVG(in_stock_day) AS in_stock
FROM v_daily WHERE brand_type = 'Private brand'
GROUP BY ALL;
