<?php

if (! defined('ABSPATH')) {
    exit;
}

final class CT_Woo_Order_Ingest
{
    private CT_Woo_Settings $settings;
    private CT_Woo_Client $client;
    private CT_Woo_Session $session;

    public function __construct(CT_Woo_Settings $settings, CT_Woo_Client $client, CT_Woo_Session $session)
    {
        $this->settings = $settings;
        $this->client = $client;
        $this->session = $session;
    }

    public function register(): void
    {
        add_action('woocommerce_checkout_order_processed', [$this, 'ingest_order'], 20, 3);
    }

    public function ingest_order(int $order_id, array $posted_data, WC_Order $order): void
    {
        if (! $this->settings->is_enabled('enable_post_order_ingest')) {
            return;
        }

        try {
            $this->client->ingest_order($this->build_ingest_payload($order));
        } catch (Throwable $exception) {
            if ($this->settings->is_enabled('debug_logging')) {
                wc_get_logger()->error($exception->getMessage(), ['source' => 'cart-titan-woo', 'context' => 'order_ingest']);
            }
        }
    }

    private function build_ingest_payload(WC_Order $order): array
    {
        $snapshot_json = (string) $order->get_meta('_ct_quote_snapshot_json', true);
        $snapshot = $snapshot_json ? json_decode($snapshot_json, true) : [];

        return [
            'external_id' => 'woo_order:' . $order->get_id(),
            'source_system' => 'woocommerce',
            'channel_code' => 'ECOM',
            'occurred_at' => gmdate('c'),
            'payload' => [
                'external_order_id' => (string) $order->get_id(),
                'currency_code' => $order->get_currency(),
                'payment_state' => $order->is_paid() ? 'cleared' : 'pending',
                'is_actionable' => $order->is_paid(),
                'service_level_code' => $order->get_meta('_ct_service_level_code', true),
                'checkout_delivery_charge_amount' => $order->get_meta('_ct_checkout_delivery_charge_amount', true),
                'customer' => [
                    'name' => trim($order->get_billing_first_name() . ' ' . $order->get_billing_last_name()),
                    'email' => $order->get_billing_email(),
                    'phone' => $order->get_billing_phone(),
                ],
                'line_items' => array_map(
                    static function (WC_Order_Item_Product $item): array {
                        $product = $item->get_product();

                        return [
                            'id' => (string) $item->get_id(),
                            'sku' => $product ? $product->get_sku() : '',
                            'name' => $item->get_name(),
                            'quantity' => (float) $item->get_quantity(),
                            'unit_price' => (float) ($item->get_total() / max(1, (int) $item->get_quantity())),
                            'product_ref' => $product ? 'woo:product:' . $product->get_id() : null,
                        ];
                    },
                    $order->get_items('line_item')
                ),
                'quote_snapshot' => $snapshot,
            ],
        ];
    }
}
