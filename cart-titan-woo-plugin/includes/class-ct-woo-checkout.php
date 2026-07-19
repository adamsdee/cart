<?php

if (! defined('ABSPATH')) {
    exit;
}

final class CT_Woo_Checkout
{
    private CT_Woo_Settings $settings;
    private CT_Woo_Client $client;
    private CT_Woo_Session $session;
    private CT_Woo_Quote_Cache $quote_cache;

    public function __construct(CT_Woo_Settings $settings, CT_Woo_Client $client, CT_Woo_Session $session, CT_Woo_Quote_Cache $quote_cache)
    {
        $this->settings = $settings;
        $this->client = $client;
        $this->session = $session;
        $this->quote_cache = $quote_cache;
    }

    public function register(): void
    {
        add_action('woocommerce_before_order_notes', [$this, 'render_fulfillment_mode_fields'], 5);
        add_action('woocommerce_checkout_update_order_review', [$this, 'capture_checkout_state']);
        add_filter('woocommerce_package_rates', [$this, 'filter_package_rates'], 20, 2);
        add_action('woocommerce_checkout_process', [$this, 'revalidate_selection_before_order']);
        add_action('wp_enqueue_scripts', [$this, 'enqueue_checkout_script']);
    }

    public function filter_package_rates(array $rates, array $package): array
    {
        if (! $this->settings->is_enabled('enable_quotes')) {
            return $rates;
        }

        $payload = $this->build_quote_payload($package);
        $requested_fingerprint = $this->quote_cache->fingerprint($payload);
        $quote = $this->session->get_quote_response();

        if (! $this->quote_cache->should_reuse($quote, $this->session->get_quote_request_fingerprint(), $requested_fingerprint)) {
            try {
                $quote = $this->client->request_quote($payload);
            } catch (Throwable $exception) {
                $this->session->clear();
                $this->log('quote_failure', $exception->getMessage());

                return [];
            }

            $this->session->set_quote_response($quote);
            $this->session->set_quote_request_fingerprint($requested_fingerprint);
        }
        $quote_rates = [];
        foreach (($quote['options'] ?? []) as $option) {
            $rate_id = 'cart_titan:' . sanitize_title((string) $option['option_code']);
            $label = (string) ($option['label'] ?? 'Cart Titan option');
            $cost = (float) ($option['checkout_delivery_charge_amount'] ?? 0);
            $quote_rates[$rate_id] = new WC_Shipping_Rate($rate_id, $label, $cost, [], 'cart_titan');
        }

        return $quote_rates;
    }

    public function revalidate_selection_before_order(): void
    {
        if (! $this->settings->is_enabled('enable_quotes')) {
            return;
        }

        $intent = $this->session->get_fulfillment_intent();
        if (empty($intent['mode'])) {
            wc_add_notice(__('Choose a fulfillment path before placing the order.', 'cart-titan-woo-plugin'), 'error');

            return;
        }

        $chosen_methods = WC()->session ? (array) WC()->session->get('chosen_shipping_methods', []) : [];
        $chosen_method = $chosen_methods[0] ?? '';
        if ($chosen_method === '') {
            wc_add_notice(__('Select a fulfillment option before placing the order.', 'cart-titan-woo-plugin'), 'error');

            return;
        }

        $previous_quote = $this->session->get_quote_response();
        $previous_selection = $this->find_selected_option($previous_quote, $chosen_method);
        $revalidation_intent = $this->build_revalidation_intent($intent, $previous_selection);

        try {
            $quote = $this->client->request_quote($this->build_quote_payload($this->current_package(), $revalidation_intent));
        } catch (Throwable $exception) {
            $this->log('quote_revalidation_failure', $exception->getMessage());
            wc_add_notice(__('We could not confirm the current fulfillment price. Please refresh checkout and try again.', 'cart-titan-woo-plugin'), 'error');

            return;
        }

        $selected_option = $this->find_selected_option($quote, $chosen_method);
        if ($selected_option === null) {
            wc_add_notice(__('The selected fulfillment option is no longer available. Please choose an updated option.', 'cart-titan-woo-plugin'), 'error');
            $this->session->clear();

            return;
        }

        $this->session->set_quote_response($quote);
        $this->session->set_quote_request_fingerprint($this->quote_cache->fingerprint($this->build_quote_payload($this->current_package(), $revalidation_intent)));
        $this->session->set_selected_option($selected_option);
        $this->session->set_fulfillment_intent($this->build_revalidation_intent($intent, $selected_option));
    }

    public function render_fulfillment_mode_fields(): void
    {
        if (! is_checkout()) {
            return;
        }

        $intent = $this->session->get_fulfillment_intent();
        $selected_mode = (string) ($intent['mode'] ?? 'delivery');

        echo '<div class="ct-woo-mode-shell">';
        echo '<h3 class="ct-woo-mode-title">' . esc_html__('Delivery method', 'cart-titan-woo-plugin') . '</h3>';
        echo '<div class="ct-woo-mode-options">';
        foreach ($this->mode_options() as $value => $label) {
            printf(
                '<label class="ct-woo-mode-option"><input type="radio" name="ct_fulfillment_mode" value="%1$s" %2$s /> <span class="ct-woo-mode-copy">%3$s</span></label>',
                esc_attr($value),
                checked($selected_mode, $value, false),
                esc_html($label)
            );
        }
        echo '</div>';
        echo '<p class="ct-woo-mode-help">' . esc_html__('Choose how the customer will receive this order, then select the exact option from the shipping list below.', 'cart-titan-woo-plugin') . '</p>';
        echo '</div>';
    }

    public function capture_checkout_state(string $posted_data): void
    {
        parse_str($posted_data, $parsed);
        $current_intent = $this->session->get_fulfillment_intent();
        $mode = sanitize_text_field((string) ($parsed['ct_fulfillment_mode'] ?? $current_intent['mode'] ?? 'delivery'));
        if (! in_array($mode, array_keys($this->mode_options()), true)) {
            $mode = 'delivery';
        }

        $intent = [
            'mode' => $mode,
            'pickup_location_code' => null,
            'locker_location_code' => null,
        ];

        $chosen_method = '';
        if (! empty($parsed['shipping_method']) && is_array($parsed['shipping_method'])) {
            $chosen_method = sanitize_text_field((string) $parsed['shipping_method'][0]);
        }

        if ($chosen_method !== '') {
            $matched_option = $this->find_selected_option($this->session->get_quote_response(), $chosen_method);
            $intent = $this->build_revalidation_intent($intent, $matched_option);
            if ($matched_option !== null) {
                $this->session->set_selected_option($matched_option);
            }
        }

        $this->session->set_fulfillment_intent($intent);
    }

    public function enqueue_checkout_script(): void
    {
        if (! function_exists('is_checkout') || ! is_checkout()) {
            return;
        }

        wp_register_style('ct-woo-checkout', false, [], CT_WOO_PLUGIN_VERSION);
        wp_enqueue_style('ct-woo-checkout');
        wp_add_inline_style('ct-woo-checkout', $this->checkout_styles());

        wc_enqueue_js(
            <<<JS
jQuery(function($) {
  $(document.body).on('change', 'input[name="ct_fulfillment_mode"]', function() {
    $(document.body).trigger('update_checkout');
  });
});
JS
        );
    }

    private function build_quote_payload(array $package, ?array $intent_override = null): array
    {
        $destination = $package['destination'] ?? [];
        $intent = $intent_override ?? $this->session->get_fulfillment_intent();

        return [
            'channel' => 'woocommerce',
            'store_code' => $this->settings->get('store_code'),
            'currency' => get_woocommerce_currency(),
            'requested_at' => gmdate('c'),
            'cart' => [
                'subtotal_amount' => WC()->cart ? (float) WC()->cart->get_subtotal() : 0,
                'lines' => array_map(
                    static function (array $item): array {
                        $product = $item['data'] ?? null;

                        return [
                            'line_ref' => (string) ($item['key'] ?? ''),
                            'product_ref' => $product ? 'woo:product:' . $product->get_id() : null,
                            'sku' => $product ? $product->get_sku() : null,
                            'name' => $product ? $product->get_name() : null,
                            'quantity' => (int) ($item['quantity'] ?? 0),
                            'unit_price_amount' => $product ? (float) wc_get_price_excluding_tax($product) : 0,
                            'weight_grams' => $product && $product->get_weight() !== '' ? (int) round((float) $product->get_weight() * 1000) : null,
                        ];
                    },
                    WC()->cart ? WC()->cart->get_cart() : []
                ),
            ],
            'customer_context' => [
                'country_code' => $destination['country'] ?? '',
                'state_code' => $destination['state'] ?? '',
                'state_name' => $destination['state'] ?? '',
                'city_name' => $destination['city'] ?? '',
                'delivery_area_code' => null,
                'postal_code' => $destination['postcode'] ?? '',
            ],
            'fulfillment_intent' => [
                'mode' => $intent['mode'] ?? 'delivery',
                'pickup_location_code' => $intent['pickup_location_code'] ?? null,
                'locker_location_code' => $intent['locker_location_code'] ?? null,
            ],
        ];
    }

    private function current_package(): array
    {
        $packages = WC()->shipping()->get_packages();

        return is_array($packages) && isset($packages[0]) ? $packages[0] : [];
    }

    private function find_selected_option(array $quote, string $chosen_method): ?array
    {
        foreach (($quote['options'] ?? []) as $option) {
            $rate_id = 'cart_titan:' . sanitize_title((string) $option['option_code']);
            if ($rate_id === $chosen_method) {
                return [
                    'quote_id' => $quote['quote_id'] ?? '',
                    'expires_at' => $quote['expires_at'] ?? '',
                    'selected_rate_id' => $rate_id,
                    'option' => $option,
                ];
            }
        }

        return null;
    }

    private function build_revalidation_intent(array $intent, ?array $selection): array
    {
        $normalized = [
            'mode' => $intent['mode'] ?? 'delivery',
            'pickup_location_code' => null,
            'locker_location_code' => null,
        ];

        if ($selection === null || ! isset($selection['option']) || ! is_array($selection['option'])) {
            return $normalized;
        }

        $option = $selection['option'];
        if (($option['mode'] ?? '') === 'store_pickup') {
            $normalized['pickup_location_code'] = $option['pickup_location_code'] ?? null;
        }
        if (($option['mode'] ?? '') === 'locker_pickup') {
            $normalized['locker_location_code'] = $option['locker_location_code'] ?? null;
        }

        return $normalized;
    }

    private function mode_options(): array
    {
        return [
            'delivery' => __('Door delivery', 'cart-titan-woo-plugin'),
            'store_pickup' => __('Store pickup', 'cart-titan-woo-plugin'),
            'locker_pickup' => __('Locker pickup', 'cart-titan-woo-plugin'),
        ];
    }

    private function checkout_styles(): string
    {
        return <<<CSS
.ct-woo-mode-shell {
  margin: 0 0 24px;
  padding: 16px;
  border: 1px solid rgba(18, 18, 18, 0.08);
  border-radius: 14px;
  background: #fff;
}

.ct-woo-mode-title {
  margin: 0 0 12px;
  font-size: 14px;
  font-weight: 600;
  color: #1f2937;
}

.ct-woo-mode-options {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.ct-woo-mode-option {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 46px;
  padding: 12px 14px;
  border: 1px solid #d8dbe6;
  border-radius: 12px;
  background: #f8f8fc;
  cursor: pointer;
  text-align: center;
  transition: border-color 0.15s ease, background-color 0.15s ease, box-shadow 0.15s ease;
}

.ct-woo-mode-option input {
  position: absolute;
  inset: 0;
  opacity: 0;
  cursor: pointer;
}

.ct-woo-mode-copy {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.2;
  color: #4b5563;
}

.ct-woo-mode-option:has(input:checked) {
  border-color: #8b73f6;
  background: #f4f0ff;
  box-shadow: 0 0 0 1px rgba(139, 115, 246, 0.18);
}

.ct-woo-mode-option:has(input:checked) .ct-woo-mode-copy {
  color: #5b45c6;
}

.ct-woo-mode-help {
  margin: 10px 0 0;
  font-size: 12px;
  line-height: 1.4;
  color: #6b7280;
}

@media (max-width: 640px) {
  .ct-woo-mode-options {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .ct-woo-mode-option:last-child:nth-child(odd) {
    grid-column: 1 / -1;
  }
}
CSS;
    }

    private function log(string $context, string $message): void
    {
        if (! $this->settings->is_enabled('debug_logging')) {
            return;
        }

        wc_get_logger()->error($message, ['source' => 'cart-titan-woo', 'context' => $context]);
    }
}
