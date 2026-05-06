from decimal import Decimal

from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import database
from .serializers import CarSerializer, RentalCreateSerializer, RentalSerializer
from .utils import calculate_discount, calculate_late_fee


@api_view(["GET"])
def index(request):
    return Response({"message": "Welcome to Car Rental API"})


@api_view(["GET"])
def get_cars(request):
    cars = database.get_available_cars()
    return Response({"cars": CarSerializer(cars, many=True).data})


@api_view(["GET"])
def get_car(request, car_id):
    car = database.get_car_by_id(car_id)
    if car is None:
        return Response({"error": "Car not found"}, status=status.HTTP_404_NOT_FOUND)
    return Response(CarSerializer(car).data)


@api_view(["POST"])
def create_rental(request):
    serializer = RentalCreateSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    data = serializer.validated_data
    car = database.get_car_by_id(data["car_id"])
    if car is None:
        return Response({"error": "Car not found"}, status=status.HTTP_404_NOT_FOUND)
    if not car.available:
        return Response({"error": "Car is not available"}, status=status.HTTP_400_BAD_REQUEST)

    days = data["days"]
    gross = car.daily_rate * days
    discount = calculate_discount(days, gross)
    total = (gross - discount).quantize(Decimal("0.01"))

    start = timezone.now()
    end = start + timezone.timedelta(days=days)

    rental = database.create_rental(
        car_id=car.id,
        customer_name=data["customer_name"],
        customer_email=data["customer_email"],
        start_date=start,
        end_date=end,
        total_cost=total,
    )

    car.available = False
    database.update_car(car)

    return Response(RentalSerializer(rental).data, status=status.HTTP_201_CREATED)


@api_view(["POST"])
def return_rental(request, rental_id):
    rental = database.get_rental_by_id(rental_id)
    if rental is None:
        return Response({"error": "Rental not found"}, status=status.HTTP_404_NOT_FOUND)
    if rental.returned:
        return Response({"error": "Car already returned"}, status=status.HTTP_400_BAD_REQUEST)

    rental.returned = True
    rental.actual_return_date = timezone.now()

    if rental.actual_return_date > rental.end_date:
        late_days = (rental.actual_return_date - rental.end_date).days or 1
        rental.late_fee = calculate_late_fee(late_days, rental.car.daily_rate).quantize(Decimal("0.01"))
        rental.total_cost = rental.total_cost + rental.late_fee

    database.update_rental(rental)

    car = rental.car
    car.available = True
    database.update_car(car)

    return Response(
        {"message": "Car returned successfully", "rental": RentalSerializer(rental).data}
    )


@api_view(["GET"])
def get_rentals(request):
    rentals = database.get_all_rentals()
    return Response({"rentals": RentalSerializer(rentals, many=True).data})


@api_view(["GET"])
def get_customer_rentals(request, customer_email):
    rentals = database.get_customer_rentals(customer_email)
    return Response({"rentals": RentalSerializer(rentals, many=True).data})


@api_view(["GET"])
def get_stats(request):
    return Response(database.get_rental_stats())
