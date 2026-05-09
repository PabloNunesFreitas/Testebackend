# Implementação — Sistema de Recompensas

Candidato: Pablo Nunes Freitas
Branch: `feature/rewards-system`

## Visão geral

A entrega cobre a feature solicitada (recompensas para clientes) e também passa por uma rodada de refatoração do código existente, que tinha bugs e padrões custosos. Mantive compatibilidade com os endpoints já documentados no README e fiz o sistema de pontos se integrar de forma transparente ao fluxo de devolução.

## Decisões de design

### 1. Esquema do banco

Optei por **modelar `Customer` como entidade própria**, em vez de manter o cliente apenas como string em `Rental`. As razões:

- Permite consolidar histórico (locações + recompensas) por pessoa, mesmo que o nome venha grafado de forma ligeiramente diferente em cada locação.
- Email já era a chave natural usada nas consultas (`/rentals/customer/{email}/`), então transformei em `unique` e fiz lookups case-insensitive (`iexact`).
- Mantive os campos `customer_name` / `customer_email` em `Rental` como cache/legado, garantindo retrocompat com o serializer e payloads antigos. A FK `Rental.customer` é populada automaticamente no `create_rental` e no `grant_points_for_rental` (caso o registro venha de seed antigo).

Modelos novos:

- `Customer(email unique, name)` — entidade do cliente.
- `RewardAccount(customer 1-1, balance, lifetime_earned, lifetime_redeemed)` — saldo e métricas de vida. O `tier` é uma `@property` calculada a partir do saldo atual; não armazeno para evitar drift entre `balance` e `tier`.
- `RewardTransaction(account FK, type, points, reason, rental FK nullable, created_at)` — log imutável (somente leitura no admin), com índice composto `(account, -created_at)` para o histórico paginável.

Acrescentei também a `Rental` os campos `discount_applied` (rastreio de desconto por resgate), `points_awarded` (flag de idempotência para a concessão automática) e o status correto do `late_fee` na devolução.

### 2. Arquitetura

Separei a lógica em camadas:

```
rentals/
├── models.py          # entidades + propriedades de domínio (tier, dias, on_time)
├── database.py        # camada fina sobre o ORM (substituiu Python loops por filter/aggregate)
├── services/
│   ├── rentals.py     # criar/devolver locação (transação + integração com rewards)
│   └── rewards.py     # cálculo de pontos, concessão idempotente, resgate
├── views.py           # apenas tradução HTTP <-> serviços
├── serializers.py     # validação e formato de saída
└── admin.py           # CRUD admin + inline de transações
```

Maior preocupação ao implementar: **garantir consistência**. A concessão de pontos roda dentro de `transaction.atomic` com `select_for_update` sobre a `RewardAccount` e checa a flag `points_awarded` antes de creditar — isso evita que duas requisições paralelas de "return" creditem duas vezes a mesma locação.

Cálculo de pontos: parametrizei tudo via `config.py` (cumprindo o TODO original do arquivo). Cada bônus é uma função pequena e testável (`_category_bonus_per_day`, `_duration_bonus`). O resultado é entregue como `dataclass PointsBreakdown`, o que tornou os testes mais expressivos — eu testo cada bônus isoladamente em vez de só o total.

### 3. Integração

A concessão de pontos foi colada ao `return_rental` no service layer (`services/rentals.py::return_rental`). A view só fala com o service e devolve o `PointsBreakdown` no payload de resposta como `points_awarded`. Isso me permite manter a API pública estável (`POST /api/rentals/{id}/return/`) e ainda assim entregar a informação dos pontos no mesmo round-trip.

Retrocompatibilidade:

- Endpoints antigos preservados; só corrigi a rota `rentals/create` que estava sem barra final no `urls.py` (inconsistente com README/testes).
- `customer_name` e `customer_email` continuam no payload de `Rental`.
- Adicionei `customer` (FK) como leitura adicional, sem quebrar consumidores existentes.

## Bugs e refatorações no código existente

| Local | Problema | Correção |
|---|---|---|
| [rentals/views.py:59 (versão original)](rentals/views.py) | `total_cost = daily_rate * days` referenciava variável inexistente | Movido para `services/rentals.py` usando `car.daily_rate` |
| [rentals/urls.py:9 (versão original)](rentals/urls.py) | `'rentals/create'` sem barra final | Corrigido para `rentals/create/` |
| [rentals/database.py](rentals/database.py) | Filtros e agregados feitos em loop Python | Reescrito com `filter` / `aggregate` / `Q` |
| [rentals/utils.py](rentals/utils.py) | `validate_rental_dates` vazio, `calculate_*` retornando float | Implementado e padronizado em `Decimal` |
| [config.py](config.py) | Constantes não usadas (TODO) | Constantes consumidas em `utils.py` e `services/rewards.py` |
| [docker-compose.yml](docker-compose.yml) | Volume `./wheeler_test:/app` apontando para diretório inexistente | Corrigido para `.:/app` |
| [pytest.ini](pytest.ini) | `python_classes = Test*` não casava com `*TestCase` | Aceita ambos os padrões |
| [rentals/tests.py (versão original)](rentals/tests/) | Métodos com prefixo `deve_` não eram coletados | Reescritos com prefixo `test_` em pacote `tests/` |

## Estratégia de testes

Coloquei os testes em pacote `rentals/tests/` para organizar por área:

- `test_rewards_service.py` — calculadora de pontos isolada da camada HTTP. Cobre cada bônus separadamente (econômico/standard/premium, 7+ dias, 14+ dias, devolução pontual vs. atrasada), idempotência da concessão, multiplicador de tier e todas as bordas do resgate (saldo insuficiente, valor abaixo do mínimo, locação já devolvida, cliente errado). Inclui um teste explícito do exemplo do FEATURE.md (Audi Q3, 8 dias, 235 pontos; com Prata, 294).
- `test_api_rentals.py` — endpoints existentes (lista, detalhe, criar, devolver, devolver duas vezes, descontos por duração, busca por cliente case-insensitive, stats).
- `test_api_rewards.py` — saldo, histórico (com filtro `?type=`), aplicar pontos (sucesso, saldo insuficiente, locação inexistente).

Os testes herdam de `django.test.TestCase` e usam `pytest-django`, então rodam via **`pytest`** ou **`python manage.py test rentals`** — ambos funcionam e ambos atualmente reportam **36 passed**.

## Como testar

```bash
# 1. Instalar dependências
pip install -r requirements.txt

# 2. Migrações
python manage.py migrate

# 3. Carregar carros de exemplo (cobre as três faixas de preço)
python manage.py shell < init_data.py

# 4. Rodar a suíte
pytest                          # ou: python manage.py test rentals

# 5. Subir o servidor
python manage.py runserver

# 6. Smoke test do fluxo de pontos
curl -X POST http://localhost:8000/api/rentals/create/ \
  -H "Content-Type: application/json" \
  -d '{"car_id": 6, "customer_name": "Maria", "customer_email": "maria@example.com", "days": 8}'

curl -X POST http://localhost:8000/api/rentals/1/return/

curl http://localhost:8000/api/rewards/customer/maria@example.com/
curl http://localhost:8000/api/rewards/customer/maria@example.com/history/
```

Ou tudo via Docker: `docker-compose up --build` (volume corrigido apontando para `.:/app`).

## Suposições feitas

1. **Tier é função do saldo atual, não do `lifetime_earned`.** O FEATURE.md apenas diz "Bronze (0-499 pontos)", "Prata (500-999)" sem qualificar. Optei por saldo (mais útil para cliente; cliente que resgatou pontos perde o multiplicador, o que cria incentivo a acumular).
2. **Multiplicador é aplicado ao total bruto da locação, com arredondamento half-up.** Ex.: 235 × 1.25 = 293.75 → 294 pontos. O FEATURE diz "arredondado" sem qualificar; usei `ROUND_HALF_UP`.
3. **Resgate só em locação ainda ativa (não devolvida).** Faz sentido de negócio (desconto antes da fatura final) e simplifica auditoria. Documentado em erro 400 explícito.
4. **Resgate em múltiplos do mínimo.** O FEATURE indica "Resgate mínimo: 100 pontos" e a tabela 100 pts = R$50. Tratei como "múltiplos de 100", o que mantém a regra de conversão linear simples.
5. **`days` na criação da locação é a duração planejada.** Aluguel "atrasado" significa `actual_return_date > end_date`. Pontos por devolução pontual exigem `actual_return_date <= end_date`.
6. **Locações importadas de seed antigo (sem `Customer` FK) são adotadas no momento do retorno** — o serviço cria/encontra o `Customer` pelo email antes de creditar, garantindo migração suave.
7. **Email é case-insensitive** em todos os lookups (Customer e Rental). É padrão de mercado e elimina uma classe inteira de bugs do tipo "cliente com email duplicado".

## O que melhoraria com mais tempo

- **Autenticação**. Hoje qualquer cliente pode consultar/resgatar pontos de qualquer email. Usaria DRF token auth + permissão por dono.
- **Paginação no histórico**. Listei na ordem decrescente com índice apropriado, mas para clientes ativos seria essencial — `LimitOffsetPagination` com cursor.
- **Expiração de pontos**. Realista em programas de fidelidade (`expires_at` na transação `earned`, job diário que cria transação `expired`).
- **Eventos de domínio**. Em vez de `services/rentals.py` chamar `services/rewards.py` diretamente, emitiria um signal `rental_returned` e teria a feature de rewards como ouvinte. Acopla menos as features.
- **Migration de dados** para popular `Customer.id` em rentals legadas em batch (atualmente acontece no momento da próxima devolução; suficiente para o desafio, mas não para produção).
- **OpenAPI/Swagger** com `drf-spectacular`.
- **Métricas/observabilidade** — pelo menos um logger estruturado nas operações de crédito/débito.

## Notas

- A SECRET_KEY do `settings.py` está fixa e marcada como insegura. Em produção iria para variável de ambiente; deixei como estava por se tratar de ambiente de avaliação.
- A configuração de admin tem o histórico de transações como inline read-only do `RewardAccount`, o que dá ao avaliador uma forma rápida de auditar manualmente uma conta no `/admin/`.
- O exemplo do FEATURE.md (Audi Q3 R$600/dia, 8 dias) está coberto explicitamente em `test_feature_md_example_audi_q3_premium_eight_days` e `test_feature_md_example_with_silver_multiplier`. Usei isso como teste de paridade com a especificação durante o desenvolvimento.
