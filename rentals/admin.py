from django.contrib import admin

from .models import Car, Customer, Rental, RewardAccount, RewardTransaction


@admin.register(Car)
class CarAdmin(admin.ModelAdmin):
    list_display = ["brand", "model", "year", "daily_rate", "available"]
    list_filter = ["available", "brand"]
    search_fields = ["brand", "model"]


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ["name", "email", "created_at"]
    search_fields = ["name", "email"]


@admin.register(Rental)
class RentalAdmin(admin.ModelAdmin):
    list_display = ["id", "car", "customer_name", "customer_email", "start_date", "end_date", "returned", "points_awarded"]
    list_filter = ["returned", "points_awarded", "start_date"]
    search_fields = ["customer_name", "customer_email"]
    date_hierarchy = "start_date"
    autocomplete_fields = ["customer"]


class RewardTransactionInline(admin.TabularInline):
    model = RewardTransaction
    extra = 0
    readonly_fields = ["type", "points", "reason", "rental", "created_at"]
    can_delete = False
    ordering = ["-created_at"]


@admin.register(RewardAccount)
class RewardAccountAdmin(admin.ModelAdmin):
    list_display = ["customer", "balance", "lifetime_earned", "lifetime_redeemed", "tier"]
    search_fields = ["customer__name", "customer__email"]
    readonly_fields = ["lifetime_earned", "lifetime_redeemed", "created_at", "updated_at"]
    inlines = [RewardTransactionInline]

    @admin.display(description="Tier")
    def tier(self, obj):
        return obj.tier


@admin.register(RewardTransaction)
class RewardTransactionAdmin(admin.ModelAdmin):
    list_display = ["id", "account", "type", "points", "reason", "rental", "created_at"]
    list_filter = ["type", "created_at"]
    search_fields = ["account__customer__email", "reason"]
    readonly_fields = ["account", "type", "points", "reason", "rental", "created_at"]
