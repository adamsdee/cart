<?php
declare(strict_types=1);
define('ABSPATH', __DIR__ . '/');
function get_option(string $key, array $default = []): array { return ['store_code' => 'uby']; }
function wp_json_encode($value): string { return json_encode($value); }
function sanitize_text_field($value): string { return (string) $value; }
final class CT_Woo_Client {
    public array $payloads = [];
    public function ingest_order(array $payload): array { $this->payloads[] = $payload; return ['status' => 'existing']; }
}
final class CT_Woo_Session {
    public array $selected = [];
    public function get_selected_option(): array { return $this->selected; }
}
final class WC_Order_Item_Product {
    public function get_meta(string $key, bool $single = true) { return ''; }
    public function get_product() { return null; }
    public function get_id(): int { return 1; }
    public function get_name(): string { return 'Fixture product'; }
    public function get_quantity(): int { return 1; }
    public function get_total(): float { return 4500; }
}
final class WC_Order {
    public function __construct(public array $meta = [], public array $titles = []) {}
    public function get_meta(string $key, bool $single = true) { return $this->meta[$key] ?? ''; }
    public function update_meta_data(string $key, $value): void { $this->meta[$key] = $value; }
    public function save(): void {}
    public function get_id(): int { return 541673; }
    public function get_currency(): string { return 'NGN'; }
    public function get_total(): float { return 7000; }
    public function is_paid(): bool { return true; }
    public function get_status(): string { return 'completed'; }
    public function get_shipping_state(): string { return 'FC'; }
    public function get_billing_state(): string { return ''; }
    public function get_address(string $type = 'billing'): array { return []; }
    public function get_billing_first_name(): string { return 'Test'; }
    public function get_billing_last_name(): string { return 'Buyer'; }
    public function get_billing_email(): string { return 'fixture@example.invalid'; }
    public function get_billing_phone(): string { return '08000000000'; }
    public function get_items(string $type): array {
        if ($type !== 'shipping') { return [new WC_Order_Item_Product()]; }
        return array_map(static fn ($title) => new class($title) {
            public function __construct(private string $title) {}
            public function get_method_title(): string { return $this->title; }
        }, $this->titles);
    }
}
require_once dirname(__DIR__) . '/includes/class-ct-woo-settings.php';
require_once dirname(__DIR__) . '/includes/class-ct-woo-order-ingest.php';
require_once dirname(__DIR__) . '/includes/class-ct-woo-order-admin.php';
require_once dirname(__DIR__) . '/includes/class-ct-woo-order-meta.php';
function check(bool $ok, string $message): void { if (!$ok) { throw new RuntimeException($message); } }
$settings = new CT_Woo_Settings();
$session = new CT_Woo_Session();
$client = new CT_Woo_Client();
$ingest = new CT_Woo_Order_Ingest($settings, $client, $session);
$build = new ReflectionMethod($ingest, 'build_ingest_payload');
$payload = static fn ($order) => $build->invoke($ingest, $order, 'order_ingest_completed')['payload'];
foreach (['Maitama' => ['abuja_maitama_ap_locker', '2100016567'], 'Apo' => ['abuja_apo_ap_locker', '2100016566']] as $place => [$code, $id]) {
    $order = new WC_Order([], ['AP Filling Station, ' . $place]);
    $p = $payload($order);
    check($p['route_code'] === 'abuja_fez_locker_pickup', 'Missing metadata must preserve ' . $place);
    check($p['locker_location_code'] === $code && $p['provider_location_id'] === $id, 'Correct locker identity');
    check($p['provider_hint'] === 'fez' && $p['payment_state'] === 'cleared', 'Provider and payment unchanged');
    check((new CT_Woo_Order_Admin())->build_fulfillment_summary($order)['primary'] === 'FEZ Locker', 'Summary uses recovered selection');
    check($payload($order) === $p, 'Repeated completion is deterministic');
}
$option = ['mode' => 'locker_pickup', 'locker_location_code' => 'abuja_apo_ap_locker', 'option_code' => 'locker_pickup.abuja_apo_ap_locker', 'currency' => 'NGN'];
$snapshot = ['quote_id' => 'fixture-quote', 'option' => $option];
check($payload(new WC_Order(['_ct_quote_snapshot_json' => json_encode($snapshot)]))['locker_location_code'] === 'abuja_apo_ap_locker', 'Recover snapshot');
check($payload(new WC_Order(['_ct_selected_option_code' => 'locker_pickup.abuja_maitama_ap_locker']))['locker_location_code'] === 'abuja_maitama_ap_locker', 'Recover saved option');
$session->selected = $snapshot;
$persisted = new WC_Order();
(new CT_Woo_Order_Meta($settings, $session))->persist_order_meta($persisted);
$session->selected = [];
(new CT_Woo_Order_Meta($settings, $session))->persist_order_meta($persisted);
check($payload($persisted)['locker_location_code'] === 'abuja_apo_ap_locker', 'Missing session cannot erase saved selection');
check($persisted->get_meta('_ct_quote_id') === 'fixture-quote', 'Quote identity preserved');
foreach ([
    new WC_Order([], ['AP Filling Station, Apo', 'AP Filling Station, Maitama']),
    new WC_Order(['_ct_locker_location_code' => 'abuja_apo_ap_locker'], ['AP Filling Station, Maitama']),
    new WC_Order(['_ct_fulfillment_mode' => 'delivery', '_ct_locker_location_code' => 'abuja_apo_ap_locker']),
    new WC_Order(['_ct_locker_location_code' => 'abuja_unknown']),
    new WC_Order([], ['AP Filling Station, Unknown']),
    new WC_Order([], ['Abuja locker pickup']),
] as $order) {
    check(!empty($payload($order)['fulfillment_mapping_issue']), 'Conflicting or unknown locker requires review');
    check((new CT_Woo_Order_Admin())->build_fulfillment_summary($order)['primary'] === 'Fulfillment needs review', 'Mapping issue visible');
}
foreach (['Delivery', 'AP', 'Deliver near Maitama', 'AP Filling Station, Maitama express'] as $title) {
    check($payload(new WC_Order([], [$title]))['route_code'] !== 'abuja_fez_locker_pickup', 'Do not guess from generic words');
}
check($payload(new WC_Order([], ['Lekki Smart Locker']))['route_code'] === 'lekki_locker_pickup', 'Existing Lekki locker preserved');
check($payload(new WC_Order([], ['Shift Two - Lekki Pick Up']))['route_code'] === 'lekki_pickup', 'Existing pickup preserved');
echo "locker-selection-recovery-test: ok\n";
