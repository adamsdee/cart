<?php
declare(strict_types=1);
define('ABSPATH', __DIR__ . '/');
function get_option(string $key, array $default = []): array { return ['store_code' => 'uby']; }
final class WC_Order_Item_Product {
    public function get_meta(string $key, bool $single = true) { return ''; }
    public function get_product() { return null; }
    public function get_id(): int { return 1; }
    public function get_name(): string { return 'Fixture merchandise'; }
    public function get_quantity(): int { return 1; }
    public function get_total(): float { return 59261; }
}
final class WC_Order {
    public function __construct(public array $meta, public string $title) {}
    public function get_meta(string $key, bool $single = true) { return $this->meta[$key] ?? ''; }
    public function get_id(): int { return 543285; }
    public function get_currency(): string { return 'NGN'; }
    public function get_total(): string { return '66847.42'; }
    public function get_shipping_total(): string { return '6500.00'; }
    public function get_total_fees(): string { return '1086.42'; }
    public function get_total_tax(): string { return '0.00'; }
    public function is_paid(): bool { return true; }
    public function get_status(): string { return 'processing'; }
    public function get_shipping_state(): string { return 'FC'; }
    public function get_billing_state(): string { return 'FC'; }
    public function get_address(string $type = 'billing'): array { return []; }
    public function get_billing_first_name(): string { return 'Fixture'; }
    public function get_billing_last_name(): string { return 'Buyer'; }
    public function get_billing_email(): string { return 'fixture@example.invalid'; }
    public function get_billing_phone(): string { return '08000000000'; }
    public function get_items(string $type): array {
        if ($type !== 'shipping') { return [42 => new WC_Order_Item_Product()]; }
        return [new class($this->title) {
            public function __construct(private string $title) {}
            public function get_method_title(): string { return $this->title; }
            public function get_method_id(): string { return 'cart_titan'; }
        }];
    }
}
require_once dirname(__DIR__) . '/includes/class-ct-woo-settings.php';
require_once dirname(__DIR__) . '/includes/class-ct-woo-order-ingest.php';
$ingest = (new ReflectionClass(CT_Woo_Order_Ingest::class))->newInstanceWithoutConstructor();
(new ReflectionProperty($ingest, 'settings'))->setValue($ingest, new CT_Woo_Settings());
$build = new ReflectionMethod($ingest, 'build_ingest_payload');
$failures = [];
$check = static function (bool $ok, string $message) use (&$failures): void { if (!$ok) { $failures[] = $message; } };
$payload = static fn (array $meta, string $title): array => $build->invoke($ingest, new WC_Order($meta, $title), 'order_ingest_paid')['payload'];
$option = ['mode' => 'delivery', 'option_code' => 'delivery.extended.fc_standard_delivery.abc', 'service_level_code' => 'extended', 'provider_hint' => 'abc', 'checkout_delivery_charge_amount' => 6500];
$meta = ['_ct_fulfillment_mode' => 'delivery', '_ct_service_level_code' => 'extended', '_ct_provider_hint' => 'abc', '_ct_checkout_delivery_charge_amount' => '6500', '_ct_quote_snapshot_json' => json_encode(['option' => $option])];
foreach (['ABC Logistics Terminal Pickup (5-7 working days)', 'GIG Terminal Pickup', 'FEZ Interstate Pickup', 'ABC Surulere Terminal Pickup', 'Standard Delivery'] as $title) {
    $p = $payload($meta, $title);
    $check($p['route_code'] === 'standard_delivery' && $p['fulfillment_mode'] === 'delivery', "Saved delivery must win over label: {$title}");
    $check($p['pickup_location_code'] === null && $p['locker_location_code'] === null, "Delivery has no store/locker destination: {$title}");
    $check($p['fulfillment_mapping_issue'] === null, "Unambiguous carrier delivery is not blocked: {$title}");
    $check($p['provider_hint'] === 'abc' && $p['service_level_code'] === 'extended', 'Saved provider/service remain authoritative');
    $check($p['total'] === '66847.42' && $p['checkout_delivery_charge_amount'] === '6500', 'Paid totals must not change');
    $check($p['payment_state'] === 'cleared' && $p['is_actionable'] && array_is_list($p['line_items']) && count($p['line_items']) === 1, 'Payment and real merchandise remain intact');
}
$quote_only = $meta;
$gig_option = ['mode' => 'delivery', 'option_code' => 'delivery.extended.interstate.gig', 'service_level_code' => 'extended', 'provider_hint' => 'gig', 'checkout_delivery_charge_amount' => 12000];
$p = $payload(['_ct_fulfillment_mode' => 'delivery', '_ct_service_level_code' => 'extended', '_ct_provider_hint' => 'gig', '_ct_checkout_delivery_charge_amount' => '12000', '_ct_quote_snapshot_json' => json_encode(['option' => $gig_option])], 'GIG Logistics');
$check($p['provider_hint'] === 'gig' && $p['checkout_delivery_charge_amount'] === '12000', 'Staff-configured GIG identity and flat charge survive order ingest');
$check($p['route_code'] === 'standard_delivery' && $p['fulfillment_mode'] === 'delivery' && $p['pickup_location_code'] === null, 'GIG stays a carrier delivery rather than a store pickup');
$p = $payload(['_ct_quote_snapshot_json' => json_encode(['option' => $gig_option])], 'GIG Logistics');
$check($p['provider_hint'] === 'gig' && $p['service_level_code'] === 'extended' && $p['fulfillment_mapping_issue'] === null, 'GIG quote snapshot preserves the selected carrier when explicit metadata is missing');
unset($quote_only['_ct_fulfillment_mode'], $quote_only['_ct_service_level_code']);
$p = $payload($quote_only, 'ABC Logistics Terminal Pickup (5-7 working days)');
$check($p['route_code'] === 'standard_delivery' && $p['service_level_code'] === 'extended', 'Saved quote supplies missing mode and service');
foreach (['lekki' => 'Lekki', 'surulere' => 'Surulere'] as $code => $label) {
    foreach ([['_ct_fulfillment_mode' => 'store_pickup', '_ct_pickup_location_code' => $code . '_store'], []] as $choice) {
        $p = $payload($choice, 'Shift Two - ' . $label . ' Pick Up');
        $check($p['route_code'] === $code . '_pickup' && $p['pickup_location_code'] === $code . '_store', 'Explicit and known legacy store pickup stay valid');
    }
}
foreach (['Apo', 'Maitama'] as $place) {
    $p = $payload([], 'AP Filling Station, ' . $place);
    $check($p['route_code'] === 'abuja_fez_locker_pickup' && $p['locker_location_code'] === 'abuja_' . strtolower($place) . '_ap_locker' && $p['fulfillment_mapping_issue'] === null, 'FEZ locker recovery is preserved');
}
foreach ([['mode' => 'store_pickup', 'pickup_location_code' => 'surulere_store', 'service_level_code' => 'pickup'], ['mode' => 'locker_pickup', 'locker_location_code' => 'abuja_apo_ap_locker', 'service_level_code' => 'locker', 'provider_hint' => 'fez']] as $choice) {
    $p = $payload(['_ct_quote_snapshot_json' => json_encode(['option' => $choice])], 'Saved checkout selection');
    $check($p['fulfillment_mode'] === $choice['mode'] && $p['fulfillment_mapping_issue'] === null, 'Quote-only store and FEZ locker choices remain valid');
    $field = $choice['mode'] === 'store_pickup' ? 'pickup_location_code' : 'locker_location_code';
    $check($p[$field] === $choice[$field], 'Quote-only destination remains exact');
}
$p = $payload([], 'ABC Logistics Terminal Pickup (5-7 working days)');
$check($p['route_code'] === 'standard_delivery', 'Carrier pickup without metadata cannot default to a BuyBetter store');
$p = $payload($meta + ['_ct_pickup_location_code' => 'lekki_store'], 'ABC Logistics Terminal Pickup (5-7 working days)');
$check($p['route_code'] === 'standard_delivery' && $p['pickup_location_code'] === null, 'Authoritative delivery does not carry an obsolete store code');
$conflict = $meta;
$conflict['_ct_quote_snapshot_json'] = json_encode(['option' => ['mode' => 'store_pickup', 'pickup_location_code' => 'lekki_store']]);
$check(!empty($payload($conflict, 'ABC Logistics Terminal Pickup')['fulfillment_mapping_issue']), 'Conflicting saved choices require review');
$check(!empty($payload($meta, 'Lekki store pickup')['fulfillment_mapping_issue']), 'Contradictory local pickup shipping line requires review');
if ($failures) { fwrite(STDERR, implode("\n", $failures) . "\n"); exit(1); }
echo "fulfillment-choice-precedence-test: ok\n";
