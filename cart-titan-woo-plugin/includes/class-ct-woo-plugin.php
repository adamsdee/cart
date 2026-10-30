<?php

if (! defined('ABSPATH')) {
    exit;
}

require_once CT_WOO_PLUGIN_DIR . 'includes/class-ct-woo-fixed-combos.php';
require_once CT_WOO_PLUGIN_DIR . 'includes/class-ct-woo-settings.php';
require_once CT_WOO_PLUGIN_DIR . 'includes/class-ct-woo-client.php';
require_once CT_WOO_PLUGIN_DIR . 'includes/class-ct-woo-session.php';
require_once CT_WOO_PLUGIN_DIR . 'includes/class-ct-woo-quote-cache.php';
require_once CT_WOO_PLUGIN_DIR . 'includes/class-ct-woo-checkout.php';
require_once CT_WOO_PLUGIN_DIR . 'includes/class-ct-woo-gift-card-fees.php';
require_once CT_WOO_PLUGIN_DIR . 'includes/class-ct-woo-order-meta.php';
require_once CT_WOO_PLUGIN_DIR . 'includes/class-ct-woo-order-ingest.php';
require_once CT_WOO_PLUGIN_DIR . 'includes/class-ct-woo-order-admin.php';
require_once CT_WOO_PLUGIN_DIR . 'includes/class-ct-woo-fulfillment-reflection.php';
require_once CT_WOO_PLUGIN_DIR . 'includes/class-ct-woo-stock-resolution.php';
require_once CT_WOO_PLUGIN_DIR . 'includes/class-ct-woo-financial-resolution.php';
require_once CT_WOO_PLUGIN_DIR . 'includes/class-ct-woo-consult-handoff.php';

final class CT_Woo_Plugin
{
    private static ?self $instance = null;

    private CT_Woo_Settings $settings;
    private CT_Woo_Client $client;
    private CT_Woo_Session $session;
    private CT_Woo_Quote_Cache $quote_cache;
    private CT_Woo_Checkout $checkout;
    private CT_Woo_Order_Meta $order_meta;
    private CT_Woo_Order_Ingest $order_ingest;
    private CT_Woo_Order_Admin $order_admin;
    private CT_Woo_Consult_Handoff $consult_handoff;

    public static function boot(): self
    {
        if (self::$instance === null) {
            self::$instance = new self();
        }

        return self::$instance;
    }

    private function __construct()
    {
        add_action('plugins_loaded', [$this, 'init']);
        add_filter('plugin_action_links_' . plugin_basename(CT_WOO_PLUGIN_FILE), [$this, 'add_settings_link']);
    }

    public function init(): void
    {
        if (! class_exists('WooCommerce')) {
            return;
        }

        $this->settings = new CT_Woo_Settings();
        $this->client = new CT_Woo_Client($this->settings);
        $this->session = new CT_Woo_Session();
        $this->quote_cache = new CT_Woo_Quote_Cache();
        $this->checkout = new CT_Woo_Checkout($this->settings, $this->client, $this->session, $this->quote_cache);
        $this->order_meta = new CT_Woo_Order_Meta($this->settings, $this->session);
        $this->order_ingest = new CT_Woo_Order_Ingest($this->settings, $this->client, $this->session);
        $this->order_admin = new CT_Woo_Order_Admin($this->settings, $this->client);
        $this->consult_handoff = new CT_Woo_Consult_Handoff($this->settings, $this->client, $this->session);

        (new CT_Woo_Fixed_Combos())->register();
        (new CT_Woo_Fulfillment_Reflection())->register();
        (new CT_Woo_Stock_Resolution())->register();
        $this->settings->register();
        $this->checkout->register();
        (new CT_Woo_Gift_Card_Fees())->register();
        $this->order_meta->register();
        $this->order_ingest->register();
        add_action('wpo_wcpdf_after_item_meta', [CT_Woo_Product_Barcodes::class, 'invoice_item_meta'], 10, 3);
        add_action('wpo_wcpdf_custom_styles', [$this, 'invoice_currency_styles']);
        $this->order_admin->register();
        $this->consult_handoff->register();
    }

    public function invoice_currency_styles(): void
    {
        // Style Woo's actual currency span with the PDF plugin's bundled glyphs.
        // The fallback also covers plain symbols inside saved shipping labels.
        echo "body.invoice { font-family: 'Open Sans', 'Currencies', sans-serif; }";
        echo ".invoice .woocommerce-Price-currencySymbol { font-family: 'Currencies'; }";
    }

    public function add_settings_link(array $links): array
    {
        $settings_link = sprintf(
            '<a href="%s">%s</a>',
            esc_url(admin_url('options-general.php?page=' . CT_Woo_Settings::OPTION_KEY)),
            esc_html__('Settings', 'cart-titan-woo-plugin')
        );

        array_unshift($links, $settings_link);

        return $links;
    }
}
