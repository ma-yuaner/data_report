"""Persistent finance ledger and read-only access to saved reconciliation summaries."""

from collections import Counter
from contextlib import closing
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
import logging
import unicodedata

from pymysql import MySQLError
from pymysql.cursors import DictCursor

from ..time_utils import business_now
from .finance_reconciliation import fill_today, group_key, refresh_after_save, snapshot_transaction
from .data_source import DataSource
from .finance_bill_rate import bill_rate


LOGGER = logging.getLogger(__name__)
RATE_SCOPE = ('payment_type', 'object_type', 'object_key', 'settlement_date')


OBJECT_TYPES = {'供应商': 'SUPPLIER', '信用卡': 'CREDIT_CARD', '支付宝': 'ALIPAY', '虚拟卡': 'VIRTUAL_CARD'}
RECORD_TYPES = {'账单': 'BILL', '付款': 'PAYMENT', '收款': 'RECEIPT', '期初余额': 'OPENING'}
OBJECT_NAMES = {value: key for key, value in OBJECT_TYPES.items()}
RECORD_NAMES = {value: key for key, value in RECORD_TYPES.items()}
TEXT_FIELDS = {
    'objectName': ('object_name', 200), 'entity': ('company_name', 200),
    'currency': ('currency_code', 12), 'paymentType': ('payment_type', 30),
    'note': ('period_remark', 500), 'cashCurrency': ('actual_currency_code', 12),
    'feeCurrency': ('fee_currency_code', 12), 'account': ('settlement_account', 200),
    'transferNote': ('finance_remark', 1000),
}
MONEY_FIELDS = {
    'amount': ('original_amount', 6), 'rate': ('bill_exchange_rate', 10),
    'issuedCny': ('bill_amount_cny', 6), 'cashAmount': ('actual_amount', 6), 'feeAmount': ('fee_amount', 6),
}


PAYMENT_ONLY_FIELDS = (
    'bill_exchange_rate', 'bill_amount_cny', 'actual_currency_code', 'actual_amount',
    'fee_currency_code', 'fee_amount', 'settlement_account',
)
OPENING_DEFAULTS = {
    'settlement_date': None, 'period_start': None, 'period_end': None,
    'is_deposit': 0, 'is_latest_period': 0, 'bill_exchange_rate': None, 'bill_amount_cny': None,
    'actual_currency_code': None, 'actual_amount': None, 'fee_currency_code': None,
    'fee_amount': None, 'settlement_account': None, 'finance_remark': None,
}


class AgingConflict(ValueError):
    pass


def parse_date(value, label, *, required=False):
    if value in (None, '') and not required:
        return None
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValueError(f'{label}无效。') from None


def text_value(value, limit):
    if value is None or value == '':
        return None
    if not isinstance(value, str) or len(value.strip()) > limit or '\x00' in value:
        raise ValueError('账龄文本字段无效或超出长度限制。')
    return value.strip() or None


def decimal_value(value, scale):
    if value is None or value == '':
        return None
    if not isinstance(value, str) or len(value) > 40:
        raise ValueError('金额或汇率格式无效。')
    try:
        parsed = Decimal(value)
        if parsed.is_finite() and abs(parsed) < 10 ** (20 - scale) and parsed == parsed.quantize(Decimal(1).scaleb(-scale)):
            return parsed
    except InvalidOperation:
        pass
    raise ValueError('金额或汇率超出可保存精度。')


def normalize(values):
    if not isinstance(values, dict):
        raise ValueError('账龄数据格式无效。')
    kind = RECORD_TYPES.get(str(values.get('kind')))
    opening = kind == 'OPENING'
    hidden_fields = OPENING_DEFAULTS if opening else PAYMENT_ONLY_FIELDS if kind != 'PAYMENT' else ()
    row = {column: text_value(values.get(key), limit) for key, (column, limit) in TEXT_FIELDS.items()
           if column not in hidden_fields}
    row.update({column: decimal_value(values.get(key), scale) for key, (column, scale) in MONEY_FIELDS.items()
                if column not in hidden_fields})
    row['object_type'] = OBJECT_TYPES.get(str(values.get('objectType')))
    row['record_type'] = kind
    if not all(row[key] for key in ('object_name', 'object_type', 'currency_code', 'record_type')) or row['original_amount'] is None:
        raise ValueError('请填写对象类型、对象名称、币种、记录类型及原币金额。')
    key = text_value(values.get('supplier'), 191)
    erp_prefix = 'erp-supplier:' if row['object_type'] == 'SUPPLIER' else 'erp-card:'
    if key and key.startswith(erp_prefix) and key[len(erp_prefix):]:
        identifier = key[len(erp_prefix):]
        if erp_prefix == 'erp-card:' and not (identifier.isascii() and identifier.isdigit()):
            raise ValueError('ERP 卡片标识无效。')
        row['object_key'] = key
    elif key and key.startswith('erp-'):
        raise ValueError('ERP 对象标识与对象类型不一致。')
    else:
        name = ''.join(unicodedata.normalize('NFKC', row['object_name']).split()).casefold()
        row['object_key'] = text_value(f'manual:{name}', 191)
    if row['payment_type'] not in {'预充值', '期结付款', '信用还款'}:
        raise ValueError('请选择有效的付款类型。')
    if row['payment_type'] == '信用还款' and row['object_type'] != 'CREDIT_CARD':
        raise ValueError('信用还款的对账对象只能是信用卡。')
    if opening:
        return {**row, **OPENING_DEFAULTS, 'source_type': 'OPENING'}
    row['settlement_date'] = parse_date(values.get('settlementDate'), '业务日期', required=True)
    row['period_start'] = parse_date(values.get('periodStart'), '账期开始日期')
    row['period_end'] = parse_date(values.get('periodEnd'), '账期结束日期')
    for key, column in (('deposit', 'is_deposit'), ('latestPeriod', 'is_latest_period')):
        if type(values.get(key)) is not bool:
            raise ValueError('请分别确认是否为押金、是否为最新账期。')
        row[column] = int(values[key])
    start, end = row['period_start'], row['period_end']
    if (start is None) != (end is None) or (start and start > end) or (row['is_latest_period'] and end is None):
        raise ValueError('请填写有效的账期起止日期。')
    if row.get('bill_exchange_rate') is not None and row['bill_exchange_rate'] <= 0:
        raise ValueError('出具账单汇率必须大于零。')
    row['source_type'] = 'MANUAL'
    if kind == 'PAYMENT':
        actual = row['actual_amount']
        if not row['actual_currency_code'] or actual is None or actual <= 0:
            raise ValueError('请选择实付币种，实付金额须为正数。')
        fee = row['fee_amount']
        if bool(row['fee_currency_code']) != (fee is not None) or (fee is not None and fee < 0):
            raise ValueError('请同时填写手续费币种和非负金额。')
    else:
        row.update(dict.fromkeys(PAYMENT_ONLY_FIELDS))
    return row


def public_record(row):
    def string(value):
        return '' if value is None else str(value)

    return {
        **{name: string(row[column]) for name, (column, _) in {**TEXT_FIELDS, **MONEY_FIELDS}.items()},
        'id': int(row['id']), 'version': row['current_version'], 'supplier': row['object_key'],
        'kind': RECORD_NAMES[row['record_type']], 'objectType': OBJECT_NAMES[row['object_type']],
        'settlementDate': string(row['settlement_date']), 'periodStart': string(row['period_start']),
        'periodEnd': string(row['period_end']), 'enteredDate': str(row['created_at'])[:10],
        'deposit': bool(row['is_deposit']), 'latestPeriod': bool(row['is_latest_period']),
        'latestPeriodAt': string(row['latest_period_effective_date']),
    }


def ledger_groups(records, day, *, split_dimensions=False):
    groups = {}
    for record in records:
        key = group_key(record) if split_dimensions else group_key(record)[:3]
        if key not in groups:
            groups[key] = {
                'id': int(record['id']), 'supplier': key[1], 'name': record['object_name'],
                'type': OBJECT_NAMES[key[0]], 'currency': key[2], 'date': day.isoformat(),
                'balance': Decimal(0), 'coverageEndDate': None, 'coverageStartDate': None,
            }
            if split_dimensions:
                groups[key].update(paymentType=key[3], entity=key[4])
        group = groups[key]
        if record['is_deposit']:
            continue
        group['balance'] += Decimal(record['original_amount'])
        end = record['period_end']
        if record['is_latest_period'] and end and (not group['coverageEndDate'] or str(end) > group['coverageEndDate']):
            group['coverageEndDate'] = str(end)
            group['coverageStartDate'] = str(record['period_start']) if record['period_start'] else None
    return [{**group, 'balance': str(group['balance'])} for group in groups.values()]


class FinanceAging:
    def __init__(self, config):
        self.config = config
        self.source = DataSource({**config, 'DATA_MODE': 'mysql'})

    def records(self, day, *, voided=False):
        if day > business_now().date():
            raise ValueError('查看日期不能晚于今天。')
        with closing(self.source.connect()) as db, db.cursor(DictCursor) as cursor:
            cursor.execute("""
                SELECT * FROM finance_aging_record
                WHERE record_status=%s AND created_at < %s ORDER BY id DESC
            """, (0 if voided else 1, day + timedelta(days=1)))
            return list(cursor.fetchall())

    def record_history(self, record_id):
        with closing(self.source.connect()) as db, db.cursor(DictCursor) as cursor:
            cursor.execute("""
                SELECT v.*, COALESCE(NULLIF(u.full_name, ''), u.username) AS actor_name
                FROM finance_aging_record_version v
                LEFT JOIN sys_user u ON u.id=v.changed_by
                WHERE v.aging_record_id=%s ORDER BY v.version_no
            """, (record_id,))
            versions = cursor.fetchall()
        history = []
        previous = {}
        for version in versions:
            snapshot = json.loads(version['record_snapshot'])
            values = public_record(snapshot)
            values.update({
                'status': '已作废' if snapshot['record_status'] == 0 else '有效',
                'rateSource': {'FI': '财务库', 'MANUAL': '手工'}.get(snapshot.get('bill_rate_source'))
                or ('财务库' if snapshot.get('fi_rate_issue_time') else None),
                'rateIssueTime': snapshot.get('fi_rate_issue_time'),
            })
            for key in ('id', 'version'):
                values.pop(key)
            automated = (snapshot.get('bill_rate_trigger') == 'SCHEDULED_BACKFILL'
                         and previous.get('rate') in ('', None) and bool(values['rate'])
                         and version['change_type'] == 'UPDATE')
            history.append({
                'version': version['version_no'], 'action': 'BACKFILL' if automated else version['change_type'],
                'at': str(version.get('changed_at') or version.get('created_at')
                          or snapshot.get('updated_at') or version['effective_date']),
                'actor': '系统' if automated else (snapshot.get('actor_name_at_change') or version['actor_name'] or (
                    f"用户 #{version['changed_by']}" if version['changed_by'] is not None else '操作人未知'
                )),
                'changes': [
                    {'field': key, 'before': previous.get(key), 'after': value}
                    for key, value in values.items() if value != previous.get(key) and (previous or value != '')
                ],
            })
            previous = values
        return history[::-1]

    def summaries(self, first, last, *, include_live_today=False):
        today = business_now().date()
        if first > last or (last - first).days > 365 or last > today:
            raise ValueError('请选择有效的查看日期范围，最多366天。')
        with closing(self.source.connect()) as db, db.cursor(DictCursor) as cursor:
            # An empty group can be audited through the last member's next version.
            # Only a proven move hides the group. A VOID still produces a visible zero.
            cursor.execute("""
                SELECT current_summary.*, moved.record_snapshot AS moved_record_snapshot
                FROM finance_reconciliation_summary current_summary
                LEFT JOIN finance_reconciliation_summary last_populated
                  ON JSON_LENGTH(current_summary.aging_versions) = 0
                 AND last_populated.id = (
                     SELECT prior.id
                     FROM finance_reconciliation_summary prior
                     WHERE prior.as_of_date = current_summary.as_of_date
                       AND prior.object_type = current_summary.object_type
                       AND prior.object_key = current_summary.object_key
                       AND prior.currency_code = current_summary.currency_code
                       AND prior.payment_type = current_summary.payment_type
                       AND prior.company_name = current_summary.company_name
                       AND prior.revision_no < current_summary.revision_no
                       AND JSON_LENGTH(prior.aging_versions) > 0
                     ORDER BY prior.revision_no DESC
                     LIMIT 1
                 )
                LEFT JOIN finance_aging_record_version moved
                  ON JSON_LENGTH(last_populated.aging_versions) = 1
                 AND moved.aging_record_id = CAST(JSON_EXTRACT(last_populated.aging_versions, '$[0][0]') AS UNSIGNED)
                 AND moved.version_no = CAST(JSON_EXTRACT(last_populated.aging_versions, '$[0][1]') AS UNSIGNED) + 1
                 AND moved.change_type = 'UPDATE'
                WHERE current_summary.as_of_date BETWEEN %s AND %s AND current_summary.current_marker=1
                ORDER BY current_summary.as_of_date DESC, current_summary.object_type, current_summary.object_key,
                         current_summary.currency_code, current_summary.payment_type, current_summary.company_name
            """, (first, last))
            saved = cursor.fetchall()
            live_records = ()
            if include_live_today and last == today:
                cursor.execute("""
                    SELECT * FROM finance_aging_record
                    WHERE record_status=1 AND created_at < %s ORDER BY id DESC
                """, (today + timedelta(days=1),))
                live_records = cursor.fetchall()
        rows = [dict(id=int(row['id']), supplier=row['object_key'], name=row['object_name'],
                     type=OBJECT_NAMES[row['object_type']], currency=row['currency_code'], date=str(row['as_of_date']),
                     paymentType=row['payment_type'], entity=row['company_name'],
                     coverageStartDate=str(row['coverage_start_date']) if row['coverage_start_date'] else None,
                     balance=str(row['aging_balance']), coverageEndDate=str(row['coverage_end_date']) if row['coverage_end_date'] else None,
                     purchaseStatus=row['purchase_status'], purchaseTotal=row['purchase_amount'], purchaseRate=row['estimated_average_rate'],
                     estimatedOriginal=row['estimated_amount_original'], estimatedCny=row['estimated_amount_cny'],
                     purchaseStartDate=str(row['purchase_start_date']) if row['purchase_start_date'] else None,
                     purchaseEndDate=str(row['purchase_end_date']) if row['purchase_end_date'] else None, saved=True)
                for row in saved if not row['moved_record_snapshot'] or (
                    group_key(json.loads(row['moved_record_snapshot'])) == group_key(row)
                )]
        if live_records:
            saved_keys = {group_key(row) for row in saved if row['as_of_date'] == today}
            rows = self.live_summary_rows(live_records, today, saved_keys) + rows
        return rows

    @staticmethod
    def live_summary_rows(records, today, saved_keys):
        active_groups = {group_key(record) for record in records if not record['is_deposit']}
        supplier_groups = Counter((key[0], key[1]) for key in active_groups)
        rows = []
        for group in ledger_groups(records, today, split_dimensions=True):
            key = (OBJECT_TYPES[group['type']], group['supplier'], group['currency'], group['paymentType'], group['entity'])
            if key in saved_keys:
                continue
            row = {**group, 'id': -group['id'], 'saved': False, 'purchaseStatus': 'NOT_APPLICABLE'}
            coverage = group['coverageEndDate']
            if key[0] == 'SUPPLIER' and key[1].startswith('erp-supplier:') and coverage:
                start = date.fromisoformat(coverage) + timedelta(days=1)
                end = today - timedelta(days=1)
                if start > end:
                    row.update(purchaseStatus='READY', purchaseTotal='0.00', estimatedOriginal=group['balance'])
                else:
                    status = 'PENDING' if supplier_groups[key[:2]] == 1 else 'UNALLOCATED'
                    row.update(purchaseStatus=status, purchaseStartDate=str(start), purchaseEndDate=str(end))
            rows.append(row)
        return rows

    def summary_details(self, summary_id):
        with closing(self.source.connect()) as db, db.cursor(DictCursor) as cursor:
            cursor.execute("""
                SELECT aging_versions, purchase_batch_id, purchase_status, purchase_amount, estimated_average_rate
                FROM finance_reconciliation_summary WHERE id=%s
            """, (summary_id,))
            summary = cursor.fetchone()
            if not summary:
                raise ValueError('对账汇总版本不存在。')
            versions = json.loads(summary['aging_versions'])
            aging = []
            for offset in range(0, len(versions), 500):
                chunk = versions[offset:offset + 500]
                pairs = ','.join(['(%s,%s)'] * len(chunk))
                cursor.execute(f"""
                    SELECT record_snapshot FROM finance_aging_record_version
                    WHERE (aging_record_id, version_no) IN ({pairs})
                    ORDER BY aging_record_id DESC
                """, tuple(value for pair in chunk for value in pair))
                snapshots = cursor.fetchall()
                if len(snapshots) != len(chunk):
                    raise RuntimeError('对账汇总关联的账龄版本不完整。')
                aging.extend(public_record(json.loads(row['record_snapshot'])) for row in snapshots)
            purchases = []
            if summary['purchase_status'] == 'READY':
                cursor.execute("""
                    SELECT i.issue_time, i.ota_order_no, i.ticket_no, i.supplier_name, i.amount,
                           i.issue_rate, i.card_name
                    FROM finance_reconciliation_purchase_item i
                    JOIN (
                        SELECT batch_id FROM finance_reconciliation_purchase_reference WHERE summary_id=%s
                        UNION DISTINCT SELECT %s
                    ) batches ON batches.batch_id=i.batch_id
                    ORDER BY i.issue_time DESC, i.batch_id, i.row_no
                """, (summary_id, summary['purchase_batch_id']))
                purchases = [
                    dict(issueTime=str(row['issue_time']), otaOrderNo=row['ota_order_no'], ticketNo=row['ticket_no'],
                         supplier=row['supplier_name'], amount=str(row['amount']),
                         rate=str(row['issue_rate']) if row['issue_rate'] is not None else None,
                         cardName=row['card_name'])
                    for row in cursor.fetchall()
                ]
            amount, rate = summary['purchase_amount'], summary['estimated_average_rate']
            return dict(records=aging, purchases=dict(
                status=summary['purchase_status'], totalAmount=str(amount) if amount is not None else None,
                averageRate=str(rate) if rate is not None else None, rows=purchases,
            ))


    def export_rows(self, selected, *, summary):
        if not isinstance(selected, list) or not 1 <= len(selected) <= 5000:
            raise ValueError('请选择要导出的对账对象或汇总行。')
        groups = set()
        days = set()
        for item in selected:
            if not isinstance(item, dict) or str(item.get('type')) not in OBJECT_TYPES:
                raise ValueError('对账导出范围无效。')
            key = text_value(item.get('supplier'), 191)
            currency = text_value(item.get('currency'), 12)
            if not key or not currency:
                raise ValueError('对账导出范围无效。')
            day = parse_date(item.get('date'), '查看日期', required=True) if summary else business_now().date()
            days.add(day)
            group = (item['type'], key, currency, day.isoformat())
            if summary:
                group += (text_value(item.get('paymentType'), 30) or '', text_value(item.get('entity'), 200) or '')
            groups.add(group)
        if summary:
            output = []
            for row in self.summaries(min(days), max(days)):
                if (row['type'], row['supplier'], row['currency'], row['date'], row['paymentType'], row['entity']) not in groups:
                    continue
                missing = None if row['type'] == '供应商' else '无需计算'
                purchase_status = {'PENDING': '待取数', 'READY': '已取数', 'NOT_APPLICABLE': '无需计算', 'UNALLOCATED': '采购待归属'}
                period = ' 至 '.join(value for value in (row['coverageStartDate'], row['coverageEndDate']) if value)
                output.append({**row, 'latestPeriodRange': period, 'purchaseStatusLabel': purchase_status[row['purchaseStatus']], **{field: str(row[field]) if row.get(field) is not None else missing
                                         for field in ('purchaseTotal', 'purchaseRate', 'estimatedOriginal', 'estimatedCny')}})
            return output
        output = []
        day = next(iter(days))
        for source in self.records(day):
            row = public_record(source)
            if (row['objectType'], row['supplier'], row['currency'], day.isoformat()) in groups:
                output.append({**row, 'name': row['objectName'], 'type': row['objectType'],
                               'deposit': '是' if row['deposit'] else '否', 'latestPeriod': '是' if row['latestPeriod'] else '否'})
        return output

    def generate_today(self):
        fill_today(self.source, self.config)
        today = business_now().date()
        return self.summaries(today, today)

    def backfill_bill_rates(self):
        with closing(self.source.connect()) as db, db.cursor(DictCursor) as cursor:
            cursor.execute("""
                SELECT * FROM finance_aging_record
                WHERE record_status=1 AND record_type='PAYMENT'
                  AND bill_exchange_rate IS NULL AND payment_type IS NOT NULL
                ORDER BY id
            """)
            pending = cursor.fetchall()
        lookups = {}
        for record in pending:
            scope = tuple(record[field] for field in RATE_SCOPE)
            if scope not in lookups:
                lookups[scope] = bill_rate(self.config, *scope)
            lookup = lookups[scope]
            if lookup['status'] != 'matched':
                continue
            try:
                self.save({'version': record['current_version']}, record['updated_by'] or record['created_by'],
                          record['id'], backfill_lookup=lookup)
            except AgingConflict:
                continue

    def save(self, values, actor_id, record_id=None, *, void=False, rate_resolver=None, backfill_lookup=None, actor_name=None):
        today = business_now().date()
        row = {} if void or backfill_lookup is not None else normalize(values)
        lookup = backfill_lookup
        if rate_resolver and row.get('record_type') == 'PAYMENT' and values.get('useFinanceRate') is True:
            try:
                lookup = rate_resolver(*(row[field] for field in RATE_SCOPE))
            except (MySQLError, OSError, RuntimeError):
                LOGGER.warning('Finance bill-rate check failed while saving', exc_info=True)
            if not lookup or lookup['status'] != 'matched':
                row['bill_exchange_rate'] = None
        rate_metadata = {'bill_rate_source': 'MANUAL'} if row.get('bill_exchange_rate') is not None else {}
        if lookup and lookup['status'] == 'matched':
            rate = decimal_value(lookup['rate'], 10)
            if backfill_lookup is None and row['bill_exchange_rate'] != rate:
                raise AgingConflict('财务库汇率已变化，请重新查询并核对汇率后保存。')
            row['bill_exchange_rate'] = rate
            rate_metadata = {'bill_rate_source': 'FI', 'fi_rate_issue_time': lookup['issueTime']}
            if backfill_lookup is not None:
                rate_metadata['bill_rate_trigger'] = 'SCHEDULED_BACKFILL'
        with snapshot_transaction(self.source) as cursor:
            previous = None
            if record_id is not None:
                cursor.execute('SELECT * FROM finance_aging_record WHERE id=%s FOR UPDATE', (record_id,))
                previous = cursor.fetchone()
                if not previous or previous['record_status'] != 1:
                    raise AgingConflict('记录不存在或已作废。')
                if type(values.get('version')) is not int or values['version'] != previous['current_version']:
                    raise AgingConflict('记录已被修改，请刷新后再操作。')
                if not void and backfill_lookup is None and row['record_type'] != previous['record_type']:
                    raise ValueError('已保存记录的类型不能直接修改。')
            prior_rate_metadata = {}
            if previous:
                cursor.execute("""
                    SELECT record_snapshot FROM finance_aging_record_version
                    WHERE aging_record_id=%s AND version_no=%s
                """, (record_id, previous['current_version']))
                prior_snapshot = cursor.fetchone()
                if prior_snapshot:
                    snapshot = json.loads(prior_snapshot['record_snapshot'])
                    prior_rate_metadata = {key: snapshot[key] for key in
                                           ('bill_rate_source', 'fi_rate_issue_time', 'bill_rate_trigger')
                                           if key in snapshot}
            if backfill_lookup is not None and (
                not previous or previous['record_type'] != 'PAYMENT' or previous['bill_exchange_rate'] is not None
            ):
                raise AgingConflict('记录已无需补汇率，请刷新。')
            if void:
                row['record_status'] = 0
                rate_metadata = prior_rate_metadata
            elif backfill_lookup is not None:
                row['bill_amount_cny'] = (previous['original_amount'] * row['bill_exchange_rate']).quantize(
                    Decimal('0.01'), rounding=ROUND_HALF_UP
                )
            else:
                entered_on = previous['created_at'].date() if previous else today
                row['latest_period_effective_date'] = entered_on if row['is_latest_period'] else None
                if row['record_type'] == 'OPENING':
                    if previous:
                        row.update({field: previous[field] for field in OPENING_DEFAULTS})
                        row['latest_period_effective_date'] = previous['latest_period_effective_date']
                        rate_metadata = prior_rate_metadata
                    else:
                        row['settlement_date'] = entered_on
                elif previous and row['record_type'] != 'PAYMENT':
                    # Preserve fields saved under the previous business rules when editing other details.
                    row.update({field: previous[field] for field in PAYMENT_ONLY_FIELDS})
                    rate_metadata = prior_rate_metadata
                if (previous and row['record_type'] == 'PAYMENT' and previous['bill_exchange_rate'] is not None
                        and all(previous[field] == row[field] for field in RATE_SCOPE)
                        and row['bill_exchange_rate'] in (None, previous['bill_exchange_rate'])):
                    row['bill_exchange_rate'] = previous['bill_exchange_rate']
                    rate_metadata = prior_rate_metadata
                if row['record_type'] == 'PAYMENT':
                    rate = row['bill_exchange_rate']
                    row['bill_amount_cny'] = (
                        (row['original_amount'] * rate).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
                        if rate is not None else None
                    )
                if previous and all(previous[key] == value for key, value in row.items()) and rate_metadata == prior_rate_metadata:
                    return public_record(previous)
            row.update(updated_by=actor_id, current_version=previous['current_version'] + 1 if previous else 1)
            if previous:
                cursor.execute('UPDATE finance_aging_record SET ' + ','.join(f'{key}=%s' for key in row) + ' WHERE id=%s',
                               (*row.values(), record_id))
            else:
                row['created_by'] = actor_id
                columns = ','.join(row)
                placeholders = ','.join(['%s'] * len(row))
                cursor.execute(f'INSERT INTO finance_aging_record ({columns}) VALUES ({placeholders})', tuple(row.values()))
                record_id = cursor.lastrowid
            cursor.execute('SELECT * FROM finance_aging_record WHERE id=%s', (record_id,))
            saved = cursor.fetchone()
            snapshot = {**saved, **rate_metadata}
            if actor_name:
                snapshot['actor_name_at_change'] = actor_name
            cursor.execute('''INSERT INTO finance_aging_record_version
                (aging_record_id, version_no, change_type, effective_date, record_snapshot, changed_by)
                VALUES (%s,%s,%s,%s,%s,%s)''',
                (record_id, saved['current_version'], 'VOID' if void else ('UPDATE' if previous else 'CREATE'),
                 today, json.dumps(snapshot, ensure_ascii=False, default=str), actor_id))
            refresh_after_save(cursor, today, previous, saved)
        return public_record(saved)
