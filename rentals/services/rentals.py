from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from ..models import Customer, Rental
from ..utils import calculate_discount, calculate_late_fee
from .rewards import grant_points_for_rental


class RentalError(Exception):
    pass


@transaction.atomic
def create_rental(*, car, customer_name, customer_email, days):
    if not car.available:
        raise RentalError("Car is not available")

    customer = Customer.get_or_create_for(customer_email, customer_name)

    daily_rate = car.daily_rate
    gross = daily_rate * days
    discount = calculate_discount(days, gross)
    total = (gross - discount).quantize(Decimal("0.01"))

    start = timezone.now()
    end = start + timezone.timedelta(days=days)

    rental = Rental.objects.create(
        car=car,
        customer=customer,
        customer_name=customer_name,
        customer_email=customer_email,
        start_date=start,
        end_date=end,
        total_cost=total,
        discount_applied=discount.quantize(Decimal("0.01")),
    )

    car.available = False
    car.save(update_fields=["available", "updated_at"])

    return rental


@transaction.atomic
def return_rental(rental):
    if rental.returned:
        raise RentalError("Car already returned")

    rental.returned = True
    rental.actual_return_date = timezone.now()

    if rental.actual_return_date > rental.end_date:
        late_days = (rental.actual_return_date - rental.end_date).days or 1
        rental.late_fee = calculate_late_fee(late_days, rental.car.daily_rate).quantize(Decimal("0.01"))
        rental.total_cost = rental.total_cost + rental.late_fee

    rental.save()

    car = rental.car
    car.available = True
    car.save(update_fields=["available", "updated_at"])

    breakdown = grant_points_for_rental(rental)
    return rental, breakdown
