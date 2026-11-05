<?php

if (! defined('ABSPATH')) {
    exit;
}

require_once __DIR__ . '/class-ct-woo-product-barcodes.php';

require_once __DIR__ . '/class-ct-woo-locker-selection.php';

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
        add_action('woocommerce_payment_complete', [$this, 'ingest_paid_order'], 20, 1);
        add_action('woocommerce_order_status_processing', [$this, 'ingest_paid_order'], 20, 1);
        add_action('woocommerce_order_status_completed', [$this, 'ingest_completed_order'], 20, 1);
    }

    public function ingest_order(int $order_id, array $posted_data, WC_Order $order): void
    {
        if (! $this->settings->is_enabled('enable_post_order_ingest')) {
            return;
        }

        $this->send_order_ingest($order, 'order_ingest');
    }

    public function ingest_paid_order($order): void
    {
        if (! $this->settings->is_enabled('enable_post_order_ingest')) {
            return;
        }

        $wc_order = $order instanceof WC_Order ? $order : wc_get_order($order);
        if (! $wc_order instanceof WC_Order) {
            return;
        }

        if (! $wc_order->is_paid()) {
            return;
        }

        $this->send_order_ingest($wc_order, 'order_ingest_paid');
    }

    public function ingest_completed_order($order): void
    {
        if (! $this->settings->is_enabled('enable_post_order_ingest')) {
            return;
        }

        $wc_order = $order instanceof WC_Order ? $order : wc_get_order($order);
        if (! $wc_order instanceof WC_Order) {
            return;
        }

        if (! $wc_order->is_paid()) {
            return;
        }

        $this->send_order_ingest($wc_order, 'order_ingest_completed');
    }

    private function send_order_ingest(WC_Order $order, string $context): void
    {
        if (in_array($order->get_status(), ['shipped', 'completed'], true) && $order->get_meta('_ct_fulfillment_reflected_status') === $order->get_status()) {
            return; // Cart owns this fulfillment event; do not replay it back.
        }
        try {
            $response = $this->client->ingest_order($this->build_ingest_payload($order, $context));
            $this->persist_ingest_response($order, $response);
        } catch (Throwable $exception) {
            if ($this->settings->is_enabled('debug_logging')) {
                wc_get_logger()->error($exception->getMessage(), ['source' => 'cart-titan-woo', 'context' => $context]);
            }
        }

        $this->mark_consult_handoff_converted($order, $context);
    }

    private function persist_ingest_response(WC_Order $order, array $response): void
    {
        if (! method_exists($order, 'update_meta_data')) {
            return;
        }

        if (! empty($response['order_operation_id'])) {
            $order->update_meta_data('_ct_order_operation_id', sanitize_text_field((string) $response['order_operation_id']));
        }
        if (! empty($response['status'])) {
            $order->update_meta_data('_ct_order_ingest_status', sanitize_text_field((string) $response['status']));
        }
        $order->update_meta_data('_ct_order_ingested_at', gmdate('c'));

        if (method_exists($order, 'save')) {
            $order->save();
        }
    }

    private function build_ingest_payload(WC_Order $order, string $context = 'order_ingest'): array
    {
        $snapshot_json = (string) $order->get_meta('_ct_quote_snapshot_json', true);
        $snapshot = $snapshot_json ? json_decode($snapshot_json, true) : [];
        $snapshot = is_array($snapshot) ? $snapshot : [];
        $locker_selection = CT_Woo_Locker_Selection::resolve($order);
        $fulfillment = $this->build_fulfillment_fields($order);
        $state_code = $this->normalize_string(
            $order->get_meta('_ct_state_code', true)
            ?: $order->get_shipping_state()
            ?: $order->get_billing_state()
        );
        $provider_hint = ($locker_selection['code'] !== null ? 'fez' : null) ?: $this->normalize_string($order->get_meta('_ct_provider_hint', true))
            ?: $this->provider_hint_from_snapshot($snapshot)
            ?: $this->provider_hint_from_shipping_text(
                $this->shipping_lines_text($order),
                $fulfillment['fulfillment_mode'],
                $fulfillment['service_level_code'],
                $this->normalize_string($order->get_meta('_ct_coverage_code', true))
            );
        $created = method_exists($order, 'get_date_created') ? $order->get_date_created() : null;

        return [
            'external_id' => 'woo_order:' . $order->get_id(),
            'source_system' => 'woocommerce',
            'channel_code' => 'ECOM',
            'occurred_at' => gmdate('c'),
            'payload' => [
                'external_order_id' => (string) $order->get_id(),
                'placed_at' => $created instanceof DateTimeInterface ? $created->format(DATE_ATOM) : null,
                'source_order_status' => method_exists($order, 'get_status') ? $this->normalize_string($order->get_status()) : null,
                'source_ingest_context' => $context,
                'currency_code' => $order->get_currency(),
                'total' => method_exists($order, 'get_total') ? $order->get_total() : null,
                'commercial_charges' => $this->commercial_charges($order),
                'payment_state' => $order->is_paid() ? 'cleared' : 'pending',
                'is_actionable' => $order->is_paid(),
                'store_code' => $this->normalize_string($order->get_meta('_ct_store_code', true) ?: $this->settings->get('store_code')),
                'fulfillment_mapping_issue' => $fulfillment['mapping_issue'] ?? $locker_selection['issue'],
                'route_code' => $fulfillment['route_code'],
                'route_name' => $fulfillment['route_name'],
                'fulfillment_method_code' => $fulfillment['fulfillment_method_code'],
                'fulfillment_mode' => $fulfillment['fulfillment_mode'],
                'service_level_code' => $fulfillment['service_level_code'],
                'checkout_delivery_charge_amount' => $order->get_meta('_ct_checkout_delivery_charge_amount', true),
                'free_delivery_applied' => $this->normalize_string($order->get_meta('_ct_free_delivery_applied', true)),
                'free_delivery_threshold_amount' => $order->get_meta('_ct_free_delivery_threshold_amount', true),
                'free_delivery_basis' => $this->normalize_string($order->get_meta('_ct_free_delivery_basis', true)),
                'free_delivery_basis_amount' => $order->get_meta('_ct_free_delivery_basis_amount', true),
                'original_delivery_charge_amount' => $order->get_meta('_ct_original_delivery_charge_amount', true),
                'delivery_discount_reason' => $this->normalize_string($order->get_meta('_ct_delivery_discount_reason', true)),
                'pickup_location_code' => $fulfillment['pickup_location_code'],
                'pickup_location_label' => $fulfillment['pickup_location_label'],
                'locker_location_code' => $fulfillment['locker_location_code'],
                'locker_location_label' => $fulfillment['locker_location_label'],
                'delivery_area_code' => $this->normalize_string($order->get_meta('_ct_delivery_area_code', true)),
                'delivery_area_label' => $this->normalize_string($order->get_meta('_ct_delivery_area_label', true)),
                'state_code' => $state_code,
                'coverage_code' => $this->normalize_string($order->get_meta('_ct_coverage_code', true)),
                'provider_hint' => $provider_hint,
                'provider_location_id' => $locker_selection['id'] ?: $this->normalize_string($order->get_meta('_ct_provider_location_id', true)),
                'provider_location_label' => $locker_selection['label'] ?: $this->normalize_string($order->get_meta('_ct_provider_location_label', true)),
                'provider_location_address' => $this->normalize_string($order->get_meta('_ct_provider_location_address', true)),
                'customer' => [
                    'name' => trim($order->get_billing_first_name() . ' ' . $order->get_billing_last_name()),
                    'email' => $order->get_billing_email(),
                    'phone' => $order->get_billing_phone(),
                ],
                'shipping_address' => $order->get_address('shipping'),
                'billing_address' => $order->get_address('billing'),
                'line_items' => array_values(array_map(
                    static function (WC_Order_Item_Product $item): array {
                        $product = $item->get_product();

                        return [
                            ...CT_Woo_Product_Barcodes::for_product($product),
                            ...self::combo_choices($item),
                            'id' => (string) $item->get_id(),
                            'sku' => $product ? $product->get_sku() : '',
                            'name' => $item->get_name(),
                            'quantity' => (float) $item->get_quantity(),
                            'unit_price' => (float) ($item->get_total() / max(1, (int) $item->get_quantity())),
                            'product_ref' => $product ? 'woo:product:' . $product->get_id() : null,
                        ];
                    },
                    $order->get_items('line_item')
                )),
                'consult_recommendation_attribution' => $this->build_consult_attribution($order),
                'quote_snapshot' => $snapshot,
            ],
        ];
    }

    private static function combo_choices(WC_Order_Item_Product $item): array
    {
        $choices = $item->get_meta('_bb_combo_choices', true);
        if (is_string($choices)) { $choices = json_decode($choices, true); }
        return is_array($choices) && $choices ? ['combo_choices' => $choices] : [];
    }

    private function mark_consult_handoff_converted(WC_Order $order, string $context): void
    {
        if (! $order->is_paid()) {
            return;
        }

        $code = $this->normalize_string($order->get_meta('_bb_consult_code', true));
        if ($code === null || $this->settings->get('consult_website_token') === '') {
            return;
        }

        try {
            $this->client->convert_consult_handoff(
                $code,
                [
                    'website_order_id' => (string) $order->get_id(),
                    'website_order_number' => method_exists($order, 'get_order_number') ? (string) $order->get_order_number() : (string) $order->get_id(),
                    'purchased_products' => $this->build_consult_purchased_products($order),
                ]
            );
            $order->update_meta_data('_bb_consult_conversion_status', 'converted');
            $order->update_meta_data('_bb_consult_converted_at', gmdate('c'));
            if (method_exists($order, 'save')) {
                $order->save();
            }
        } catch (Throwable $exception) {
            $order->update_meta_data('_bb_consult_conversion_status', 'failed');
            $order->update_meta_data('_bb_consult_conversion_error', $exception->getMessage());
            if (method_exists($order, 'save')) {
                $order->save();
            }
            if ($this->settings->is_enabled('debug_logging')) {
                wc_get_logger()->error($exception->getMessage(), ['source' => 'cart-titan-woo', 'context' => $context . '_consult_convert']);
            }
        }
    }

    private function commercial_charges(WC_Order $order): ?array
    {
        foreach (['get_shipping_total', 'get_total_fees', 'get_total_tax'] as $method) {
            if (! method_exists($order, $method)) {
                return null;
            }
        }
        return [
            'shipping' => (string) $order->get_shipping_total(),
            'fees' => (string) $order->get_total_fees(),
            'tax' => (string) $order->get_total_tax(),
        ];
    }

    private function build_consult_attribution(WC_Order $order): ?array
    {
        $code = $this->normalize_string($order->get_meta('_bb_consult_code', true));
        if ($code === null) {
            return null;
        }

        return [
            'code' => $code,
            'source_kind' => $this->normalize_string($order->get_meta('_bb_consult_source_kind', true)),
            'source_public_id' => $this->normalize_string($order->get_meta('_bb_consult_source_public_id', true)),
            'client_public_id' => $this->normalize_string($order->get_meta('_bb_consult_client_public_id', true)),
            'client_email' => $this->normalize_string($order->get_meta('_bb_consult_client_email', true)),
            'client_phone' => $this->normalize_string($order->get_meta('_bb_consult_client_phone', true)),
            'esthetician_code' => $this->normalize_string($order->get_meta('_bb_consult_esthetician_code', true)),
            'esthetician_name' => $this->normalize_string($order->get_meta('_bb_consult_esthetician_name', true)),
            'source_channel' => $this->normalize_string($order->get_meta('_bb_consult_source_channel', true)),
            'source_reason' => $this->normalize_string($order->get_meta('_bb_consult_source_reason', true)),
            'products_snapshot' => $this->decode_json_meta($order->get_meta('_bb_consult_products_snapshot_json', true)),
            'load_result' => $this->decode_json_meta($order->get_meta('_bb_consult_load_result_json', true)),
        ];
    }

    private function build_consult_purchased_products(WC_Order $order): array
    {
        return array_map(
            static function (WC_Order_Item_Product $item): array {
                $product = $item->get_product();

                return [
                    'sku' => $product ? $product->get_sku() : '',
                    'quantity' => max(1, (int) $item->get_quantity()),
                    'amount_kobo' => (int) round(((float) $item->get_total()) * 100),
                ];
            },
            $order->get_items('line_item')
        );
    }

    private function decode_json_meta($value): array
    {
        $decoded = json_decode((string) $value, true);

        return is_array($decoded) ? $decoded : [];
    }

    private function build_fulfillment_fields(WC_Order $order): array
    {
        $snapshot = $this->decode_json_meta($order->get_meta('_ct_quote_snapshot_json', true));
        $option = is_array($snapshot['option'] ?? null) ? $snapshot['option'] : [];
        $meta_mode = $this->normalize_string($order->get_meta('_ct_fulfillment_mode', true));
        $quote_mode = $this->normalize_string($option['mode'] ?? null);
        $saved_mode = $meta_mode ?: $quote_mode;
        $mode = $saved_mode ?: 'delivery';
        $pickup_location_code = $this->normalize_string($order->get_meta('_ct_pickup_location_code', true)) ?: $this->normalize_string($option['pickup_location_code'] ?? null);
        $locker_location_code = $this->normalize_string($order->get_meta('_ct_locker_location_code', true)) ?: $this->normalize_string($option['locker_location_code'] ?? null);
        $service_level_code = $this->normalize_string($order->get_meta('_ct_service_level_code', true)) ?: $this->normalize_string($option['service_level_code'] ?? null);
        $mapping_issue = $meta_mode && $quote_mode && $meta_mode !== $quote_mode
            ? 'Saved fulfillment choices conflict; review the checkout selection.'
            : null;
        $legacy_store = $this->legacy_store_pickup_code($order);
        if ($saved_mode === 'delivery') {
            $pickup_location_code = null;
            $locker_location_code = null;
            if ($legacy_store !== null) {
                $mapping_issue = 'Saved delivery choice conflicts with a store pickup shipping line; review the selection.';
            }
        }

        $selection = CT_Woo_Locker_Selection::resolve($order);
        if ($selection['code'] !== null && $selection['issue'] === null && $mapping_issue === null) {
            $mode = 'locker_pickup';
            $locker_location_code = $selection['code'];
            $service_level_code = 'locker';
        }

        // Labels can recover a known legacy location only without a saved mode.
        $shipping_text = $this->shipping_lines_text($order);
        $inferred_store_pickup = false;
        if ($saved_mode === null && $mode === 'delivery' && $pickup_location_code === null && $locker_location_code === null) {
            if ($selection['issue'] === null && str_contains($shipping_text, 'lekki') && ($service_level_code === 'locker' || str_contains($shipping_text, 'locker'))) {
                $mode = 'locker_pickup';
                $locker_location_code = 'lekki_smart_locker';
            } elseif ($selection['issue'] === null && $legacy_store !== null) {
                $mode = 'store_pickup';
                $inferred_store_pickup = true;
                $pickup_location_code = $legacy_store;
            }
        }

        if ($mode === 'store_pickup' || $pickup_location_code !== null) {
            $location = $this->pickup_location_context($pickup_location_code);

            return [
                'mapping_issue' => $mapping_issue,
                'route_code' => $location['route_code'],
                'route_name' => $location['route_name'],
                'fulfillment_method_code' => 'store_pickup',
                'fulfillment_mode' => 'store_pickup',
                'service_level_code' => $service_level_code ?: 'pickup',
                'pickup_location_code' => $pickup_location_code,
                'pickup_location_label' => $inferred_store_pickup ? $location['route_name'] : $location['location_label'],
                'locker_location_code' => null,
                'locker_location_label' => null,
            ];
        }

        if ($mode === 'locker_pickup' || $locker_location_code !== null) {
            $location = $this->locker_location_context($locker_location_code);

            return [
                'mapping_issue' => $mapping_issue,
                'route_code' => $location['route_code'],
                'route_name' => $location['route_name'],
                'fulfillment_method_code' => 'locker_pickup',
                'fulfillment_mode' => 'locker_pickup',
                'service_level_code' => $service_level_code ?: 'locker',
                'pickup_location_code' => null,
                'pickup_location_label' => null,
                'locker_location_code' => $locker_location_code,
                'locker_location_label' => $location['location_label'],
            ];
        }

        return [
            'mapping_issue' => $mapping_issue,
            'route_code' => 'standard_delivery',
            'route_name' => 'Standard delivery',
            'fulfillment_method_code' => 'provider_delivery',
            'fulfillment_mode' => 'delivery',
            'service_level_code' => $service_level_code,
            'pickup_location_code' => null,
            'pickup_location_label' => null,
            'locker_location_code' => null,
            'locker_location_label' => null,
        ];
    }

    private function legacy_store_pickup_code(WC_Order $order): ?string
    {
        foreach ((array) $order->get_items('shipping') as $item) {
            if (! is_object($item) || ! method_exists($item, 'get_method_title')) {
                continue;
            }
            $title = strtolower(trim((string) $item->get_method_title()));
            if (preg_match('/^(?:shift (?:one|two) - )?(lekki|surulere)(?: store| lagos)? pick ?up(?:$| \()/u', $title, $match)) {
                return $match[1] . '_store';
            }
        }

        return null;
    }

    private function pickup_location_context(?string $location_code): array
    {
        if ($location_code === 'surulere_store') {
            return [
                'route_code' => 'surulere_pickup',
                'route_name' => 'Surulere Store Pickup',
                'location_label' => 'Surulere store',
            ];
        }

        if ($location_code === 'lekki_store') {
            return [
                'route_code' => 'lekki_pickup',
                'route_name' => 'Lekki Store Pickup',
                'location_label' => 'Lekki store',
            ];
        }

        return [
            'route_code' => 'store_pickup',
            'route_name' => 'Store Pickup',
            'location_label' => 'Store pickup',
        ];
    }

    private function locker_location_context(?string $location_code): array
    {
        if ($location_code === 'lekki_smart_locker') {
            return [
                'route_code' => 'lekki_locker_pickup',
                'route_name' => 'Lekki Smart Locker Pickup',
                'location_label' => 'Lekki Smart Locker',
            ];
        }

        if ($location_code === 'abuja_apo_ap_locker') {
            return [
                'route_code' => 'abuja_fez_locker_pickup',
                'route_name' => 'Abuja Fez Locker Pickup',
                'location_label' => 'AP Filling Station, Apo',
            ];
        }

        if ($location_code === 'abuja_maitama_ap_locker') {
            return [
                'route_code' => 'abuja_fez_locker_pickup',
                'route_name' => 'Abuja Fez Locker Pickup',
                'location_label' => 'AP Filling Station, Maitama',
            ];
        }

        return [
            'route_code' => 'locker_pickup',
            'route_name' => 'Locker Pickup',
            'location_label' => 'Locker pickup',
        ];
    }

    private function provider_hint_from_snapshot(array $snapshot): ?string
    {
        $option = $snapshot['option'] ?? null;
        if (! is_array($option)) {
            return null;
        }

        return $this->normalize_string($option['provider_hint'] ?? null);
    }

    private function provider_hint_from_shipping_text(
        string $shipping_text,
        ?string $fulfillment_mode,
        ?string $service_level_code,
        ?string $coverage_code
    ): ?string {
        $text = strtolower($shipping_text);
        if ($text === '') {
            return null;
        }

        if (str_contains($text, 'abc')) {
            return 'abc';
        }

        if (str_contains($text, 'gigm') || str_contains($text, 'gig')) {
            return 'gig';
        }

        if (str_contains($text, 'dellyman')) {
            return 'dellyman';
        }

        if (str_contains($text, 'dle')) {
            return 'dle_interstate';
        }

        if (str_contains($text, 'fez')) {
            return $this->looks_interstate_delivery($text, $fulfillment_mode, $service_level_code, $coverage_code)
                ? 'fez_interstate'
                : 'fez';
        }

        return null;
    }

    private function looks_interstate_delivery(
        string $shipping_text,
        ?string $fulfillment_mode,
        ?string $service_level_code,
        ?string $coverage_code
    ): bool {
        return $fulfillment_mode === 'delivery'
            && (
                $coverage_code === 'interstate'
                || $service_level_code === 'interstate'
                || str_contains($shipping_text, 'interstate')
                || str_contains($shipping_text, 'extended')
                || str_contains($shipping_text, '5-7')
            );
    }

    private function shipping_lines_text(WC_Order $order): string
    {
        if (! method_exists($order, 'get_items')) {
            return '';
        }

        $parts = [];
        foreach ((array) $order->get_items('shipping') as $item) {
            foreach (['get_method_title', 'get_method_id', 'get_name'] as $method) {
                if (is_object($item) && method_exists($item, $method)) {
                    $value = $this->normalize_string($item->{$method}());
                    if ($value !== null) {
                        $parts[] = $value;
                    }
                }
            }
        }

        return strtolower(implode(' ', $parts));
    }

    private function normalize_string($value): ?string
    {
        if (! is_scalar($value)) {
            return null;
        }

        $normalized = trim((string) $value);

        return $normalized === '' ? null : $normalized;
    }
}
