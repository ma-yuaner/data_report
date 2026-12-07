"""ERP purchase snapshots split by issue date for reuse and safe pruning."""

from contextlib import closing
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP
import logging

from pymysql import MySQLError
from pymysql.cursors import DictCursor

from ..time_utils import business_now_naive
from .finance_purchases import erp_query, purchase_details

LOGGER = logging.getLogger(__name__)
RATE_UNIT = Decimal('0.0000000001')


def purchase_days(cursor, day, supplier, start, end):
    cursor.execute("""
        SELECT id, purchase_start_date, fetched_at FROM finance_reconciliation_purchase_batch
        WHERE as_of_date=%s AND supplier_key=%s AND purchase_start_date BETWEEN %s AND %s
          AND purchase_start_date=purchase_end_date ORDER BY purchase_start_date
    """, (day, supplier, start, end))
    return {row['purchase_start_date']: row for row in cursor.fetchall()}


def legacy_purchase(cursor, day, supplier, start, end):
    cursor.execute("""
        SELECT id, purchase_amount, average_rate, fetched_at FROM finance_reconciliation_purchase_batch
        WHERE as_of_date=%s AND supplier_key=%s AND purchase_start_date=%s
          AND purchase_end_date=%s AND batch_origin='LEGACY'
    """, (day, supplier, start, end))
    return cursor.fetchone()


def purchase_totals(cursor, day, supplier, start, end):
    legacy = legacy_purchase(cursor, day, supplier, start, end)
    if legacy:
        return legacy, ()
    days = purchase_days(cursor, day, supplier, start, end)
    if len(days) != (end - start).days + 1:
        return None, ()
    cursor.execute("""
        SELECT COALESCE(SUM(i.amount), 0) AS amount,
               COALESCE(SUM(i.amount * i.issue_rate), 0) AS weighted_amount
        FROM finance_reconciliation_purchase_batch b
        JOIN finance_reconciliation_purchase_item i ON i.batch_id=b.id
        WHERE b.as_of_date=%s AND b.supplier_key=%s AND b.purchase_start_date BETWEEN %s AND %s
          AND b.purchase_start_date=b.purchase_end_date
    """, (day, supplier, start, end))
    totals = cursor.fetchone()
    amount = totals['amount']
    rate = (totals['weighted_amount'] / amount).quantize(RATE_UNIT, rounding=ROUND_HALF_UP) if amount else None
    return (
        dict(id=None, purchase_amount=amount, average_rate=rate,
             fetched_at=max(row['fetched_at'] for row in days.values())),
        tuple(row['id'] for row in days.values()),
    )


def missing_purchase_ranges(start, end, available):
    first = None
    while start <= end:
        if start not in available and first is None:
            first = start
        elif start in available and first is not None:
            yield first, start - timedelta(days=1)
            first = None
        start += timedelta(days=1)
    if first is not None:
        yield first, end


def _save_day(cursor, day, supplier, issue_day, origin, fetched, rows):
    # Preserve the first completed snapshot if another worker already stored this day.
    if purchase_days(cursor, day, supplier, issue_day, issue_day):
        return
    cursor.execute("""
        INSERT INTO finance_reconciliation_purchase_batch
            (as_of_date, supplier_key, purchase_start_date, purchase_end_date, batch_origin, row_count, fetched_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s)
    """, (day, supplier, issue_day, issue_day, origin, len(rows), fetched))
    batch_id = cursor.lastrowid
    if rows:
        cursor.executemany("""
            INSERT INTO finance_reconciliation_purchase_item
                (batch_id, row_no, issue_time, ota_order_no, ticket_no, supplier_name, amount, issue_rate, card_name)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """, [(batch_id, index, *row) for index, row in enumerate(rows, 1)])


def prepare_purchase_range(source, config, day, supplier, start, end, *, origin, transaction):
    with closing(source.connect()) as db, db.cursor(DictCursor) as cursor:
        if legacy_purchase(cursor, day, supplier, start, end):
            return True
        available = purchase_days(cursor, day, supplier, start, end)
    complete = True
    for first, last in missing_purchase_ranges(start, end, available):
        try:
            rows = purchase_details(supplier[len('erp-supplier:'):], first, last + timedelta(days=1),
                                    query=lambda sql, params: erp_query(config, sql, params),
                                    by_code=True, limit=None)
        except (MySQLError, OSError, KeyError, ValueError):
            LOGGER.exception('Finance ERP purchase lookup failed for %s/%s to %s', day, first, last)
            complete = False
            continue
        fetched = business_now_naive()
        rows_by_day = {}
        invalid_days = set()
        for row in rows:
            issue_day = row[0].date()
            if row[4] is None or (row[4] != 0 and row[5] is None):
                invalid_days.add(issue_day)
            rows_by_day.setdefault(issue_day, []).append(row)
        if invalid_days:
            LOGGER.warning('Finance ERP purchase lookup has incomplete amount/rate on %s day(s)', len(invalid_days))
            complete = False
        for offset in range((last - first).days + 1):
            issue_day = first + timedelta(days=offset)
            if issue_day not in invalid_days:
                with transaction(source) as cursor:
                    _save_day(cursor, day, supplier, issue_day, origin, fetched, rows_by_day.get(issue_day, ()))
    return complete


def clean_unreferenced_purchase_days(source, day, *, transaction):
    while True:
        with transaction(source) as cursor:
            cursor.execute("""
                SELECT b.id FROM finance_reconciliation_purchase_batch b
                WHERE b.batch_origin IN ('PREFETCH','ON_DEMAND') AND b.as_of_date < %s
                  AND NOT EXISTS (
                      SELECT 1 FROM finance_reconciliation_purchase_reference r WHERE r.batch_id=b.id
                  )
                  AND NOT EXISTS (
                      SELECT 1 FROM finance_reconciliation_summary s WHERE s.purchase_batch_id=b.id
                  )
                  AND NOT EXISTS (
                      SELECT 1 FROM finance_reconciliation_summary s
                      WHERE s.current_marker=1 AND s.purchase_status='PENDING'
                        AND s.as_of_date=b.as_of_date AND s.object_key=b.supplier_key
                        AND b.purchase_start_date BETWEEN s.purchase_start_date AND s.purchase_end_date
                  )
                ORDER BY b.as_of_date, b.id LIMIT 25
            """, (day,))
            ids = tuple(row['id'] for row in cursor.fetchall())
            if not ids:
                return
            placeholders = ','.join(['%s'] * len(ids))
            cursor.execute(f'DELETE FROM finance_reconciliation_purchase_item WHERE batch_id IN ({placeholders})', ids)
            cursor.execute(f'DELETE FROM finance_reconciliation_purchase_batch WHERE id IN ({placeholders})', ids)
