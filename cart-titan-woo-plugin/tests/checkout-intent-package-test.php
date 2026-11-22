<?php

declare(strict_types=1);

define('ABSPATH', __DIR__ . '/');

if (! function_exists('get_woocommerce_currency')) {
    function get_woocommerce_currency(): string
    {
        return 'NGN';
    }
}

if (! function_exists('wc_get_price_excluding_tax')) {
    function wc_get_price_excluding_tax($product): float
    {
        return (float) $product->get_price();
    }
}

if (! function_exists('sanitize_title')) {
    function sanitize_title(string $value): string
    {
        return strtolower(trim(preg_replace('/[^A-Za-z0-9]+/', '-', $value), '-'));
    }
}

if (! function_exists('WC')) {
    function WC(): object
    {
        global $ct_test_wc;

        return $ct_test_wc;
    }
}

final class CT_Woo_Settings
{
    public function is_enabled(string $key): bool
    {
        return $key === 'enable_quotes';
    }

    public function get(string $key): string
    {
        if ($key === 'store_code') {
            return 'uby';
        }

        return '';
    }
}

final class CT_Woo_Client
{
}

final class CT_Woo_Session
{
    public function get_fulfillment_intent(): array
    {
        return [
            'mode' => 'locker_pickup',
            'pickup_location_code' => null,
            'locker_location_code' => 'locker_12',
        ];
    }

    public function get_quote_response(): array
    {
        return [];
    }

    public function get_delivery_area_code(): ?string
    {
        return null;
    }

    public function get_checkout_destination(): array
    {
        return [];
    }
}

final class CT_Woo_Quote_Cache
{
}

final class CT_Test_Product
{
    public function __construct(
        private int $id,
        private string $sku,
        private string $name,
        private float $price,
        private string $weight
    ) {
    }

    public function get_id(): int
    {
        return $this->id;
    }

    public function get_sku(): string
    {
        return $this->sku;
    }

    public function get_name(): string
    {
        return $this->name;
    }

    public function get_price(): float
    {
        return $this->price;
    }

    public function get_weight(): string
    {
        return $this->weight;
    }
}

final class CT_Test_Cart
{
    public function get_subtotal(): float
    {
        return 10000.0;
    }
    public function get_cart_contents_total(): float { return 9000.25; }

    public function get_cart(): array
    {
        return [
            'abc123' => [
                'key' => 'abc123',
                'data' => new CT_Test_Product(7, 'SKU-7', 'Body Butter', 5000.0, '0.25'),
                'quantity' => 2,
            ],
        ];
    }
}

$ct_test_wc = (object) [
    'cart' => new CT_Test_Cart(),
];

require_once dirname(__DIR__) . '/includes/class-ct-woo-checkout.php';

function assert_true(bool $condition, string $message): void
{
    if (! $condition) {
        fwrite(STDERR, "Assertion failed: {$message}\n");
        exit(1);
    }
}

$checkout = new CT_Woo_Checkout(
    new CT_Woo_Settings(),
    new CT_Woo_Client(),
    new CT_Woo_Session(),
    new CT_Woo_Quote_Cache()
);

$packages = $checkout->stamp_intent_into_packages([
    [
        'destination' => [
            'country' => 'NG',
            'state' => 'LA',
            'city' => 'Lekki',
            'postcode' => '100001',
        ],
    ],
]);

assert_true(isset($packages[0]['ct_fulfillment_intent']), 'fulfillment intent should be stamped into Woo packages');
assert_true($packages[0]['ct_fulfillment_intent']['mode'] === 'locker_pickup', 'stamped package should include the current mode');
assert_true($packages[0]['ct_fulfillment_intent']['locker_location_code'] === 'locker_12', 'stamped package should include locker context');

$reflection = new ReflectionClass(CT_Woo_Checkout::class);
$build_payload = $reflection->getMethod('build_quote_payload');
$build_payload->setAccessible(true);
$payload = $build_payload->invoke($checkout, $packages[0], null);

assert_true($payload['fulfillment_intent']['mode'] === 'locker_pickup', 'quote payload should prefer stamped package intent');
assert_true($payload['fulfillment_intent']['locker_location_code'] === 'locker_12', 'quote payload should carry stamped locker context');
assert_true($payload['cart']['subtotal_amount'] === 10000.0, 'Original goods subtotal must remain available');
assert_true($payload['cart']['discounted_subtotal_amount'] === 9000.25, 'Quotes must receive native post-product-discount goods value, without adding shipping or fees');
assert_true(array_is_list($payload['cart']['lines']), 'cart lines must serialize as a JSON array');

echo "checkout-intent-package-test: ok\n";
