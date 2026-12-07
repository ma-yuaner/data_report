-- MySQL 5.7. Apply after finance-reconciliation-status-v3.sql, before starting the updated app and worker.
-- Existing batches retain their amounts and remain readable through the legacy summary foreign key.

ALTER TABLE finance_reconciliation_purchase_batch
    MODIFY COLUMN purchase_amount DECIMAL(36,12) NULL COMMENT '旧版批次合计，新版由汇总版本按实际引用计算',
    ADD COLUMN batch_origin VARCHAR(12) CHARACTER SET ascii NOT NULL DEFAULT 'LEGACY'
        COMMENT 'LEGACY=旧版，PREFETCH=凌晨预取，ON_DEMAND=缺失日期补取',
    ADD KEY idx_fin_purchase_origin_date (batch_origin, as_of_date);

CREATE TABLE finance_reconciliation_purchase_reference (
    summary_id BIGINT UNSIGNED NOT NULL COMMENT '引用采购底稿的汇总版本主键',
    batch_id BIGINT UNSIGNED NOT NULL COMMENT '关联的指定出票日采购批次',
    PRIMARY KEY (summary_id, batch_id),
    KEY idx_fin_purchase_ref_batch (batch_id),
    CONSTRAINT fk_fin_purchase_ref_summary FOREIGN KEY (summary_id)
        REFERENCES finance_reconciliation_summary (id),
    CONSTRAINT fk_fin_purchase_ref_batch FOREIGN KEY (batch_id)
        REFERENCES finance_reconciliation_purchase_batch (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='对账汇总版本引用的采购日批次，供回查及清理保护';
