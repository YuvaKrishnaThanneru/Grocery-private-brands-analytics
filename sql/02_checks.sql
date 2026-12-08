-- Rows returned here are data problems.
SELECT 'sold more than received' AS check_name, COUNT(*) FROM daily_item_sales WHERE units_sold > units_received HAVING COUNT(*) > 0;
SELECT 'negative units', COUNT(*) FROM daily_item_sales WHERE units_sold < 0 OR units_received < 0 OR units_shrink < 0 HAVING COUNT(*) > 0;
SELECT 'price below cost', COUNT(*) FROM daily_item_sales WHERE unit_price < unit_cost HAVING COUNT(*) > 0;
SELECT 'duplicate rows', COUNT(*) FROM (SELECT date, store_id, channel, category, brand_type, COUNT(*) c FROM daily_item_sales GROUP BY ALL HAVING c > 1) HAVING COUNT(*) > 0;
