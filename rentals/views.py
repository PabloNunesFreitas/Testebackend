from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import database
from .serializers import CarSerializer, RentalCreateSerializer, RentalSerializer
from .services import rentals as rental_service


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

    try:
        rental = rental_service.create_rental(
            car=car,
            customer_name=data["customer_name"],
            customer_email=data["customer_email"],
            days=data["days"],
        )
    except rental_service.RentalError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    return Response(RentalSerializer(rental).data, status=status.HTTP_201_CREATED)


@api_view(["POST"])
def return_rental(request, rental_id):
    rental = database.get_rental_by_id(rental_id)
    if rental is None:
        return Response({"error": "Rental not found"}, status=status.HTTP_404_NOT_FOUND)

    try:
        rental, breakdown = rental_service.return_rental(rental)
    except rental_service.RentalError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    payload = {
        "message": "Car returned successfully",
        "rental": RentalSerializer(rental).data,
    }
    if breakdown:
        payload["points_awarded"] = breakdown.as_dict()
    return Response(payload)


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
