-- PV-20261125. 候选索引。先 SHOW INDEX，确认没有同前缀索引后，由 DBA 单独执行。
SHOW INDEX FROM sibebid.bi_issue_profit_volume_sync;

CREATE INDEX idx_pv_row_type_business_date
ON sibebid.bi_issue_profit_volume_sync (row_type, business_date);

-- 复查索引路径。批次号随目标快照自动读取。
EXPLAIN
SELECT business_date, issue_id, order_reference, ticket_no_raw, issue_profit_raw
FROM sibebid.bi_issue_profit_volume_sync
WHERE row_type = 'data'
  AND business_date = '2026-11-29'
  AND source_ads_run_id = (
    SELECT MAX(source_ads_run_id)
    FROM sibebid.bi_issue_profit_volume_sync
    WHERE row_type = 'coverage' AND business_date = '2026-11-29'
  )
ORDER BY business_date, BINARY issue_id
LIMIT 100001;
