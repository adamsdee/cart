<?php
if (!defined('ABSPATH')) { exit; }

/** Resolution stock belongs to its native order; no expiry or generic REST restock. */
final class CT_Woo_Stock_Resolution
{
    public function clear_order_cache($id, array $items = []): void
    {
        clean_post_cache($id);
        wp_cache_delete('order-items-' . $id, 'orders');
        foreach ($items as $item) {
            wp_cache_delete('item-' . $item->get_id(), 'order-items');
            wp_cache_delete($item->get_meta_cache_key(), 'order-items');
            wp_cache_delete($item->get_id(), 'order_item_meta');
        }
        if (class_exists('\Automattic\WooCommerce\Utilities\OrderUtil')
            && \Automattic\WooCommerce\Utilities\OrderUtil::orders_cache_usage_is_enabled()) {
            wc_get_container()->get(\Automattic\WooCommerce\Caches\OrderCache::class)->remove($id);
        }
    }

    public function register(): void
    {
        add_action('rest_api_init', function () {
            register_rest_route('wc/v3', '/cart-titan/orders/(?P<id>\d+)/stock-resolution', [
                'methods' => ['GET', 'POST'], 'callback' => [$this, 'handle'],
                'permission_callback' => static fn() => current_user_can('edit_shop_orders') && current_user_can('manage_woocommerce'),
            ]);
        });
    }

    private function canonical($value)
    {
        if (!is_array($value)) { return $value; }
        if (!array_is_list($value)) { ksort($value); }
        return array_map([$this, 'canonical'], $value);
    }

    public function fingerprint(array $value): string
    {
        return hash('sha256', wp_json_encode($this->canonical($value)));
    }

    public function snapshot($order): array
    {
        $items = [];
        foreach ($order->get_items('line_item') as $item) {
            $items[] = ['id' => $item->get_id(), 'product_id' => $item->get_product_id(),
                'variation_id' => $item->get_variation_id(), 'quantity' => $item->get_quantity(),
                'sku' => $item->get_product() ? $item->get_product()->get_sku() : null,
                'subtotal' => wc_format_decimal($item->get_subtotal(), 2),
                'total' => wc_format_decimal($item->get_total(), 2), 'taxes' => $item->get_taxes(),
                'reduced_stock' => (string)$item->get_meta('_reduced_stock')];
        }
        usort($items, static fn($a, $b) => $a['id'] <=> $b['id']);
        $snapshot = ['id' => $order->get_id(), 'store_origin' => rtrim(site_url(), '/'),
            'status' => $order->get_status(), 'currency' => $order->get_currency(),
            'total' => wc_format_decimal($order->get_total(), 2), 'items' => $items,
            'shipping_total' => wc_format_decimal($order->get_shipping_total(), 2),
            'discount_total' => wc_format_decimal($order->get_discount_total(), 2)];
        if (method_exists($order, 'get_refunds')) {
            $snapshot['native_refund_ids'] = array_map(static fn($refund) => $refund->get_id(), $order->get_refunds());
            sort($snapshot['native_refund_ids']);
        }
        if (method_exists($order, 'get_transaction_id')) { $snapshot['original_capture_reference'] = $order->get_transaction_id(); }
        return class_exists('CT_Woo_Financial_Resolution') ? CT_Woo_Financial_Resolution::current_snapshot($order, $snapshot) : $snapshot;
    }

    public function handle($request)
    {
        global $wpdb;
        $id = (int)$request['id'];
        if ($request->get_method() === 'GET') {
            $order = wc_get_order($id);
            if (!$order) { return new WP_Error('order_not_found', 'Order not found.', ['status' => 404]); }
            $snapshot = $this->snapshot($order);
            $result = ['snapshot' => $snapshot, 'source_version' => $this->fingerprint($snapshot),
                'native_resolution_enabled' => get_option('ct_native_resolutions_enabled', 'no') === 'yes'];
            if (class_exists('CT_Woo_Financial_Resolution')) {
                $result['financial_resolution_contract'] = CT_Woo_Financial_Resolution::CONTRACT;
                $result['native_financial_resolution_enabled'] = get_option('ct_native_financial_resolutions_enabled', 'no') === 'yes';
                $reservation = $request->get_param('reservation_id');
                if ($reservation !== null && wp_is_uuid($reservation)) {
                    $saved = $order->get_meta('_ct_resolution_' . $reservation);
                    $result['financial_replacement_commitment'] = $saved ? [
                        'decision_hash' => $saved['decision_hash'],
                        'status' => isset($saved['apply']) ? 'applied' : (isset($saved['release']) ? 'released' : 'reserved'),
                        'lines' => $saved['reserve']['receipt']['lines'] ?? [],
                    ] : null;
                }
            }
            if ($request->get_param('quote_products') !== null) {
                $ids = explode(',', (string)$request->get_param('quote_products'));
                $quantity = filter_var($request->get_param('quote_quantity'), FILTER_VALIDATE_INT);
                if (count($ids) > 25 || !$quantity || $quantity < 1) {
                    return new WP_Error('invalid_quote', 'Exact products and a positive quantity are required.', ['status' => 422]);
                }
                $result['replacement_quotes'] = [];
                foreach ($ids as $value) {
                    if (!ctype_digit($value) || (int)$value < 1 || !($product = wc_get_product((int)$value))) {
                        return new WP_Error('invalid_quote', 'A replacement product is missing.', ['status' => 409]);
                    }
                    $item = new WC_Order_Item_Product(); $item->set_product($product); $item->set_quantity($quantity);
                    $net = wc_get_price_excluding_tax($product, ['qty' => $quantity, 'price' => $product->get_price()]);
                    $item->set_subtotal($net); $item->set_total($net);
                    if (!apply_filters('woocommerce_order_is_vat_exempt', 'yes' === $order->get_meta('is_vat_exempt'), $order)) {
                        $item->calculate_taxes($order->get_taxable_location());
                    }
                    $result['replacement_quotes'][] = ['id' => $product->get_id(), 'quantity' => $quantity,
                        'unit_price' => wc_format_decimal($product->get_price(), 2),
                        'total' => wc_format_decimal($item->get_total() + $item->get_total_tax(), 2),
                        'currency' => $order->get_currency()];
                }
            }
            return $result;
        }
        if (get_option('ct_native_resolutions_enabled', 'no') !== 'yes') {
            return new WP_Error('native_resolution_disabled', 'Native resolution writes are disabled.', ['status' => 503]);
        }
        $body = $request->get_json_params();
        if (is_array($body) && ($body['action'] ?? '') === 'apply_financial' && class_exists('CT_Woo_Financial_Resolution')) {
            return (new CT_Woo_Financial_Resolution($this))->apply($request);
        }
        if (!is_array($body) || !preg_match('/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/', $body['reservation_id'] ?? '')
            || !preg_match('/^[a-f0-9]{64}$/', $body['decision_hash'] ?? '')
            || !in_array($body['action'] ?? '', ['reserve', 'apply', 'release'], true)) {
            return new WP_Error('invalid_resolution', 'An immutable resolution identity is required.', ['status' => 422]);
        }
        // Without SESSION, this is rejected inside an active transaction on both
        // MySQL and MariaDB. Never implicitly commit a caller's transaction.
        // After waiting for a product lock, native checkout holds must be read
        // from the latest committed state rather than an earlier order snapshot.
        if ($wpdb->query('SET TRANSACTION ISOLATION LEVEL READ COMMITTED, READ WRITE') === false || $wpdb->query('START TRANSACTION') === false) {
            return new WP_Error('resolution_busy', 'Another stock update is in progress.', ['status' => 503]);
        }
        $committed = false;
        $changed_items = [];
        $stock_ids = [];
        $stock_before = []; $stock_after = [];
        try {
            $hpos = class_exists('\Automattic\WooCommerce\Utilities\OrderUtil')
                && \Automattic\WooCommerce\Utilities\OrderUtil::custom_orders_table_usage_is_enabled();
            $table = $hpos ? $wpdb->prefix . 'wc_orders' : $wpdb->posts;
            $column = $hpos ? 'status' : 'post_status';
            $status = $wpdb->get_var($wpdb->prepare("SELECT {$column} FROM {$table} WHERE ID = %d FOR UPDATE", $id));
            if ($wpdb->last_error) { throw new RuntimeException('The native order could not be locked.'); }
            $this->clear_order_cache($id);
            $order = wc_get_order($id);
            if (!$order || $status !== 'wc-' . $order->get_status()) {
                return new WP_Error('source_order_changed', 'The source order changed.', ['status' => 409]);
            }
            $order->read_meta_data(true);
            $key = '_ct_resolution_' . $body['reservation_id'];
            $saved = $order->get_meta($key);
            $action = $body['action'];
            $hash = $this->fingerprint($body);
            if ($saved) {
                if (($saved['decision_hash'] ?? '') !== $body['decision_hash']) {
                    return new WP_Error('resolution_identity_conflict', 'This identity belongs to another decision.', ['status' => 409]);
                }
                if (isset($saved['release']) && $action !== 'release') {
                    return new WP_Error('resolution_released', 'This replacement reservation was abandoned.', ['status' => 409]);
                }
                if (isset($saved[$action])) {
                    if ($saved[$action]['request_hash'] !== $hash) {
                        return new WP_Error('resolution_content_changed', 'The accepted resolution contents changed.', ['status' => 409]);
                    }
                    return $saved[$action]['receipt'];
                }
            }
            if ($action === 'release') {
                if (isset($saved['apply'])) {
                    return new WP_Error('resolution_already_applied', 'The order changes already happened; keep the case paused for review.', ['status' => 409]);
                }
                if (isset($saved['reserve']) && $saved['reserve']['receipt']['lines'] !== ($body['replacements'] ?? null)) {
                    return new WP_Error('resolution_content_changed', 'Release must identify the original replacement commitment.', ['status' => 409]);
                }
                // Releasing ownership is not a physical return. The ordinary
                // source-driven stock publisher restores only verified availability.
                $receipt = ['status' => 'released', 'reservation_id' => $body['reservation_id'],
                    'decision_hash' => $body['decision_hash'], 'order_id' => $id,
                    'missing_goods_restocked' => false, 'stock_increased' => false,
                    'next_action' => 'source_availability_publication'];
                $saved = $saved ?: ['decision_hash' => $body['decision_hash'], 'original_snapshot' => $this->snapshot($order)];
                $saved['release'] = ['request_hash' => $hash, 'receipt' => $receipt];
                $order->update_meta_data($key, $saved); $order->save();
                if ($wpdb->query('COMMIT') === false) { throw new RuntimeException('The native release commit is unknown.'); }
                $committed = true;
                return $receipt;
            }
            if (!in_array($order->get_status(), ['processing', 'on-hold', 'lrfp', 'srfp'], true)
                || $order->get_currency() !== ($body['currency'] ?? '')
                || $this->fingerprint($this->snapshot($order)) !== ($body['source_version'] ?? '')) {
                return new WP_Error('source_order_changed', 'Review the current native order before applying this decision.', ['status' => 409]);
            }
            $lines = $body['replacements'] ?? [];
            if (!is_array($lines) || count($lines) > 100 || ($action === 'reserve' && !$lines)) {
                return new WP_Error('replacement_lines_required', 'Exact replacement variants are required.', ['status' => 422]);
            }
            $products = [];
            $totals = [];
            foreach ($lines as $line) {
                $pid = (int)($line['variation_id'] ?? 0) ?: (int)($line['product_id'] ?? 0);
                $product = wc_get_product($pid);
                if (!$product || !is_int($line['quantity'] ?? null) || $line['quantity'] < 1
                    || $product->get_sku() !== ($line['sku'] ?? '') || $product->get_status() !== 'publish'
                    || ($product->is_type('variation') && $product->get_parent_id() !== (int)$line['product_id'])
                    || $product->is_type('variable') || !$product->managing_stock() || $product->backorders_allowed()
                    || $product->is_type('variation') && $product->get_stock_managed_by_id() !== $pid
                    || wc_format_decimal($product->get_price(), 2) !== wc_format_decimal($line['unit_price'] ?? '-1', 2)) {
                    return new WP_Error('replacement_unverified', 'A replacement mapping, price or stock rule changed.', ['status' => 409]);
                }
                $managed = $product->get_stock_managed_by_id();
                $totals[$managed] = ($totals[$managed] ?? 0) + $line['quantity'];
                $products[] = [$product, $line];
            }
            $stock_ids = array_keys($totals); sort($stock_ids, SORT_NUMERIC);
            foreach ($stock_ids as $stock_id) {
                // Woo's own atomic stock writes update these product rows too.
                $wpdb->get_var($wpdb->prepare("SELECT meta_id FROM {$wpdb->postmeta} WHERE post_id = %d AND meta_key = '_stock' FOR UPDATE", $stock_id));
                if ($wpdb->last_error) { throw new RuntimeException('The native product stock could not be locked.'); }
            }
            if ($action === 'reserve') {
                foreach ($totals as $stock_id => $quantity) {
                    clean_post_cache($stock_id);
                    $product = wc_get_product($stock_id);
                    $product->get_data_store()->read($product);
                    $stock_before[$stock_id] = $product->get_stock_quantity();
                    if ($product->get_stock_quantity() - wc_get_held_stock_quantity($product, $id) < $quantity) {
                        return new WP_Error('replacement_out_of_stock', 'Not all replacement units remain available.', ['status' => 409]);
                    }
                }
                foreach ($totals as $stock_id => $quantity) {
                    $stock_after[$stock_id] = wc_update_product_stock($stock_id, $quantity, 'decrease');
                    if (!is_numeric($stock_after[$stock_id]) || $stock_after[$stock_id] != $stock_before[$stock_id] - $quantity) {
                        throw new RuntimeException('Replacement stock was not confirmed.');
                    }
                }
                $receipt = ['status' => 'reserved', 'reservation_id' => $body['reservation_id'],
                    'decision_hash' => $body['decision_hash'], 'order_id' => $id,
                    'lines' => $lines, 'expires_at' => null, 'stock_before' => $stock_before, 'stock_after' => $stock_after];
            } else {
                if (!$saved || !isset($saved['reserve']) || $saved['reserve']['receipt']['lines'] !== $lines) {
                    return new WP_Error('replacement_reservation_required', 'The exact native replacement reservation is required.', ['status' => 409]);
                }
                $changes = $body['original_changes'] ?? [];
                if (!is_array($changes) || !$changes || count($changes) > 100) {
                    return new WP_Error('original_changes_required', 'Exact affected native lines are required.', ['status' => 422]);
                }
                $seen = [];
                foreach ($changes as $change) {
                    // Use this order's loaded item. The default get_item() can
                    // load a foreign order's item and leaves totals using a stale copy.
                    $item = $order->get_item((int)($change['line_id'] ?? 0), false);
                    $remaining = $change['remaining_quantity'] ?? null;
                    if (!$item || !$item->is_type('line_item') || isset($seen[$item->get_id()]) || !is_int($remaining)
                        || $remaining < 0 || $remaining >= $item->get_quantity()
                        || $order->get_qty_refunded_for_item($item->get_id()) != 0) {
                        return new WP_Error('original_line_changed', 'The affected original line changed or has a refund.', ['status' => 409]);
                    }
                    $seen[$item->get_id()] = true;
                    $changed_items[] = $item;
                    $old = $item->get_quantity(); $removed = $old - $remaining;
                    $taxes = $item->get_taxes();
                    foreach ($taxes as &$values) { foreach ($values as &$value) { $value = wc_format_decimal((float)$value * $remaining / $old, 2); } unset($value); } unset($values);
                    $item->set_quantity($remaining);
                    $item->set_subtotal(wc_format_decimal((float)$item->get_subtotal() * $remaining / $old, 2));
                    $item->set_total(wc_format_decimal((float)$item->get_total() * $remaining / $old, 2));
                    $item->set_taxes($taxes);
                    // The missing units were never returned. Do not call the REST
                    // adjustment helper, wc_increase_stock_levels or a return API.
                    $item->update_meta_data('_reduced_stock', max(0, (float)$item->get_meta('_reduced_stock') - $removed));
                    $item->add_meta_data('_ct_missing_stock_resolution', $body['reservation_id'], true);
                    $item->save();
                }
                $new_ids = [];
                foreach ($products as [$product, $line]) {
                    $item = new WC_Order_Item_Product();
                    $item->set_product($product); $item->set_quantity($line['quantity']);
                    $net = wc_get_price_excluding_tax($product, ['qty' => $line['quantity'], 'price' => $line['unit_price']]);
                    $item->set_subtotal($net); $item->set_total($net);
                    $item->add_meta_data('_reduced_stock', $line['quantity'], true);
                    $item->add_meta_data('_ct_replacement_reservation', $body['reservation_id'], true);
                    $order->add_item($item); $item->save(); $new_ids[] = $item->get_id();
                    $changed_items[] = $item;
                }
                $order->calculate_taxes(); $order->calculate_totals(false);
                if (wc_format_decimal($order->get_total(), 2) !== wc_format_decimal($body['final_total'] ?? '-1', 2)) {
                    return new WP_Error('resolution_total_mismatch', 'Native discounts/tax do not match the customer-approved total.', ['status' => 409]);
                }
                $receipt = ['status' => 'applied', 'reservation_id' => $body['reservation_id'],
                    'decision_hash' => $body['decision_hash'], 'order_id' => $id, 'replacement_line_ids' => $new_ids,
                    'final_total' => wc_format_decimal($order->get_total(), 2), 'currency' => $order->get_currency(),
                    'missing_goods_restocked' => false, 'replacement_stock_deducted_again' => false];
            }
            if ($action === 'apply') { $receipt['current_snapshot'] = $this->snapshot($order); }
            $saved = $saved ?: ['decision_hash' => $body['decision_hash'], 'original_snapshot' => $this->snapshot($order)];
            $saved[$action] = ['request_hash' => $hash, 'receipt' => $receipt];
            $order->update_meta_data($key, $saved); $order->save();
            $order->add_order_note('Cart resolution ' . $action . ': ' . $body['reservation_id']);
            if ($wpdb->query('COMMIT') === false) { throw new RuntimeException('The native resolution commit is unknown.'); }
            $committed = true;
            return $receipt;
        } catch (Throwable $error) {
            return new WP_Error('resolution_not_confirmed', 'The native result is unknown. Check the same resolution identity.', ['status' => 503]);
        } finally {
            if (!$committed) {
                $wpdb->query('ROLLBACK'); $this->clear_order_cache($id, $changed_items);
                foreach ($stock_ids as $stock_id) { clean_post_cache($stock_id); wc_delete_product_transients($stock_id); }
            }
        }
    }
}
