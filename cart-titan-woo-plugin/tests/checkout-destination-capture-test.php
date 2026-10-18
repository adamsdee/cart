<?php

declare(strict_types=1);

define('ABSPATH', __DIR__ . '/');

if (! function_exists('__')) {
    function __(string $value, string $domain = ''): string
    {
        unset($domain);

        return $value;
    }
}

if (! function_exists('sanitize_text_field')) {
    function sanitize_text_field(string $value): string
    {
        return trim($value);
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
        return (object) [];
    }
}

final class CT_Woo_Settings
{
}

final class CT_Woo_Client
{
}

final class CT_Woo_Session
{
    public array $destination = [];
    public ?string $area_code = null;
    public array $intent = [];

    public function get_fulfillment_intent(): array
    {
        return ['mode' => 'delivery'];
    }

    public function get_quote_response(): array
    {
        return [
            'options' => [
                [
                    'option_code' => 'locker_pickup.abuja_apo_ap_locker',
                    'mode' => 'locker_pickup',
                    'locker_location_code' => 'abuja_apo_ap_locker',
                ],
                [
                    'option_code' => 'locker_pickup.abuja_maitama_ap_locker',
                    'mode' => 'locker_pickup',
                    'locker_location_code' => 'abuja_maitama_ap_locker',
                ],
            ],
        ];
    }

    public function set_fulfillment_intent(array $intent): void
    {
        $this->intent = $intent;
    }

    public function set_checkout_destination(array $destination): void
    {
        $this->destination = $destination;
    }

    public function set_delivery_area_code(?string $delivery_area_code): void
    {
        $this->area_code = $delivery_area_code;
    }
}

final class CT_Woo_Quote_Cache
{
}

require_once dirname(__DIR__) . '/includes/class-ct-woo-checkout.php';

function assert_true(bool $condition, string $message): void
{
    if (! $condition) {
        fwrite(STDERR, "Assertion failed: {$message}\n");
        exit(1);
    }
}

$session = new CT_Woo_Session();
$checkout = new CT_Woo_Checkout(
    new CT_Woo_Settings(),
    new CT_Woo_Client(),
    $session,
    new CT_Woo_Quote_Cache()
);

$checkout->capture_checkout_state(http_build_query([
    'ship_to_different_address' => '1',
    'billing_country' => 'NG',
    'billing_state' => 'LA',
    'billing_city' => 'ayobo ipaja',
    'billing_postcode' => '',
    'shipping_country' => 'NG',
    'shipping_state' => '',
    'shipping_city' => '',
    'shipping_postcode' => '',
    'ct_fulfillment_mode' => 'delivery',
    'ct_delivery_area_code' => 'ayobo_ipaja',
]));

assert_true($session->destination['country'] === 'NG', 'same-as-billing checkout should use billing country when shipping destination is empty');
assert_true($session->destination['state'] === 'LA', 'same-as-billing checkout should use billing state when shipping destination is empty');
assert_true($session->destination['city'] === 'ayobo ipaja', 'same-as-billing checkout should use billing city when shipping destination is empty');
assert_true($session->area_code === 'ayobo_ipaja', 'checkout should capture the delivery area code');

$checkout->capture_checkout_state(http_build_query([
    'ship_to_different_address' => '1',
    'billing_country' => 'NG',
    'billing_state' => 'LA',
    'billing_city' => 'Lekki',
    'shipping_country' => 'NG',
    'shipping_state' => 'RI',
    'shipping_city' => 'Port Harcourt',
    'ct_fulfillment_mode' => 'delivery',
]));

assert_true($session->destination['state'] === 'RI', 'different shipping checkout should use shipping state when present');
assert_true($session->destination['city'] === 'Port Harcourt', 'different shipping checkout should use shipping city when present');

$checkout->capture_checkout_state(http_build_query([
    'billing_country' => 'NG',
    'billing_state' => 'FC',
    'billing_city' => 'Abuja Municipal Area Council',
    'ct_fulfillment_mode' => 'locker_pickup',
    'shipping_method' => ['cart_titan:locker-pickup-abuja-apo-ap-locker'],
]));

assert_true($session->intent['mode'] === 'locker_pickup', 'checkout refresh should preserve locker pickup mode');
assert_true($session->intent['locker_location_code'] === null, 'checkout refresh must not persist Woo auto-selected locker as customer intent');

echo "checkout-destination-capture-test: ok\n";
