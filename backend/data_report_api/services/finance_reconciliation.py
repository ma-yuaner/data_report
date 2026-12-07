"""Stored supplier reconciliation versions and immutable ERP purchase batches."""

from contextlib import closing, contextmanager
import logging
from datetime import date, timedelta, time
from decimal import Decimal, ROUND_HALF_UP
import json

from pymysql import MySQLError
from pymysql.cursors import DictCursor

from ..time_utils import business_now, business_now_naive
from .finance_purchase_snapshots import clean_unreferenced_purchase_days, prepare_purchase_range, purchase_totals

LOGGER = logging.getLogger(__name__)

GROUP_FIELDS = ('object_type', 'object_key', 'currency_code', 'payment_type', 'company_name')
AMOUNT_UNIT = Decimal('0.000001')


def group_key(row):
    return tuple(row[field] or '' for field in GROUP_FIELDS)


@contextmanager
def snapshot_transaction(source):
    # Serialize all writers, including the scheduled entry point and ledger edits.
    with closing(source.connect()) as db, db.cursor(DictCursor) as cursor:
        cursor.execute("SELECT GET_LOCK(CONCAT('fin-recon:', MD5(DATABASE())), 30) AS acquired")
        if cursor.fetchone()['acquired'] != 1:
            raise RuntimeError('财务汇总正在处理，请稍后重试。')
        try:
            db.begin()
            yield cursor
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            cursor.execute("SELECT RELEASE_LOCK(CONCAT('fin-recon:', MD5(DATABASE())))")


def group_records(cursor, day, key):
    cursor.execute("""
        SELECT * FROM finance_aging_record
        WHERE object_type=%s AND object_key=%s AND currency_code=%s
          AND BINARY COALESCE(payment_type, '')=BINARY %s
          AND BINARY COALESCE(company_name, '')=BINARY %s
          AND record_status=1 AND created_at < %s
        ORDER BY id DESC
    """, (*key, day + timedelta(days=1)))
    return cursor.fetchall()


def prefetch_today(source, config, day):
    clean_unreferenced_purchase_days(source, day, transaction=snapshot_transaction)
    with closing(source.connect()) as db, db.cursor(DictCursor) as cursor:
        cursor.execute("""
            SELECT object_key, MAX(CASE WHEN is_latest_period=1 THEN period_end END) AS coverage_end
            FROM finance_aging_record
            WHERE object_type='SUPPLIER' AND object_key LIKE 'erp-supplier:%%'
              AND record_status=1 AND is_deposit=0 AND created_at < %s
            GROUP BY object_key
            HAVING COUNT(DISTINCT currency_code, BINARY COALESCE(payment_type, ''),
                                  BINARY COALESCE(company_name, ''))=1 AND coverage_end < %s
        """, (business_now_naive(), day - timedelta(days=1)))
        suppliers = cursor.fetchall()
    complete = True
    for row in suppliers:
        if not prepare_purchase_range(source, config, day, row['object_key'],
                                      row['coverage_end'] + timedelta(days=1), day - timedelta(days=1),
                                      origin='PREFETCH', transaction=snapshot_transaction):
            complete = False
    LOGGER.info('Finance purchase prefetch for %s: suppliers=%s complete=%s', day, len(suppliers), complete)
    return complete


def publish_summary(cursor, day, key, name, *, allow_purchase):
    from .finance_aging import ledger_groups

    records = group_records(cursor, day, key)
    group = ledger_groups(records, day, split_dimensions=True)[0] if records else None
    if group:
        name = group['name']
    balance = Decimal(group['balance']) if group else Decimal(0)
    coverage_start = group['coverageStartDate'] if group else None
    coverage = group['coverageEndDate'] if group else None
    if coverage:
        coverage = date.fromisoformat(coverage)
    if coverage_start:
        coverage_start = date.fromisoformat(coverage_start)

    start = end = amount = rate = original = cny = fetched = batch_id = None
    purchase_batch_ids = ()
    status = 'NOT_APPLICABLE'
    if coverage and key[0] == 'SUPPLIER' and key[1].startswith('erp-supplier:'):
        first, last = coverage + timedelta(days=1), day - timedelta(days=1)
        if first > last:
            status, amount = 'READY', Decimal(0)
        else:
            start, end = first, last
            # The ERP purchase amount belongs to the supplier and cannot be allocated twice.
            cursor.execute("""
                SELECT COUNT(DISTINCT currency_code, BINARY COALESCE(payment_type, ''),
                                      BINARY COALESCE(company_name, '')) AS row_groups
                FROM finance_aging_record
                WHERE object_type='SUPPLIER' AND object_key=%s AND record_status=1
                  AND is_deposit=0 AND created_at < %s
            """, (key[1], day + timedelta(days=1)))
            unique_group = cursor.fetchone()['row_groups'] == 1
            batch = None
            if unique_group and allow_purchase:
                batch, purchase_batch_ids = purchase_totals(cursor, day, key[1], start, end)
            status = ('READY' if batch else 'PENDING') if unique_group else 'UNALLOCATED'
            if batch:
                batch_id, amount, rate, fetched = (batch[field] for field in
                                                    ('id', 'purchase_amount', 'average_rate', 'fetched_at'))
        if amount is not None:
            original = (balance + amount).quantize(AMOUNT_UNIT, rounding=ROUND_HALF_UP)
            if rate is not None:
                cny = ((balance + amount) * rate).quantize(AMOUNT_UNIT, rounding=ROUND_HALF_UP)
    versions = [[row['id'], row['current_version']] for row in records]
    cursor.execute("""
        SELECT * FROM finance_reconciliation_summary
        WHERE as_of_date=%s AND object_type=%s AND object_key=%s AND currency_code=%s
          AND payment_type=%s AND company_name=%s AND current_marker=1
    """, (day, *key))
    previous = cursor.fetchone()
    values = dict(object_name=name, aging_balance=balance, coverage_start_date=coverage_start, coverage_end_date=coverage,
                  purchase_start_date=start, purchase_end_date=end, purchase_amount=amount,
                  estimated_average_rate=rate, estimated_amount_original=original,
                  estimated_amount_cny=cny, purchase_fetched_at=fetched, purchase_batch_id=batch_id,
                  purchase_status=status)
    if previous and all(previous[field] == value for field, value in values.items()) and (
        json.loads(previous['aging_versions']) == versions
    ):
        if not purchase_batch_ids:
            return
        cursor.execute("""
            SELECT batch_id FROM finance_reconciliation_purchase_reference WHERE summary_id=%s
        """, (previous['id'],))
        if {row['batch_id'] for row in cursor.fetchall()} == set(purchase_batch_ids):
            return
    if previous:
        cursor.execute('UPDATE finance_reconciliation_summary SET current_marker=0 WHERE id=%s', (previous['id'],))
    values.update(as_of_date=day, **dict(zip(GROUP_FIELDS, key)),
                  current_marker=1, revision_no=previous['revision_no'] + 1 if previous else 1,
                  snapshot_at=business_now_naive(), aging_versions=json.dumps(versions))
    columns = ','.join(values)
    placeholders = ','.join(['%s'] * len(values))
    cursor.execute(f'INSERT INTO finance_reconciliation_summary ({columns}) VALUES ({placeholders})', tuple(values.values()))

    if purchase_batch_ids:
        summary_id = cursor.lastrowid
        cursor.executemany("""
            INSERT INTO finance_reconciliation_purchase_reference (summary_id, batch_id) VALUES (%s,%s)
        """, [(summary_id, batch_id) for batch_id in purchase_batch_ids])


def refresh_after_save(cursor, today, previous, saved):
    entered = saved['created_at'].date()
    # A supplier's currency allocation can affect its other currencies too.
    changed_groups = {group_key(row): row['object_name'] for row in (previous, saved) if row}
    targets = {}
    for object_type, object_key in sorted({key[:2] for key in changed_groups}):
        cursor.execute("""
            SELECT as_of_date, object_type, object_key, currency_code, payment_type, company_name, object_name
            FROM finance_reconciliation_summary
            WHERE object_type=%s AND object_key=%s AND as_of_date BETWEEN %s AND %s AND current_marker=1
        """, (object_type, object_key, entered, today))
        targets.update({(row['as_of_date'], group_key(row)): row['object_name'] for row in cursor.fetchall()})
    changed_days = {today}
    changed_days.update(day for day, key in targets if key in changed_groups)
    for day in changed_days:
        targets.update({(day, key): name for key, name in changed_groups.items()})
    after_release = business_now().time() >= time(9, 30)
    for (day, key), name in sorted(targets.items()):
        publish_summary(cursor, day, key, name, allow_purchase=day < today or after_release)


def fill_today(source, config):
    now = business_now()
    if now.time() < time(9, 30):
        return False
    day = now.date()
    with closing(source.connect()) as db, db.cursor(DictCursor) as cursor:
        cursor.execute("""
            SELECT r.object_type, r.object_key, r.currency_code, r.payment_type, r.company_name,
                   MAX(r.object_name) AS object_name
            FROM (
                SELECT object_type, object_key, currency_code, object_name,
                       CONVERT(COALESCE(payment_type, '') USING utf8mb4) COLLATE utf8mb4_bin AS payment_type,
                       CONVERT(COALESCE(company_name, '') USING utf8mb4) COLLATE utf8mb4_bin AS company_name
                FROM finance_aging_record WHERE created_at < %s
            ) r
            LEFT JOIN finance_reconciliation_summary s
              ON s.as_of_date=%s AND s.object_type=r.object_type AND s.object_key=r.object_key
             AND s.currency_code=r.currency_code AND s.payment_type=r.payment_type
             AND s.company_name=r.company_name AND s.current_marker=1
            WHERE s.id IS NULL
            GROUP BY r.object_type, r.object_key, r.currency_code, r.payment_type, r.company_name
        """, (day + timedelta(days=1), day))
        missing = cursor.fetchall()
    all_succeeded = True
    for group in missing:
        try:
            with snapshot_transaction(source) as cursor:
                publish_summary(cursor, day, group_key(group), group['object_name'], allow_purchase=True)
        except (MySQLError, RuntimeError):
            all_succeeded = False
            LOGGER.exception('Finance snapshot failed for %s', day)

    with closing(source.connect()) as db, db.cursor(DictCursor) as cursor:
        cursor.execute("""
            SELECT * FROM finance_reconciliation_summary
            WHERE current_marker=1 AND purchase_status='PENDING'
            ORDER BY as_of_date DESC, id
        """)
        pending = cursor.fetchall()
    for group in pending:
        target_day = group['as_of_date']
        key = group_key(group)
        try:
            complete = prepare_purchase_range(source, config, target_day, key[1],
                                              group['purchase_start_date'], group['purchase_end_date'],
                                              origin='ON_DEMAND', transaction=snapshot_transaction)
            if not complete:
                all_succeeded = False
                continue
            with snapshot_transaction(source) as cursor:
                # Re-read the ledger: the eligible interval may have changed during ERP lookup.
                publish_summary(cursor, target_day, key, group['object_name'], allow_purchase=True)
        except (MySQLError, RuntimeError):
            all_succeeded = False
            LOGGER.exception('Finance purchase snapshot failed for %s', target_day)
    return all_succeeded
