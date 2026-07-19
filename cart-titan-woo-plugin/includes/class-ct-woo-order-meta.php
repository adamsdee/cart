<?php

if (! defined('ABSPATH')) {
    exit;
}

final class CT_Woo_Order_Meta
{
    private CT_Woo_Settings $settings;
    private CT_Woo_Session $session;

    public function __construct(CT_Woo_Settings $settings, CT_Woo_Session $session)
    {
        $this->settings = $settings;
        $this->session = $session;
    }

    public function register(): void
    {
        add_action('woocommerce_checkout_create_order', [$this, 'persist_order_meta'], 20, 2);
    }

    public function persist_order_meta(WC_Order $order): void
    {
        $selected = $this->session->get_selected_option();
        $option = $selected['option'] ?? null;
        if (! is_array($option)) {
            return;
        }

        $snapshot = [
            'quote_id' => $selected['quote_id'] ?? '',
            'expires_at' => $selected['expires_at'] ?? '',
            'selected_rate_id' => $selected['selected_rate_id'] ?? '',
            'option' => $option,
        ];

        $order->update_meta_data('_ct_quote_id', (string) ($selected['quote_id'] ?? ''));
        $order->update_meta_data('_ct_store_code', $this->settings->get('store_code'));
        $order->update_meta_data('_ct_fulfillment_mode', (string) ($option['mode'] ?? ''));
        $order->update_meta_data('_ct_selected_option_code', (string) ($option['option_code'] ?? ''));
        $order->update_meta_data('_ct_checkout_delivery_charge_amount', (string) ($option['checkout_delivery_charge_amount'] ?? '0'));
        $order->update_meta_data('_ct_checkout_delivery_currency', (string) ($option['currency'] ?? get_woocommerce_currency()));
        $order->update_meta_data('_ct_pickup_location_code', (string) ($option['pickup_location_code'] ?? ''));
        $order->update_meta_data('_ct_locker_location_code', (string) ($option['locker_location_code'] ?? ''));
        $order->update_meta_data('_ct_service_level_code', (string) ($option['service_level_code'] ?? ''));
        $order->update_meta_data('_ct_delivery_area_code', (string) ($option['metadata']['area_code'] ?? ''));
        $order->update_meta_data('_ct_delivery_area_label', (string) ($option['metadata']['area_label'] ?? ''));
        $order->update_meta_data('_ct_resolution_source', (string) ($option['metadata']['resolution_source'] ?? ''));
        $order->update_meta_data('_ct_quote_status', (string) ($option['metadata']['decision_status'] ?? ''));
        $order->update_meta_data('_ct_unavailability_reason', (string) ($option['metadata']['reason_code'] ?? ''));
        $order->update_meta_data('_ct_rule_refs_json', wp_json_encode($option['metadata']['rule_refs'] ?? []));
        $order->update_meta_data('_ct_provider_hint', (string) ($option['provider_hint'] ?? ''));
        $order->update_meta_data('_ct_quote_expires_at', (string) ($selected['expires_at'] ?? ''));
        $order->update_meta_data('_ct_quote_snapshot_json', wp_json_encode($snapshot));
    }
}
