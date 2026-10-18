<?php

if (! defined('ABSPATH')) {
    exit;
}

final class CT_Woo_Consult_Handoff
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
        add_action('wp_loaded', [$this, 'maybe_load_consult_cart'], 20);
    }

    public function maybe_load_consult_cart(): void
    {
        if (! $this->settings->is_enabled('enable_consult_handoffs')) {
            return;
        }
        if (empty($_GET['bb_consult_code'])) {
            return;
        }
        if (! function_exists('WC') || ! WC()->cart) {
            return;
        }

        $code = $this->normalize_code((string) wp_unslash($_GET['bb_consult_code']));
        if ($code === '') {
            return;
        }

        $existing = $this->session->get_consult_handoff();
        if (($existing['code'] ?? '') === $code && ! empty($existing['loaded_at'])) {
            $this->redirect_to_cart($code);
            return;
        }

        try {
            $handoff = $this->client->request_consult_handoff($code);
        } catch (Throwable $exception) {
            $this->log($exception->getMessage(), 'consult_handoff_lookup');
            wc_add_notice(__('We could not load this recommendation link. Please contact BuyBetter support.', 'cart-titan-woo-plugin'), 'error');
            $this->redirect_to_cart($code);
            return;
        }

        $result = $this->load_products($handoff);
        $handoff['loaded_at'] = gmdate('c');
        $handoff['load_result'] = $result;
        $this->session->set_consult_handoff($handoff);

        if ($result['added'] > 0) {
            wc_add_notice(__('Recommended products have been added to your cart.', 'cart-titan-woo-plugin'), 'success');
        }
        if ($result['skipped'] > 0) {
            wc_add_notice(__('Some recommended products are currently unavailable and were not added.', 'cart-titan-woo-plugin'), 'notice');
        }

        $this->redirect_to_cart($code);
    }

    public function load_products(array $handoff): array
    {
        $added = 0;
        $skipped = [];
        $products = is_array($handoff['products'] ?? null) ? $handoff['products'] : [];

        foreach ($products as $product) {
            $sku = $this->normalize_scalar($product['sku'] ?? '');
            $quantity = max(1, (int) ($product['quantity'] ?? 1));
            if ($sku === '') {
                $skipped[] = ['sku' => '', 'reason' => 'missing_sku'];
                continue;
            }

            $product_id = function_exists('wc_get_product_id_by_sku') ? (int) wc_get_product_id_by_sku($sku) : 0;
            $woo_product = $product_id > 0 && function_exists('wc_get_product') ? wc_get_product($product_id) : null;
            if (! $this->is_safe_cart_product($woo_product, $quantity)) {
                $skipped[] = ['sku' => $sku, 'reason' => 'unavailable'];
                continue;
            }

            if ($this->cart_already_has_sku($sku, $handoff['code'] ?? '')) {
                continue;
            }

            $cart_item_data = [
                'bb_consult_code' => $this->normalize_scalar($handoff['code'] ?? ''),
                'bb_consult_source_public_id' => $this->normalize_scalar($handoff['source_public_id'] ?? ''),
            ];
            $added_to_cart = false;
            if (method_exists($woo_product, 'is_type') && $woo_product->is_type('variation') && method_exists($woo_product, 'get_parent_id')) {
                $added_to_cart = (bool) WC()->cart->add_to_cart($woo_product->get_parent_id(), $quantity, $product_id, [], $cart_item_data);
            } else {
                $added_to_cart = (bool) WC()->cart->add_to_cart($product_id, $quantity, 0, [], $cart_item_data);
            }

            if ($added_to_cart) {
                $added++;
            } else {
                $skipped[] = ['sku' => $sku, 'reason' => 'cart_rejected'];
            }
        }

        return [
            'added' => $added,
            'skipped' => count($skipped),
            'skipped_products' => $skipped,
        ];
    }

    private function is_safe_cart_product($product, int $quantity): bool
    {
        if (! is_object($product)) {
            return false;
        }
        if (method_exists($product, 'get_status') && $product->get_status() !== 'publish') {
            return false;
        }
        if (method_exists($product, 'is_purchasable') && ! $product->is_purchasable()) {
            return false;
        }
        if (method_exists($product, 'is_in_stock') && ! $product->is_in_stock()) {
            return false;
        }
        if (method_exists($product, 'has_enough_stock') && ! $product->has_enough_stock($quantity)) {
            return false;
        }

        return true;
    }

    private function cart_already_has_sku(string $sku, string $code): bool
    {
        foreach (WC()->cart->get_cart() as $item) {
            $product = is_array($item) ? ($item['data'] ?? null) : null;
            $item_code = is_array($item) ? $this->normalize_scalar($item['bb_consult_code'] ?? '') : '';
            if ($code !== '' && $item_code !== $code) {
                continue;
            }
            if (is_object($product) && method_exists($product, 'get_sku') && $product->get_sku() === $sku) {
                return true;
            }
        }

        return false;
    }

    private function redirect_to_cart(string $code): void
    {
        $url = function_exists('wc_get_cart_url') ? wc_get_cart_url() : home_url('/cart/');
        wp_safe_redirect(add_query_arg('bb_consult_loaded', rawurlencode($code), $url));
        exit;
    }

    private function normalize_code(string $code): string
    {
        return preg_replace('/[^A-Z0-9-]/', '', strtoupper($code)) ?: '';
    }

    private function normalize_scalar($value): string
    {
        return is_scalar($value) ? trim((string) $value) : '';
    }

    private function log(string $message, string $context): void
    {
        if ($this->settings->is_enabled('debug_logging') && function_exists('wc_get_logger')) {
            wc_get_logger()->error($message, ['source' => 'cart-titan-woo', 'context' => $context]);
        }
    }
}
