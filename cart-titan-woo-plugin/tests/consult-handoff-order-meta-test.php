<?php

declare(strict_types=1);

define('ABSPATH', __DIR__ . '/');

function wp_json_encode($value): string
{
    return json_encode($value);
}

function get_woocommerce_currency(): string
{
    return 'NGN';
}

final class WC_Order
{
    public array $meta = [];

    public function update_meta_data(string $key, $value): void
    {
        $this->meta[$key] = $value;
    }
}

final class CT_Woo_Settings
{
    public function get(string $key): string
    {
        return $key === 'store_code' ? 'uby' : '';
    }
}

final class CT_Woo_Session
{
    public function get_selected_option(): array
    {
        return [];
    }

    public function get_consult_handoff(): array
    {
        return [
            'code' => 'BBR-1234',
            'source_kind' => 'recommendation',
            'source_public_id' => 'reco-1',
            'client_public_id' => 'client-1',
            'client_email' => 'jane@example.com',
            'client_phone' => '08000000000',
            'esthetician_code' => 'benedicta',
            'esthetician_name' => 'Benedicta Chidubem Udeigwe',
            'source_channel' => 'whatsapp',
            'source_reason' => 'follow_up',
            'products' => [
                ['sku' => 'BB-CLE-001', 'quantity' => 1],
            ],
            'load_result' => ['added' => 1, 'skipped' => 0],
        ];
    }
}

require_once dirname(__DIR__) . '/includes/class-ct-woo-order-meta.php';

function assert_true(bool $condition, string $message): void
{
    if (! $condition) {
        fwrite(STDERR, "Assertion failed: {$message}\n");
        exit(1);
    }
}

$order = new WC_Order();
$meta = new CT_Woo_Order_Meta(new CT_Woo_Settings(), new CT_Woo_Session());
$meta->persist_order_meta($order);

assert_true($order->meta['_bb_consult_code'] === 'BBR-1234', 'consult code should persist to Woo order meta');
assert_true($order->meta['_bb_consult_source_kind'] === 'recommendation', 'consult source kind should persist');
assert_true($order->meta['_bb_consult_source_public_id'] === 'reco-1', 'consult source public id should persist');
assert_true($order->meta['_bb_consult_client_public_id'] === 'client-1', 'client id should persist');
assert_true($order->meta['_bb_consult_esthetician_code'] === 'benedicta', 'esthetician code should persist');
assert_true($order->meta['_bb_consult_source_channel'] === 'whatsapp', 'source channel should persist');
assert_true(json_decode($order->meta['_bb_consult_products_snapshot_json'], true)[0]['sku'] === 'BB-CLE-001', 'product snapshot should persist');

echo "consult-handoff-order-meta-test: ok\n";
