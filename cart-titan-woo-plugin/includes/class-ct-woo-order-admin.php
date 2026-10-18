<?php

if (! defined('ABSPATH')) {
    exit;
}

require_once __DIR__ . '/class-ct-woo-locker-selection.php';

final class CT_Woo_Order_Admin
{
    private const COLUMN_KEY = 'ct_fulfillment';
    private const STATUS_CACHE_TTL = 60;

    private const LOCKER_LABELS = [
        'abuja_apo_ap_locker' => 'AP Filling Station, Apo',
        'abuja_maitama_ap_locker' => 'AP Filling Station, Maitama',
        'lekki_smart_locker' => 'Lekki Smart Locker',
    ];

    private const PICKUP_LABELS = [
        'lekki_store' => 'Lekki store',
        'surulere_store' => 'Surulere store',
    ];

    private ?CT_Woo_Settings $settings;
    private ?CT_Woo_Client $client;

    public function __construct(?CT_Woo_Settings $settings = null, ?CT_Woo_Client $client = null)
    {
        $this->settings = $settings;
        $this->client = $client;
    }

    public function register(): void
    {
        add_filter('manage_edit-shop_order_columns', [$this, 'add_order_column'], 20);
        add_action('manage_shop_order_posts_custom_column', [$this, 'render_legacy_order_column'], 20, 2);
        add_filter('manage_woocommerce_page_wc-orders_columns', [$this, 'add_order_column'], 20);
        add_action('manage_woocommerce_page_wc-orders_custom_column', [$this, 'render_hpos_order_column'], 20, 2);
        add_action('woocommerce_admin_order_data_after_shipping_address', [$this, 'render_order_detail_summary'], 20);
    }

    public function add_order_column(array $columns): array
    {
        $next = [];
        $inserted = false;

        foreach ($columns as $key => $label) {
            $next[$key] = $label;
            if ($key === 'order_status') {
                $next[self::COLUMN_KEY] = __('Cart Titan', 'cart-titan-woo-plugin');
                $inserted = true;
            }
        }

        if (! $inserted) {
            $next[self::COLUMN_KEY] = __('Cart Titan', 'cart-titan-woo-plugin');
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

        echo '<p class="ct-woo-order-detail-fulfillment"><strong>' . esc_html__('Cart Titan:', 'cart-titan-woo-plugin') . '</strong> ';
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
        $locker_label = $this->normalize($order->get_meta('_ct_provider_location_label', true));
        $locker_id = $this->normalize($order->get_meta('_ct_provider_location_id', true));
        $pickup_code = $this->normalize($order->get_meta('_ct_pickup_location_code', true));
        $service_level = $this->normalize($order->get_meta('_ct_service_level_code', true));

        $selection = CT_Woo_Locker_Selection::resolve($order);
        if ($selection['issue'] !== null) {
            return ['primary' => 'Fulfillment needs review', 'secondary' => $selection['issue'], 'badge' => 'Review'];
        }
        if ($selection['code'] !== null) {
            $mode = 'locker_pickup';
            $locker_code = $selection['code'];
            $locker_label = $selection['label'];
            $locker_id = $selection['id'];
            $provider = 'fez';
        }

        if ($mode === 'locker_pickup' || $locker_code !== '') {
            $is_fez = $provider === 'fez' || str_starts_with($locker_code, 'abuja_') || $locker_id !== '';
            $location = $locker_label ?: (self::LOCKER_LABELS[$locker_code] ?? $locker_code);
            $secondary = $locker_id !== '' ? $location . ' / ' . $locker_id : $location;
            $status_line = $is_fez ? $this->provider_status_line($order) : '';
            if ($status_line !== '') {
                $secondary = trim($secondary . ' | ' . $status_line, ' |');
            }

            return [
                'primary' => $is_fez ? 'FEZ Locker' : 'Locker pickup',
                'secondary' => $secondary,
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

    private function provider_status_line($order): string
    {
        $status = $this->provider_status_lookup($order);
        if ($status === null) {
            return '';
        }

        if (! empty($status['lookup_unavailable'])) {
            return 'FEZ: Status unavailable';
        }

        $cart_status = $this->human_status($this->normalize($status['current_status'] ?? ''));
        $submissions = is_array($status['provider_order_submissions'] ?? null) ? $status['provider_order_submissions'] : [];
        $latest = $this->normalize($status['latest_provider_status_code'] ?? '');
        $submission = $submissions[0] ?? [];
        $submission_status = is_array($submission) ? $this->normalize($submission['submission_status'] ?? '') : '';
        $provider_ref = is_array($submission) ? $this->normalize($submission['provider_reference'] ?? '') : '';
        $failure = is_array($submission) ? $this->normalize($submission['failure_reason'] ?? '') : '';

        if (in_array(strtolower($latest), ['success', 'successful', 'ok', 'error', 'failed', 'failure'], true)) {
            $latest = '';
        }
        if ($latest !== '' && $provider_ref !== '') {
            $fez_status = $this->human_status($latest);
        } elseif ($submission_status === 'succeeded' && $provider_ref !== '') {
            $fez_status = 'Booked';
        } elseif ($submission_status === 'succeeded' || $submission_status === 'unknown') {
            $fez_status = 'Outcome unknown — review before retrying';
        } elseif ($submission_status === 'failed') {
            $fez_status = 'Failed';
        } elseif ($submission_status !== '') {
            $fez_status = $this->human_status($submission_status);
        } else {
            $reasons = $status['booking_block_reasons'] ?? [];
            if (! empty($reasons)) {
                $fez_status = 'Blocked / ' . implode(', ', array_map([$this, 'human_status'], $reasons));
            } elseif (($status['payment_state'] ?? 'cleared') !== 'cleared' || ($status['is_actionable'] ?? true) === false) {
                $fez_status = 'Blocked / Order is on hold';
            } else {
                $fez_status = 'Not submitted / Awaiting booking trigger';
            }
        }

        if ($provider_ref !== '') {
            $fez_status .= ' / ' . $provider_ref;
        } elseif ($failure !== '') {
            $fez_status .= ' / ' . $failure;
        }

        return trim(($cart_status !== '' ? 'Cart: ' . $cart_status . ' | ' : '') . 'FEZ: ' . $fez_status);
    }

    private function provider_status_lookup($order): ?array
    {
        if ($this->client === null || $this->settings === null || $this->settings->get('ingest_secret') === '') {
            return null;
        }
        if (! is_object($order) || ! method_exists($order, 'get_id')) {
            return null;
        }

        $order_id = $this->normalize($order->get_id());
        if ($order_id === '') {
            return null;
        }

        $cache_key = 'ct_woo_provider_submission_' . md5($order_id);
        if (function_exists('get_transient')) {
            $cached = get_transient($cache_key);
            if (is_array($cached)) {
                return $cached;
            }
        }

        try {
            $status = $this->client->request_provider_submission_status($order_id);
        } catch (Throwable $exception) {
            if ($this->settings->is_enabled('debug_logging') && function_exists('wc_get_logger')) {
                wc_get_logger()->error($exception->getMessage(), ['source' => 'cart-titan-woo', 'context' => 'provider_submission_status']);
            }

            $status = ['lookup_unavailable' => true];
        }

        if (function_exists('set_transient')) {
            set_transient($cache_key, $status, self::STATUS_CACHE_TTL);
        }

        return $status;
    }

    private function human_status(string $status): string
    {
        if ($status === '') {
            return '';
        }

        return ucwords(str_replace('_', ' ', $status));
    }
}
