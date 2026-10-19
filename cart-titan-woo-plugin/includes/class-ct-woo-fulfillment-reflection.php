<?php
if (!defined('ABSPATH')) { exit; }

/** Reflect verified Cart milestones. Checkout, payment and inventory stay untouched. */
final class CT_Woo_Fulfillment_Reflection
{
    public function register(): void
    {
        add_action('rest_api_init', function () {
            register_rest_route('wc/v3', '/cart-titan/orders/(?P<id>\d+)/fulfillment', [
                'methods' => 'POST', 'callback' => [$this, 'reflect'],
                'permission_callback' => static fn() => current_user_can('edit_shop_orders'),
            ]);
        });
        add_action('woocommerce_email', function ($mailer) {
            foreach ($mailer->get_emails() as $email) {
                // Preserve unrelated messages, including refunds and cancellations.
                if (str_contains($email->id, 'completed') || str_contains($email->id, 'shipped')) {
                    add_filter('woocommerce_email_enabled_' . $email->id, [$this, 'allow_email'], 20, 2);
                }
            }
        });
        add_filter('woocommerce_payment_complete_reduce_order_stock', [$this, 'allow_stock_reduction'], 20, 2);
        add_filter('woocommerce_allow_send_queued_transactional_email', [$this, 'allow_queued_email'], 20, 3);
    }

    public function allow_stock_reduction($allowed, $order_id)
    {
        return $this->is_reflected(wc_get_order($order_id)) ? false : $allowed;
    }

    public function allow_email($enabled, $order)
    {
        return $this->is_reflected($order) ? false : $enabled;
    }

    public function allow_queued_email($allowed, $filter, $args)
    {
        if (!preg_match('/^woocommerce_order_status_(?:.*_to_)?(shipped|completed)$/', $filter)) { return $allowed; }
        $order = isset($args[0]) ? wc_get_order($args[0]) : null;
        return $this->is_reflected($order) ? false : $allowed;
    }

    private function is_reflected($order): bool
    {
        return $order instanceof WC_Order && in_array($order->get_status(), ['shipped', 'completed'], true)
            && $order->get_meta('_ct_fulfillment_reflected_status') === $order->get_status();
    }

    public function reflect($request)
    {
        global $wpdb;
        $id = (int)$request['id'];
        $body = $request->get_json_params();
        $target = $body['target_status'] ?? '';
        if (!in_array($target, ['shipped', 'completed'], true) || !preg_match('/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/', $body['event_id'] ?? '')
            || !isset($body['expected_total'], $body['expected_currency'])) {
            return new WP_Error('invalid_cart_milestone', 'A verified Cart milestone is required.', ['status' => 422]);
        }
        if (!isset(wc_get_order_statuses()['wc-' . $target])) {
            return new WP_Error('missing_order_status', 'The requested Woo status is not registered.', ['status' => 503]);
        }
        // Lock the actual Woo row, also used by admin, refunds and REST writes.
        // An advisory Cart-only lock cannot protect against those writers.
        if ($wpdb->get_var('SELECT @@in_transaction') || $wpdb->query('START TRANSACTION') === false) {
            return new WP_Error('cart_milestone_busy', 'Another update is in progress. Retry this milestone.', ['status' => 503]);
        }
        $committed = false;
        try {
            $hpos = class_exists('\Automattic\WooCommerce\Utilities\OrderUtil')
                && \Automattic\WooCommerce\Utilities\OrderUtil::custom_orders_table_usage_is_enabled();
            $table = $hpos ? $wpdb->prefix . 'wc_orders' : $wpdb->posts;
            $column = $hpos ? 'status' : 'post_status';
            $persisted_status = $wpdb->get_var($wpdb->prepare("SELECT {$column} FROM {$table} WHERE ID = %d FOR UPDATE", $id));
            if ($wpdb->last_error) {
                return new WP_Error('cart_milestone_busy', 'The order could not be locked. Retry this milestone.', ['status' => 503]);
            }
            clean_post_cache($id);
            $order = wc_get_order($id);
            if (!$order) { return new WP_Error('order_not_found', 'Order not found.', ['status' => 404]); }
            $current = $order->get_status();
            if ($persisted_status !== 'wc-' . $current) {
                return new WP_Error('source_order_changed', 'Woo changed during synchronization. Retry with fresh source state.', ['status' => 409]);
            }
            if (!in_array($current, ['processing', 'shipped', 'completed', 'lrfp', 'srfp', 'pu'], true)) {
                return new WP_Error('source_order_requires_review', 'Woo has a hold, cancellation, refund or unpaid state. Review before synchronizing.', ['status' => 409]);
            }
            if (wc_format_decimal($order->get_total(), 2) !== wc_format_decimal($body['expected_total'], 2)
                || $order->get_currency() !== $body['expected_currency']) {
                return new WP_Error('source_amount_changed', 'The Woo total or currency differs from Cart. Review the source sale.', ['status' => 409]);
            }
            if ($current === $target || in_array($current, ['completed', 'pu'], true)) {
                return ['status' => 'updated', 'woo_status' => $current, 'changed' => false];
            }
            if (!$order->get_date_paid() && $current !== 'processing') {
                return new WP_Error('source_payment_requires_review', 'Woo has no paid date for this order.', ['status' => 409]);
            }
            $order->update_meta_data('_ct_fulfillment_reflected_status', $target);
            $order->update_meta_data('_ct_fulfillment_event_id', $body['event_id']);
            // Persist the marker with the status before Woo dispatches hooks, including deferred email.
            $order->set_status($target);
            // Completion must not release reservations or reduce stock a second time.
            $release_priority = has_action('woocommerce_order_status_completed', 'wc_release_stock_for_order');
            if ($release_priority !== false) {
                remove_action('woocommerce_order_status_completed', 'wc_release_stock_for_order', $release_priority);
            }
            try {
                $order->save();
            } finally {
                if ($release_priority !== false) {
                    add_action('woocommerce_order_status_completed', 'wc_release_stock_for_order', $release_priority);
                }
            }
            $order->add_order_note('Verified Cart fulfillment: ' . $target . ' (event ' . $body['event_id'] . ').');
            if ($wpdb->query('COMMIT') === false) {
                return new WP_Error('cart_milestone_commit_failed', 'Woo has not confirmed the milestone. Retry safely.', ['status' => 503]);
            }
            $committed = true;
            return ['status' => 'updated', 'woo_status' => $order->get_status(), 'changed' => true];
        } finally {
            if (!$committed) { $wpdb->query('ROLLBACK'); }
        }
    }
}
