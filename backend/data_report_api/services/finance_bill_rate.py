"""Read settlement rates from the independent finance MySQL database."""

from decimal import Decimal

import pymysql


def bill_rate(config, payment_type, object_type, object_key, issue_date):
    def result(status, message, rate=None, issue_time=None, candidates=()):
        return {'status': status, 'message': message, 'rate': str(rate) if rate is not None else None,
                'issueTime': issue_time.isoformat(sep=' ') if issue_time else None,
                'candidates': [str(rate) for rate in candidates]}

    if payment_type == '信用还款' and object_type != 'CREDIT_CARD':
        raise ValueError('信用还款的对账对象只能是信用卡。')
    use_card = payment_type == '信用还款' or (payment_type == '预充值' and object_type != 'SUPPLIER')
    if use_card:
        _, prefix, card_id = object_key.partition('erp-card:')
        if not object_key.startswith('erp-card:') or not prefix or not card_id.isascii() or not card_id.isdigit():
            return result('unmatched', '该对象没有 ERP 卡片 ID，汇率留空。')
        condition = 'sett_type=%s AND source_code=%s AND card_id=%s'
        params = ('T12', 'CN_CREDIT_CARD', int(card_id))
    elif object_type == 'SUPPLIER' and payment_type in {'预充值', '期结付款'}:
        prefix, _, supplier_code = object_key.partition(':')
        if prefix != 'erp-supplier' or not supplier_code:
            return result('unmatched', '该对象没有 ERP 供应商编码，汇率留空。')
        condition = 'sett_type=%s AND source_code=%s'
        params = ('T12' if payment_type == '预充值' else 'T13', supplier_code)
    else:
        return result('notApplicable', '当前付款类型和对象没有汇率匹配规则。')

    if not all(config.get(name) for name in ('FI_MYSQL_HOST', 'FI_MYSQL_USER', 'FI_MYSQL_DATABASE')):
        raise RuntimeError('财务库连接尚未配置。')
    with pymysql.connect(
        host=config['FI_MYSQL_HOST'], port=int(config['FI_MYSQL_PORT']),
        user=config['FI_MYSQL_USER'], password=config['FI_MYSQL_PASSWORD'], database=config['FI_MYSQL_DATABASE'],
        charset=config.get('FI_MYSQL_CHARSET') or 'utf8mb4', connect_timeout=config.get('FI_MYSQL_CONNECT_TIMEOUT', 10),
        read_timeout=min(config.get('FI_MYSQL_READ_TIMEOUT', 15), 15),
        write_timeout=config.get('FI_MYSQL_WRITE_TIMEOUT', 10),
    ) as connection:
        with connection.cursor() as cursor:
            filters = ("issue_date=%s AND source_type='SIBE_SUPPLIER' "
                       "AND sett_curr_rate>0 AND issue_time IS NOT NULL AND " + condition)
            scope = (issue_date, *params)
            cursor.execute(f'''
                SELECT DISTINCT sett_curr_rate, issue_time FROM fi_cash_card_tran
                WHERE {filters} AND issue_time=(
                    SELECT MAX(issue_time) FROM fi_cash_card_tran WHERE {filters}
                )
                ORDER BY sett_curr_rate
            ''', (*scope, *scope))
            rows = cursor.fetchall()
    if not rows:
        return result('unmatched', '该业务日期和对象未匹配到有效汇率，可以手动输入或是留空保存。')
    rate, issue_time = rows[0]
    if len(rows) > 1:
        return result('ambiguous', '系统有多条汇率无法确定，可手工填入。',
                      issue_time=issue_time, candidates=[row[0] for row in rows])
    return result('matched', '', Decimal(str(rate)), issue_time)
