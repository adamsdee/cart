<?php
/**
 * Plugin Name: Cart Titan Woo Order Column
 * Plugin URI: https://buybetter.ng
 * Description: Adds a Cart Titan fulfillment summary column to WooCommerce orders without changing checkout behavior.
 * Version: 0.1.0
 * Author: BuyBetter
 * Author URI: https://buybetter.ng
 * Requires at least: 6.0
 * Requires PHP: 8.1
 * Text Domain: cart-titan-woo-order-column
 */

if (! defined('ABSPATH')) {
    exit;
}

final class CT_Woo_Order_Column
{
    private const COLUMN_KEY = 'ct_fulfillment';

    private const LOCKER_LABELS = [
        'abuja_apo_ap_locker' => 'AP Filling Station, Apo',
        'abuja_maitama_ap_locker' => 'AP Filling Station, Maitama',
        'lekki_smart_locker' => 'Lekki Smart Locker',
    ];

    private const PICKUP_LABELS = [
        'lekki_store' => 'Lekki store',
        'surulere_store' => 'Surulere store',
    ];

    public static function boot(): void
    {
        $self = new self();
        add_filter('manage_edit-shop_order_columns', [$self, 'add_order_column'], 20);
        add_action('manage_shop_order_posts_custom_column', [$self, 'render_legacy_order_column'], 20, 2);
        add_filter('manage_woocommerce_page_wc-orders_columns', [$self, 'add_order_column'], 20);
        add_action('manage_woocommerce_page_wc-orders_custom_column', [$self, 'render_hpos_order_column'], 20, 2);
        add_action('woocommerce_admin_order_data_after_shipping_address', [$self, 'render_order_detail_summary'], 20);
    }

    public function add_order_column(array $columns): array
    {
        $next = [];
        $inserted = false;

        foreach ($columns as $key => $label) {
            $next[$key] = $label;
            if ($key === 'order_status') {
                $next[self::COLUMN_KEY] = __('Cart Titan', 'cart-titan-woo-order-column');
                $inserted = true;
            }
        }

        if (! $inserted) {
            $next[self::COLUMN_KEY] = __('Cart Titan', 'cart-titan-woo-order-column');
        }

        return $next;
    }

    public function render_legacy_order_column(string $column, int $post_id): void
    {
        if ($column !== self::COLUMN_KEY || ! function_exists('wc_get_order')) {
            return;
        }

        $this->render_summary(wc_get_order($post_id));
    }

    public function render_hpos_order_column(string $column, $order): void
    {
        if ($column !== self::COLUMN_KEY) {
            return;
        }

        if (! is_object($order) && function_exists('wc_get_order')) {
            $order = wc_get_order($order);
        }

        $this->render_summary($order);
    }

    public function render_order_detail_summary($order): void
    {
        $summary = $this->build_fulfillment_summary($order);
        if ($summary['primary'] === '') {
            return;
        }

        echo '<p class="ct-woo-order-detail-fulfillment"><strong>' . esc_html__('Cart Titan:', 'cart-titan-woo-order-column') . '</strong> ';
        echo esc_html($summary['primary']);
        if ($summary['secondary'] !== '') {
            echo '<br><span>' . esc_html($summary['secondary']) . '</span>';
        }
        echo '</p>';
    }

    public function build_fulfillment_summary($order): array
    {
        if (! is_object($order) || ! method_exists($order, 'get_meta')) {
            return ['primary' => '', 'secondary' => '', 'badge' => ''];
        }

        $mode = $this->normalize($order->get_meta('_ct_fulfillment_mode', true));
        $provider = $this->normalize($order->get_meta('_ct_provider_hint', true));
        $locker_code = $this->normalize($order->get_meta('_ct_locker_location_code', true));
        $pickup_code = $this->normalize($order->get_meta('_ct_pickup_location_code', true));
        $service_level = $this->normalize($order->get_meta('_ct_service_level_code', true));

        if ($mode === 'locker_pickup' || $locker_code !== '') {
            $is_fez = $provider === 'fez' || str_starts_with($locker_code, 'abuja_');
            return [
                'primary' => $is_fez ? 'FEZ Locker' : 'Locker pickup',
                'secondary' => self::LOCKER_LABELS[$locker_code] ?? $locker_code,
                'badge' => $is_fez ? 'FEZ' : 'Locker',
            ];
        }

        if ($mode === 'store_pickup' || $pickup_code !== '') {
            return [
                'primary' => 'Store pickup',
                'secondary' => self::PICKUP_LABELS[$pickup_code] ?? $pickup_code,
                'badge' => 'Pickup',
            ];
        }

        if ($provider === 'fez_interstate') {
            return ['primary' => 'FEZ Delivery', 'secondary' => $this->delivery_secondary($order), 'badge' => 'FEZ'];
        }

        if ($provider === 'abc') {
            return ['primary' => 'ABC Delivery', 'secondary' => $this->delivery_secondary($order), 'badge' => 'ABC'];
        }

        if ($mode === 'delivery' || $service_level !== '') {
            return ['primary' => 'Delivery', 'secondary' => $this->delivery_secondary($order), 'badge' => 'Delivery'];
        }

        return ['primary' => '', 'secondary' => '', 'badge' => ''];
    }

    private function render_summary($order): void
    {
        $summary = $this->build_fulfillment_summary($order);
        if ($summary['primary'] === '') {
            echo '&mdash;';
            return;
        }

        echo '<span class="ct-woo-order-fulfillment">';
        if ($summary['badge'] !== '') {
            echo '<mark style="display:inline-block;padding:2px 6px;border-radius:3px;background:#e8f4ff;color:#135e96;font-weight:600;">' . esc_html($summary['badge']) . '</mark><br>';
        }
        echo '<strong>' . esc_html($summary['primary']) . '</strong>';
        if ($summary['secondary'] !== '') {
            echo '<br><span style="color:#646970;">' . esc_html($summary['secondary']) . '</span>';
        }
        echo '</span>';
    }

    private function delivery_secondary($order): string
    {
        $state = $this->normalize($order->get_meta('_ct_state_code', true));
        $area = $this->normalize($order->get_meta('_ct_delivery_area_label', true));
        if ($area !== '' && $state !== '') {
            return $area . ' / ' . $state;
        }

        return $area ?: $state;
    }

    private function normalize($value): string
    {
        if (! is_scalar($value)) {
            return '';
        }

        return trim((string) $value);
    }
}

CT_Woo_Order_Column::boot();
