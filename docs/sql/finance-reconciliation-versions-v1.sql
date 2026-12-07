-- 仅供审阅，适用 MySQL 5.7。执行前核对现有对账汇总表为空，并确认旧索引结构。
-- 检查行数：SELECT COUNT(*) FROM finance_reconciliation_summary;
-- 检查表结构：SHOW CREATE TABLE finance_reconciliation_summary;

CREATE TABLE finance_reconciliation_purchase_batch (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '采购批次主键',
    as_of_date DATE NOT NULL COMMENT '对账查看日期',
    supplier_key VARCHAR(191) NOT NULL COMMENT 'ERP 供应商唯一标识',
    purchase_start_date DATE NOT NULL COMMENT '采购区间开始日期，含当天',
    purchase_end_date DATE NOT NULL COMMENT '采购区间结束日期，含当天',
    purchase_amount DECIMAL(36,12) NOT NULL COMMENT '同批逐票采购金额合计',
    average_rate DECIMAL(24,10) NULL COMMENT '按采购金额加权的出票汇率',
    row_count INT UNSIGNED NOT NULL COMMENT '批次逐票明细条数',
    fetched_at DATETIME(6) NOT NULL COMMENT 'ERP 采购取数时间，北京时间',
    PRIMARY KEY (id),
    UNIQUE KEY uq_fin_purchase_scope (as_of_date, supplier_key, purchase_start_date, purchase_end_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='财务供应对账采购取数批次';

CREATE TABLE finance_reconciliation_purchase_item (
    batch_id BIGINT UNSIGNED NOT NULL COMMENT '关联的采购批次主键',
    row_no INT UNSIGNED NOT NULL COMMENT '采购明细在批次内的行号',
    issue_time DATETIME(6) NOT NULL COMMENT 'ERP 出票时间',
    ota_order_no VARCHAR(255) NULL COMMENT 'OTA 订单号',
    ticket_no VARCHAR(255) NULL COMMENT '机票票号',
    supplier_name VARCHAR(255) NOT NULL COMMENT '取数时的 ERP 供应商名称',
    amount DECIMAL(36,12) NOT NULL COMMENT '该条明细的 ERP 采购金额',
    issue_rate DECIMAL(30,15) NULL COMMENT '该条明细的 ERP 出票汇率',
    card_name VARCHAR(255) NULL COMMENT 'ERP 支付卡名称',
    PRIMARY KEY (batch_id, row_no),
    CONSTRAINT fk_fin_purchase_item_batch FOREIGN KEY (batch_id)
        REFERENCES finance_reconciliation_purchase_batch (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='财务供应对账采购逐票明细';

-- 按索引列识别旧唯一索引，允许同一汇总范围保留多个版本。
SELECT GROUP_CONCAT(CONCAT('DROP INDEX `', REPLACE(index_name, '`', '``'), '`') SEPARATOR ', ')
INTO @fin_obsolete_summary_indexes
FROM (
    SELECT index_name
    FROM information_schema.statistics
    WHERE table_schema=DATABASE() AND table_name='finance_reconciliation_summary'
      AND non_unique=0 AND index_name <> 'PRIMARY'
    GROUP BY index_name
    HAVING GROUP_CONCAT(column_name ORDER BY column_name SEPARATOR ',')
        = 'as_of_date,currency_code,object_key,object_type'
) AS obsolete_indexes;

SET @fin_summary_ddl = CONCAT(
    'ALTER TABLE finance_reconciliation_summary ',
    IF(@fin_obsolete_summary_indexes IS NULL, '', CONCAT(@fin_obsolete_summary_indexes, ', ')),
    'ADD COLUMN current_marker TINYINT UNSIGNED NULL COMMENT ''当前版本为 1，已替代的版本为 NULL'', ',
    'ADD COLUMN aging_versions JSON NOT NULL COMMENT ''汇总所用账龄明细的记录 ID 与版本号列表'', ',
    'ADD COLUMN purchase_batch_id BIGINT UNSIGNED NULL COMMENT ''本版汇总引用的采购批次主键'', ',
    'ADD COLUMN purchase_status ENUM(''NOT_APPLICABLE'',''READY'',''PENDING'') NOT NULL COMMENT ''采购状态：无需计算、已就绪或待取数'', ',
    'ADD COLUMN generated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) COMMENT ''汇总版本生成时间，北京时间'', ',
    'MODIFY COLUMN purchase_amount DECIMAL(36,12) NULL COMMENT ''本版汇总所用的采购总额'', ',
    'ADD UNIQUE KEY uq_fin_summary_current (as_of_date, object_type, object_key, currency_code, current_marker), ',
    'ADD KEY idx_fin_summary_date (current_marker, as_of_date), ',
    'ADD KEY idx_fin_summary_object (object_type, object_key, current_marker, as_of_date), ',
    'ADD KEY idx_fin_summary_pending (current_marker, purchase_status, as_of_date), ',
    'ADD CONSTRAINT fk_fin_summary_purchase FOREIGN KEY (purchase_batch_id) ',
    'REFERENCES finance_reconciliation_purchase_batch (id), ',
    'COMMENT = ''财务供应对账汇总及历史版本'''
);
PREPARE fin_summary_migration FROM @fin_summary_ddl;
EXECUTE fin_summary_migration;
DEALLOCATE PREPARE fin_summary_migration;
