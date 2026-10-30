<?php

if (! defined('ABSPATH')) {
    exit;
}

final class CT_Woo_Settings
{
    public const OPTION_KEY = 'ct_woo_plugin_settings';

    public function register(): void
    {
        add_action('admin_init', [$this, 'register_settings']);
        add_action('admin_menu', [$this, 'register_menu']);
    }

    public function register_settings(): void
    {
        register_setting(self::OPTION_KEY, self::OPTION_KEY, [$this, 'sanitize']);

        add_settings_section(
            'ct_woo_plugin_main',
            __('Cart Titan Woo Plugin', 'cart-titan-woo-plugin'),
            function (): void {
                echo '<p>Configure the Cart Titan storefront quote and post-order ingest connection.</p>';
            },
            self::OPTION_KEY
        );

        foreach ($this->fields() as $field_key => $field) {
            add_settings_field(
                $field_key,
                $field['label'],
                function () use ($field_key, $field): void {
                    $options = $this->all();
                    $value = $options[$field_key] ?? $field['default'];
                    $type = $field['type'] ?? 'text';
                    $checked = ! empty($value) ? 'checked' : '';
                    if ($type === 'checkbox') {
                        echo sprintf(
                            '<input type="checkbox" name="%1$s[%2$s]" value="1" %3$s />',
                            esc_attr(self::OPTION_KEY),
                            esc_attr($field_key),
                            $checked
                        );
                    } else {
                        echo sprintf(
                            '<input class="regular-text" type="%4$s" name="%1$s[%2$s]" value="%3$s" />',
                            esc_attr(self::OPTION_KEY),
                            esc_attr($field_key),
                            esc_attr((string) $value),
                            esc_attr($type)
                        );
                    }
                    if (! empty($field['help'])) {
                        echo sprintf('<p class="description">%s</p>', esc_html($field['help']));
                    }
                },
                self::OPTION_KEY,
                'ct_woo_plugin_main'
            );
        }
    }

    public function register_menu(): void
    {
        add_options_page(
            __('Cart Titan Woo Plugin', 'cart-titan-woo-plugin'),
            __('Cart Titan Woo', 'cart-titan-woo-plugin'),
            'manage_woocommerce',
            self::OPTION_KEY,
            [$this, 'render_page']
        );
    }

    public function render_page(): void
    {
        echo '<div class="wrap"><h1>Cart Titan Woo Plugin</h1><form method="post" action="options.php">';
        settings_fields(self::OPTION_KEY);
        do_settings_sections(self::OPTION_KEY);
        submit_button();
        echo '</form></div>';
    }

    public function sanitize(array $input): array
    {
        $sanitized = [];
        foreach ($this->fields() as $key => $field) {
            if (($field['type'] ?? 'text') === 'checkbox') {
                $sanitized[$key] = ! empty($input[$key]) ? '1' : '0';
            } else {
                $sanitized[$key] = sanitize_text_field((string) ($input[$key] ?? $field['default']));
            }
        }

        return $sanitized;
    }

    public function get(string $key): string
    {
        $options = $this->all();
        $fields = $this->fields();

        return (string) ($options[$key] ?? $fields[$key]['default'] ?? '');
    }

    public function is_enabled(string $key): bool
    {
        return $this->get($key) === '1';
    }

    public function all(): array
    {
        $options = get_option(self::OPTION_KEY, []);

        return is_array($options) ? $options : [];
    }

    private function fields(): array
    {
        return [
            'api_base_url' => [
                'label' => 'Cart Titan API Base URL',
                'default' => 'https://orders-staging.buybetter.ng/api',
                'help' => 'Base URL for storefront quotes and post-order ingest.',
            ],
            'store_code' => [
                'label' => 'Store Code',
                'default' => 'uby',
                'help' => 'Storefront source code such as trr or uby.',
            ],
            'storefront_secret' => [
                'label' => 'Storefront Secret',
                'default' => '',
                'help' => 'Bearer secret used for the storefront quote route.',
            ],
            'ingest_secret' => [
                'label' => 'Ingest Secret',
                'default' => '',
                'help' => 'Secret for post-order ingest into Cart Titan.',
            ],
            'consult_service_base_url' => [
                'label' => 'Consult Service Base URL',
                'default' => 'https://consult.buybetter.ng',
                'help' => 'Base URL for consult recommendation handoff lookup.',
            ],
            'consult_website_token' => [
                'label' => 'Consult Website Token',
                'default' => '',
                'help' => 'Server-side token used to load consult recommendation handoffs.',
            ],
            'request_timeout' => [
                'label' => 'Request Timeout Seconds',
                'default' => '10',
                'help' => 'Timeout for quote and ingest requests.',
            ],
            'enable_quotes' => [
                'label' => 'Enable quote-powered checkout',
                'type' => 'checkbox',
                'default' => '1',
                'help' => 'When enabled, Cart Titan becomes the authoritative source for checkout fulfillment options.',
            ],
            'enable_post_order_ingest' => [
                'label' => 'Enable post-order ingest',
                'type' => 'checkbox',
                'default' => '1',
                'help' => 'When enabled, completed Woo orders are relayed into Cart Titan after checkout.',
            ],
            'enable_consult_handoffs' => [
                'label' => 'Enable consult recommendation handoffs',
                'type' => 'checkbox',
                'default' => '1',
                'help' => 'When enabled, bb_consult_code links load recommended products into the Woo cart.',
            ],
            'debug_logging' => [
                'label' => 'Debug logging',
                'type' => 'checkbox',
                'default' => '0',
                'help' => 'Write quote and ingest failures to Woo logs.',
            ],
        ];
    }
}
