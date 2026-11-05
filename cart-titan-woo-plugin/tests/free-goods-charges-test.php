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
    public function get_total(): float { return 0; }
}
final class WC_Order {
    public function __construct(public array $meta = [], public array $titles = []) {}
    public function get_meta(string $key, bool $single = true) { return $this->meta[$key] ?? ''; }
    public function update_meta_data(string $key, $value): void { $this->meta[$key] = $value; }
    public function save(): void {}
    public function get_id(): int { return 541673; }
    public function get_currency(): string { return 'NGN'; }
    public function get_total(): float { return 2637.50; }
    public function get_shipping_total(): string { return "2500.00"; }
    public function get_total_fees(): string { return "137.50"; }
    public function get_total_tax(): string { return "0.00"; }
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
        if ($type !== 'shipping') { return [12001 => new WC_Order_Item_Product()]; }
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
$order = new WC_Order([], ['AP Filling Station, Apo']);
$p = $payload($order);
check(array_is_list($p['line_items']), 'Woo item IDs must serialize as a JSON list, not an object');
check($p['total'] === 2637.50, 'Preserve the actual paid total');
check($p['commercial_charges'] === ['shipping' => '2500.00', 'fees' => '137.50', 'tax' => '0.00'], 'Keep explicit charges including fees');
check($p['line_items'][0]['unit_price'] === 0.0 && $p['line_items'][0]['quantity'] === 1.0, 'Do not invent a merchandise value');
check($p['payment_state'] === 'cleared' && $p['locker_location_code'] === 'abuja_apo_ap_locker', 'Preserve payment and locker selection');
check($order->get_total() === 2637.50, 'Payload generation does not edit Woo prices');
echo "free-goods-charges-test: ok\n";
