# 综合分析舱等与乘客类型｜立项与产品规划 v1.3

2026-12-01 · COMP-20261201-01 · 源字段已确认 · 主会话执行

在现有「业务分析 → 综合分析」增加「乘客类型」「舱等」两个主页面筛选项。沿用当前筛选交互，两个条件可单独使用，也可同时使用。下钻和下载沿用原有条件。

现有综合分析出票清洗读取 Hive `lywz.dwd_order_issue_wide_year`，页面汇总读取 MySQL `bi_business_profit_dimension_day`。优先使用现有出票宽表的同口径字段。

| 页面名称 | 现有 Hive 出票宽表字段 | 取数决定 |
| --- | --- | --- |
| 乘客类型 | `age_type_desc` | 直接使用现有宽表描述。 |
| 舱等 | `segment_cabin_grade` | 原记录粒度内转换为单一舱等，用于综合分析 ADS。 |

舱等按英文逗号拆分，去首尾空格并转大写，以完整编码匹配。出现任意 `Y` 整条归经济舱，`Y,Y` 及 `C,Y` 均只计一次。其余单一已识别编码按 `W` 超级经济舱、`C` 商务舱、`F` 头等舱、`P` 豪华头等舱转换。空值、无匹配编码及没有 `Y` 但命中多个舱等的异常记录，建议暂归「未知」并核对实库取值。 [Travelport 舱等编码](https://support.travelport.com/webhelp/formats/Content/Fare/FareDisplay.htm)

沿用现有 Hive 加工和 Hive → MySQL 同步，在清洗层统一生成舱等结果，主页面筛选使用汇总分组值。验收检查 `Y,Y`、`C,Y`、`C,C`、小写与空格、空值与未知编码、两个条件组合和清空，并核对转换前后出票计数及金额。

[ADS 同步步骤](comprehensive-cabin-v4-runbook.md)
