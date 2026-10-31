<?php
if (!defined('ABSPATH')) { exit; }

/** Native order/refund projection; Odoo owns actual customer cash accounting. */
final class CT_Woo_Financial_Resolution
{
    public const CONTRACT = 'cart-financial-v1';
    public function __construct(private CT_Woo_Stock_Resolution $stock) {}

    public static function current_snapshot($order, array $snapshot): array
    {
        if (!$order->get_meta('_ct_financial_executions')) { return $snapshot; }
        $snapshot['total'] = wc_format_decimal((float)$order->get_total() - (float)$order->get_total_refunded(), 2);
        foreach ($snapshot['items'] as &$row) {
            $id = $row['id'];
            $refund = (float)$order->get_total_refunded_for_item($id);
            $row['quantity'] += (int)$order->get_qty_refunded_for_item($id);
            $row['total'] = wc_format_decimal((float)$row['total'] - $refund, 2);
            $row['subtotal'] = wc_format_decimal((float)$row['subtotal'] - $refund, 2);
            foreach ($row['taxes'] as &$taxes) {
                foreach ($taxes as $rate => &$value) {
                    $value = wc_format_decimal((float)$value - (float)$order->get_tax_refunded_for_item($id, $rate), 2);
                } unset($value);
            } unset($taxes);
        } unset($row);
        $snapshot['financial_contract'] = self::CONTRACT;
        return $snapshot;
    }

    private function current_item($order, $item): array
    {
        $type = $item->get_type(); $id = $item->get_id();
        $refunded = (float)$order->get_total_refunded_for_item($id, $type);
        $quantity = $type === 'line_item' ? $item->get_quantity() + $order->get_qty_refunded_for_item($id) : 1;
        $taxes = [];
        foreach (($item->get_taxes()['total'] ?? []) as $rate => $amount) {
            $taxes[$rate] = wc_format_decimal((float)$amount - $order->get_tax_refunded_for_item($id, $rate, $type), 2);
        }
        return ['quantity' => $quantity, 'total' => wc_format_decimal((float)$item->get_total() - $refunded, 2), 'taxes' => $taxes];
    }

    private function reduce_current_item($order, $item, int $remaining): void
    {
        $current = $this->current_item($order, $item);
        if ($current['quantity'] <= 0 || $remaining < 0 || $remaining >= $current['quantity']) {
            throw new RuntimeException('The current affected quantity changed.');
        }
        $ratio = $remaining / $current['quantity']; $id = $item->get_id();
        $refund = (float)$order->get_total_refunded_for_item($id);
        $item->set_quantity($remaining - $order->get_qty_refunded_for_item($id));
        $item->set_subtotal(wc_format_decimal($refund + ((float)$item->get_subtotal() - $refund) * $ratio, 2));
        $item->set_total(wc_format_decimal($refund + ((float)$item->get_total() - $refund) * $ratio, 2));
        $taxes = $item->get_taxes();
        foreach ($taxes as &$values) {
            foreach ($values as $rate => &$amount) {
                $previous = (float)$order->get_tax_refunded_for_item($id, $rate);
                $amount = wc_format_decimal($previous + ((float)$amount - $previous) * $ratio, 2);
            } unset($amount);
        } unset($values);
        $item->set_taxes($taxes);
        $item->update_meta_data('_reduced_stock', max(0, (float)$item->get_meta('_reduced_stock') - ($current['quantity'] - $remaining)));
        $item->save();
    }

    public function apply($request)
    {
        global $wpdb;
        if (get_option('ct_native_resolutions_enabled', 'no') !== 'yes'
            || get_option('ct_native_financial_resolutions_enabled', 'no') !== 'yes') {
            return new WP_Error('financial_resolution_disabled', 'Native financial resolution writes are disabled.', ['status' => 503]);
        }
        $body = $request->get_json_params(); $id = (int)$request['id'];
        if (!is_array($body) || !wp_is_uuid($body['execution_id'] ?? '') || !preg_match('/^[a-f0-9]{64}$/', $body['decision_hash'] ?? '')
            || !in_array($body['outcome'] ?? '', ['resolve_items', 'cancel_order'], true)) {
            return new WP_Error('financial_resolution_invalid', 'The exact approved native execution is required.', ['status' => 422]);
        }
        if ($wpdb->query('SET TRANSACTION ISOLATION LEVEL READ COMMITTED, READ WRITE') === false || $wpdb->query('START TRANSACTION') === false) {
            return new WP_Error('financial_resolution_busy', 'Another native update is in progress.', ['status' => 503]);
        }
        $committed = false; $changed = []; $stock_ids = []; $refund = null;
        $mail_guard = static fn() => false;
        add_filter('woocommerce_email_enabled_customer_refunded_order', $mail_guard, PHP_INT_MAX);
        try {
            $hpos = class_exists('\Automattic\WooCommerce\Utilities\OrderUtil')
                && \Automattic\WooCommerce\Utilities\OrderUtil::custom_orders_table_usage_is_enabled();
            $table = $hpos ? $wpdb->prefix . 'wc_orders' : $wpdb->posts;
            $wpdb->get_var($wpdb->prepare("SELECT ID FROM {$table} WHERE ID = %d FOR UPDATE", $id));
            if ($wpdb->last_error) { throw new RuntimeException('The order could not be locked.'); }
            $this->stock->clear_order_cache($id); $order = wc_get_order($id);
            if (!$order) { throw new RuntimeException('The exact native order is missing.'); }
            $order->read_meta_data(true); $history = $order->get_meta('_ct_financial_executions') ?: [];
            $hash = $this->stock->fingerprint($body);
            if (isset($history[$body['execution_id']])) {
                if ($history[$body['execution_id']]['request_hash'] !== $hash) { throw new RuntimeException('The original execution evidence changed.'); }
                return $history[$body['execution_id']]['receipt'];
            }
            $snapshot = $this->stock->snapshot($order);
            if ($this->stock->fingerprint($snapshot) !== ($body['source_version'] ?? '')
                || !in_array($order->get_status(), ['processing', 'on-hold', 'lrfp', 'srfp'], true)
                || $order->get_currency() !== ($body['currency'] ?? '')
                || wc_format_decimal($body['original_total'], 2) !== $snapshot['total']) {
                throw new RuntimeException('The reviewed native order changed.');
            }
            $native = $body['native_confirmation'] ?? [];
            if (($native['native_confirmed'] ?? false) !== true || ($native['execution_id'] ?? '') !== $body['execution_id']
                || ($native['decision_hash'] ?? '') !== $body['decision_hash'] || ($native['currency'] ?? '') !== $body['currency']
                || ($native['bank_transfer_initiated'] ?? null) !== false || !($native['payment_ids'] ?? [])
                || wc_format_decimal($native['final_total'] ?? '-1', 2) !== wc_format_decimal($body['final_total'], 2)
                || wc_format_decimal($native['net_cash'] ?? '-1', 2) !== wc_format_decimal($body['final_total'], 2)
                || wc_format_decimal($native['residual'] ?? '-1', 2) !== '0.00') {
                throw new RuntimeException('Odoo must confirm the exact actual cash and corrected amount first.');
            }
            $known_refunds = [];
            foreach ($history as $previous) {
                if ($previous['receipt']['native_refund_id']) { $known_refunds[] = $previous['receipt']['native_refund_id']; }
            }
            $actual_refunds = array_map(static fn($row) => $row->get_id(), $order->get_refunds());
            sort($known_refunds); sort($actual_refunds);
            if ($known_refunds !== $actual_refunds) { throw new RuntimeException('An unowned existing refund needs Finance matching.'); }
            $delta = (float)$body['final_total'] - (float)$body['original_total'];
            $evidence = $body['financial_confirmation'] ?? null;
            if ($delta != 0 && (!$evidence || ($evidence['source'] ?? '') !== 'finance_manual'
                || ($evidence['decision_hash'] ?? '') !== $body['decision_hash'] || ($evidence['currency'] ?? '') !== $body['currency']
                || ($evidence['purpose'] ?? 'refund') !== ($delta < 0 ? 'refund' : 'additional_payment')
                || wc_format_decimal($evidence['amount'] ?? '-1', 2) !== wc_format_decimal(abs($delta), 2))) {
                throw new RuntimeException('The actual Finance-confirmed transfer differs from the approved correction.');
            }
            if ($delta == 0 && $evidence) { throw new RuntimeException('An equal-value correction has no cash transfer.'); }
            $replacements = $body['replacements'] ?? []; $cancel = $body['outcome'] === 'cancel_order';
            if (!is_array($replacements) || count($replacements) > 25 || $cancel && ($replacements || (float)$body['final_total'] != 0)) {
                throw new RuntimeException('The accepted replacement or cancellation contents changed.');
            }
            $hold = null;
            if ($replacements) {
                if (!wp_is_uuid($body['reservation_id'] ?? '')) { throw new RuntimeException('The exact stock commitment is required.'); }
                $hold = $order->get_meta('_ct_resolution_' . $body['reservation_id']);
                if (!$hold || isset($hold['apply']) || isset($hold['release'])
                    || ($hold['decision_hash'] ?? '') !== $body['decision_hash']
                    || ($hold['reserve']['receipt']['lines'] ?? null) !== $replacements) {
                    throw new RuntimeException('The original replacement commitment is not available.');
                }
            } elseif (!empty($body['reservation_id'])) { throw new RuntimeException('No replacement commitment may be abandoned by this correction.'); }
            $changes = $body['original_changes'] ?? [];
            if (!is_array($changes) || !$changes || count($changes) > 100) { throw new RuntimeException('Exact original quantities are required.'); }
            $seen = []; $refund_lines = []; $originals = [];
            foreach ($changes as $change) {
                $item = $order->get_item((int)($change['line_id'] ?? 0), false);
                $remaining = $change['remaining_quantity'] ?? null;
                if (!$item || !$item->is_type('line_item') || isset($seen[$item->get_id()]) || !is_int($remaining)) {
                    throw new RuntimeException('An affected native line is missing or duplicated.');
                }
                $current = $this->current_item($order, $item);
                if ($remaining < 0 || $remaining >= $current['quantity'] || $cancel && $remaining !== 0) {
                    throw new RuntimeException('The current native quantities changed.');
                }
                $originals[] = [$item, $remaining, $current]; $changed[] = $item; $seen[$item->get_id()] = true;
            }
            if ($cancel) {
                foreach ($order->get_items('line_item') as $item) {
                    if ($this->current_item($order, $item)['quantity'] > 0 && !isset($seen[$item->get_id()])) {
                        throw new RuntimeException('Cancellation must cover every current native product.');
                    }
                }
            }
            $products = [];
            foreach ($replacements as $line) {
                $pid = (int)($line['variation_id'] ?? 0) ?: (int)$line['product_id']; $product = wc_get_product($pid);
                if (!$product || $product->get_sku() !== $line['sku'] || $product->get_status() !== 'publish'
                    || !$product->managing_stock() || $product->backorders_allowed() || !is_int($line['quantity']) || $line['quantity'] < 1
                    || $product->is_type('variable') || $product->get_stock_managed_by_id() !== $pid
                    || $product->is_type('variation') && $product->get_parent_id() !== (int)$line['product_id']) {
                    throw new RuntimeException('A committed native replacement identity or stock rule changed.');
                }
                $products[] = [$product, $line];
            }
            foreach (array_merge(array_map(static fn($row) => $row[0]->get_product(), $originals),
                    array_map(static fn($row) => $row[0], $products)) as $product) {
                if ($product && $product->managing_stock()) { $stock_ids[] = $product->get_stock_managed_by_id(); }
            }
            $stock_ids = array_values(array_unique($stock_ids)); sort($stock_ids, SORT_NUMERIC); $before_stock = [];
            foreach ($stock_ids as $stock_id) {
                $wpdb->get_var($wpdb->prepare("SELECT meta_id FROM {$wpdb->postmeta} WHERE post_id = %d AND meta_key = '_stock' FOR UPDATE", $stock_id));
                if ($wpdb->last_error) { throw new RuntimeException('The affected stock could not be locked.'); }
                $product = wc_get_product($stock_id); $product->get_data_store()->read($product);
                $before_stock[$stock_id] = $product->get_stock_quantity();
            }
            $transaction_id = $order->get_transaction_id(); $new_ids = []; $cash_refund = max(0, -$delta);
            $vat_exempt = (bool)apply_filters('woocommerce_order_is_vat_exempt', 'yes' === $order->get_meta('is_vat_exempt'), $order);
            if ($products) {
                foreach ($originals as [$item, $remaining]) { $this->reduce_current_item($order, $item, $remaining); }
                foreach ($products as $index => [$product, $line]) {
                    $item = new WC_Order_Item_Product(); $item->set_product($product); $item->set_quantity($line['quantity']);
                    $agreed = new WC_Order_Item_Product(); $agreed->set_product($product); $agreed->set_quantity($line['quantity']);
                    $net = (float)wc_format_decimal(wc_get_price_excluding_tax($product,
                        ['qty' => $line['quantity'], 'price' => $line['unit_price']]), 2);
                    $agreed->set_total($net); $agreed->set_subtotal($net);
                    if (!$vat_exempt) { $agreed->calculate_taxes($order->get_taxable_location()); }
                    $agreed_taxes = $agreed->get_taxes()['total'];
                    $boost = $index === 0 ? $cash_refund : 0;
                    $inclusive = (float)$agreed->get_total() + (float)$agreed->get_total_tax() + $boost;
                    $native_rates = !$vat_exempt && $product->get_tax_status() === 'taxable'
                        ? WC_Tax::find_rates(array_merge($order->get_taxable_location(), ['tax_class' => $item->get_tax_class()])) : [];
                    $gross_net = wc_format_decimal($inclusive - array_sum(WC_Tax::calc_tax($inclusive, $native_rates, true)), 2);
                    $item->set_total($gross_net); $item->set_subtotal($gross_net);
                    if (!$vat_exempt) { $item->calculate_taxes($order->get_taxable_location()); }
                    $item->update_meta_data('_reduced_stock', $line['quantity']);
                    $item->add_meta_data('_ct_replacement_reservation', $body['reservation_id'], true);
                    $item->add_meta_data('Agreed replacement total', $body['currency'] . ' ' . wc_format_decimal($inclusive - $boost, 2), true);
                    $order->add_item($item); $item->save(); $changed[] = $item; $new_ids[] = $item->get_id();
                    if ($boost) {
                        $tax = []; foreach ($item->get_taxes()['total'] as $rate => $amount) {
                            $tax[$rate] = wc_format_decimal((float)wc_format_decimal($amount, 2)
                                - (float)wc_format_decimal($agreed_taxes[$rate] ?? 0, 2), 2);
                        }
                        $refund_lines[$item->get_id()] = ['qty' => 0,
                            'refund_total' => wc_format_decimal((float)$item->get_total() - (float)$agreed->get_total(), 2), 'refund_tax' => $tax];
                    }
                }
                $order->update_taxes(); $order->calculate_totals(false); $order->save();
            } else {
                foreach ($originals as [$item, $remaining, $current]) {
                    $units = $current['quantity'] - $remaining; $ratio = $units / $current['quantity']; $tax = [];
                    foreach ($current['taxes'] as $rate => $amount) { $tax[$rate] = wc_format_decimal((float)$amount * $ratio, 2); }
                    $refund_lines[$item->get_id()] = ['qty' => $units,
                        'refund_total' => wc_format_decimal((float)$current['total'] * $ratio, 2), 'refund_tax' => $tax];
                    $item->update_meta_data('_reduced_stock', max(0, (float)$item->get_meta('_reduced_stock') - $units)); $item->save();
                }
                if ($cancel) {
                    foreach ($order->get_items(['shipping', 'fee']) as $item) {
                        $current = $this->current_item($order, $item);
                        $refund_lines[$item->get_id()] = ['qty' => 0, 'refund_total' => $current['total'], 'refund_tax' => $current['taxes']];
                    }
                }
            }
            $predicted = (float)$order->get_total() - (float)$order->get_total_refunded() - $cash_refund;
            $allocated = array_sum(array_map(static fn($row) => (float)$row['refund_total'] + array_sum(array_map('floatval', $row['refund_tax'])), $refund_lines));
            do_action('ct_woo_financial_money_readback', ['predicted_total' => $predicted, 'allocated_refund' => $allocated,
                'actual_refund' => $cash_refund, 'expected_total' => $body['final_total'], 'native_gross' => $order->get_total(),
                'items' => array_map(static fn($item) => ['id' => $item->get_id(), 'quantity' => $item->get_quantity(),
                    'total' => $item->get_total(), 'taxes' => $item->get_taxes()], $order->get_items())]);
            if (wc_format_decimal($predicted, 2) !== wc_format_decimal($body['final_total'], 2)
                || wc_format_decimal($allocated, 2) !== wc_format_decimal($cash_refund, 2)) {
                throw new RuntimeException('Native paid-value allocation, VAT or shipping differs from the approved final amount.');
            }
            if ($cash_refund) {
                $refund = wc_create_refund(['order_id' => $id, 'amount' => $cash_refund,
                    'reason' => 'Cart Finance-confirmed correction ' . $body['execution_id'], 'line_items' => $refund_lines,
                    'refund_payment' => false, 'restock_items' => false]);
                if (is_wp_error($refund)) { throw new RuntimeException('The exact native cash refund was not recorded.'); }
            }
            foreach ($stock_ids as $stock_id) {
                $product = wc_get_product($stock_id); $product->get_data_store()->read($product);
                if ($product->get_stock_quantity() != $before_stock[$stock_id]) { throw new RuntimeException('A native financial correction unexpectedly changed physical stock.'); }
            }
            $this->stock->clear_order_cache($id, $changed); $order = wc_get_order($id); $order->get_data_store()->read($order);
            $final = wc_format_decimal((float)$order->get_total() - (float)$order->get_total_refunded(), 2);
            if ($final !== wc_format_decimal($body['final_total'], 2) || $order->get_transaction_id() !== $transaction_id) {
                throw new RuntimeException('The native cash readback or original capture identity changed.');
            }
            $receipt = ['status' => 'applied', 'execution_id' => $body['execution_id'], 'reservation_id' => $body['reservation_id'] ?? null,
                'decision_hash' => $body['decision_hash'], 'order_id' => $id, 'replacement_line_ids' => $new_ids,
                'final_total' => $final, 'currency' => $body['currency'], 'native_refund_id' => $refund ? $refund->get_id() : null,
                'actual_cash_confirmed' => true, 'confirmation_source' => 'finance_manual_odoo_accounting',
                'missing_goods_restocked' => false, 'replacement_stock_deducted_again' => false,
                'bank_transfer_initiated' => false, 'original_capture_preserved' => true, 'customer_notification_initiated' => false];
            $history[$body['execution_id']] = ['request_hash' => $hash, 'original_snapshot' => $snapshot,
                'native_confirmation' => $native, 'receipt' => $receipt];
            $order->update_meta_data('_ct_financial_executions', $history); $order->save();
            $receipt['current_snapshot'] = $this->stock->snapshot($order);
            $history[$body['execution_id']]['receipt'] = $receipt;
            $order->update_meta_data('_ct_financial_executions', $history); $order->save();
            if ($hold) {
                $hold['apply'] = ['request_hash' => $hash, 'receipt' => $receipt];
                $order->update_meta_data('_ct_resolution_' . $body['reservation_id'], $hold); $order->save();
            }
            $order->add_order_note('Cart approved correction ' . $body['execution_id'] . '; actual transfer confirmed in Odoo, original capture retained.');
            if ($wpdb->query('COMMIT') === false) { throw new RuntimeException('The native commit is unknown.'); }
            $committed = true; return $receipt;
        } catch (Throwable $error) {
            do_action('ct_woo_financial_resolution_rejected', $error);
            return new WP_Error('financial_resolution_not_confirmed', 'The native financial result is not confirmed. Keep this execution paused for recovery.', ['status' => 409]);
        } finally {
            remove_filter('woocommerce_email_enabled_customer_refunded_order', $mail_guard, PHP_INT_MAX);
            if (!$committed) {
                $wpdb->query('ROLLBACK'); $this->stock->clear_order_cache($id, $changed);
                foreach ($stock_ids as $stock_id) { clean_post_cache($stock_id); wc_delete_product_transients($stock_id); }
            }
        }
    }
}
