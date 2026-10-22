<?php
/**
 * Plugin Name: Cart Titan Woo Plugin
 * Plugin URI: https://buybetter.ng
 * Description: Thin WooCommerce adapter that sources fulfillment options from Cart Titan and persists normalized checkout metadata.
 * Version: 0.1.37
 * Author: BuyBetter
 * Author URI: https://buybetter.ng
 * Requires at least: 6.0
 * Requires PHP: 8.1
 * Text Domain: cart-titan-woo-plugin
 */

if (! defined('ABSPATH')) {
    exit;
}

define('CT_WOO_PLUGIN_VERSION', '0.1.37');
define('CT_WOO_PLUGIN_FILE', __FILE__);
define('CT_WOO_PLUGIN_DIR', plugin_dir_path(__FILE__));

require_once CT_WOO_PLUGIN_DIR . 'includes/class-ct-woo-plugin.php';

CT_Woo_Plugin::boot();
