<?php
declare(strict_types=1);

// Reuse the standalone in-memory checkout fixture; no WordPress database,
// payment gateway, provider or network request is involved.
require __DIR__ . '/checkout-quote-freshness-test.php';

function price_review_checkout(int $displayed, int $fresh): CT_Woo_Session {
    WC()->session->values = [];
    $GLOBALS['notices'] = [];
    $session = new CT_Woo_Session();
    $option = ['option_code' => 'locker_apo', 'mode' => 'locker_pickup', 'locker_location_code' => 'abuja_apo_ap_locker', 'checkout_delivery_charge_amount' => $displayed, 'currency' => 'NGN'];
    $quote = ['quote_id' => 'already-open', 'expires_at' => gmdate('c', time() + 900), 'options' => [$option]];
    $session->set_quote_response($quote);
    $session->set_fulfillment_intent(['mode' => 'locker_pickup']);
    WC()->session->set('chosen_shipping_methods', ['cart_titan:locker-apo']);
    WC()->session->set('shipping_for_package_0', ['rates' => ['old-price' => $displayed]]);
    $client = new CT_Woo_Client();
    $quote['quote_id'] = 'fresh';
    $quote['options'][0]['checkout_delivery_charge_amount'] = $fresh;
    $client->response = $quote;
    (new CT_Woo_Checkout(new CT_Woo_Settings(), $client, $session, new CT_Woo_Quote_Cache()))->revalidate_selection_before_order();
    expect($client->requests === 1, 'A place-order attempt must make exactly one quote request');
    return $session;
}

foreach ([[2500, 3500], [3500, 2500], [2500, 0], [0, 2500]] as [$displayed, $fresh]) {
    $session = price_review_checkout($displayed, $fresh);
    expect(count($GLOBALS['notices']) === 1 && $GLOBALS['notices'][0][0] === 'error', 'A changed delivery price must block this payment attempt until the customer reviews the updated total');
    expect(WC()->session->get('refresh_totals') === true, 'Woo must be told to refresh displayed totals');
    expect(WC()->session->get('shipping_for_package_0') === null, 'The old Woo package-rate cache must be invalidated');
    expect($session->get_selected_option()['option']['checkout_delivery_charge_amount'] === $fresh, 'Fresh quote facts must be ready for the checkout refresh');
}

price_review_checkout(3500, 3500);
expect($GLOBALS['notices'] === [], 'An unchanged charge must remain payable without a spurious price-change error');
expect(WC()->session->get('refresh_totals') !== true, 'An unchanged quote must not force a checkout refresh');

// The native rate can be older than the Cart quote saved in the session.
final class WC_Shipping_Rate {
    public function get_cost(): string { return '2500.00'; }
}
$GLOBALS['wc'] = new class(WC()) {
    public object $session;
    public object $cart;
    public function __construct(object $previous) { $this->session = $previous->session; $this->cart = $previous->cart; }
    public function shipping(): object {
        return new class {
            public function get_packages(): array {
                return [['destination' => ['country' => 'NG', 'state' => 'FC', 'city' => 'Apo'], 'rates' => ['cart_titan:locker-apo' => new WC_Shipping_Rate()]]];
            }
        };
    }
};
price_review_checkout(3500, 3500);
expect(count($GLOBALS['notices']) === 1, 'The native shipping rate must agree with the fresh quote even if the cached quote already agrees');
echo "checkout-price-review-test: ok\n";
