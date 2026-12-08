"""Finance ledger, saved reconciliation summaries and ERP references."""

from datetime import date
from decimal import Decimal

import pymysql
from flask import current_app, g, jsonify, request

from ..services.finance_aging import AgingConflict, FinanceAging, OBJECT_TYPES, ledger_groups, parse_date, public_record, text_value
from ..services.finance_bill_rate import bill_rate
from ..services.finance_purchases import erp_query as query_erp, purchase_details
from ..shared.permissions import permission_codes
from ..time_utils import business_now
from .common import json_body, ok


def can_read_reconciliation():
    user = getattr(g, 'current_user', None) or {}
    return user.get('is_admin') or 'finance.reconciliation' in (user.get('menu_codes') or ())


def can_edit_reconciliation():
    user = getattr(g, 'current_user', None) or {}
    return can_read_reconciliation() and (user.get('is_admin') or 'finance.reconciliation.edit' in permission_codes(user))


def ledger_error(error):
    if isinstance(error, AgingConflict):
        status, message = 409, str(error)
    elif isinstance(error, ValueError):
        status, message = 400, str(error)
    else:
        current_app.logger.exception('Finance ledger database operation failed')
        status, message = 503, '财务对账数据库暂不可用。'
    return jsonify(success=False, message=message, data=None), status


def erp_query(sql, params):
    return query_erp(current_app.config, sql, params)


def register_routes(api):
    @api.get('/v1/finance/reconciliation/bill-rate')
    def reconciliation_bill_rate():
        if not can_edit_reconciliation():
            return jsonify(success=False, message='当前账号没有录入和修改账龄的权限。', data=None), 403
        try:
            payment_type = request.args.get('paymentType')
            object_type = OBJECT_TYPES.get(request.args.get('objectType'))
            key = text_value(request.args.get('objectKey'), 191)
            day = parse_date(request.args.get('date'), '业务日期', required=True)
            if payment_type not in {'信用还款', '预充值', '期结付款'} or not object_type or not key:
                raise ValueError('请提供付款类型、对账对象和业务日期。')
            return ok(bill_rate(current_app.config, payment_type, object_type, key, day))
        except (pymysql.MySQLError, RuntimeError, ValueError) as error:
            return ledger_error(error)

    @api.get('/v1/finance/reconciliation/records')
    def reconciliation_records():
        if not can_read_reconciliation():
            return jsonify(success=False, message='当前账号没有财务供应对账权限。', data=None), 403
        try:
            day = parse_date(request.args.get('asOf'), '查看日期') or business_now().date()
            rows = FinanceAging(current_app.config).records(day)
            return ok({'records': [public_record(row) for row in rows], 'groups': ledger_groups(rows, day)})
        except (pymysql.MySQLError, RuntimeError, ValueError) as error:
            return ledger_error(error)

    @api.get('/v1/finance/reconciliation/records/<int:record_id>/history')
    def reconciliation_record_history(record_id):
        if not can_read_reconciliation():
            return jsonify(success=False, message='当前账号没有财务供应对账权限。', data=None), 403
        try:
            return ok(FinanceAging(current_app.config).record_history(record_id))
        except (pymysql.MySQLError, RuntimeError, ValueError) as error:
            return ledger_error(error)

    @api.get('/v1/finance/reconciliation/records/voided')
    def reconciliation_voided_records():
        if not can_read_reconciliation():
            return jsonify(success=False, message='当前账号没有财务供应对账权限。', data=None), 403
        try:
            rows = FinanceAging(current_app.config).records(business_now().date(), voided=True)
            return ok([public_record(row) for row in rows])
        except (pymysql.MySQLError, RuntimeError, ValueError) as error:
            return ledger_error(error)

    @api.get('/v1/finance/reconciliation/summaries')
    def reconciliation_summaries():
        if not can_read_reconciliation():
            return jsonify(success=False, message='当前账号没有财务供应对账权限。', data=None), 403
        try:
            today = business_now().date()
            first = parse_date(request.args.get('start'), '开始日期') or today
            last = parse_date(request.args.get('end'), '结束日期') or today
            return ok(FinanceAging(current_app.config).summaries(first, last, include_live_today=True))
        except (pymysql.MySQLError, RuntimeError, ValueError) as error:
            return ledger_error(error)

    @api.get('/v1/finance/reconciliation/summaries/<int:summary_id>/details')
    def reconciliation_summary_details(summary_id):
        if not can_read_reconciliation():
            return jsonify(success=False, message='当前账号没有财务供应对账权限。', data=None), 403
        try:
            return ok(FinanceAging(current_app.config).summary_details(summary_id))
        except (pymysql.MySQLError, RuntimeError, ValueError) as error:
            return ledger_error(error)

    @api.post('/v1/finance/reconciliation/summaries/generate')
    def reconciliation_generate():
        if not can_edit_reconciliation():
            return jsonify(success=False, message='当前账号没有生成财务对账汇总的权限。', data=None), 403
        try:
            return ok(FinanceAging(current_app.config).generate_today())
        except (pymysql.MySQLError, RuntimeError, ValueError) as error:
            return ledger_error(error)

    @api.post('/v1/finance/reconciliation/records')
    @api.patch('/v1/finance/reconciliation/records/<int:record_id>')
    @api.delete('/v1/finance/reconciliation/records/<int:record_id>')
    def reconciliation_save(record_id=None):
        if not can_edit_reconciliation():
            return jsonify(success=False, message='当前账号没有录入和修改账龄的权限。', data=None), 403
        try:
            return ok(FinanceAging(current_app.config).save(
                json_body(), int(g.current_user['id']), record_id, void=request.method == 'DELETE',
                actor_name=g.current_user.get('display_name') or g.current_user.get('username'),
                rate_resolver=lambda *args: bill_rate(current_app.config, *args),
            ))
        except (pymysql.MySQLError, RuntimeError, ValueError) as error:
            return ledger_error(error)

    @api.get('/v1/finance/reconciliation/purchases')
    def reconciliation_purchases():
        if not can_read_reconciliation():
            return jsonify(success=False, message='当前账号没有财务供应对账权限。', data=None), 403
        supplier = request.args.get('supplier', '').strip()
        try:
            start = date.fromisoformat(request.args.get('start', ''))
            end = date.fromisoformat(request.args.get('end', ''))
        except ValueError:
            return jsonify(success=False, message='请填写有效的采购日期范围。', data=None), 400
        if not supplier or not 0 <= (end - start).days <= 31:
            return jsonify(success=False, message='请选择供应商及最长 31 天的采购日期范围。', data=None), 400

        try:
            rows = purchase_details(supplier, start, end, query=erp_query)
        except (pymysql.MySQLError, OSError, ValueError):
            return jsonify(success=False, message='ERP 系统采购暂不可用。', data=None), 503
        if len(rows) > 10000:
            return jsonify(success=False, message='明细超过 10000 条，请缩短采购范围。', data=None), 422

        total = sum((Decimal(str(row[4])) for row in rows if row[4] is not None), Decimal(0))
        incomplete = any(row[4] is None or (row[4] != 0 and row[5] is None) for row in rows)
        weighted = sum((Decimal(str(row[4])) * Decimal(str(row[5])) for row in rows if row[4] is not None and row[5] is not None), Decimal(0))
        return ok({
            'totalAmount': None if any(row[4] is None for row in rows) else str(total),
            'averageRate': str(weighted / total) if total and not incomplete else None,
            'rows': [dict(issueTime=str(time), otaOrderNo=order, ticketNo=ticket, supplier=name,
                          amount=None if amount is None else str(amount), rate=None if rate is None else str(rate), cardName=card)
                     for time, order, ticket, name, amount, rate, card in rows],
        })

    @api.get('/v1/finance/reconciliation/currencies')
    def reconciliation_currencies():
        if not can_read_reconciliation():
            return jsonify(success=False, message='当前账号没有财务供应对账权限。', data=None), 403
        try:
            rows = erp_query("""
                SELECT DISTINCT exchange_currency FROM sibe_exchange_rate
                WHERE exchange_currency IS NOT NULL AND exchange_currency <> ''
            """, ())
            return ok(sorted({row[0].strip() for row in rows if row[0].strip()}))
        except (pymysql.MySQLError, OSError, ValueError):
            return jsonify(success=False, message='ERP 币种名单暂不可用。', data=None), 503

    @api.get('/v1/finance/reconciliation/objects')
    def reconciliation_objects():
        if not can_read_reconciliation():
            return jsonify(success=False, message='当前账号没有财务供应对账权限。', data=None), 403

        kind = request.args.get('type')
        if kind == '供应商':
            sql = """
                SELECT ss.supplier_code, TRIM(ss.supplier_cname), bc.company_cname, ss.settlement_currency
                FROM sibe_supplier ss
                LEFT JOIN base_company bc ON bc.company_code = ss.inner_company AND bc.status = 1
                WHERE ss.status = 1 AND TRIM(ss.supplier_cname) <> ''
                ORDER BY 2, 1
            """
        elif kind in ('信用卡', '虚拟卡', '支付宝'):
            sql = """
                SELECT sc.id, TRIM(sc.card_cname), bc.company_cname, sc.card_currency
                FROM sibe_card sc
                LEFT JOIN base_company bc ON bc.company_code = sc.company_code AND bc.status = 1
                WHERE sc.status = 1 AND TRIM(sc.card_cname) <> ''
                ORDER BY 2, 1
            """
        else:
            return jsonify(success=False, message='无效的对账对象类型。', data=None), 400

        try:
            return ok([{'id': str(object_id), 'name': name, 'company': company, 'currency': currency}
                       for object_id, name, company, currency in erp_query(sql, ())])
        except (pymysql.MySQLError, OSError, ValueError):
            return jsonify(success=False, message='ERP 对账对象暂不可用。', data=None), 503
