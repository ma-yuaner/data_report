"""Run 03:00 purchasing prefetch and 09:30 reconciliation snapshot completion."""

import argparse
import logging
from time import sleep

from ..time_utils import business_now

from ..config import Config
from ..services.finance_aging import FinanceAging
from ..services.finance_reconciliation import fill_today, prefetch_today


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--once', action='store_true', help='Run one check and exit')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    config = {key: getattr(Config, key) for key in dir(Config) if key.isupper()}
    ledger = FinanceAging(config)
    last_rate_slot = None
    last_prefetch_day = None
    while True:
        try:
            now = business_now()
            slot = (now.hour, now.minute)
            if slot == (3, 0) and now.date() != last_prefetch_day:
                last_prefetch_day = now.date()
                complete = prefetch_today(ledger.source, config, now.date())
                if args.once and not complete:
                    return 1
            rate_slot = (now.date(), slot)
            if slot in {(9, 30), (12, 0), (16, 0), (22, 0)} and rate_slot != last_rate_slot:
                last_rate_slot = rate_slot
                try:
                    ledger.backfill_bill_rates()
                except Exception:
                    logging.exception('Finance bill-rate backfill failed')
                    if args.once:
                        return 1
            if slot >= (9, 30):
                succeeded = fill_today(ledger.source, config)
                if args.once and not succeeded:
                    return 1
        except Exception:
            logging.exception('Finance reconciliation snapshot completion failed')
            if args.once:
                return 1
        if args.once:
            return 0
        now = business_now()
        sleep(60 - now.second - now.microsecond / 1000000)


if __name__ == '__main__':
    raise SystemExit(main())
