from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from rentals.models import RewardAccount

from .factories import make_car


class RewardsAPIBase(TestCase):
    def setUp(self):
        self.client = APIClient()

    def _create_and_return(self, car, *, email="x@y.com", name="X", days=1):
        create = self.client.post(
            "/api/rentals/create/",
            {"car_id": car.id, "customer_name": name, "customer_email": email, "days": days},
            format="json",
        )
        rental_id = create.data["id"]
        self.client.post(f"/api/rentals/{rental_id}/return/")
        return rental_id


class CustomerRewardsTestCase(RewardsAPIBase):
    def test_get_balance_after_rental(self):
        car = make_car(daily_rate="600.00")
        self._create_and_return(car, days=8)

        response = self.client.get("/api/rewards/customer/x@y.com/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["customer_email"], "x@y.com")
        self.assertEqual(response.data["total_points"], 235)
        self.assertEqual(response.data["tier"], "Bronze")
        self.assertEqual(response.data["points_to_next_tier"], 500 - 235)
        self.assertEqual(response.data["lifetime_points_earned"], 235)

    def test_unknown_customer_returns_404(self):
        response = self.client.get("/api/rewards/customer/missing@example.com/")
        self.assertEqual(response.status_code, 404)


class RewardsHistoryTestCase(RewardsAPIBase):
    def test_history_returns_transactions(self):
        car = make_car(daily_rate="600.00")
        rental_id = self._create_and_return(car, days=8)

        response = self.client.get("/api/rewards/customer/x@y.com/history/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["customer_email"], "x@y.com")
        self.assertEqual(len(response.data["transactions"]), 1)
        tx = response.data["transactions"][0]
        self.assertEqual(tx["type"], "earned")
        self.assertEqual(tx["points"], 235)
        self.assertEqual(tx["rental_id"], rental_id)

    def test_history_filter_by_type(self):
        car = make_car(daily_rate="600.00")
        self._create_and_return(car, days=8)

        response = self.client.get("/api/rewards/customer/x@y.com/history/?type=redeemed")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["transactions"], [])


class ApplyRewardsTestCase(RewardsAPIBase):
    def _earn_balance(self, balance_target):
        car = make_car(daily_rate="600.00")
        self._create_and_return(car, days=14)
        account = RewardAccount.objects.get()
        account.balance = balance_target
        account.save()
        return account

    def test_redeem_applies_discount_to_active_rental(self):
        self._earn_balance(400)
        new_car = make_car(daily_rate="200.00", model="Yaris")
        create = self.client.post(
            "/api/rentals/create/",
            {"car_id": new_car.id, "customer_name": "X", "customer_email": "x@y.com", "days": 3},
            format="json",
        )
        rental_id = create.data["id"]
        original_total = Decimal(str(create.data["total_cost"]))

        response = self.client.post(
            "/api/rewards/apply/",
            {"rental_id": rental_id, "customer_email": "x@y.com", "points_to_redeem": 200},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["discount_applied"], 100.0)
        self.assertEqual(response.data["remaining_points"], 200)
        self.assertEqual(
            Decimal(str(response.data["rental"]["total_cost"])),
            original_total - Decimal("100.00"),
        )

    def test_redeem_insufficient_balance(self):
        self._earn_balance(50)
        new_car = make_car(daily_rate="200.00", model="Yaris")
        create = self.client.post(
            "/api/rentals/create/",
            {"car_id": new_car.id, "customer_name": "X", "customer_email": "x@y.com", "days": 3},
            format="json",
        )

        response = self.client.post(
            "/api/rewards/apply/",
            {"rental_id": create.data["id"], "customer_email": "x@y.com", "points_to_redeem": 100},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_redeem_invalid_rental(self):
        response = self.client.post(
            "/api/rewards/apply/",
            {"rental_id": 9999, "customer_email": "x@y.com", "points_to_redeem": 100},
            format="json",
        )
        self.assertEqual(response.status_code, 404)
