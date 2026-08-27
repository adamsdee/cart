<?php

declare(strict_types=1);

define('ABSPATH', __DIR__ . '/');

function __(string $text, string $domain = ''): string
{
    unset($domain);

    return $text;
}

function esc_html__(string $text, string $domain = ''): string
{
    unset($domain);

    return htmlspecialchars($text, ENT_QUOTES);
}

function esc_html(string $text): string
{
    return htmlspecialchars($text, ENT_QUOTES);
}

function add_filter(string $hook, callable $callback, int $priority = 10): void
{
    unset($hook, $callback, $priority);
}

function add_action(string $hook, callable $callback, int $priority = 10, int $accepted_args = 1): void
{
    unset($hook, $callback, $priority, $accepted_args);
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
}

require_once dirname(__DIR__) . '/cart-titan-woo-order-column.php';

function assert_true(bool $condition, string $message): void
{
    if (! $condition) {
        fwrite(STDERR, "Assertion failed: {$message}\n");
        exit(1);
    }
}

$admin = new CT_Woo_Order_Column();

$columns = $admin->add_order_column([
    'order_number' => 'Order',
    'order_status' => 'Status',
    'order_total' => 'Total',
]);

assert_true(isset($columns['ct_fulfillment']), 'Cart Titan column should be added');
assert_true(array_keys($columns) === ['order_number', 'order_status', 'ct_fulfillment', 'order_total'], 'column should sit after status');

$fez = $admin->build_fulfillment_summary(new WC_Order([
    '_ct_fulfillment_mode' => 'locker_pickup',
    '_ct_locker_location_code' => 'abuja_apo_ap_locker',
    '_ct_provider_hint' => 'fez',
]));

assert_true($fez['primary'] === 'FEZ Locker', 'FEZ locker should be explicit');
assert_true($fez['secondary'] === 'AP Filling Station, Apo', 'FEZ locker code should show human location');
assert_true($fez['badge'] === 'FEZ', 'FEZ badge should be explicit');

$delivery = $admin->build_fulfillment_summary(new WC_Order([
    '_ct_fulfillment_mode' => 'delivery',
    '_ct_provider_hint' => 'abc',
    '_ct_state_code' => 'FC',
]));

assert_true($delivery['primary'] === 'ABC Delivery', 'ABC delivery should be explicit');
assert_true($delivery['secondary'] === 'FC', 'state should show for delivery rows');

echo "order-column-test: ok\n";
