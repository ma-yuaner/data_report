-- MySQL 只读验收。选择已经完成 V4 ADS 同步的同一个业务日。
SET @business_date = '2026-12-01';
SET @etl_run_id = '3ebb6846-b122-4475-b3e4-e723bf0c3a45';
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
  AND metric_version = 'v4' AND etl_run_id = @etl_run_id
  AND passenger_type_desc = @passenger_type AND cabin_class = @cabin_class;
