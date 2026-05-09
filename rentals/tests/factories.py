from decimal import Decimal

from django.utils import timezone

from rentals.models import Car, Customer, Rental


def make_car(daily_rate="200.00", brand="Toyota", model="Corolla", year=2022, available=True):
    return Car.objects.create(
        brand=brand,
        model=model,
        year=year,
        daily_rate=Decimal(str(daily_rate)),
        available=available,
    )


def make_customer(email="cliente@example.com", name="Cliente Teste"):
    return Customer.objects.create(email=email, name=name)


def make_rental(car, *, days=5, customer_email="cliente@example.com", customer_name="Cliente Teste",
                start_offset_days=0, end_offset_days=None):
    start = timezone.now() + timezone.timedelta(days=start_offset_days)
    end = start + timezone.timedelta(days=end_offset_days if end_offset_days is not None else days)
    customer = Customer.get_or_create_for(customer_email, customer_name)
    return Rental.objects.create(
        car=car,
        customer=customer,
        customer_name=customer_name,
        customer_email=customer_email,
        start_date=start,
        end_date=end,
        total_cost=Decimal(str(car.daily_rate)) * days,
    )
