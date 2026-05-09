from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from rentals.models import Rental, RewardAccount

from .factories import make_car


class CarsAPITestCase(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_list_only_available_cars(self):
        make_car(brand="A", model="1", available=True)
        make_car(brand="B", model="2", available=False)

        response = self.client.get("/api/cars/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["cars"]), 1)
        self.assertEqual(response.data["cars"][0]["brand"], "A")

    def test_get_car_detail(self):
        car = make_car()
        response = self.client.get(f"/api/cars/{car.id}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["brand"], "Toyota")

    def test_get_car_not_found(self):
        response = self.client.get("/api/cars/9999/")
        self.assertEqual(response.status_code, 404)


class RentalsAPITestCase(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_create_rental_marks_car_unavailable(self):
        car = make_car(daily_rate="200.00")

        response = self.client.post(
            "/api/rentals/create/",
            {"car_id": car.id, "customer_name": "João", "customer_email": "joao@example.com", "days": 5},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        car.refresh_from_db()
        self.assertFalse(car.available)

    def test_create_rental_applies_short_discount(self):
        car = make_car(daily_rate="100.00")

        response = self.client.post(
            "/api/rentals/create/",
            {"car_id": car.id, "customer_name": "X", "customer_email": "x@y.com", "days": 5},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        rental = Rental.objects.get(pk=response.data["id"])
        self.assertEqual(rental.total_cost, Decimal("475.00"))

    def test_create_rental_applies_week_discount(self):
        car = make_car(daily_rate="100.00")

        response = self.client.post(
            "/api/rentals/create/",
            {"car_id": car.id, "customer_name": "X", "customer_email": "x@y.com", "days": 10},
            format="json",
        )

        rental = Rental.objects.get(pk=response.data["id"])
        self.assertEqual(rental.total_cost, Decimal("900.00"))

    def test_create_rental_unavailable_car(self):
        car = make_car(available=False)
        response = self.client.post(
            "/api/rentals/create/",
            {"car_id": car.id, "customer_name": "X", "customer_email": "x@y.com", "days": 1},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_create_rental_invalid_payload(self):
        response = self.client.post("/api/rentals/create/", {}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_return_rental_makes_car_available_and_grants_points(self):
        car = make_car(daily_rate="200.00")
        create = self.client.post(
            "/api/rentals/create/",
            {"car_id": car.id, "customer_name": "X", "customer_email": "x@y.com", "days": 1},
            format="json",
        )
        rental_id = create.data["id"]

        response = self.client.post(f"/api/rentals/{rental_id}/return/")

        self.assertEqual(response.status_code, 200)
        car.refresh_from_db()
        self.assertTrue(car.available)
        self.assertTrue(RewardAccount.objects.filter(customer__email="x@y.com").exists())

    def test_return_already_returned(self):
        car = make_car()
        create = self.client.post(
            "/api/rentals/create/",
            {"car_id": car.id, "customer_name": "X", "customer_email": "x@y.com", "days": 1},
            format="json",
        )
        rental_id = create.data["id"]
        self.client.post(f"/api/rentals/{rental_id}/return/")

        response = self.client.post(f"/api/rentals/{rental_id}/return/")
        self.assertEqual(response.status_code, 400)

    def test_customer_rentals_case_insensitive(self):
        car = make_car()
        self.client.post(
            "/api/rentals/create/",
            {"car_id": car.id, "customer_name": "X", "customer_email": "Joao@Example.com", "days": 1},
            format="json",
        )

        response = self.client.get("/api/rentals/customer/joao@example.com/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["rentals"]), 1)

    def test_stats(self):
        car = make_car()
        self.client.post(
            "/api/rentals/create/",
            {"car_id": car.id, "customer_name": "X", "customer_email": "x@y.com", "days": 1},
            format="json",
        )

        response = self.client.get("/api/stats/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["total_rentals"], 1)
        self.assertEqual(response.data["active_rentals"], 1)
        self.assertEqual(response.data["total_cars"], 1)
        self.assertEqual(response.data["available_cars"], 0)
