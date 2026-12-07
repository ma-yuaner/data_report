"""Shared ERP purchase scope for the page and the export worker."""

import pymysql


PURCHASE_SCOPE = """
    FROM order_info_issue oii
    JOIN order_info oi ON oi.id = oii.order_id
    JOIN sibe_supplier ss ON ss.supplier_code = oii.supplier_code
    LEFT JOIN sibe_card sc ON sc.id = oii.payment_card_id
    WHERE oii.refund_issue_flag = 0 AND oi.order_status = 'ticketed'
      AND ss.supplier_cname = %s
      AND oii.issue_ticket_time >= %s AND oii.issue_ticket_time < %s
      AND (sc.card_cname IS NULL OR (sc.card_cname NOT LIKE %s AND sc.card_cname NOT LIKE %s))
"""


def purchase_params(supplier, start, end):
    return supplier, start, end, '%信用卡%', '%虚拟卡%'


def erp_query(config, sql, params):
    with pymysql.connect(
        host=config['ERP_MYSQL_HOST'], port=int(config['ERP_MYSQL_PORT']),
        user=config['ERP_MYSQL_USER'], password=config['ERP_MYSQL_PASSWORD'],
        database=config['ERP_MYSQL_DATABASE'], charset='utf8mb4',
        connect_timeout=5, read_timeout=10, write_timeout=5,
    ) as connection, connection.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchall()


def purchase_details(supplier, start, end, *, query, by_code=False, limit=10001):
    if start >= end:
        return []
    sql = """
        SELECT oii.issue_ticket_time, oi.ota_order_no, oii.issue_ticket_no,
               ss.supplier_cname, oii.issue_total_amount, oii.issue_exchange_rate, sc.card_cname
    """ + PURCHASE_SCOPE + """
        ORDER BY oii.issue_ticket_time DESC, oii.id DESC
    """
    if by_code:
        sql = sql.replace("ss.supplier_cname = %s", "oii.supplier_code = %s")
    params = purchase_params(supplier, start, end)
    if limit is not None:
        sql += " LIMIT %s"
        params += (limit,)
    return query(sql, params)
