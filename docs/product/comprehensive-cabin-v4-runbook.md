# 综合分析 V4 重算、同步与对账

## 1. 调度负责人核对现行任务（只读）

在 216 或所用调度平台打开最近一次成功实例，核对执行命令、项目版本、覆盖日期、输出表和批次。已配置到 216 的环境可运行：

```bash
crontab -l | grep -nE 'bi_business_profit_dimension_day|business_profit_dimension_day'
ps -eo args | grep '[b]i_business_profit_dimension_day_etl.py'
```

以实例日志中的 `HIVE_ETL_DONE target=lywz.ads_business_profit_dimension_day batch_id=...` 或等效的成功回执为准，并与 Hive ADS 的 `etl_run_id` 比对。若使用平台调度，从任务实例读取命令和日志。2026-12-01 的 MySQL 只读核验看到 11 月 30 日 13:30 的加工批次，单凭该时间无法识别调度实例。发布检出中默认入口写综合 ADS，`--with-profit-volume` 写盈冲候选表。

## 2. Hive 负责人重算（先只读，再写入）

确认原任务的完整覆盖起止日、解释器和上游完成时间。以下按仓库默认日期预填 2026-01-01 至 2026-12-02。若线上正式范围不同，以已确认的完整范围替换。ADS 是非分区全表覆盖，单日重算会替换整表。

```bash
cd /home/lywz/data-team-repo
py=/opt/module/miniconda3/envs/python3.11/bin/python
job=etl_scripts/automation/bi_business_profit_dimension_day_etl.py
"$py" -B "$job" --start-date 2026-01-01 --end-date 2026-12-02 --preview
```

备份当前 ADS 和出票同步视图。在写入窗口协调旧任务，避免旧版本重跑覆盖 V4。先确认新列不存在，执行 ETL 仓库 `data_pipelines/src/ddl/ADS/upgrade_business_profit_dimension_v4.sql`。从 `data_pipelines/src/ddl/DWS/business_ticket_product_detail_views.sql` 更新 `lywz.vw_order_issue_ticket_product_year`，其余视图沿用现行定义。先检查结构，成功后执行全量重算。

```bash
"$py" -B "$job" --start-date 2026-01-01 --end-date 2026-12-02 --check-schema &&
"$py" -B "$job" --start-date 2026-01-01 --end-date 2026-12-02
```

记录 `HIVE_ETL_DONE` 的批次、日期数和覆盖行数。每天应有出、退、改、增四条覆盖标记。检查新批次为 `v4`，并核对完整日期和源数量。失败时停止下游发布并保留当前可用 MySQL 快照。

## 3. 同步负责人同步 MySQL（写入）

确认目标库和备份后执行 [MySQL 加列脚本](../sql/comprehensive-passenger-cabin-v4.sql)。在已有同步任务中按字段名加 `passenger_type_desc`、`cabin_class` 两个映射，保留源批次和版本。ADS 从 `lywz.ads_business_profit_dimension_day` 到 `sibebid.bi_business_profit_dimension_day`，按原全量发布机制替换完整结果。V4 行键已变化，同步后应只有新覆盖而无遗留 V3 键。出票宽表从更新后的 `lywz.vw_order_issue_ticket_product_year` 到 `sibebid.bi_order_issue_year`，保留原 MySQL 出票业务日映射。两张表使用同一上游就绪窗口。现行同步平台的任务 ID 和配置需以线上实际实例为准。

## 4. 测试或业务负责人对账（只读）

执行 [组合筛选对账脚本](../sql/comprehensive-passenger-cabin-v4-check.sql)，默认业务日为 2026-12-01，条件为「成人 + 经济舱」。若该日新批次未覆盖，改为已同步且有样本的业务日。先确认 coverage 为 V4 且批次与 Hive 一致，再逐项比较 ADS 与出票明细的行数、已知利润和缺失利润。两边均为零时另选有命中的组合。

对账通过后发布应用。用有权限的普通账号从综合分析使用同一日期和条件下钻，核对两个明细字段、日汇总及行数，清空条件后复验四业务视图。真实同步、页面和权限验收须留下对应回执。
