"""Workbooks for selected database reconciliation records."""

import json
from decimal import Decimal, InvalidOperation

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell

from .finance_aging import FinanceAging


SUMMARY_KIND = "finance_reconciliation_summary"
AGING_KIND = "finance_reconciliation_aging"
PURCHASE_SCHEMA = (
    ('date', '查看日期'), ('supplier', '供应商'), ('currency', '汇总币种'),
    ('issueTime', '出票时间'), ('order', 'OTA订单号'), ('ticket', '票号'),
    ('amount', '采购总额'), ('rate', '出票汇率'), ('card', '支付卡名称'),
)
SCHEMAS = {
    SUMMARY_KIND: (
        ("name", "对账对象"), ("type", "对象类型"), ("currency", "币种"),
        ("latestPeriodRange", "最新账期"), ("paymentType", "付款类型"), ("entity", "签约主体"), ("date", "查看日期"),
        ("balance", "余额"), ("purchaseStatusLabel", "采购状态"), ("purchaseTotal", "采购总价"), ("estimatedOriginal", "预估金额-原币"),
        ("purchaseRate", "预估平均汇率"), ("estimatedCny", "预估金额-CNY"),
    ),
    AGING_KIND: (
        ("paymentType", "付款类型"), ("entity", "签约主体"), ("name", "对账对象"), ("type", "对象类型"),
        ("currency", "币种"), ("kind", "结算类型"), ("settlementDate", "收/付款日期"),
        ("enteredDate", "录入日期"), ("periodStart", "账单开始日期"), ("periodEnd", "账单结束日期"),
        ("amount", "原币金额"), ("note", "账期备注"), ("deposit", "押金"), ("latestPeriod", "最新账期"),
        ("rate", "出具账单汇率"), ("issuedCny", "出具账单人民币金额"), ("cashCurrency", "实际结算币种"),
        ("cashAmount", "实际结算金额"), ("feeCurrency", "手续费币种"), ("feeAmount", "手续费金额"),
        ("account", "结算账户"), ("transferNote", "财务资金管理收付款备注"),
    ),
}
NUMERIC_FIELDS = {
    "balance", "purchaseTotal", "estimatedOriginal", "purchaseRate", "estimatedCny", "amount",
    "rate", "issuedCny", "cashAmount", "feeAmount",
}


def normalize_rows(kind, rows):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 5000:
        raise ValueError("请选择 1 至 5000 条财务对账记录")
    result = []
    for row in rows:
        if not isinstance(row, dict) or not all(isinstance(row.get(key), str) and row[key].strip()
                                                for key in ("name", "type", "currency")):
            raise ValueError("财务对账导出记录缺少对象、类型或币种")
        cells = {}
        for key, _ in SCHEMAS[kind]:
            value = row.get(key)
            if value is not None and (not isinstance(value, str) or len(value) > 4000
                                      or any(ord(ch) < 32 and ch not in "\t\n\r" for ch in value)):
                raise ValueError("财务对账导出字段格式无效或超出长度限制")
            cells[key] = value
        result.append(cells)
    if len(json.dumps(result, ensure_ascii=False).encode("utf-8")) > 2_000_000:
        raise ValueError("财务对账导出数据过大，请分批导出")
    return result


def summary_details(config, groups, check_cancel):
    ledger = FinanceAging(config)
    aging, purchases = [], []
    for group in groups:
        check_cancel()
        if not group.get('id'):
            raise ValueError('该导出任务缺少汇总版本，请重新提交。')
        details = ledger.summary_details(group['id'])
        aging.extend(dict(row, name=row['objectName'], type=row['objectType'], date=group['date'],
                          deposit='是' if row['deposit'] else '否', latestPeriod='是' if row['latestPeriod'] else '否')
                     for row in details['records'])
        purchases.extend(dict(date=group['date'], supplier=row['supplier'], currency=group['currency'],
                              issueTime=row['issueTime'], order=row['otaOrderNo'], ticket=row['ticketNo'],
                              amount=row['amount'], rate=row['rate'], card=row['cardName'])
                         for row in details['purchases']['rows'])
        if len(aging) > 100000 or len(purchases) > 100000:
            raise ValueError('对账明细超过导出上限，请缩小范围。')
    return aging, purchases


def write_workbook(kind, rows, path, title, check_cancel, *, details=None):
    workbook = Workbook(write_only=True)
    sheets = [(title, SCHEMAS[kind], rows)]
    if details is not None:
        aging, purchases = details
        sheets.extend([('机票账龄明细', (('date', '查看日期'), *SCHEMAS[AGING_KIND]), aging),
                       ('系统采购明细', PURCHASE_SCHEMA, purchases)])
    try:
        for name, schema, values in sheets:
            check_cancel()
            sheet = workbook.create_sheet(name)
            sheet.append([label for _, label in schema])
            for index, row in enumerate(values):
                if index % 100 == 0:
                    check_cancel()
                cells = []
                for key, _ in schema:
                    value = row.get(key)
                    if value and key in NUMERIC_FIELDS:
                        try:
                            number = Decimal(str(value))
                            if number.is_finite() and abs(number) <= Decimal("1e20"):
                                cells.append(number)
                                continue
                        except InvalidOperation:
                            pass
                    cell = WriteOnlyCell(sheet, value=value)
                    if isinstance(value, str):
                        cell.data_type = "s"
                    cells.append(cell)
                sheet.append(cells)
        workbook.save(path)
    finally:
        for sheet in workbook.worksheets:
            if not sheet.closed:
                sheet.close()
        workbook.close()
