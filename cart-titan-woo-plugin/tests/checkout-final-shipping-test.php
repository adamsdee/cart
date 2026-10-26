<?php
declare(strict_types=1);
require __DIR__ . '/checkout-quote-freshness-test.php';
function add_action(string $hook, mixed $callback, int $priority = 10, int $accepted_args = 1): void {
    $GLOBALS['registered_actions'][$hook] = [$callback, $priority];
}
function add_filter(string $hook, mixed $callback, int $priority = 10, int $accepted_args = 1): void {}

final class WC_Order {
    public function __construct(private float $shipping, private string $currency = 'NGN') {}
    public function get_shipping_total(): float { return $this->shipping; }
    public function get_currency(): string { return $this->currency; }
}
$session = new CT_Woo_Session();
$session->set_selected_option(['option' => ['checkout_delivery_charge_amount' => 3000, 'currency' => 'NGN']]);
$checkout = new CT_Woo_Checkout(new CT_Woo_Settings(), new CT_Woo_Client(), $session, new CT_Woo_Quote_Cache());
$checkout->register();
expect(($GLOBALS['registered_actions']['woocommerce_checkout_create_order'] ?? null) === [[$checkout, 'validate_final_order_shipping'], 10], 'Final shipping must be checked before order metadata persistence and payment');
foreach ([6000, 0] as $charged) {
    WC()->session->set('refresh_totals', false);
    WC()->session->set('shipping_for_package_0', ['stale' => true]);
    $failed = false;
    try { $checkout->validate_final_order_shipping(new WC_Order($charged)); }
    catch (Exception $e) { $failed = str_contains($e->getMessage(), 'delivery'); }
    expect($failed, 'A final order charge different from the confirmed quote must not reach payment');
    expect(WC()->session->get('refresh_totals') === true, 'Mismatch must request refreshed totals');
    expect(WC()->session->get('shipping_for_package_0') === null, 'Retry must not reuse stale package prices');
}
$checkout->validate_final_order_shipping(new WC_Order(3000));
$session->set_selected_option(['option' => ['checkout_delivery_charge_amount' => 0, 'currency' => 'NGN']]);
$checkout->validate_final_order_shipping(new WC_Order(0));
$failed = false;
try { $checkout->validate_final_order_shipping(new WC_Order(0, 'USD')); }
catch (Exception $e) { $failed = str_contains($e->getMessage(), 'delivery'); }
expect($failed, 'Currency disagreement must not reach payment');
$checkout->validate_final_order_shipping(new WC_Order(0));
$session->set_selected_option([]);
$checkout->validate_final_order_shipping(new WC_Order(0));
echo "checkout-final-shipping-test: ok\n";
