from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from rentals.models import RewardAccount, RewardTransaction
from rentals.services import rewards as rewards_service

from .factories import make_car, make_rental


class PointsCalculationTestCase(TestCase):
    def test_economy_short_rental_only_base_points(self):
        car = make_car(daily_rate="180.00")
        rental = make_rental(car, days=2)
        rental.actual_return_date = rental.end_date

        breakdown = rewards_service.calculate_points(rental)

        self.assertEqual(breakdown.base, 20)
        self.assertEqual(breakdown.category_bonus, 0)
        self.assertEqual(breakdown.duration_bonus, 0)
        self.assertEqual(breakdown.on_time_bonus, 25)
        self.assertEqual(breakdown.total, 45)

    def test_standard_category_bonus(self):
        car = make_car(daily_rate="350.00")
        rental = make_rental(car, days=4)
        rental.actual_return_date = rental.end_date

        breakdown = rewards_service.calculate_points(rental)

        self.assertEqual(breakdown.category_bonus, 5 * 4)

    def test_premium_category_bonus(self):
        car = make_car(daily_rate="600.00")
        rental = make_rental(car, days=3)
        rental.actual_return_date = rental.end_date

        breakdown = rewards_service.calculate_points(rental)

        self.assertEqual(breakdown.category_bonus, 10 * 3)

    def test_long_rental_bonus_seven_days(self):
        car = make_car(daily_rate="180.00")
        rental = make_rental(car, days=7)
        rental.actual_return_date = rental.end_date

        breakdown = rewards_service.calculate_points(rental)

        self.assertEqual(breakdown.duration_bonus, 50)

    def test_extra_long_rental_bonus_fourteen_days(self):
        car = make_car(daily_rate="180.00")
        rental = make_rental(car, days=14)
        rental.actual_return_date = rental.end_date

        breakdown = rewards_service.calculate_points(rental)

        self.assertEqual(breakdown.duration_bonus, 150)

    def test_late_return_no_on_time_bonus(self):
        car = make_car(daily_rate="180.00")
        rental = make_rental(car, days=3)
        rental.actual_return_date = rental.end_date + timezone.timedelta(days=2)

        breakdown = rewards_service.calculate_points(rental)

        self.assertEqual(breakdown.on_time_bonus, 0)

    def test_feature_md_example_audi_q3_premium_eight_days(self):
        car = make_car(daily_rate="600.00", brand="Audi", model="Q3")
        rental = make_rental(car, days=8)
        rental.actual_return_date = rental.end_date

        breakdown = rewards_service.calculate_points(rental)

        self.assertEqual(breakdown.base, 80)
        self.assertEqual(breakdown.category_bonus, 80)
        self.assertEqual(breakdown.duration_bonus, 50)
        self.assertEqual(breakdown.on_time_bonus, 25)
        self.assertEqual(breakdown.total, 235)

    def test_feature_md_example_with_silver_multiplier(self):
        car = make_car(daily_rate="600.00")
        rental = make_rental(car, days=8)
        rental.actual_return_date = rental.end_date

        breakdown = rewards_service.calculate_points(rental, multiplier=Decimal("1.25"))

        self.assertEqual(breakdown.total, 294)


class GrantPointsTestCase(TestCase):
    def _return(self, rental, on_time=True):
        rental.returned = True
        if on_time:
            rental.actual_return_date = rental.end_date - timezone.timedelta(hours=1)
        else:
            rental.actual_return_date = rental.end_date + timezone.timedelta(days=1)
        rental.save()

    def test_grant_creates_account_and_transaction(self):
        car = make_car(daily_rate="180.00")
        rental = make_rental(car, days=3)
        self._return(rental)

        breakdown = rewards_service.grant_points_for_rental(rental)
        rental.refresh_from_db()

        self.assertEqual(breakdown.total, 55)
        self.assertTrue(rental.points_awarded)
        self.assertEqual(RewardAccount.objects.count(), 1)
        self.assertEqual(RewardTransaction.objects.count(), 1)

        account = RewardAccount.objects.get()
        self.assertEqual(account.balance, 55)
        self.assertEqual(account.lifetime_earned, 55)

    def test_grant_is_idempotent(self):
        car = make_car(daily_rate="180.00")
        rental = make_rental(car, days=3)
        self._return(rental)

        rewards_service.grant_points_for_rental(rental)
        result = rewards_service.grant_points_for_rental(rental)

        self.assertIsNone(result)
        self.assertEqual(RewardTransaction.objects.count(), 1)

    def test_grant_requires_returned_rental(self):
        car = make_car(daily_rate="180.00")
        rental = make_rental(car, days=3)

        with self.assertRaises(ValueError):
            rewards_service.grant_points_for_rental(rental)

    def test_tier_multiplier_applies_after_threshold(self):
        car = make_car(daily_rate="600.00")
        first = make_rental(car, days=8)
        self._return(first)
        rewards_service.grant_points_for_rental(first)

        account = RewardAccount.objects.get()
        account.balance = 600
        account.lifetime_earned = 600
        account.save()
        self.assertEqual(account.tier, "Prata")

        car2 = make_car(daily_rate="600.00", model="Q5")
        second = make_rental(car2, days=8)
        self._return(second)
        rewards_service.grant_points_for_rental(second)

        account.refresh_from_db()
        self.assertEqual(account.balance, 600 + 294)


class RedemptionTestCase(TestCase):
    def _setup_account_with_balance(self, balance):
        car = make_car(daily_rate="600.00")
        rental = make_rental(car, days=14)
        rental.returned = True
        rental.actual_return_date = rental.end_date
        rental.save()
        rewards_service.grant_points_for_rental(rental)

        account = RewardAccount.objects.get()
        account.balance = balance
        account.lifetime_earned = max(account.lifetime_earned, balance)
        account.save()
        return account

    def test_redeem_applies_discount_and_debits(self):
        self._setup_account_with_balance(500)
        car = make_car(daily_rate="200.00", model="Yaris")
        active_rental = make_rental(car, days=3)

        result = rewards_service.redeem_points(active_rental, "cliente@example.com", 200)
        active_rental.refresh_from_db()

        self.assertEqual(result["discount"], Decimal("100.00"))
        self.assertEqual(active_rental.discount_applied, Decimal("100.00"))
        self.assertEqual(result["remaining_balance"], 300)

    def test_redeem_below_minimum_raises(self):
        self._setup_account_with_balance(500)
        car = make_car(daily_rate="200.00", model="Yaris")
        active_rental = make_rental(car, days=3)

        with self.assertRaises(ValueError):
            rewards_service.redeem_points(active_rental, "cliente@example.com", 50)

    def test_redeem_insufficient_balance_raises(self):
        self._setup_account_with_balance(50)
        car = make_car(daily_rate="200.00", model="Yaris")
        active_rental = make_rental(car, days=3)

        with self.assertRaises(ValueError):
            rewards_service.redeem_points(active_rental, "cliente@example.com", 100)

    def test_redeem_on_returned_rental_raises(self):
        self._setup_account_with_balance(500)
        car = make_car(daily_rate="200.00", model="Yaris")
        rental = make_rental(car, days=3)
        rental.returned = True
        rental.save()

        with self.assertRaises(ValueError):
            rewards_service.redeem_points(rental, "cliente@example.com", 100)

    def test_redeem_wrong_customer_raises(self):
        self._setup_account_with_balance(500)
        car = make_car(daily_rate="200.00", model="Yaris")
        rental = make_rental(car, days=3, customer_email="outro@example.com", customer_name="Outro")

        with self.assertRaises(ValueError):
            rewards_service.redeem_points(rental, "cliente@example.com", 100)
