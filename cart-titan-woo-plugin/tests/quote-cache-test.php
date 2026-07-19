<?php

declare(strict_types=1);

define('ABSPATH', __DIR__ . '/');

require_once dirname(__DIR__) . '/includes/class-ct-woo-quote-cache.php';

function assert_true(bool $condition, string $message): void
{
    if (! $condition) {
        fwrite(STDERR, "Assertion failed: {$message}\n");
        exit(1);
    }
}

$guard = new CT_Woo_Quote_Cache();

$payloadA = [
    'channel' => 'woocommerce',
    'store_code' => 'uby',
    'requested_at' => '2026-07-17T10:00:00Z',
    'cart' => [
        'subtotal_amount' => 10000,
        'lines' => [
            ['sku' => 'SKU-1', 'quantity' => 1],
        ],
    ],
    'customer_context' => [
        'state_code' => 'LA',
        'city_name' => 'Lekki',
    ],
    'fulfillment_intent' => [
        'mode' => 'delivery',
        'pickup_location_code' => null,
        'locker_location_code' => null,
    ],
];

$payloadB = $payloadA;
$payloadB['requested_at'] = '2026-07-17T10:00:30Z';

$fingerprintA = $guard->fingerprint($payloadA);
$fingerprintB = $guard->fingerprint($payloadB);

assert_true($fingerprintA === $fingerprintB, 'requested_at should not affect the quote fingerprint');

$cachedQuote = [
    'quote_id' => 'qt_123',
    'expires_at' => '2026-07-17T10:15:00+00:00',
];

assert_true(
    $guard->should_reuse($cachedQuote, $fingerprintA, $fingerprintB, strtotime('2026-07-17T10:05:00+00:00')),
    'matching non-expired quotes should be reusable'
);

$payloadC = $payloadA;
$payloadC['cart']['lines'][0]['quantity'] = 2;
assert_true(
    ! $guard->should_reuse($cachedQuote, $fingerprintA, $guard->fingerprint($payloadC), strtotime('2026-07-17T10:05:00+00:00')),
    'cart changes must force a fresh quote request'
);

$expiredQuote = [
    'quote_id' => 'qt_124',
    'expires_at' => '2026-07-17T10:01:00+00:00',
];

assert_true(
    ! $guard->should_reuse($expiredQuote, $fingerprintA, $fingerprintB, strtotime('2026-07-17T10:05:00+00:00')),
    'expired quotes must not be reused'
);

echo "quote-cache-test: ok\n";
