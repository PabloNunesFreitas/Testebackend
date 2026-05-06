from decimal import Decimal

import config


def calculate_discount(days, total):
    total = Decimal(str(total))
    if days >= config.DISCOUNT_THRESHOLD_WEEK:
        rate = Decimal(str(config.DISCOUNT_RATE_WEEK))
    elif days >= config.DISCOUNT_THRESHOLD_SHORT:
        rate = Decimal(str(config.DISCOUNT_RATE_SHORT))
    else:
        return Decimal("0")
    return total * rate


def calculate_late_fee(late_days, daily_rate):
    return Decimal(str(daily_rate)) * late_days * Decimal(str(config.LATE_FEE_MULTIPLIER))


def validate_rental_dates(start_date, end_date):
    if end_date <= start_date:
        raise ValueError("end_date deve ser posterior a start_date")
