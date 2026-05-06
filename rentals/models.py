from decimal import Decimal

from django.core.validators import EmailValidator, MinValueValidator
from django.db import models

import config


class Car(models.Model):
    brand = models.CharField(max_length=100)
    model = models.CharField(max_length=100)
    year = models.IntegerField(validators=[MinValueValidator(1900)])
    daily_rate = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    available = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "cars"
        ordering = ["brand", "model"]

    def __str__(self):
        return f"{self.brand} {self.model} ({self.year})"


class Customer(models.Model):
    email = models.EmailField(unique=True, validators=[EmailValidator()])
    name = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "customers"
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} <{self.email}>"

    @classmethod
    def get_or_create_for(cls, email, name):
        existing = cls.objects.filter(email__iexact=email).first()
        if existing:
            if name and existing.name != name:
                existing.name = name
                existing.save(update_fields=["name", "updated_at"])
            return existing
        return cls.objects.create(email=email, name=name)


class Rental(models.Model):
    car = models.ForeignKey(Car, on_delete=models.CASCADE, related_name="rentals")
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, related_name="rentals", null=True, blank=True
    )
    customer_name = models.CharField(max_length=200)
    customer_email = models.EmailField(validators=[EmailValidator()])
    start_date = models.DateTimeField()
    end_date = models.DateTimeField()
    total_cost = models.DecimalField(max_digits=10, decimal_places=2)
    discount_applied = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0"))
    returned = models.BooleanField(default=False)
    actual_return_date = models.DateTimeField(null=True, blank=True)
    late_fee = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    points_awarded = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "rentals"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Rental {self.id} - {self.customer_name}"

    @property
    def rental_days(self):
        delta = self.end_date - self.start_date
        return max(delta.days, 1)

    @property
    def returned_on_time(self):
        if not self.actual_return_date:
            return False
        return self.actual_return_date <= self.end_date


class RewardAccount(models.Model):
    customer = models.OneToOneField(Customer, on_delete=models.CASCADE, related_name="reward_account")
    balance = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    lifetime_earned = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    lifetime_redeemed = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "reward_accounts"

    def __str__(self):
        return f"RewardAccount({self.customer.email}, balance={self.balance})"

    @property
    def tier(self):
        if self.balance >= config.REWARD_TIER_GOLD_MIN:
            return "Ouro"
        if self.balance >= config.REWARD_TIER_SILVER_MIN:
            return "Prata"
        return "Bronze"

    @property
    def tier_multiplier(self):
        return Decimal(str(config.REWARD_TIER_MULTIPLIERS[self.tier]))

    @property
    def points_to_next_tier(self):
        if self.balance >= config.REWARD_TIER_GOLD_MIN:
            return 0
        if self.balance >= config.REWARD_TIER_SILVER_MIN:
            return config.REWARD_TIER_GOLD_MIN - self.balance
        return config.REWARD_TIER_SILVER_MIN - self.balance


class RewardTransaction(models.Model):
    EARNED = "earned"
    REDEEMED = "redeemed"
    TYPES = [(EARNED, "Earned"), (REDEEMED, "Redeemed")]

    account = models.ForeignKey(RewardAccount, on_delete=models.CASCADE, related_name="transactions")
    type = models.CharField(max_length=10, choices=TYPES)
    points = models.IntegerField()
    reason = models.CharField(max_length=255)
    rental = models.ForeignKey(
        Rental, on_delete=models.SET_NULL, related_name="reward_transactions", null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "reward_transactions"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["account", "-created_at"])]

    def __str__(self):
        return f"{self.type} {self.points}pts ({self.reason})"
