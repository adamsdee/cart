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
            $this->persist_consult_handoff_meta($order);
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
        $order->update_meta_data('_ct_state_code', (string) ($option['metadata']['state_code'] ?? ''));
        $order->update_meta_data('_ct_coverage_code', (string) ($option['metadata']['coverage_code'] ?? $option['metadata']['zone_group_code'] ?? ''));
        $order->update_meta_data('_ct_delivery_area_code', (string) ($option['metadata']['area_code'] ?? ''));
        $order->update_meta_data('_ct_delivery_area_label', (string) ($option['metadata']['area_label'] ?? ''));
        $order->update_meta_data('_ct_resolution_source', (string) ($option['metadata']['resolution_source'] ?? ''));
        $order->update_meta_data('_ct_quote_status', (string) ($option['metadata']['decision_status'] ?? ''));
        $order->update_meta_data('_ct_unavailability_reason', (string) ($option['metadata']['reason_code'] ?? ''));
        $order->update_meta_data('_ct_free_delivery_applied', ! empty($option['metadata']['free_delivery_applied']) ? 'yes' : 'no');
        $order->update_meta_data('_ct_free_delivery_threshold_amount', (string) ($option['metadata']['free_delivery_threshold_amount'] ?? ''));
        $order->update_meta_data('_ct_free_delivery_basis', (string) ($option['metadata']['free_delivery_basis'] ?? ''));
        $order->update_meta_data('_ct_free_delivery_basis_amount', (string) (
            $option['metadata']['cart_discounted_subtotal_amount']
            ?? $option['metadata']['cart_subtotal_amount']
            ?? ''
        ));
        $order->update_meta_data('_ct_original_delivery_charge_amount', (string) ($option['metadata']['original_customer_charge_amount'] ?? ''));
        $order->update_meta_data('_ct_delivery_discount_percent', (string) ($option['metadata']['delivery_discount_percent'] ?? '0.00'));
        $order->update_meta_data('_ct_delivery_discount_amount', (string) ($option['metadata']['delivery_discount_amount'] ?? '0.00'));
        $order->update_meta_data('_ct_delivery_discount_reason', (string) ($option['metadata']['delivery_discount_reason'] ?? ''));
        $order->update_meta_data('_ct_rule_refs_json', wp_json_encode($option['metadata']['rule_refs'] ?? []));
        $order->update_meta_data('_ct_provider_hint', (string) ($option['provider_hint'] ?? ''));
        $order->update_meta_data('_ct_provider_location_id', (string) ($option['metadata']['provider_location_id'] ?? ''));
        $order->update_meta_data('_ct_provider_location_label', (string) ($option['metadata']['provider_location_label'] ?? ''));
        $order->update_meta_data('_ct_provider_location_address', (string) ($option['metadata']['provider_location_address'] ?? ''));
        $order->update_meta_data('_ct_quote_expires_at', (string) ($selected['expires_at'] ?? ''));
        $order->update_meta_data('_ct_quote_snapshot_json', wp_json_encode($snapshot));
        $this->persist_consult_handoff_meta($order);
    }

    private function persist_consult_handoff_meta(WC_Order $order): void
    {
        if (! method_exists($this->session, 'get_consult_handoff')) {
            return;
        }

        $handoff = $this->session->get_consult_handoff();
        if (! is_array($handoff) || empty($handoff['code'])) {
            return;
        }

        $order->update_meta_data('_bb_consult_code', (string) ($handoff['code'] ?? ''));
        $order->update_meta_data('_bb_consult_source_kind', (string) ($handoff['source_kind'] ?? ''));
        $order->update_meta_data('_bb_consult_source_public_id', (string) ($handoff['source_public_id'] ?? ''));
        $order->update_meta_data('_bb_consult_client_public_id', (string) ($handoff['client_public_id'] ?? ''));
        $order->update_meta_data('_bb_consult_client_email', (string) ($handoff['client_email'] ?? ''));
        $order->update_meta_data('_bb_consult_client_phone', (string) ($handoff['client_phone'] ?? ''));
        $order->update_meta_data('_bb_consult_esthetician_code', (string) ($handoff['esthetician_code'] ?? ''));
        $order->update_meta_data('_bb_consult_esthetician_name', (string) ($handoff['esthetician_name'] ?? ''));
        $order->update_meta_data('_bb_consult_source_channel', (string) ($handoff['source_channel'] ?? ''));
        $order->update_meta_data('_bb_consult_source_reason', (string) ($handoff['source_reason'] ?? ''));
        $order->update_meta_data('_bb_consult_products_snapshot_json', wp_json_encode($handoff['products'] ?? []));
        $order->update_meta_data('_bb_consult_load_result_json', wp_json_encode($handoff['load_result'] ?? []));
    }
}
