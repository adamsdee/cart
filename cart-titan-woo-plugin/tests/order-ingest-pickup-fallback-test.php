<?php

declare(strict_types=1);

define('ABSPATH', __DIR__ . '/');

function get_option(string $key, array $default = []): array
{
    unset($key, $default);

    return ['store_code' => 'uby'];
}

final class WC_Order_Item_Product
{
    public function get_meta(string $key, bool $single = true) { return ''; }
    public function get_product()
    {
        return null;
    }

    public function get_id(): int
    {
        return 1;
    }

    public function get_name(): string
    {
        return 'Kojivit Ultra Gel 30g';
    }

    public function get_quantity(): int
    {
        return 1;
    }

    public function get_total(): float
    {
        return 10750.0;
    }
}

final class WC_Order_Item_Shipping
{
    public function get_method_title(): string
    {
        return 'Shift Two - Lekki Pick Up';
    }

    public function get_method_id(): string
    {
        return 'shift_two';
    }

    public function get_name(): string
    {
        return 'Pickup';
    }
}

final class WC_Order
{
    private array $meta;

    public function __construct(array $meta = [])
    {
        $this->meta = $meta;
    }

    public function get_meta(string $key, bool $single = true)
    {
        unset($single);

        return $this->meta[$key] ?? '';
    }

    public function get_id(): int
    {
        return 526436;
    }

    public function get_currency(): string
    {
        return 'NGN';
    }

    public function is_paid(): bool
    {
        return true;
    }

    public function get_status(): string
    {
        return 'processing';
    }

    public function get_shipping_state(): string
    {
        return 'LA';
    }

    public function get_billing_state(): string
    {
        return '';
    }

    public function get_address(string $type = 'billing'): array { return []; }
    public function get_billing_first_name(): string
    {
        return 'Ada';
    }

    public function get_billing_last_name(): string
    {
        return 'Buyer';
    }

    public function get_billing_email(): string
    {
        return 'ada@example.com';
    }

    public function get_billing_phone(): string
    {
        return '08000000000';
    }

    public function get_items(string $type): array
    {
        if ($type === 'shipping') {
            return [new WC_Order_Item_Shipping()];
        }

        return [new WC_Order_Item_Product()];
    }
}

require_once dirname(__DIR__) . '/includes/class-ct-woo-settings.php';
require_once dirname(__DIR__) . '/includes/class-ct-woo-order-ingest.php';

function assert_true(bool $condition, string $message): void
{
    if (! $condition) {
        fwrite(STDERR, "Assertion failed: {$message}\n");
        exit(1);
    }
}

$settings = new CT_Woo_Settings();
$ingest = (new ReflectionClass(CT_Woo_Order_Ingest::class))->newInstanceWithoutConstructor();
$settings_property = new ReflectionProperty(CT_Woo_Order_Ingest::class, 'settings');
$settings_property->setAccessible(true);
$settings_property->setValue($ingest, $settings);

$method = new ReflectionMethod(CT_Woo_Order_Ingest::class, 'build_ingest_payload');
$method->setAccessible(true);
$payload = $method->invoke($ingest, new WC_Order(), 'order_ingest_paid');

assert_true($payload['payload']['route_code'] === 'lekki_pickup', 'Shift Two Lekki pickup should map to Lekki pickup route');
assert_true($payload['payload']['fulfillment_method_code'] === 'store_pickup', 'fallback pickup should be store pickup');
assert_true($payload['payload']['service_level_code'] === 'pickup', 'fallback pickup should use pickup service level');
assert_true($payload['payload']['pickup_location_code'] === 'lekki_store', 'fallback pickup should set Lekki store');
assert_true($payload['payload']['pickup_location_label'] === 'Lekki Store Pickup', 'fallback pickup should set Lekki label');

$opaque_payload = $method->invoke($ingest, new WC_Order(['_ct_service_level_code' => 'pickup']), 'order_ingest_paid');

assert_true($opaque_payload['payload']['route_code'] === 'lekki_pickup', 'opaque Shift Two with pickup service level should map to Lekki pickup route');
assert_true($opaque_payload['payload']['pickup_location_code'] === 'lekki_store', 'opaque Shift Two with pickup service level should set Lekki store');

echo "order-ingest-pickup-fallback-test: ok\n";
