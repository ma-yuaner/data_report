-- 综合分析 V4。确认库、现有字段和备份后执行。字段按名称配置同步。
ALTER TABLE sibebid.bi_business_profit_dimension_day
  ADD COLUMN passenger_type_desc VARCHAR(255) NULL COMMENT '出票乘客类型，取出票宽表年龄类型描述',
  ADD COLUMN cabin_class VARCHAR(32) NULL COMMENT '出票舱等中文分类，含Y归经济舱';
ALTER TABLE sibebid.bi_order_issue_year
  ADD COLUMN passenger_type_desc VARCHAR(255) NULL COMMENT '出票乘客类型，与综合分析汇总同源',
  ADD COLUMN cabin_class VARCHAR(32) NULL COMMENT '出票舱等中文分类，与综合分析汇总同规则';
