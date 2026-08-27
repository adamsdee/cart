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

final class CT_Woo_Settings
{
    public function get(string $key): string
    {
        return $key === 'ingest_secret' ? 'shared-secret' : '';
    }

    public function is_enabled(string $key): bool
    {
        unset($key);

        return false;
    }
}

final class CT_Woo_Client
{
    public function request_provider_submission_status(string $external_order_ref): array
    {
        assert_true($external_order_ref === '519999', 'status lookup should use Woo order id');

        return [
            'external_order_ref' => '519999',
            'order_operation_id' => '11111111-1111-1111-1111-111111111111',
            'current_status' => 'ready',
            'route_code' => 'abuja_fez_locker_pickup',
            'fulfillment_method_code' => 'locker_pickup',
            'latest_provider_status_code' => 'ready_for_pickup',
            'provider_order_submissions' => [
                [
                    'provider_code' => 'fez',
                    'provider_location_id' => '2100016566',
                    'provider_reference' => 'FEZ-519999',
                    'submission_status' => 'succeeded',
                    'failure_reason' => null,
                ],
            ],
        ];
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
        return 519999;
    }
}

require_once dirname(__DIR__) . '/includes/class-ct-woo-order-admin.php';

function assert_true(bool $condition, string $message): void
{
    if (! $condition) {
        fwrite(STDERR, "Assertion failed: {$message}\n");
        exit(1);
    }
}

$admin = new CT_Woo_Order_Admin();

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
    '_ct_provider_location_id' => '2100016566',
    '_ct_provider_location_label' => 'AP Filling Station, Apo',
]));

assert_true($fez['primary'] === 'FEZ Locker', 'FEZ locker should be explicit');
assert_true($fez['secondary'] === 'AP Filling Station, Apo / 2100016566', 'FEZ locker ID should be visible');
assert_true($fez['badge'] === 'FEZ', 'FEZ badge should be explicit');

$admin_with_status = new CT_Woo_Order_Admin(new CT_Woo_Settings(), new CT_Woo_Client());
$fez_with_status = $admin_with_status->build_fulfillment_summary(new WC_Order([
    '_ct_fulfillment_mode' => 'locker_pickup',
    '_ct_locker_location_code' => 'abuja_apo_ap_locker',
    '_ct_provider_hint' => 'fez',
    '_ct_provider_location_id' => '2100016566',
    '_ct_provider_location_label' => 'AP Filling Station, Apo',
]));

assert_true(
    $fez_with_status['secondary'] === 'AP Filling Station, Apo / 2100016566 | Cart: Ready | FEZ: Ready For Pickup / FEZ-519999',
    'FEZ status should be appended when Cart Titan returns it'
);

$delivery = $admin->build_fulfillment_summary(new WC_Order([
    '_ct_fulfillment_mode' => 'delivery',
    '_ct_provider_hint' => 'abc',
    '_ct_state_code' => 'FC',
]));

assert_true($delivery['primary'] === 'ABC Delivery', 'ABC delivery should be explicit');
assert_true($delivery['secondary'] === 'FC', 'state should show for delivery rows');

echo "order-admin-column-test: ok\n";
