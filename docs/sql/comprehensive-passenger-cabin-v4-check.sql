-- MySQL 只读验收。选择已经完成 V4 ADS 和出票宽表同步的同一个业务日。
SET @business_date = '2026-12-01';
SET @passenger_type = '成人';
SET @cabin_class = '经济舱';

SELECT metric_version, etl_run_id, source_row_count
FROM sibebid.bi_business_profit_dimension_day
WHERE dt = @business_date AND business_type = 'issue' AND row_type = 'coverage';

SELECT 'ADS' AS dataset,
       COALESCE(SUM(business_count), 0) AS row_count,
       SUM(known_profit_cny) AS known_profit_cny,
       COALESCE(SUM(profit_missing_count), 0) AS profit_missing_count
FROM sibebid.bi_business_profit_dimension_day
WHERE dt = @business_date AND business_type = 'issue' AND row_type = 'data'
  AND metric_version = 'v4'
  AND passenger_type_desc = @passenger_type AND cabin_class = @cabin_class
UNION ALL
SELECT '出票明细', COUNT(*), SUM(CAST(issue_profit AS DECIMAL(28,4))), COUNT(*) - COUNT(issue_profit)
FROM sibebid.bi_order_issue_year
WHERE operator_date >= @business_date AND operator_date < DATE_ADD(@business_date, INTERVAL 1 DAY)
  AND order_status = 'TICKETED' AND issue_status = 'I_UPDATED'
  AND refund_flag <> 3 AND refund_issue_flag = '否'
  AND passenger_type_desc = @passenger_type AND cabin_class = @cabin_class;
