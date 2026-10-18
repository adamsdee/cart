# Initialize checkout configuration during deployment

Checkout quote requests previously called the provider/settings, fallback and same-day initialization routines every time. Even when no defaults were missing and the configuration cache was warm, these routines repeatedly read configuration tables.

`cart-titan-migrate`, already required by the deployment pipeline, now initializes missing checkout configuration after applying migrations. The quote builder reads configuration without creating it. The existing initializer functions remain available to settings screens and test fixtures. They preserve saved operator prices. No existing test was changed to accommodate this move.

## Measured result

Same local SQLite fixture, same in-memory Redis test double, 20 warmed quotes per destination, before/after this change:

| Quote | SELECTs before | SELECTs after | Provider SELECTs before/after | Median local milliseconds before/after |
|---|---:|---:|---:|---:|
| FCT interstate | 30 | 0 | 15 / 0 | 7.934 / 0.534 |
| Lagos unresolved-area fallback | 40 | 10 | 15 / 0 | 8.353 / 1.964 |

Amounts are unchanged: FCT ₦6,500/₦7,750; Lagos ₦3,500/₦3,000/₦4,500. Neither warmed run wrote configuration. These are controlled local measurements, not a production latency guarantee; public staging and production checks remain necessary. Cold-cache configuration reads are retained. The existing Lagos resolver still performs ten reads in this fixture and is not rewritten in this batch.

## Blast radius and release checks

This changes Cart deployment initialization and the checkout quote path. It does not change API versions, option codes, Woo code, Ymir/Odoo integrations, payments or existing orders. Normal staging/production deployments initialize defaults before starting the new API and then clear its quote cache.

Fresh environments must run `cart-titan-migrate` before serving checkout; starting an uninitialized application and expecting the first customer to provision defaults is no longer supported. A new regression checks repeatable initialization, preserved operator charges, identical quote options, no configuration writes and no provider/integration setup reads during a warmed quote. Full existing API, frontend and Woo gates remain required, including PostgreSQL and Redis checks.

## Recovery

Revert through the normal release pipeline if necessary. Initialized configuration is compatible with the previous code and must be retained. No schema deletion or data reversal is needed.

Release evidence: PR #12, `5404cfbb53424d6d68e51805faf1863e66849f40`. All 394 API tests, 89 frontend tests/build and Woo scripts passed. Staging `39166932650` and production `39169196359` passed, including deployed quote and saved-price checks.
