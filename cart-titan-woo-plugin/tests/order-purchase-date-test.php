<?php
declare(strict_types=1);
define('ABSPATH', __DIR__ . '/');
function get_option(string $key, array $default = []): array { return ['store_code' => 'uby']; }
final class WC_Order {
    public function __construct(private ?DateTimeInterface $created) {}
    public function get_date_created(): ?DateTimeInterface { return $this->created; }
    public function get_meta(string $key, bool $single = true) { return ''; }
    public function get_id(): int { return 123; }
    public function get_currency(): string { return 'NGN'; }
    public function get_total(): string { return '1000'; }
    public function get_shipping_total(): string { return '0'; }
    public function get_total_fees(): string { return '0'; }
    public function get_total_tax(): string { return '0'; }
    public function is_paid(): bool { return true; }
    public function get_status(): string { return 'processing'; }
    public function get_shipping_state(): string { return 'LA'; }
    public function get_billing_state(): string { return 'LA'; }
    public function get_address(string $type = 'billing'): array { return []; }
    public function get_billing_first_name(): string { return 'Fixture'; }
    public function get_billing_last_name(): string { return 'Customer'; }
    public function get_billing_email(): string { return 'fixture@example.invalid'; }
    public function get_billing_phone(): string { return ''; }
    public function get_items(string $type): array { return []; }
}
require_once dirname(__DIR__) . '/includes/class-ct-woo-settings.php';
require_once dirname(__DIR__) . '/includes/class-ct-woo-order-ingest.php';
$ingest = (new ReflectionClass(CT_Woo_Order_Ingest::class))->newInstanceWithoutConstructor();
(new ReflectionProperty($ingest, 'settings'))->setValue($ingest, new CT_Woo_Settings());
$build = new ReflectionMethod($ingest, 'build_ingest_payload');
$created = new DateTimeImmutable('2026-09-15T23:30:00+00:00');
foreach (['order_ingest', 'order_ingest_paid', 'order_ingest_completed'] as $context) {
    $body = $build->invoke($ingest, new WC_Order($created), $context);
    if (($body['payload']['placed_at'] ?? null) !== $created->format(DATE_ATOM)) {
        throw new RuntimeException('Delayed ingest must preserve the original purchase timestamp');
    }
    if (abs(strtotime($body['occurred_at']) - time()) > 10) {
        throw new RuntimeException('The event timestamp must remain separate from the purchase timestamp');
    }
}
$legacy = $build->invoke($ingest, new WC_Order(null), 'order_ingest');
if (($legacy['payload']['placed_at'] ?? null) !== null) {
    throw new RuntimeException('A missing source timestamp must not be invented');
}
echo "order-purchase-date-test: ok\n";
