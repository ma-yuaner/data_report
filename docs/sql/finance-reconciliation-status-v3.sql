-- MySQL 5.7。在五维汇总表结构上执行，执行期间暂停旧版写入。
-- 如已有历史版本，先将其原 NULL 状态回填为 0，再执行下方 ALTER。
-- 非空库回填前需先移除原唯一索引并启用新唯一索引，避免多个历史版本的 0 冲突。
-- 本段用于空表，执行前先确认 SELECT COUNT(*) 返回 0。

ALTER TABLE finance_reconciliation_summary
    DROP INDEX uq_fin_summary_current,
    MODIFY COLUMN current_marker TINYINT UNSIGNED NOT NULL DEFAULT 0
        COMMENT '汇总版本状态：1 为当前有效，0 为已替代',
    ADD COLUMN current_unique_marker TINYINT UNSIGNED
        GENERATED ALWAYS AS (CASE WHEN current_marker = 1 THEN 1 ELSE NULL END) VIRTUAL
        COMMENT '唯一索引辅助列，仅当前有效版本参与同组唯一约束',
    ADD UNIQUE KEY uq_fin_summary_current
        (as_of_date, object_type, object_key, currency_code, payment_type, company_name, current_unique_marker);
