"""Query MySQL business wide-table rows for comprehensive-analysis drill-down."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from .comprehensive_analysis import BUSINESSES, DIMENSIONS, TEAM_FIVE_FILTER, TEAM_FIVE_OPERATORS
from ..shared.periods import parse_analysis_period
from .data_source import DataSource


@dataclass(frozen=True)
class DetailColumn:
    key: str
    title: str
    expression: str
    value_type: str = "text"
    width: int = 140


@dataclass(frozen=True)
class DetailSpec:
    table: str
    time_field: str
    order_field: str
    platform_filters: tuple[tuple[str, int], ...]
    site_filters: tuple[tuple[str, int], ...]
    airline_field: str
    policy_field: str
    product_field: str
    columns: tuple[DetailColumn, ...]
    base_condition: str | None = None


def column(
    key: str,
    title: str,
    field_or_expression: str,
    value_type: str = "text",
    width: int = 140,
    *,
    raw: bool = False,
) -> DetailColumn:
    expression = field_or_expression if raw else f"src.{field_or_expression}"
    return DetailColumn(key, title, expression, value_type, width)


ISSUE_SEGMENT_PROFIT = (
    "CASE WHEN src.segment_num IS NULL OR src.segment_num=0 "
    "THEN NULL ELSE src.issue_profit/src.segment_num END"
)


ANCILLARY_GROUPS = {
    "seat": ("精准选座", "偏好选座", "选座"),
    "checkin": ("值机",),
    "baggage": ("托运行李", "手提行李", "行李"),
    "meal": ("餐食",),
}


DETAIL_SPECS = {
    "issue": DetailSpec(
        table="bi_order_issue_year",
        time_field="operator_date",
        order_field="order_id",
        platform_filters=(("src.ota_code", 0), ("src.ota_cname", 1)),
        site_filters=(("src.ota_code", 0), ("src.ota_site_code", 1), ("src.ota_site_cname", 2)),
        airline_field="air_line",
        policy_field="policy_operator",
        product_field="product_type",
        columns=(
            column("issueDate", "出票日期", "DATE(src.operator_date)", "date", 115, raw=True),
            column("otaOrderNo", "OTA订单号", "ota_order_no", width=150),
            column("otaName", "OTA平台名称", "ota_cname", width=125),
            column("siteName", "站点名称", "ota_site_cname", width=150),
            column("airline", "航司", "air_line", width=85),
            column("airRoute", "航程", "segment_airport", width=170),
            column("segmentCount", "航段数", "segment_num", "count", 90),
            column("ticketCount", "票数", "iss_num", "count", 85),
            column("estimatedProfit", "预估利润(公式)", "issue_profit", "money", 145),
            column(
                "singleSegmentProfit",
                "单段利润",
                ISSUE_SEGMENT_PROFIT,
                "money",
                125,
                raw=True,
            ),
            column("supplierName", "供应商名称", "supplier_name", width=150),
            column("policyOperator", "政策员", "policy_operator", width=110),
            column("operator", "出票员", "issue_operator", width=110),
            column(
                "lossReason",
                "亏损原因",
                "COALESCE(NULLIF(TRIM(reason_dict.det_cname), ''), "
                "NULLIF(TRIM(source_order.profit_reason_type), ''))",
                width=220,
                raw=True,
            ),
        ),
        base_condition=(
            "src.order_status='TICKETED' AND src.issue_status='I_UPDATED' "
            "AND src.refund_flag<>3 AND src.refund_issue_flag='否'"
        ),
    ),
    "change": DetailSpec(
        table="bi_change_issue_year",
        time_field="change_issue_time",
        order_field="change_issue_id",
        platform_filters=(("src.ota_code", 0), ("src.ota_cname", 1)),
        site_filters=(("src.ota_code", 0), ("src.ota_site_code", 1), ("src.ota_site_cname", 2)),
        airline_field="air_line",
        policy_field="policy_operator",
        product_field="ticket_product_raw",
        columns=(
            column("businessDate", "业务日期", "DATE(src.change_issue_time)", "date", 115, raw=True),
            column("otaOrderNo", "OTA订单号", "ota_order_no", width=150),
            column("changeOrderNo", "改签单号", "ota_change_no", width=150),
            column("issueTicketNo", "出票票号", "old_issue_ticket_no", width=150),
            column("otaName", "OTA平台名称", "ota_cname", width=125),
            column("siteName", "站点名称", "ota_site_cname", width=150),
            column("airline", "航司", "air_line", width=85),
            column("ticketCount", "票数", "1", "count", 85, raw=True),
            column("estimatedProfit", "预估利润(公式)", "change_profit", "money", 145),
            column("supplierName", "供应商名称", "supplier_cname", width=150),
            column("policyOperator", "政策员", "policy_operator", width=110),
            column("operator", "操作员", "change_operator", width=110),
            column("performanceCategory", "业绩分类", "change_category", width=155),
            column("profitRemark", "利润备注", "profit_remark", width=220),
        ),
    ),
    "refund": DetailSpec(
        table="bi_refund_issue_year",
        time_field="apply_datetime",
        order_field="refund_issue_id",
        platform_filters=(("src.ota_code", 0), ("src.ota_cname", 1)),
        site_filters=(("src.ota_code", 0), ("src.ota_site_code", 1), ("src.ota_site_cname", 2)),
        airline_field="marketing_airline_s",
        policy_field="policy_operator",
        product_field="ticket_product_raw",
        columns=(
            column("businessDate", "业务日期", "DATE(src.apply_datetime)", "date", 115, raw=True),
            column("otaOrderNo", "OTA订单号", "ota_order_no", width=150),
            column("issueTicketNo", "出票票号", "refund_ticket_no", width=150),
            column("otaName", "OTA平台名称", "ota_cname", width=125),
            column("siteName", "站点名称", "ota_site_cname", width=150),
            column("airline", "航司", "marketing_airline_s", width=85),
            column("ticketCount", "票数", "1", "count", 85, raw=True),
            column("estimatedProfit", "预估利润(公式)", "refund_profit", "money", 145),
            column("supplierName", "供应商名称", "supplier_cname", width=150),
            column("policyOperator", "政策员", "policy_operator", width=110),
            column("operator", "操作员", "refund_operator", width=110),
            column("performanceCategory", "业绩分类", "business_type_desc", width=155),
            column("profitRemark", "利润备注", "profit_remark", width=220),
        ),
        base_condition=(
            "src.business_type_desc IN ('正常退票（退票）','售后退票作废（退票）') "
            "AND src.supplier_refund_operator IS NOT NULL "
            "AND TRIM(src.supplier_refund_operator)<>''"
        ),
    ),
    "ancillary": DetailSpec(
        table="bi_aux_pur_year",
        time_field="create_time",
        order_field="pur_id",
        platform_filters=(("src.ota_code", 0), ("src.ota_cname", 1)),
        site_filters=(("src.ota_code", 0), ("src.ota_site_code", 1), ("src.ota_site_cname", 2)),
        airline_field="air_line",
        policy_field="policy_operator",
        product_field="ticket_product_raw",
        columns=(
            column("businessDate", "业务日期", "DATE(src.create_time)", "date", 115, raw=True),
            column("entryDate", "进单日期", "create_time", "datetime", 175),
            column("productType", "产品类型", "NULLIF(TRIM(src.product_type_desc), '')", width=120, raw=True),
            column("otaOrderNo", "OTA订单号", "ota_order_no", width=150),
            column("otaName", "OTA平台名称", "ota_cname", width=125),
            column("siteName", "站点名称", "ota_site_cname", width=150),
            column("airline", "航司", "air_line", width=85),
            column("ticketCount", "票数", "1", "count", 85, raw=True),
            column("estimatedProfit", "预估利润(公式)", "profit", "money", 145),
            column("supplierName", "供应商名称", "supplier_cname", width=150),
            column("policyOperator", "政策员", "policy_operator", width=110),
            column("operator", "操作员", "operator_name", width=110),
        ),
        base_condition="src.aux_status='已购买'",
    ),
}

BUSINESS_LABELS = {
    "issue": "出票",
    "refund": "退票",
    "change": "改签",
    "ancillary": "增值",
}


def parse_detail_filters(filters: dict[str, str | None]) -> dict[str, list[str | None]]:
    result: dict[str, list[str | None]] = {}
    groups = filters.get("ancillaryTypes")
    if groups is not None:
        if not isinstance(groups, str) or len(groups) > 60:
            raise ValueError("增值产品类型不合法")
        selected = groups.split(",")
        if any(group not in ANCILLARY_GROUPS for group in selected):
            raise ValueError("增值产品类型不合法")
        result["ancillaryTypes"] = sorted(set(selected))
    for key, fields in DIMENSIONS.items():
        token = filters.get(key)
        if not token:
            continue
        if key == "policy" and token == TEAM_FIVE_FILTER:
            result[key] = list(TEAM_FIVE_OPERATORS)
            continue
        try:
            values = json.loads(token)
            if not isinstance(values, list) or len(values) != len(fields):
                raise ValueError
            if any(
                value is not None
                and (not isinstance(value, str) or len(value) > 1000)
                for value in values
            ):
                raise ValueError
        except (ValueError, TypeError):
            raise ValueError(f"{key}筛选值不合法") from None
        result[key] = values
    return result


def normalized_condition(expression: str, value: str | None) -> tuple[str, list[str]]:
    normalized = f"NULLIF(TRIM({expression}),'')"
    if value is None:
        return f"{normalized} IS NULL", []
    return f"{normalized}=%s", [value]


def build_detail_queries(
    *,
    database: str,
    business: str,
    start_date: str,
    next_date: str,
    filters: dict[str, list[str | None]],
    page: int,
    page_size: int,
    include_totals: bool = False,
    segment_profit_order: str | None = None,
) -> tuple[str, str, list[str], list[Any]]:
    spec = DETAIL_SPECS[business]
    table = f"{database}.{spec.table}"
    conditions = [f"src.{spec.time_field}>=%s", f"src.{spec.time_field}<%s"]
    parameters: list[str] = [start_date, next_date]
    if spec.base_condition:
        conditions.append(spec.base_condition)

    if groups := filters.get("ancillaryTypes"):
        if business != "ancillary":
            raise ValueError("增值产品类型仅适用于增值明细")
        names = [name for group in groups if group for name in ANCILLARY_GROUPS[group]]
        placeholders = ", ".join("%s" for _ in names)
        conditions.append(f"TRIM(src.product_type_desc) IN ({placeholders})")
        parameters.extend(names)

    mappings = {
        "platform": spec.platform_filters,
        "site": spec.site_filters,
        "airline": ((f"src.{spec.airline_field}", 0),),
        # The ADS product token carries its OTA namespace plus the ticket
        # product. MySQL wide tables expose that value under a business-
        # specific source field (issue currently uses product_type).
        "product": (
            ("src.ota_code", 0),
            ("src.ota_cname", 1),
            (f"src.{spec.product_field}", 2),
        ),
        "policy": ((f"src.{spec.policy_field}", 0),),
        "supplier": (("src.supplier_name" if business == "issue" else "src.supplier_cname", 0),),
        "gds": (("src.analysis_gds_code", 0),),
    }
    for key, expressions in mappings.items():
        if key not in filters:
            continue
        if key == "policy" and len(filters[key]) > 1:
            placeholders = ", ".join("%s" for _ in filters[key])
            conditions.append(f"NULLIF(TRIM(src.{spec.policy_field}),'') IN ({placeholders})")
            parameters.extend(filters[key])
            continue
        for expression, value_index in expressions:
            condition, values = normalized_condition(expression, filters[key][value_index])
            conditions.append(condition)
            parameters.extend(values)

    where_clause = "\n  AND ".join(conditions)
    aggregate = "COUNT(1)"
    if business == "ancillary" and include_totals:
        aggregate += ", SUM(src.profit)"
    count_query = f"SELECT {aggregate} FROM {table} src WHERE {where_clause}"
    offset = (page - 1) * page_size
    select_clause = ",\n       ".join(item.expression for item in spec.columns)
    from_clause = f"FROM {table} src\n"
    if business == "issue":
        from_clause += (
            f"LEFT JOIN {database}.bi_order_wide_year source_order ON source_order.id=src.order_id\n"
            " AND source_order.ota_code=src.ota_code AND source_order.ota_order_no=src.ota_order_no\n"
            f"LEFT JOIN {database}.bi_risk_reason_dict reason_dict\n"
            "  ON reason_dict.parent_code='PRODUCT_PROFIT_REASON_TYPE'\n"
            " AND reason_dict.det_code=NULLIF(TRIM(source_order.profit_reason_type), '')\n"
        )
    order_by = f"src.{spec.time_field} DESC, src.{spec.order_field} DESC"
    if segment_profit_order is not None:
        directions = {"asc": "ASC", "desc": "DESC"}
        if business != "issue" or segment_profit_order not in directions:
            raise ValueError("单段利润排序参数不合法")
        direction = directions[segment_profit_order]
        order_by = f"({ISSUE_SEGMENT_PROFIT}) IS NULL, ({ISSUE_SEGMENT_PROFIT}) {direction}, {order_by}"
    data_query = (
        f"SELECT {select_clause}\n"
        f"{from_clause}"
        f"WHERE {where_clause}\n"
        f"ORDER BY {order_by}\n"
        "LIMIT %s OFFSET %s"
    )
    return count_query, data_query, parameters, [*parameters, page_size, offset]


def serialize_value(value: Any, value_type: str) -> str | int | None:
    if value is None:
        return None
    if value_type == "count":
        return int(value)
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (date, datetime)):
        return str(value)
    return str(value)


def missing_product_column(error: Exception, product_field: str) -> bool:
    detail = " ".join(str(item) for item in getattr(error, "args", ())).lower()
    return product_field.lower() in detail and (
        "unknown column" in detail or "不存在" in detail or "1054" in detail
    )


class ComprehensiveDetailService:
    def __init__(self, config: dict[str, Any]):
        self.source = DataSource({**config, "DATA_MODE": "mysql"})

    def details(
        self,
        *,
        start_value: str | None,
        end_value: str | None,
        business: str,
        filters: dict[str, str | None],
        page_value: str | int | None = 1,
        page_size_value: str | int | None = 50,
        segment_profit_order: str | None = None,
    ) -> dict[str, Any]:
        if business not in BUSINESSES:
            raise ValueError("不支持的业务类型")
        first, last = parse_analysis_period(start_value, end_value)
        if (last - first).days > 30:
            raise ValueError("宽表明细单次最多查询31天，请从日汇总进入或缩小日期范围")
        try:
            page = int(page_value or 1)
            page_size = int(page_size_value or 50)
        except (TypeError, ValueError):
            raise ValueError("分页参数不合法") from None
        if page < 1 or page > 10_000 or page_size < 1 or page_size > 100:
            raise ValueError("页码必须大于0，每页最多100条")
        parsed_filters = parse_detail_filters(filters)
        spec = DETAIL_SPECS[business]
        response = {
            "available": False,
            "error": "",
            "source": f"MySQL · {self.source.database}.{spec.table}",
            "business": {"key": business, "label": BUSINESS_LABELS[business]},
            "period": {"startDate": first.isoformat(), "endDate": last.isoformat()},
            "columns": [
                {
                    "key": item.key,
                    "title": item.title,
                    "valueType": item.value_type,
                    "width": item.width,
                }
                for item in spec.columns
            ],
            "page": page,
            "pageSize": page_size,
            "total": 0,
            "rows": [],
        }
        count_query, data_query, count_params, data_params = build_detail_queries(
            database=self.source.database,
            business=business,
            start_date=first.isoformat(),
            next_date=(last + timedelta(days=1)).isoformat(),
            filters=parsed_filters,
            page=page,
            page_size=page_size,
            include_totals=True,
            segment_profit_order=segment_profit_order,
        )
        connection = count_cursor = data_cursor = None
        try:
            connection = self.source.connect()
            count_cursor = connection.cursor()
            count_cursor.execute(count_query, count_params)
            aggregate_row = count_cursor.fetchone()
            total = int(aggregate_row[0] or 0)
            if business == "ancillary":
                response["totals"] = {
                    "ticketCount": total,
                    "estimatedProfit": serialize_value(aggregate_row[1], "money"),
                }
            data_cursor = connection.cursor()
            data_cursor.execute(data_query, data_params)
            raw_rows = data_cursor.fetchall()
            rows = []
            for index, raw_row in enumerate(raw_rows, start=(page - 1) * page_size + 1):
                row = {
                    item.key: serialize_value(value, item.value_type)
                    for item, value in zip(spec.columns, raw_row)
                }
                row["recordKey"] = f"{business}-{page}-{index}"
                rows.append(row)
            response["rows"] = rows
            response["total"] = total
            response["available"] = True
            return response
        except Exception as error:
            logging.getLogger(__name__).exception("MySQL comprehensive detail query failed")
            if "product" in parsed_filters and missing_product_column(
                error, spec.product_field
            ):
                response["error"] = (
                    f"MySQL宽表缺少产品字段{spec.product_field}，"
                    "请检查宽表结构与同步任务后再按产品下钻。"
                )
            else:
                response["error"] = "宽表明细查询失败，请检查MySQL连接、源表字段与当前筛选条件。"
            return response
        finally:
            if count_cursor is not None:
                count_cursor.close()
            if data_cursor is not None:
                data_cursor.close()
            if connection is not None:
                connection.close()
