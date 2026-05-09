from rest_framework import serializers

from .models import Car, Customer, Rental, RewardAccount, RewardTransaction


class CarSerializer(serializers.ModelSerializer):
    class Meta:
        model = Car
        fields = ["id", "brand", "model", "year", "daily_rate", "available", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = ["id", "name", "email", "created_at"]
        read_only_fields = fields


class RentalSerializer(serializers.ModelSerializer):
    class Meta:
        model = Rental
        fields = [
            "id", "car", "customer", "customer_name", "customer_email",
            "start_date", "end_date", "total_cost", "discount_applied",
            "returned", "actual_return_date", "late_fee", "points_awarded",
            "created_at", "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at", "points_awarded"]


class RentalCreateSerializer(serializers.Serializer):
    car_id = serializers.IntegerField()
    customer_name = serializers.CharField(max_length=200)
    customer_email = serializers.EmailField()
    days = serializers.IntegerField(min_value=1)


class RewardAccountSerializer(serializers.Serializer):
    customer_email = serializers.EmailField(source="customer.email")
    customer_name = serializers.CharField(source="customer.name")
    total_points = serializers.IntegerField(source="balance")
    tier = serializers.CharField()
    points_to_next_tier = serializers.IntegerField()
    lifetime_points_earned = serializers.IntegerField(source="lifetime_earned")
    lifetime_points_redeemed = serializers.IntegerField(source="lifetime_redeemed")


class RewardTransactionSerializer(serializers.ModelSerializer):
    rental_id = serializers.PrimaryKeyRelatedField(source="rental", read_only=True)
    timestamp = serializers.DateTimeField(source="created_at", read_only=True)

    class Meta:
        model = RewardTransaction
        fields = ["id", "type", "points", "reason", "rental_id", "timestamp"]


class ApplyRewardsSerializer(serializers.Serializer):
    rental_id = serializers.IntegerField()
    customer_email = serializers.EmailField()
    points_to_redeem = serializers.IntegerField(min_value=1)
