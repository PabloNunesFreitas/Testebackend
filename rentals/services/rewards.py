from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction

import config

from ..models import Customer, RewardAccount, RewardTransaction


@dataclass
class PointsBreakdown:
    base: int
    category_bonus: int
    duration_bonus: int
    on_time_bonus: int
    multiplier: Decimal
    total: int

    def as_dict(self):
        return {
            "base": self.base,
            "category_bonus": self.category_bonus,
            "duration_bonus": self.duration_bonus,
            "on_time_bonus": self.on_time_bonus,
            "multiplier": float(self.multiplier),
            "total": self.total,
        }


def _category_bonus_per_day(daily_rate):
    rate = Decimal(daily_rate)
    if rate >= config.REWARD_PREMIUM_DAILY_RATE:
        return config.REWARD_PREMIUM_BONUS_PER_DAY
    if rate >= config.REWARD_STANDARD_DAILY_RATE:
        return config.REWARD_STANDARD_BONUS_PER_DAY
    return 0


def _duration_bonus(days):
    if days >= config.REWARD_EXTRA_LONG_RENTAL_DAYS:
        return config.REWARD_EXTRA_LONG_RENTAL_BONUS
    if days >= config.REWARD_LONG_RENTAL_DAYS:
        return config.REWARD_LONG_RENTAL_BONUS
    return 0


def calculate_points(rental, multiplier=Decimal("1")):
    days = rental.rental_days
    base = config.REWARD_POINTS_PER_DAY * days
    category_bonus = _category_bonus_per_day(rental.car.daily_rate) * days
    duration_bonus = _duration_bonus(days)
    on_time_bonus = config.REWARD_ON_TIME_RETURN_BONUS if rental.returned_on_time else 0

    subtotal = base + category_bonus + duration_bonus + on_time_bonus
    total = int(
        (Decimal(subtotal) * Decimal(multiplier)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )

    return PointsBreakdown(
        base=base,
        category_bonus=category_bonus,
        duration_bonus=duration_bonus,
        on_time_bonus=on_time_bonus,
        multiplier=Decimal(multiplier),
        total=total,
    )


def get_or_create_account(customer):
    account, _ = RewardAccount.objects.get_or_create(customer=customer)
    return account


def get_account_by_email(email):
    customer = Customer.objects.filter(email__iexact=email).first()
    if not customer:
        return None
    return get_or_create_account(customer)


@transaction.atomic
def grant_points_for_rental(rental):
    if rental.points_awarded:
        return None
    if not rental.returned:
        raise ValueError("Pontos só podem ser concedidos após devolução do carro.")

    customer = rental.customer or Customer.get_or_create_for(rental.customer_email, rental.customer_name)
    if rental.customer_id != customer.id:
        rental.customer = customer

    RewardAccount.objects.get_or_create(customer=customer)
    account = RewardAccount.objects.select_for_update().get(customer=customer)
    breakdown = calculate_points(rental, multiplier=account.tier_multiplier)

    if breakdown.total <= 0:
        rental.points_awarded = True
        rental.save(update_fields=["points_awarded", "customer", "updated_at"])
        return breakdown

    account.balance += breakdown.total
    account.lifetime_earned += breakdown.total
    account.save(update_fields=["balance", "lifetime_earned", "updated_at"])

    RewardTransaction.objects.create(
        account=account,
        type=RewardTransaction.EARNED,
        points=breakdown.total,
        reason=_build_earn_reason(rental, breakdown),
        rental=rental,
    )

    rental.points_awarded = True
    rental.save(update_fields=["points_awarded", "customer", "updated_at"])
    return breakdown


def _build_earn_reason(rental, breakdown):
    days = rental.rental_days
    on_time = "devolução pontual" if rental.returned_on_time else "devolução atrasada"
    return f"Locação #{rental.id} - {days} dia(s) com {on_time}"


@transaction.atomic
def redeem_points(rental, customer_email, points_to_redeem):
    if points_to_redeem < config.REWARD_MIN_REDEMPTION:
        raise ValueError(f"Resgate mínimo de {config.REWARD_MIN_REDEMPTION} pontos.")
    if points_to_redeem % config.REWARD_MIN_REDEMPTION != 0:
        raise ValueError(f"Resgate em múltiplos de {config.REWARD_MIN_REDEMPTION} pontos.")
    if rental.returned:
        raise ValueError("Não é possível resgatar pontos em locação já devolvida.")
    if rental.customer_email.lower() != customer_email.lower():
        raise ValueError("Cliente não corresponde à locação informada.")

    account = get_account_by_email(customer_email)
    if not account:
        raise ValueError("Cliente não possui conta de recompensas.")

    account = RewardAccount.objects.select_for_update().get(pk=account.pk)
    if account.balance < points_to_redeem:
        raise ValueError("Saldo de pontos insuficiente.")

    discount = (Decimal(points_to_redeem) * Decimal(str(config.REWARD_REDEMPTION_RATIO))).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    if discount > rental.total_cost:
        discount = rental.total_cost

    account.balance -= points_to_redeem
    account.lifetime_redeemed += points_to_redeem
    account.save(update_fields=["balance", "lifetime_redeemed", "updated_at"])

    rental.discount_applied = (rental.discount_applied or Decimal("0")) + discount
    rental.total_cost = rental.total_cost - discount
    rental.save(update_fields=["discount_applied", "total_cost", "updated_at"])

    RewardTransaction.objects.create(
        account=account,
        type=RewardTransaction.REDEEMED,
        points=-points_to_redeem,
        reason=f"Desconto na locação #{rental.id}",
        rental=rental,
    )

    return {"discount": discount, "remaining_balance": account.balance}
