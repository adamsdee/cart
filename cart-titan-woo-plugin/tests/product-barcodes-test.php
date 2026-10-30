<?php
declare(strict_types=1);
define('ABSPATH', __DIR__ . '/');
function esc_html($v): string { return htmlspecialchars((string) $v, ENT_QUOTES); }
require_once dirname(__DIR__) . '/includes/class-ct-woo-product-barcodes.php';
function check(bool $ok, string $message): void { if (!$ok) { throw new RuntimeException($message); } }
$product = new class {
    public string $primary = '0001234567890';
    public array $alternates = [' 000999 ', '000999', '0001234567890', '', '000888'];
    public function get_global_unique_id(): string { return $this->primary; }
    public function meta_exists($key): bool { return true; }
    public function get_meta($key, $single = true): array { return $this->alternates; }
    public function get_sku(): string { throw new RuntimeException('SKU is not a barcode'); }
    public function get_parent_id(): int { throw new RuntimeException('Never use parent barcodes'); }
};
$values = CT_Woo_Product_Barcodes::for_product($product);
check($values === ['barcode' => '0001234567890', 'alternate_barcodes' => ['000888', '000999']], 'Exact variant strings must survive');
$document = new class { public function get_type(): string { return 'invoice'; } };
$column = CT_Woo_Product_Barcodes::invoice_column(['data' => 'Product'], ['type' => 'product'], ['product' => $product], $document);
foreach (['0001234567890', '000888', '000999', 'Barcode:', 'Alternate barcodes:'] as $v) {
    check(str_contains($column['data'], $v), 'Invoice must contain ' . $v);
}
$product->primary = '';
$product->alternates = [];
$column = CT_Woo_Product_Barcodes::invoice_column(['data' => 'Product'], ['type' => 'product'], ['product' => $product], $document);
check(str_contains($column['data'], 'Unavailable'), 'Missing barcodes must be visible');
check(CT_Woo_Product_Barcodes::for_product(null) === [], 'Deleted products must not invent an identity');
check(CT_Woo_Product_Barcodes::invoice_column(['data' => 'Qty'], ['type' => 'quantity'], [], $document) === ['data' => 'Qty'], 'Other invoice columns remain unchanged');
echo "product-barcodes-test: ok\n";
