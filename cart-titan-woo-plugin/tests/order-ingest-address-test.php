<?php
declare(strict_types=1);
define('ABSPATH', __DIR__ . '/');
function get_option(string $key, array $default = []): array {
    return ['store_code' => 'uby', 'enable_post_order_ingest' => '1'];
}
function sanitize_text_field($value): string { return (string) $value; }
final class CT_Woo_Client {
    public array $payloads = [];
    public function ingest_order(array $payload): array {
        $this->payloads[] = $payload;
        return ['status' => 'created'];
    }
}
final class CT_Woo_Session {}
final class WC_Order_Item_Product {
    public function get_meta(string $key, bool $single = true) { return ''; }
    public function get_product() { return null; }
    public function get_id(): int { return 1; }
    public function get_name(): string { return 'Address regression fixture'; }
    public function get_quantity(): int { return 1; }
    public function get_total(): float { return 10750; }
}
final class WC_Order {
    public array $meta;
    public array $addresses;
    public function __construct(string $case) {
        $this->meta = ['_ct_fulfillment_mode' => 'delivery', '_ct_service_level_code' => 'same_day',
            '_ct_state_code' => 'LA', '_ct_coverage_code' => 'lagos_mainland',
            '_ct_delivery_area_code' => 'yaba', '_ct_checkout_delivery_charge_amount' => '4500.00'];
        $this->addresses = [
            'shipping' => ['address_1' => '12 Shipping Street', 'address_2' => 'Flat 4',
                'city' => 'Yaba', 'state' => 'LA', 'postcode' => '010012', 'country' => 'NG'],
            'billing' => ['address_1' => '5 Billing Road', 'address_2' => '',
                'city' => 'Ikeja', 'state' => 'LA', 'postcode' => '010001', 'country' => 'NG'],
        ];
        if ($case === 'billing_only') {
            $this->addresses['shipping'] = array_fill_keys(array_keys($this->addresses['shipping']), '');
        } elseif ($case === 'store_pickup') {
            $this->meta['_ct_fulfillment_mode'] = 'store_pickup';
            $this->meta['_ct_pickup_location_code'] = 'lekki_store';
            $this->meta['_ct_service_level_code'] = 'pickup';
        } elseif ($case === 'locker_pickup') {
            $this->meta['_ct_fulfillment_mode'] = 'locker_pickup';
            $this->meta['_ct_locker_location_code'] = 'abuja_apo_ap_locker';
            $this->meta['_ct_service_level_code'] = 'locker';
        }
    }
    public function get_address(string $type = 'billing'): array { return $this->addresses[$type]; }
    public function get_meta(string $key, bool $single = true) { return $this->meta[$key] ?? ''; }
    public function update_meta_data(string $key, $value): void { $this->meta[$key] = $value; }
    public function save(): void {}
    public function get_id(): int { return 549386; }
    public function get_currency(): string { return 'NGN'; }
    public function get_total(): string { return '15578.75'; }
    public function get_shipping_total(): string { return '4500.00'; }
    public function get_total_fees(): string { return '328.75'; }
    public function get_total_tax(): string { return '0.00'; }
    public function get_status(): string { return 'processing'; }
    public function is_paid(): bool { return true; }
    public function get_shipping_state(): string { return $this->addresses['shipping']['state']; }
    public function get_billing_state(): string { return $this->addresses['billing']['state']; }
    public function get_billing_first_name(): string { return 'Fixture'; }
    public function get_billing_last_name(): string { return 'Buyer'; }
    public function get_billing_email(): string { return 'fixture@example.invalid'; }
    public function get_billing_phone(): string { return '08000000000'; }
    public function get_items(string $type): array { return $type === 'shipping' ? [] : [new WC_Order_Item_Product()]; }
}
require_once dirname(__DIR__) . '/includes/class-ct-woo-settings.php';
require_once dirname(__DIR__) . '/includes/class-ct-woo-order-ingest.php';

function sent_payload(string $case, string $hook): array {
    $order = new WC_Order($case);
    $client = new CT_Woo_Client();
    $ingest = new CT_Woo_Order_Ingest(new CT_Woo_Settings(), $client, new CT_Woo_Session());
    if ($hook === 'checkout') { $ingest->ingest_order($order->get_id(), [], $order); }
    elseif ($hook === 'paid') { $ingest->ingest_paid_order($order); }
    else { $ingest->ingest_completed_order($order); }
    if (count($client->payloads) !== 1) { throw new RuntimeException('The callback must send one immediate message'); }
    return $client->payloads[0];
}

if (isset($argv[1])) {
    echo json_encode(sent_payload($argv[1], 'checkout'), JSON_THROW_ON_ERROR);
    exit;
}
foreach (['delivery', 'billing_only', 'store_pickup', 'locker_pickup'] as $case) {
    foreach (['checkout', 'paid', 'completed'] as $hook) {
        $body = sent_payload($case, $hook)['payload'];
        $expected = new WC_Order($case);
        foreach (['shipping', 'billing'] as $type) {
            if (($body[$type . '_address'] ?? null) !== $expected->get_address($type)) {
                throw new RuntimeException("{$case}/{$hook}: missing or changed {$type} address in immediate message");
            }
        }
        if ($body['total'] !== '15578.75' || $body['payment_state'] !== 'cleared'
            || $body['checkout_delivery_charge_amount'] !== '4500.00' || count($body['line_items']) !== 1) {
            throw new RuntimeException('Address export must preserve payment, charges and merchandise');
        }
    }
}
echo "order-ingest-address-test: 12 immediate callback/address cases passed\n";
