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

备份当前 ADS。在写入窗口协调旧任务，避免旧版本重跑覆盖 V4。先确认新列不存在，执行 ETL 仓库 `data_pipelines/src/ddl/ADS/upgrade_business_profit_dimension_v4.sql`。先检查结构，成功后执行全量重算。

```bash
"$py" -B "$job" --start-date 2026-01-01 --end-date 2026-12-02 --check-schema &&
"$py" -B "$job" --start-date 2026-01-01 --end-date 2026-12-02
```

记录 `HIVE_ETL_DONE` 的批次、日期数和覆盖行数。每天应有出、退、改、增四条覆盖标记。检查新批次为 `v4`，并核对完整日期和源数量。失败时停止下游发布并保留当前可用 MySQL 快照。

## 3. 同步负责人同步 MySQL（写入）

Hive 已完成批次 `3ebb6846-b122-4475-b3e4-e723bf0c3a45`，从 2026-01-01 至 2026-12-02 共 658,374 行，覆盖标记 1,344 行。

执行 [MySQL 加列脚本](../sql/comprehensive-passenger-cabin-v4.sql)，在原同步任务补两个同名字段的映射。源表 `lywz.ads_business_profit_dimension_day`，目标 `sibebid.bi_business_profit_dimension_day`，按现行全量替换方式同步上述 V4 批次，保留数据和覆盖标记。本次只涉及综合分析 ADS。

## 4. 验证主页面（只读）

运行 [组合筛选核对脚本](../sql/comprehensive-passenger-cabin-v4-check.sql)，先确认 2026-12-01 的覆盖行和批次，再核对「成人 + 经济舱」的 ADS 票数与已知利润。部署后用同日同条件核对主页面，打开原下钻时按原有条件查询。
