<?php

declare(strict_types=1);

define('ABSPATH', __DIR__ . '/');

function get_option(string $key, array $default = []): array
{
    unset($key, $default);

    return ['store_code' => 'uby'];
}

function wp_json_encode($value): string
{
    return json_encode($value);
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
        return 'CeraVe Cream 200ml';
    }

    public function get_quantity(): int
    {
        return 1;
    }

    public function get_total(): float
    {
        return 4500.0;
    }
}

final class WC_Order
{
    private array $meta;

    public function __construct(array $meta)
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
        return 433741;
    }

    public function get_currency(): string
    {
        return 'NGN';
    }

    public function get_total(): float
    {
        return 4500.0;
    }

    public function is_paid(): bool
    {
        return true;
    }

    public function get_status(): string
    {
        return 'completed';
    }

    public function get_shipping_state(): string
    {
        return 'FC';
    }

    public function get_billing_state(): string
    {
        return '';
    }

    public function get_address(string $type = 'billing'): array { return []; }
    public function get_billing_first_name(): string
    {
        return 'Jane';
    }

    public function get_billing_last_name(): string
    {
        return 'Doe';
    }

    public function get_billing_email(): string
    {
        return 'jane@example.com';
    }

    public function get_billing_phone(): string
    {
        return '08000000000';
    }

    public function get_items(string $type): array
    {
        unset($type);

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

$order = new WC_Order([
    '_ct_store_code' => 'uby',
    '_ct_fulfillment_mode' => 'locker_pickup',
    '_ct_locker_location_code' => 'abuja_apo_ap_locker',
    '_ct_service_level_code' => 'locker',
    '_ct_checkout_delivery_charge_amount' => '0',
    '_ct_provider_hint' => 'fez',
    '_ct_provider_location_id' => '2100016566',
    '_ct_provider_location_label' => 'AP Filling Station, Apo',
    '_ct_provider_location_address' => 'AP Apo - Opp GTBank, Along GUDU ROAD, Abuja.',
    '_ct_state_code' => 'FC',
    '_ct_coverage_code' => 'interstate',
    '_ct_free_delivery_applied' => 'no',
    '_ct_quote_snapshot_json' => '{"option":{"locker_location_code":"abuja_apo_ap_locker"}}',
]);

$settings = new CT_Woo_Settings();
$ingest = (new ReflectionClass(CT_Woo_Order_Ingest::class))->newInstanceWithoutConstructor();
$settings_property = new ReflectionProperty(CT_Woo_Order_Ingest::class, 'settings');
$settings_property->setAccessible(true);
$settings_property->setValue($ingest, $settings);

$method = new ReflectionMethod(CT_Woo_Order_Ingest::class, 'build_ingest_payload');
$method->setAccessible(true);
$payload = $method->invoke($ingest, $order, 'order_ingest_completed');

assert_true($payload['payload']['store_code'] === 'uby', 'store code should be relayed');
assert_true($payload['payload']['source_order_status'] === 'completed', 'Woo order status should be relayed');
assert_true($payload['payload']['source_ingest_context'] === 'order_ingest_completed', 'Woo ingest context should be relayed');
assert_true($payload['payload']['route_code'] === 'abuja_fez_locker_pickup', 'Abuja locker should map to Fez route');
assert_true($payload['payload']['fulfillment_method_code'] === 'locker_pickup', 'fulfillment method should stay locker pickup');
assert_true($payload['payload']['locker_location_code'] === 'abuja_apo_ap_locker', 'selected Abuja locker should be relayed');
assert_true($payload['payload']['locker_location_label'] === 'AP Filling Station, Apo', 'selected Abuja locker label should be normalized');
assert_true($payload['payload']['provider_hint'] === 'fez', 'provider hint should be relayed');
assert_true($payload['payload']['provider_location_id'] === '2100016566', 'Fez locker ID should be relayed');
assert_true($payload['payload']['provider_location_label'] === 'AP Filling Station, Apo', 'Fez locker label should be relayed');
assert_true($payload['payload']['provider_location_address'] === 'AP Apo - Opp GTBank, Along GUDU ROAD, Abuja.', 'Fez locker address should be relayed');
assert_true($payload['payload']['state_code'] === 'FC', 'state code should be relayed');
assert_true($payload['payload']['coverage_code'] === 'interstate', 'coverage code should be relayed');
assert_true($payload['payload']['free_delivery_applied'] === 'no', 'free delivery evidence should be relayed');

echo "order-ingest-locker-contract-test: ok\n";
