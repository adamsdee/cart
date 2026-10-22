<?php
declare(strict_types=1);
define('ABSPATH', __DIR__ . '/');
function esc_html($v): string { return htmlspecialchars((string) $v, ENT_QUOTES); }
require_once dirname(__DIR__) . '/includes/class-ct-woo-product-barcodes.php';
$product = new class {
    public function get_global_unique_id(): string { return '0001234567890'; }
    public function meta_exists($key): bool { return true; }
    public function get_meta($key, $single = true): array { return ['000999']; }
};
ob_start();
CT_Woo_Product_Barcodes::invoice_item_meta('invoice', ['product' => $product], null);
$html = ob_get_clean();
foreach (['Barcode:', '0001234567890', 'Alternate barcodes:', '000999'] as $value) {
    if (!str_contains($html, $value)) throw new RuntimeException('Native invoice missing ' . $value);
}
ob_start();
CT_Woo_Product_Barcodes::invoice_item_meta('credit-note', ['product' => $product], null);
if (ob_get_clean() !== '') throw new RuntimeException('Other documents changed');
$source = file_get_contents(dirname(__DIR__) . '/includes/class-ct-woo-plugin.php');
if (!str_contains($source, "add_action('wpo_wcpdf_after_item_meta'")) throw new RuntimeException('Native template hook not registered');
if (str_contains($source, "add_filter('wpo_wcpdf_templates_item_column_data'")) throw new RuntimeException('Do not register duplicate rendering hooks');
echo "product-barcodes-native-invoice-test: ok\n";
