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
        return 'Interstate Test Item';
    }

    public function get_quantity(): int
    {
        return 1;
    }

    public function get_total(): float
    {
        return 12000.0;
    }
}

final class WC_Order_Item_Shipping
{
    private string $method_title;
    private string $method_id;

    public function __construct(string $method_title, string $method_id)
    {
        $this->method_title = $method_title;
        $this->method_id = $method_id;
    }

    public function get_method_title(): string
    {
        return $this->method_title;
    }

    public function get_method_id(): string
    {
        return $this->method_id;
    }

    public function get_name(): string
    {
        return $this->method_title;
    }
}

final class WC_Order
{
    private array $meta;
    private array $shipping_items;

    public function __construct(array $meta = [], array $shipping_items = [])
    {
        $this->meta = $meta;
        $this->shipping_items = $shipping_items;
    }

    public function get_meta(string $key, bool $single = true)
    {
        unset($single);

        return $this->meta[$key] ?? '';
    }

    public function get_id(): int
    {
        return 526700;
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
        return 'FC';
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
            return $this->shipping_items;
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

$snapshot_payload = $method->invoke(
    $ingest,
    new WC_Order([
        '_ct_fulfillment_mode' => 'delivery',
        '_ct_service_level_code' => 'extended',
        '_ct_coverage_code' => 'interstate',
        '_ct_quote_snapshot_json' => '{"option":{"provider_hint":"abc","mode":"delivery","service_level_code":"extended"}}',
    ]),
    'order_ingest_paid'
);

assert_true($snapshot_payload['payload']['provider_hint'] === 'abc', 'provider hint should fall back to quote snapshot option');

$shipping_payload = $method->invoke(
    $ingest,
    new WC_Order(
        [
            '_ct_fulfillment_mode' => 'delivery',
            '_ct_service_level_code' => 'extended',
            '_ct_coverage_code' => 'interstate',
        ],
        [new WC_Order_Item_Shipping('FEZ Delivery (5-7 working days)', 'cart_titan_fez')]
    ),
    'order_ingest_paid'
);

assert_true($shipping_payload['payload']['provider_hint'] === 'fez_interstate', 'interstate FEZ shipping text should infer Fez interstate provider');

echo "order-ingest-provider-fallback-test: ok\n";
