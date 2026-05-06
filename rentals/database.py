from django.db.models import Count, Q, Sum

from .models import Car, Rental


def get_all_cars():
    return Car.objects.all()


def get_available_cars():
    return Car.objects.filter(available=True)


def get_car_by_id(car_id):
    return Car.objects.filter(pk=car_id).first()


def create_rental(car_id, customer_name, customer_email, start_date, end_date, total_cost):
    return Rental.objects.create(
        car_id=car_id,
        customer_name=customer_name,
        customer_email=customer_email,
        start_date=start_date,
        end_date=end_date,
        total_cost=total_cost,
    )


def get_rental_by_id(rental_id):
    return Rental.objects.filter(pk=rental_id).select_related("car").first()


def get_all_rentals():
    return Rental.objects.select_related("car").all()


def get_customer_rentals(customer_email):
    return Rental.objects.select_related("car").filter(customer_email__iexact=customer_email)


def update_rental(rental):
    rental.save()
    return rental


def update_car(car):
    car.save()
    return car


def get_rental_stats():
    rental_stats = Rental.objects.aggregate(
        total_rentals=Count("id"),
        active_rentals=Count("id", filter=Q(returned=False)),
        total_revenue=Sum("total_cost"),
    )
    car_stats = Car.objects.aggregate(
        total_cars=Count("id"),
        available_cars=Count("id", filter=Q(available=True)),
    )
    return {
        "total_rentals": rental_stats["total_rentals"] or 0,
        "active_rentals": rental_stats["active_rentals"] or 0,
        "available_cars": car_stats["available_cars"] or 0,
        "total_cars": car_stats["total_cars"] or 0,
        "total_revenue": float(rental_stats["total_revenue"] or 0),
    }
