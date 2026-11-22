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
        add_action('woocommerce_checkout_create_order', [$this, 'validate_final_order_shipping'], 10);
        add_action('woocommerce_after_checkout_validation', [$this, 'validate_checkout_before_payment'], 20, 2);
        add_filter('option_woocommerce_shipping_cost_requires_address', [$this, 'disable_address_required_for_store_pickup'], 20);
        add_filter('woocommerce_cart_shipping_packages', [$this, 'stamp_intent_into_packages'], 20);
        add_filter('woocommerce_cart_ready_to_calc_shipping', [$this, 'allow_store_pickup_shipping_without_full_address'], 20);
        add_filter('woocommerce_package_rates', [$this, 'filter_package_rates'], 20, 2);
        add_filter('woocommerce_product_backorders_allowed', [$this, 'disallow_backorders'], 20, 3);
        add_action('wp_enqueue_scripts', [$this, 'enqueue_checkout_script']);
        add_action('wp_ajax_ct_woo_serviceable_areas', [$this, 'ajax_serviceable_areas']);
        add_action('wp_ajax_nopriv_ct_woo_serviceable_areas', [$this, 'ajax_serviceable_areas']);
    }

    public function stamp_intent_into_packages(array $packages): array
    {
        if (! $this->settings->is_enabled('enable_quotes')) {
            return $packages;
        }

        $intent = $this->session->get_fulfillment_intent();
        foreach ($packages as &$package) {
            $package['ct_fulfillment_intent'] = [
                'mode' => $intent['mode'] ?? 'delivery',
                'pickup_location_code' => $intent['pickup_location_code'] ?? null,
                'locker_location_code' => $intent['locker_location_code'] ?? null,
            ];
            $package = $this->with_store_pickup_destination_defaults($package, $intent);
        }
        unset($package);

        return $packages;
    }

    public function disable_address_required_for_store_pickup($value)
    {
        if (! $this->settings->is_enabled('enable_quotes')) {
            return $value;
        }

        $intent = $this->session->get_fulfillment_intent();

        return (($intent['mode'] ?? '') === 'store_pickup') ? 'no' : $value;
    }

    public function allow_store_pickup_shipping_without_full_address(bool $ready): bool
    {
        if (! $this->settings->is_enabled('enable_quotes')) {
            return $ready;
        }

        $intent = $this->session->get_fulfillment_intent();

        return (($intent['mode'] ?? '') === 'store_pickup') ? true : $ready;
    }

    private function with_store_pickup_destination_defaults(array $package, array $intent): array
    {
        if (($intent['mode'] ?? '') !== 'store_pickup') {
            return $package;
        }

        if (! isset($package['destination']) || ! is_array($package['destination'])) {
            $package['destination'] = [];
        }

        $package['destination']['country'] = 'NG';
        $package['destination']['state'] = 'LA';
        if (trim((string) ($package['destination']['city'] ?? '')) === '') {
            $package['destination']['city'] = 'Lagos';
        }

        return $package;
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

        if (! $this->cart_needs_cart_titan_fulfillment()) {
            $this->session->set_selected_option([]);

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

        // Woo calculates totals before this validation hook. Updating quote
        // metadata alone must not permit payment against the old shipping rate.
        $package = $this->current_package();
        $displayed_rate = $package['rates'][$chosen_method] ?? null;
        $displayed_amount = $displayed_rate instanceof WC_Shipping_Rate
            ? $displayed_rate->get_cost()
            : ($previous_selection['option']['checkout_delivery_charge_amount'] ?? null);
        $fresh_amount = $selected_option['option']['checkout_delivery_charge_amount'] ?? null;
        if ($displayed_amount === null || $fresh_amount === null
            || round((float) $displayed_amount, 2) !== round((float) $fresh_amount, 2)
            || ($selected_option['option']['currency'] ?? get_woocommerce_currency()) !== get_woocommerce_currency()) {
            $this->refresh_shipping_totals();
            wc_add_notice(__('The delivery price has changed. Please review the updated total before placing your order.', 'cart-titan-woo-plugin'), 'error');
        }
    }

    public function validate_final_order_shipping(WC_Order $order): void
    {
        if (! $this->settings->is_enabled('enable_quotes')) {
            return;
        }

        $selection = $this->session->get_selected_option();
        if (empty($selection)) {
            return;
        }

        $option = $selection['option'] ?? [];
        $amount = $option['checkout_delivery_charge_amount'] ?? null;
        if ($amount === null
            || round((float) $order->get_shipping_total(), 2) !== round((float) $amount, 2)
            || ($option['currency'] ?? get_woocommerce_currency()) !== $order->get_currency()) {
            $this->refresh_shipping_totals();
            throw new Exception(__('The delivery price has changed. Please review the updated total before placing your order.', 'cart-titan-woo-plugin'));
        }
    }

    private function refresh_shipping_totals(): void
    {
        if (WC()->session) {
            WC()->session->set('refresh_totals', true);
            foreach (array_keys(WC()->shipping()->get_packages()) as $package_key) {
                WC()->session->set('shipping_for_package_' . $package_key, null);
            }
        }
    }

    public function validate_checkout_before_payment(array $data, WP_Error $errors): void
    {
        unset($data);

        if (! $this->settings->is_enabled('enable_quotes')) {
            return;
        }

        $this->revalidate_selection_before_order();
        $this->validate_cart_stock_snapshot($errors);
    }

    public function disallow_backorders(bool $allowed, $product, $product_id): bool
    {
        unset($allowed, $product, $product_id);

        if (! $this->settings->is_enabled('enable_quotes')) {
            return false;
        }

        return false;
    }

    public function render_fulfillment_mode_fields(): void
    {
        if (! is_checkout()) {
            return;
        }

        if (! $this->cart_needs_cart_titan_fulfillment()) {
            return;
        }

        $intent = $this->session->get_fulfillment_intent();
        $selected_mode = (string) ($intent['mode'] ?? 'delivery');

        echo '<div class="ct-woo-mode-shell">';
        echo '<h3 class="ct-woo-mode-title">' . esc_html__('Delivery method', 'cart-titan-woo-plugin') . '</h3>';
        echo '<div class="ct-woo-mode-options">';
        $descriptions = $this->mode_option_descriptions();
        foreach ($this->mode_options() as $value => $label) {
            printf(
                '<label class="ct-woo-mode-option"><input type="radio" name="ct_fulfillment_mode" value="%1$s" %2$s /> <span class="ct-woo-mode-text"><span class="ct-woo-mode-copy">%3$s</span><span class="ct-woo-mode-note">%4$s</span></span></label>',
                esc_attr($value),
                checked($selected_mode, $value, false),
                esc_html($label),
                esc_html((string) ($descriptions[$value] ?? ''))
            );
        }
        echo '</div>';
        echo '<p class="ct-woo-mode-help">' . esc_html__('Choose how the customer will receive this order, then select the exact option from the shipping list below.', 'cart-titan-woo-plugin') . '</p>';
        printf(
            '<input type="hidden" id="ct_delivery_area_code" name="ct_delivery_area_code" value="%s" />',
            esc_attr((string) ($this->session->get_delivery_area_code() ?? ''))
        );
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

        $this->session->set_fulfillment_intent($intent);
        $this->session->set_checkout_destination($this->destination_from_checkout_data($parsed));
        $this->session->set_delivery_area_code(sanitize_text_field((string) ($parsed['ct_delivery_area_code'] ?? '')) ?: null);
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
  const endpoint = {
    url: {$this->json_for_js(admin_url('admin-ajax.php'))},
    nonce: {$this->json_for_js(wp_create_nonce('ct_woo_serviceable_areas'))}
  };
  const cache = {};
  const storageKey = {$this->json_for_js('ctWooServiceableAreasByState:' . CT_WOO_PLUGIN_VERSION)};
  const legacyStorageKey = 'ctWooServiceableAreasByState';
  const modeDescriptions = {
    delivery: '',
    store_pickup: 'Ready within 48 hours. We will email you when it is ready.',
    locker_pickup: 'Ready within 48 hours. We will email you when it is ready.'
  };
  const visibleTabModeMap = {
    delivery: 'delivery',
    pickup: 'store_pickup',
    locker: 'locker_pickup'
  };

  const decorateVisibleModeTabs = function() {
    $('.bb-delivery-tab').each(function() {
      const tab = $(this);
      const mode = visibleTabModeMap[String(tab.data('tab') || '')] || '';
      const note = modeDescriptions[mode] || '';
      if (!note) {
        return;
      }

      let label = tab.find('.ct-woo-mode-visible-copy').first().text().trim();
      if (!label) {
        const clone = tab.clone();
        clone.find('.ct-woo-mode-visible-note').remove();
        label = clone.text().trim();
      }

      tab.empty()
        .append($('<span/>', { class: 'ct-woo-mode-visible-copy', text: label }))
        .append($('<span/>', { class: 'ct-woo-mode-visible-note', text: note }));
    });
  };

  const readStoredCache = function() {
    try {
      const parsed = JSON.parse(window.localStorage.getItem(storageKey) || '{}');
      return parsed && typeof parsed === 'object' ? parsed : {};
    } catch (error) {
      return {};
    }
  };

  const writeStoredCache = function(nextCache) {
    try {
      window.localStorage.setItem(storageKey, JSON.stringify(nextCache));
    } catch (error) {
      return;
    }
  };

  const hydrateCache = function() {
    try {
      window.localStorage.removeItem(legacyStorageKey);
    } catch (error) {
      // Ignore storage permission failures; the live request path still works.
    }
    const stored = readStoredCache();
    Object.keys(stored).forEach(function(key) {
      if (Array.isArray(stored[key]) && stored[key].length) {
        cache[key] = stored[key];
      }
    });
  };

  const activePrefix = function() {
    const shippingChecked = $('#ship-to-different-address-checkbox').is(':checked');
    const shippingHasDestination = String($('[name="shipping_state"]').first().val() || '').trim() !== ''
      || String($('[name="shipping_city"]').first().val() || '').trim() !== ''
      || String($('[name="shipping_address_1"]').first().val() || '').trim() !== '';
    return shippingChecked && shippingHasDestination ? 'shipping' : 'billing';
  };

  const readField = function(name) {
    return $('[name="' + name + '"]').first();
  };

  const areaCodeField = function() {
    return $('#ct_delivery_area_code');
  };

  const ensureDataList = function(input) {
    const listId = input.attr('id') + '_ct_areas';
    let list = $('#' + listId);
    if (!list.length) {
      list = $('<datalist/>', { id: listId });
      input.after(list);
    }
    input.attr('list', listId);
    return list;
  };

  const applyOptions = function(prefix, items) {
    const cityField = readField(prefix + '_city');
    const currentValue = String(cityField.val() || '').trim();
    const hiddenField = areaCodeField();
    const optionsByCity = {};
    items.forEach(function(item) {
      optionsByCity[item.city_name] = item;
    });

    if (cityField.is('select')) {
      cityField.empty();
      cityField.append($('<option/>', { value: '', text: 'Select city' }));
      items.forEach(function(item) {
        cityField.append($('<option/>', { value: item.city_name, text: item.city_name, 'data-delivery-area-code': item.delivery_area_code }));
      });
      if (optionsByCity[currentValue]) {
        cityField.val(currentValue);
        hiddenField.val(optionsByCity[currentValue].delivery_area_code || '');
      } else {
        hiddenField.val('');
      }
    } else if (cityField.length) {
      const list = ensureDataList(cityField);
      list.empty();
      items.forEach(function(item) {
        list.append($('<option/>', { value: item.city_name }));
      });
      if (optionsByCity[currentValue]) {
        hiddenField.val(optionsByCity[currentValue].delivery_area_code || '');
      } else {
        hiddenField.val('');
      }
    }
  };

  const syncAreaCodeFromCity = function() {
    const prefix = activePrefix();
    const cityField = readField(prefix + '_city');
    const stateCode = String(readField(prefix + '_state').val() || '');
    const items = cache[stateCode] || [];
    const currentValue = String(cityField.val() || '').trim();
    const match = items.find(function(item) { return item.city_name === currentValue; }) || null;
    areaCodeField().val(match ? (match.delivery_area_code || '') : '');
  };

  const refreshAreas = function() {
    const prefix = activePrefix();
    const stateCode = String(readField(prefix + '_state').val() || '').trim();
    if (!stateCode) {
      areaCodeField().val('');
      return;
    }
    if (Array.isArray(cache[stateCode]) && cache[stateCode].length) {
      applyOptions(prefix, cache[stateCode]);
      return;
    }
    $.post(endpoint.url, {
      action: 'ct_woo_serviceable_areas',
      nonce: endpoint.nonce,
      state_code: stateCode
    }).done(function(response) {
      const items = response && response.success && response.data && Array.isArray(response.data.items) ? response.data.items : [];
      if (items.length) {
        cache[stateCode] = items;
        writeStoredCache(cache);
      } else {
        delete cache[stateCode];
        writeStoredCache(cache);
      }
      applyOptions(prefix, items);
    }).fail(function() {
      if (Array.isArray(cache[stateCode]) && cache[stateCode].length) {
        applyOptions(prefix, cache[stateCode]);
        return;
      }
      areaCodeField().val('');
    });
  };

  $(document.body).on('change', 'input[name="ct_fulfillment_mode"]', function() {
    $(document.body).trigger('update_checkout');
  });
  $(document.body).on('updated_checkout', function() {
    decorateVisibleModeTabs();
  });
  $(document.body).on('change', '#billing_state, #shipping_state, #billing_city, #shipping_city, #ship-to-different-address-checkbox', function() {
    if ($(this).is('#billing_city, #shipping_city')) {
      syncAreaCodeFromCity();
    } else {
      refreshAreas();
    }
    $(document.body).trigger('update_checkout');
  });
  hydrateCache();
  decorateVisibleModeTabs();
  window.setTimeout(decorateVisibleModeTabs, 250);
  refreshAreas();
});
JS
        );
    }

    private function build_quote_payload(array $package, ?array $intent_override = null): array
    {
        $destination = $this->merge_checkout_destination(($package['destination'] ?? []), $this->session->get_checkout_destination());
        $package_intent = isset($package['ct_fulfillment_intent']) && is_array($package['ct_fulfillment_intent'])
            ? $package['ct_fulfillment_intent']
            : null;
        $intent = $intent_override ?? $package_intent ?? $this->session->get_fulfillment_intent();

        return [
            'channel' => 'woocommerce',
            'store_code' => $this->settings->get('store_code'),
            'currency' => get_woocommerce_currency(),
            'requested_at' => gmdate('c'),
            'cart' => [
                'subtotal_amount' => WC()->cart ? (float) WC()->cart->get_subtotal() : 0,
                'discounted_subtotal_amount' => WC()->cart ? (float) WC()->cart->get_cart_contents_total() : 0,
                'lines' => array_values(
                    array_map(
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
                    )
                ),
            ],
            'customer_context' => [
                'country_code' => $destination['country'] ?? '',
                'state_code' => $destination['state'] ?? '',
                'state_name' => $destination['state'] ?? '',
                'city_name' => $destination['city'] ?? '',
                'delivery_area_code' => $this->session->get_delivery_area_code(),
                'postal_code' => $destination['postcode'] ?? '',
            ],
            'fulfillment_intent' => [
                'mode' => $intent['mode'] ?? 'delivery',
                'pickup_location_code' => $intent['pickup_location_code'] ?? null,
                'locker_location_code' => $intent['locker_location_code'] ?? null,
            ],
        ];
    }

    private function merge_checkout_destination(array $package_destination, array $session_destination): array
    {
        $merged = $package_destination;
        foreach (['country', 'state', 'city', 'postcode'] as $key) {
            $posted_value = trim((string) ($session_destination[$key] ?? ''));
            if ($posted_value !== '') {
                $merged[$key] = $posted_value;
            }
        }

        return $merged;
    }

    private function destination_from_checkout_data(array $data): array
    {
        $prefix = $this->checkout_destination_prefix($data);

        return [
            'country' => (string) ($data[$prefix . '_country'] ?? ''),
            'state' => (string) ($data[$prefix . '_state'] ?? ''),
            'city' => (string) ($data[$prefix . '_city'] ?? ''),
            'postcode' => (string) ($data[$prefix . '_postcode'] ?? ''),
        ];
    }

    private function checkout_destination_prefix(array $data): string
    {
        if (empty($data['ship_to_different_address'])) {
            return 'billing';
        }

        $shipping_has_destination = $this->posted_destination_has_value($data, 'shipping');

        return $shipping_has_destination ? 'shipping' : 'billing';
    }

    private function posted_destination_has_value(array $data, string $prefix): bool
    {
        foreach (['state', 'city', 'address_1', 'postcode'] as $field) {
            if (trim((string) ($data[$prefix . '_' . $field] ?? '')) !== '') {
                return true;
            }
        }

        return false;
    }

    private function current_package(): array
    {
        $packages = WC()->shipping()->get_packages();

        return is_array($packages) && isset($packages[0]) ? $packages[0] : [];
    }

    private function cart_needs_cart_titan_fulfillment(): bool
    {
        $woocommerce = function_exists('WC') ? WC() : null;
        $cart = $woocommerce && isset($woocommerce->cart) ? $woocommerce->cart : null;
        if (! $cart) {
            return true;
        }

        if (method_exists($cart, 'needs_shipping')) {
            return (bool) $cart->needs_shipping();
        }

        if (! method_exists($cart, 'get_cart')) {
            return true;
        }

        foreach ((array) $cart->get_cart() as $item) {
            $product = $item['data'] ?? null;
            if (! $product) {
                continue;
            }

            if (method_exists($product, 'needs_shipping')) {
                if ((bool) $product->needs_shipping()) {
                    return true;
                }
                continue;
            }

            if (method_exists($product, 'is_virtual') && (bool) $product->is_virtual()) {
                continue;
            }

            return true;
        }

        return false;
    }

    public function ajax_serviceable_areas(): void
    {
        check_ajax_referer('ct_woo_serviceable_areas', 'nonce');

        $state_code = sanitize_text_field((string) ($_POST['state_code'] ?? ''));
        if ($state_code === '') {
            wp_send_json_success(['items' => []]);
        }

        try {
            $response = $this->client->request_serviceable_areas($state_code);
        } catch (Throwable $exception) {
            $this->log('areas_fetch_failure', $exception->getMessage());
            wp_send_json_error(['message' => 'Unable to load serviceable areas right now.'], 500);
        }

        wp_send_json_success(['items' => $response['items'] ?? []]);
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

    private function validate_cart_stock_snapshot(WP_Error $errors): void
    {
        $cart = WC()->cart;
        if (! $cart || ! method_exists($cart, 'get_cart')) {
            return;
        }

        foreach ((array) $cart->get_cart() as $item) {
            $product = $item['data'] ?? null;
            $quantity = max(0, (int) ($item['quantity'] ?? 0));
            if (! $product || $quantity <= 0) {
                continue;
            }

            $product_name = method_exists($product, 'get_name') ? (string) $product->get_name() : __('This item', 'cart-titan-woo-plugin');
            $is_in_stock = method_exists($product, 'is_in_stock') ? (bool) $product->is_in_stock() : true;
            $has_enough_stock = method_exists($product, 'has_enough_stock') ? (bool) $product->has_enough_stock($quantity) : $is_in_stock;

            if (! $is_in_stock) {
                $errors->add(
                    'ct_woo_stock_unavailable',
                    sprintf(
                        __('%s is now out of stock. Please remove it from your cart before payment.', 'cart-titan-woo-plugin'),
                        $product_name
                    )
                );
                continue;
            }

            if (! $has_enough_stock) {
                $errors->add(
                    'ct_woo_stock_unavailable',
                    sprintf(
                        __('%s no longer has enough stock for the quantity requested. Please update your cart before payment.', 'cart-titan-woo-plugin'),
                        $product_name
                    )
                );
            }
        }
    }

    private function mode_options(): array
    {
        return [
            'delivery' => __('Door delivery', 'cart-titan-woo-plugin'),
            'store_pickup' => __('Store pickup', 'cart-titan-woo-plugin'),
            'locker_pickup' => __('Locker pickup', 'cart-titan-woo-plugin'),
        ];
    }

    private function mode_option_descriptions(): array
    {
        return [
            'delivery' => '',
            'store_pickup' => __('Ready within 48 hours. We will email you when it is ready.', 'cart-titan-woo-plugin'),
            'locker_pickup' => __('Ready within 48 hours. We will email you when it is ready.', 'cart-titan-woo-plugin'),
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
  justify-content: flex-start;
  min-height: 82px;
  padding: 12px 14px;
  border: 1px solid #d8dbe6;
  border-radius: 12px;
  background: #f8f8fc;
  cursor: pointer;
  text-align: left;
  transition: border-color 0.15s ease, background-color 0.15s ease, box-shadow 0.15s ease;
}

.ct-woo-mode-option input {
  position: absolute;
  inset: 0;
  opacity: 0;
  cursor: pointer;
}

.ct-woo-mode-text {
  display: grid;
  gap: 5px;
}

.ct-woo-mode-copy {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.2;
  color: #4b5563;
}

.ct-woo-mode-note {
  display: block;
  font-size: 11px;
  font-weight: 500;
  line-height: 1.35;
  color: #6b7280;
}

.ct-woo-mode-option:has(input:checked) {
  border-color: #8b73f6;
  background: #f4f0ff;
  box-shadow: 0 0 0 1px rgba(139, 115, 246, 0.18);
}

.ct-woo-mode-option:has(input:checked) .ct-woo-mode-copy {
  color: #5b45c6;
}

.ct-woo-mode-option:has(input:checked) .ct-woo-mode-note {
  color: #5f54a8;
}

.ct-woo-mode-help {
  margin: 10px 0 0;
  font-size: 12px;
  line-height: 1.4;
  color: #6b7280;
}

.bb-delivery-tab .ct-woo-mode-visible-copy,
.bb-delivery-tab .ct-woo-mode-visible-note {
  display: block;
}

.bb-delivery-tab .ct-woo-mode-visible-copy {
  font-size: 13px;
  font-weight: 700;
  line-height: 1.2;
}

.bb-delivery-tab .ct-woo-mode-visible-note {
  margin-top: 4px;
  font-size: 11px;
  font-weight: 500;
  line-height: 1.35;
  white-space: normal;
}

@media (max-width: 640px) {
  .ct-woo-mode-options {
    grid-template-columns: 1fr;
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

    private function json_for_js(string $value): string
    {
        return wp_json_encode($value, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE) ?: '""';
    }
}
