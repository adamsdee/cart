<?php
declare(strict_types=1);

define('ABSPATH', __DIR__ . '/');
function WC(): object { return $GLOBALS['wc']; }
function get_woocommerce_currency(): string { return 'NGN'; }
function sanitize_title(string $value): string { return strtolower(str_replace('_', '-', $value)); }
function __(string $value, string $domain = ''): string { return $value; }
function wc_add_notice(string $message, string $type): void { $GLOBALS['notices'][] = [$type, $message]; }
function expect(bool $value, string $message): void {
    if (!$value) { throw new RuntimeException($message); }
}

final class CT_Woo_Settings {
    public function is_enabled(string $key): bool { return $key === 'enable_quotes'; }
    public function get(string $key): string { return $key === 'store_code' ? 'uby' : ''; }
}
final class CT_Woo_Client {
    public int $requests = 0;
    public array $response = [];
    public bool $unavailable = false;
    public function request_quote(array $payload): array {
        $this->requests++;
        expect($payload['fulfillment_intent']['locker_location_code'] === 'abuja_apo_ap_locker', 'Revalidation must retain the chosen locker');
        if ($this->unavailable) { throw new RuntimeException('test outage'); }
        return $this->response;
    }
}

require_once dirname(__DIR__) . '/includes/class-ct-woo-session.php';
require_once dirname(__DIR__) . '/includes/class-ct-woo-quote-cache.php';
require_once dirname(__DIR__) . '/includes/class-ct-woo-checkout.php';

$GLOBALS['wc'] = new class {
    public object $session;
    public object $cart;
    public function __construct() {
        $this->session = new class {
            public array $values = [];
            public function get(string $key, mixed $default = null): mixed { return $this->values[$key] ?? $default; }
            public function set(string $key, mixed $value): void { $this->values[$key] = $value; }
        };
        $this->cart = new class {
            public function needs_shipping(): bool { return true; }
            public function get_cart(): array { return []; }
            public function get_subtotal(): float { return 35500; }
    public function get_cart_contents_total(): float { return (float) $this->get_subtotal(); }
        };
    }
    public function shipping(): object {
        return new class {
            public function get_packages(): array { return [['destination' => ['country' => 'NG', 'state' => 'FC', 'city' => 'Apo']]]; }
        };
    }
};
$GLOBALS['notices'] = [];
$session = new CT_Woo_Session();
$client = new CT_Woo_Client();
$checkout = new CT_Woo_Checkout(new CT_Woo_Settings(), $client, $session, new CT_Woo_Quote_Cache());
$option = ['option_code' => 'locker_apo', 'mode' => 'locker_pickup', 'locker_location_code' => 'abuja_apo_ap_locker', 'checkout_delivery_charge_amount' => 2500, 'currency' => 'NGN'];
$old = ['quote_id' => 'old', 'expires_at' => gmdate('c', time() + 900), 'options' => [$option]];
$session->set_quote_response($old);
$session->set_fulfillment_intent(['mode' => 'locker_pickup']);
WC()->session->set('chosen_shipping_methods', ['cart_titan:locker-apo']);
$option['checkout_delivery_charge_amount'] = 3500;
$client->response = ['quote_id' => 'fresh', 'expires_at' => $old['expires_at'], 'options' => [$option]];
$checkout->revalidate_selection_before_order();
expect($client->requests === 1, 'Order placement must request a fresh quote even before the cached quote expires');
expect($session->get_selected_option()['option']['checkout_delivery_charge_amount'] === 3500, 'Selected quote facts must come from the fresh response');

$client->response['options'] = [];
$notices_before = count($GLOBALS['notices']);
$checkout->revalidate_selection_before_order();
expect($session->get_selected_option() === [], 'An unavailable option must clear the old selection');
expect(count($GLOBALS['notices']) === $notices_before + 1 && end($GLOBALS['notices'])[0] === 'error', 'An unavailable option must block checkout');

$session->set_fulfillment_intent(['mode' => 'locker_pickup']);
$session->set_quote_response($old);
$client->unavailable = true;
$notices_before = count($GLOBALS['notices']);
$checkout->revalidate_selection_before_order();
expect(count($GLOBALS['notices']) === $notices_before + 1 && end($GLOBALS['notices'])[0] === 'error', 'An upstream failure must block checkout');
echo "checkout-quote-freshness-test: ok\n";
