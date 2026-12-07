-- MySQL 5.7. 在上一版采购及汇总版本表结构上执行。
-- 执行前确认旧粒度汇总表为空。有历史汇总时，需先制定历史版本的保留及重算方案。

ALTER TABLE finance_reconciliation_summary
    ADD COLUMN revision_no INT UNSIGNED NOT NULL DEFAULT 1 COMMENT '同组汇总版本号，从 1 递增',
    ADD COLUMN snapshot_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) COMMENT '应用生成快照的时间，北京时间',
    ADD COLUMN coverage_start_date DATE NULL COMMENT '最新有效账期开始日期，含当天' AFTER aging_balance,
    ADD COLUMN payment_type VARCHAR(30) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin
        NOT NULL DEFAULT '' COMMENT '汇总付款类型，空字符串表示账龄未填写' AFTER currency_code,
    ADD COLUMN company_name VARCHAR(200) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin
        NOT NULL DEFAULT '' COMMENT '汇总签约主体，空字符串表示账龄未填写' AFTER payment_type,
    MODIFY COLUMN purchase_status ENUM('NOT_APPLICABLE','READY','PENDING','UNALLOCATED')
        NOT NULL COMMENT '采购状态：无需计算、已取数、待取数、待归属',
    DROP INDEX uq_fin_summary_current,
    ADD UNIQUE KEY uq_fin_summary_current
        (as_of_date, object_type, object_key, currency_code, payment_type, company_name, current_marker);
