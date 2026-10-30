<?php
/** Run with wp eval-file on the isolated Woo staging site. Never uses live stock. */
if (home_url() !== 'https://wordpress-538548-5704622.cloudwaysapps.com') {
    throw new RuntimeException('This test requires the isolated Woo staging site.');
}
function ct_combo_assert($condition, string $message): void {
    if (!$condition) { throw new RuntimeException($message); }
}
// These local Woo lifecycle fixtures use synthetic recipe IDs; the separate end-to-end
// test uses real Odoo recipes and the normal outbound relay.
add_filter('woocommerce_webhook_should_deliver', '__return_false');
add_filter('pre_wp_mail', '__return_true');
foreach (['woocommerce_checkout_order_processed', 'woocommerce_payment_complete', 'woocommerce_order_status_processing'] as $hook) {
    foreach (($GLOBALS['wp_filter'][$hook]->callbacks ?? []) as $priority => $callbacks) {
        foreach ($callbacks as $callback) {
            $function = $callback['function'];
            if (is_array($function) && $function[0] instanceof CT_Woo_Order_Ingest) { remove_action($hook, $function, $priority); }
        }
    }
}
require_once '/tmp/ct-021-stock-guard-fixture.php';
ct_combo_assert(function_exists('buybetter_no_negative_stock_guard_order_failures'), 'The production stock guard must be present in this parity test.');
$products = [];
try {
    foreach (['Component A', 'Component B', 'Fixed Combo'] as $index => $label) {
        $p = new WC_Product_Simple();
        $p->set_name('RETIRED AFTER TEST — CT-021 ' . $label);
        $p->set_status('publish');
        $p->set_catalog_visibility('hidden');
        $p->set_regular_price($index === 2 ? '100' : '60');
        $p->set_manage_stock($index !== 2);
        $p->set_stock_quantity($index === 0 ? 5 : 3);
        $p->set_stock_status('instock');
        $p->save();
        $products[] = $p;
    }
    [$a, $b, $parent] = $products;
    $groups = [];
    foreach ([$a, $b] as $index => $p) {
        $groups[] = ['odoo_combo_id' => 900000 + $index, 'required' => true, 'qty_max' => 1, 'qty_free' => 1,
            'options' => [['product_id' => $p->get_id(), 'odoo_product_id' => 900000 + $index,
                'odoo_combo_id' => 900000 + $index, 'odoo_combo_item_id' => 900000 + $index]]];
    }
    $parent->update_meta_data('_bb_combo_config', wp_json_encode([
        'version' => 2, 'inventory_mode' => 'components', 'groups' => $groups,
    ]));
    $parent->save();
    if (!WC()->cart) { wc_load_cart(); }
    WC()->cart->empty_cart();
    $key = WC()->cart->add_to_cart($parent->get_id(), 1);
    ct_combo_assert((bool)$key, 'Fixed combo must be addable.');
    $cart = WC()->cart->get_cart();
    ct_combo_assert(count($cart) === 3, 'Buying one fixed combo must add both mandatory component stock lines.');
    $quantities = [];
    foreach ($cart as $line) {
        if (!empty($line['bb_combo_parent'])) { $quantities[$line['product_id']] = $line['quantity']; }
    }
    ct_combo_assert($quantities === [$a->get_id() => 1, $b->get_id() => 1], 'One unit of every component is required.');
    WC()->cart->set_quantity($key, 2);
    WC()->cart->calculate_totals();
    ct_combo_assert((float)WC()->cart->get_subtotal() === 200.0, 'Included products must not add a second charge.');
    foreach (WC()->cart->get_cart() as $line) { ct_combo_assert($line['quantity'] === 2, 'Parent quantity must synchronize included units.'); }
    $order_id = WC()->checkout()->create_order(['billing_first_name' => 'CT-021', 'billing_last_name' => 'Isolated Test', 'billing_country' => 'NG', 'billing_email' => 'ct021@example.invalid']);
    ct_combo_assert(!is_wp_error($order_id), 'Normal checkout must create the order.');
    $order = wc_get_order($order_id);
    ct_combo_assert(count($order->get_items()) === 3, 'Order must retain the stock-bearing components.');
    ct_combo_assert((int)wc_get_held_stock_quantity($b) === 2, 'Native checkout must reserve component stock.');
    $order->payment_complete('CT-021-STAGING-ONLY');
    ct_combo_assert((int)wc_get_product($a->get_id())->get_stock_quantity() === 3, 'Two combos must deduct two of component A.');
    ct_combo_assert((int)wc_get_product($b->get_id())->get_stock_quantity() === 1, 'Two combos must deduct two of component B.');
    wc_maybe_reduce_stock_levels($order);
    ct_combo_assert((int)wc_get_product($b->get_id())->get_stock_quantity() === 1, 'Repeated reduction must be idempotent.');
    $order->update_status('cancelled');
    ct_combo_assert((int)wc_get_product($a->get_id())->get_stock_quantity() === 5, 'Cancellation must restore component A.');
    ct_combo_assert((int)wc_get_product($b->get_id())->get_stock_quantity() === 3, 'Cancellation must restore component B.');
    $order->delete(true);
    WC()->session->set('order_awaiting_payment', null);
    $refund_order_id = WC()->checkout()->create_order(['billing_first_name' => 'CT-021', 'billing_last_name' => 'Refund Test', 'billing_country' => 'NG', 'billing_email' => 'ct021@example.invalid']);
    ct_combo_assert(!is_wp_error($refund_order_id), 'Refund checkout must create an order.');
    $refund_order = wc_get_order($refund_order_id);
    $refund_order->payment_complete('CT-021-STAGING-REFUND');
    $parent_id = null;
    foreach ($refund_order->get_items() as $id => $item) { if ($item->get_meta('_bb_combo_key', true)) { $parent_id = $id; } }
    $refund_args = ['order_id' => $refund_order_id, 'amount' => 100, 'refund_payment' => false, 'restock_items' => true,
        'line_items' => [$parent_id => ['qty' => 1, 'refund_total' => 100]]];
    $refund = wc_create_refund($refund_args);
    ct_combo_assert(!is_wp_error($refund), 'One-combo partial refund must succeed.');
    ct_combo_assert((int)wc_get_product($a->get_id())->get_stock_quantity() === 4 && (int)wc_get_product($b->get_id())->get_stock_quantity() === 2, 'Refunding one of two combos must restore one of every included product.');
    do_action('woocommerce_refund_created', $refund->get_id(), $refund_args);
    ct_combo_assert((int)wc_get_product($b->get_id())->get_stock_quantity() === 2, 'Duplicate refund notification must not restock twice.');
    $refund_order = wc_get_order($refund_order_id);
    $refund_order->update_status('cancelled');
    ct_combo_assert((int)wc_get_product($a->get_id())->get_stock_quantity() === 5 && (int)wc_get_product($b->get_id())->get_stock_quantity() === 3, 'Cancel after partial refund must restore only the remaining reduced units.');
    $refund_order->delete(true);
    WC()->session->set('order_awaiting_payment', null);
    $full_order_id = WC()->checkout()->create_order(['billing_first_name' => 'CT-021', 'billing_last_name' => 'Full Refund Test', 'billing_country' => 'NG', 'billing_email' => 'ct021@example.invalid']);
    ct_combo_assert(!is_wp_error($full_order_id), 'Full-refund checkout must create an order.');
    $full_order = wc_get_order($full_order_id); $full_order->payment_complete('CT-021-STAGING-FULL-REFUND');
    $full_parent_id = null;
    foreach ($full_order->get_items() as $id => $item) { if ($item->get_meta('_bb_combo_key', true)) { $full_parent_id = $id; } }
    $full_args = ['order_id' => $full_order_id, 'amount' => (float)$full_order->get_total(), 'refund_payment' => false, 'restock_items' => true,
        'line_items' => [$full_parent_id => ['qty' => 2, 'refund_total' => 200]]];
    $fully_refunded_before = did_action('woocommerce_order_fully_refunded');
    $full_refund = wc_create_refund($full_args);
    ct_combo_assert(!is_wp_error($full_refund), 'Full combo refund must succeed.');
    ct_combo_assert(wc_get_order($full_order_id)->get_status() === 'refunded' && did_action('woocommerce_order_fully_refunded') === $fully_refunded_before + 1, 'Full parent refund must emit the full-refund event and reach refunded status.');
    ct_combo_assert((int)wc_get_product($a->get_id())->get_stock_quantity() === 5 && (int)wc_get_product($b->get_id())->get_stock_quantity() === 3, 'Full refund must restore all included units.');
    do_action('woocommerce_refund_created', $full_refund->get_id(), $full_args);
    ct_combo_assert((int)wc_get_product($b->get_id())->get_stock_quantity() === 3, 'Duplicate full-refund callback must not restock again.');
    $full_order->delete(true);
    $gift = new WC_Product_Simple();
    $gift->set_name('RETIRED AFTER TEST — CT-021 Free Gift');
    $gift->set_status('publish'); $gift->set_catalog_visibility('hidden'); $gift->set_regular_price('0');
    $gift->save(); $products[] = $gift;
    foreach ([true, false] as $refund_parent_quantity) {
        WC()->cart->empty_cart(); WC()->session->set('order_awaiting_payment', null);
        WC()->cart->add_to_cart($parent->get_id(), 1);
        WC()->cart->add_to_cart($gift->get_id(), 1);
        WC()->cart->calculate_totals();
        $gift_order_id = WC()->checkout()->create_order(['billing_first_name' => 'CT-021', 'billing_last_name' => 'Free Gift Refund Test', 'billing_country' => 'NG', 'billing_email' => 'ct021@example.invalid']);
        ct_combo_assert(!is_wp_error($gift_order_id), 'Free-gift checkout must create an order.');
        $gift_order = wc_get_order($gift_order_id); $gift_order->payment_complete('CT-021-STAGING-GIFT-REFUND');
        foreach ($gift_order->get_items() as $id => $item) { if ($item->get_meta('_bb_combo_key', true)) { $gift_parent_id = $id; } }
        $gift_refund = wc_create_refund(['order_id' => $gift_order_id, 'amount' => (float)$gift_order->get_total(), 'refund_payment' => false, 'restock_items' => true,
            'line_items' => $refund_parent_quantity ? [$gift_parent_id => ['qty' => 1, 'refund_total' => 100]] : []]);
        ct_combo_assert(!is_wp_error($gift_refund), 'Free-gift refund must succeed.');
        ct_combo_assert(wc_get_order($gift_order_id)->get_status() === ($refund_parent_quantity ? 'processing' : 'refunded'), 'Free commercial gifts must retain native Woo partial versus amount-only full refund behavior.');
        // Amount-only refunds do not request physical restocking; cancel the test order to restore its stock.
        $gift_order = wc_get_order($gift_order_id); $gift_order->update_status('cancelled'); $gift_order->delete(true);
        ct_combo_assert((int)wc_get_product($b->get_id())->get_stock_quantity() === 3, 'Free-gift refund cleanup must restore only reduced stock.');
    }
    WC()->cart->empty_cart();
    WC()->session->set('order_awaiting_payment', null);
    $shared = new WC_Product_Simple();
    $shared->set_name('RETIRED AFTER TEST — CT-021 Shared Component Combo');
    $shared->set_status('publish'); $shared->set_catalog_visibility('hidden'); $shared->set_regular_price('100');
    $shared->update_meta_data('_bb_combo_config', $parent->get_meta('_bb_combo_config', true));
    $shared->save(); $products[] = $shared;
    ct_combo_assert(CT_Woo_Fixed_Combos::capacity(wc_get_product($parent->get_id())) === 3, 'Combo quantity is the minimum component stock.');
    ct_combo_assert((bool)WC()->cart->add_to_cart($parent->get_id(), 1), 'First combo must add.');
    ct_combo_assert((bool)WC()->cart->add_to_cart($shared->get_id(), 1), 'A second combo shares component stock.');
    ct_combo_assert((bool)WC()->cart->add_to_cart($b->get_id(), 1), 'A standalone unit can use the last remaining component.');
    ct_combo_assert(!WC()->cart->add_to_cart($parent->get_id(), 1), 'Aggregate demand across combos and standalone products must block overselling.');
    wc_clear_notices();
    WC()->cart->calculate_totals();
    ct_combo_assert((float)WC()->cart->get_subtotal() === 260.0, 'A separately purchased component must retain its own price.');
    $shared_order_id = WC()->checkout()->create_order(['billing_first_name' => 'CT-021', 'billing_last_name' => 'Shared Stock Test', 'billing_country' => 'NG', 'billing_email' => 'ct021@example.invalid']);
    ct_combo_assert(!is_wp_error($shared_order_id), 'Shared-component checkout must reserve aggregate units.');
    $shared_order = wc_get_order($shared_order_id);
    $shared_order->payment_complete('CT-021-STAGING-SHARED');
    ct_combo_assert((int)wc_get_product($b->get_id())->get_stock_quantity() === 0, 'Two combos and a standalone purchase must deduct three units from the same stock.');
    ct_combo_assert(!wc_get_product($parent->get_id())->is_in_stock() && !wc_get_product($shared->get_id())->is_in_stock(), 'Every combo using a zero-stock component must be unavailable.');
    $shared_order->update_status('cancelled');
    ct_combo_assert((int)wc_get_product($b->get_id())->get_stock_quantity() === 3, 'Shared-component cancellation restores all three units once.');
    $shared_order->delete(true);
    $shared->set_status('trash'); $shared->save();
    wc_update_product_stock($b, 1, 'increase');
    ct_combo_assert(wc_get_product($shared->get_id())->get_status() === 'trash', 'Component stock changes must never republish a retired combo.');
    wc_update_product_stock($b, 1, 'decrease');
    echo wp_json_encode(['passed' => true, 'component_stock_lines' => $quantities, 'normal_checkout_order' => $order_id, 'native_reservation_reduction_repeat_cancel' => true, 'partial_refund_repeat_cancel' => true, 'full_refund_status_event_repeat' => true, 'free_gift_refund_semantics' => true, 'production_stock_guard' => true, 'shared_combo_standalone_stock' => true, 'zero_stock_and_retired_guard' => true]);
} finally {
    if (WC()->cart) { WC()->cart->empty_cart(); }
    foreach ($products as $p) { $p->set_status('trash'); $p->save(); }
}
