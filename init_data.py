# Inicializa o banco com carros de exemplo cobrindo as três faixas de preço.
# Executar com: python manage.py shell < init_data.py

from decimal import Decimal

from rentals.models import Car

cars_data = [
    {"brand": "Toyota", "model": "Corolla", "year": 2020, "daily_rate": Decimal("180.00")},
    {"brand": "Honda", "model": "Civic", "year": 2021, "daily_rate": Decimal("220.00")},
    {"brand": "Ford", "model": "Mustang", "year": 2022, "daily_rate": Decimal("400.00")},
    {"brand": "Tesla", "model": "Model 3", "year": 2023, "daily_rate": Decimal("450.00")},
    {"brand": "BMW", "model": "X5", "year": 2021, "daily_rate": Decimal("550.00")},
    {"brand": "Audi", "model": "Q3", "year": 2024, "daily_rate": Decimal("600.00")},
]

for data in cars_data:
    Car.objects.get_or_create(**data, defaults={"available": True})

print("Carros de exemplo criados com sucesso!")
