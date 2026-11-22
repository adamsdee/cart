<?php
// Contract/logic tests only. Live Woo hooks and SQL concurrency need native proof.
define('ABSPATH', __DIR__);
function site_url() { return 'http://127.0.0.1:8184'; }
function add_action(...$args) {}
function current_user_can($permission) { return true; }
function register_rest_route(...$args) {}
function clean_post_cache($id) {}
function wp_cache_delete(...$args) {}
function wc_delete_product_transients($id) {}
function wp_json_encode($value) { return json_encode($value); }
function wc_format_decimal($value, $places) { return number_format((float)$value, $places, '.', ''); }
function get_option($key, $default = '') { global $enabled; return $key === 'ct_native_resolutions_enabled' && $enabled ? 'yes' : $default; }
function wc_get_held_stock_quantity($product, $order) { global $checkout_holds; return $checkout_holds[$product->id] ?? 0; }
function wc_get_price_excluding_tax($product, $args) { return $args['qty'] * (float)$args['price']; }
function wc_increase_stock_levels(...$args) { throw new RuntimeException('Missing goods must never be restocked'); }
function wc_reduce_stock_levels(...$args) { throw new RuntimeException('Replacement stock must not be deducted twice'); }
class WP_Error { public function __construct(public $code, public $message, public $data) {} }
class Product {
    public int $stock = 10; public int $price = 10000;
    public function __construct(public int $id, public string $sku) {}
    public function get_sku() { return $this->sku; }
    public function get_status() { return 'publish'; }
    public function is_type($kind) { return false; }
    public function managing_stock() { return true; }
    public function backorders_allowed() { return false; }
    public function get_price() { return (string)$this->price; }
    public function get_stock_managed_by_id() { return $this->id; }
    public function get_stock_quantity() { return $this->stock; }
    public function get_data_store() { return new class { public function read($product) {} }; }
}
class WC_Order_Item_Product {
    public int $id = 0; public int $product_id = 0; public int $quantity = 1;
    public string $subtotal = '0.00'; public string $total = '0.00'; public array $meta = []; public array $taxes = ['total' => [], 'subtotal' => []];
    public function get_id() { return $this->id; }
    public function get_meta_cache_key() { return 'item-meta-' . $this->id; }
    public function get_product() { return wc_get_product($this->product_id); }
    public function get_product_id() { return $this->product_id; }
    public function get_variation_id() { return 0; }
    public function get_quantity() { return $this->quantity; }
    public function get_subtotal() { return $this->subtotal; }
    public function get_cart_contents_total(): float { return (float) $this->get_subtotal(); }
    public function get_total() { return $this->total; }
    public function get_taxes() { return $this->taxes; }
    public function get_meta($key) { return $this->meta[$key] ?? ''; }
    public function is_type($kind) { return $kind === 'line_item'; }
    public function set_product($product) { $this->product_id = $product->id; }
    public function set_quantity($value) { $this->quantity = $value; }
    public function set_subtotal($value) { $this->subtotal = (string)$value; }
    public function set_total($value) { $this->total = (string)$value; }
    public function set_taxes($value) { $this->taxes = $value; }
    public function update_meta_data($key, $value) { $this->meta[$key] = $value; }
    public function add_meta_data($key, $value, $unique = false) { $this->meta[$key] = $value; }
    public function save() {}
}
class WC_Order {
    public array $items = []; public array $meta = []; public array $notes = []; public string $total = '27000.00';
    public function get_id() { return 41; }
    public function read_meta_data($force = false) {}
    public function get_status() { return 'processing'; }
    public function get_currency() { return 'NGN'; }
    public function get_total() { return $this->total; }
    public function get_shipping_total() { return '1000.00'; }
    public function get_discount_total() { return '0.00'; }
    public function get_items($kind) { return $this->items; }
    public function get_item($id) { return $this->items[$id] ?? false; }
    public function get_qty_refunded_for_item($id) { return 0; }
    public function get_meta($key) { return $this->meta[$key] ?? ''; }
    public function update_meta_data($key, $value) { $this->meta[$key] = $value; }
    public function add_item($item) { $item->id = max(array_keys($this->items)) + 1; $this->items[$item->id] = $item; }
    public function calculate_taxes() {}
    public function calculate_totals($taxes) { $this->total = wc_format_decimal(1000 + array_sum(array_map(static fn($item) => (float)$item->total, $this->items)), 2); }
    public function save() {}
    public function add_order_note($note) { $this->notes[] = $note; }
}
class Request extends ArrayObject {
    public array $body = []; public string $method = 'GET';
    public function get_param($name) { return null; }
    public function get_method() { return $this->method; }
    public function get_json_params() { return $this->body; }
}
function wc_get_order($id) { global $order; return $id === 41 ? $order : false; }
function wc_get_product($id) { global $products; return $products[$id] ?? false; }
function wc_update_product_stock($id, $quantity, $action) {
    global $products, $stock_writes;
    if ($action !== 'decrease') { throw new RuntimeException('Unexpected stock increase'); }
    $stock_writes++; return $products[$id]->stock -= $quantity;
}
$wpdb = new class {
    public string $prefix = 'wp_'; public string $posts = 'wp_posts'; public string $postmeta = 'wp_postmeta'; public string $last_error = '';
    public ?string $snapshot = null;
    public function prepare($query, $value) { return $query . ' ' . $value; }
    public function get_var($query) { return str_contains($query, '@@in_transaction') ? 0 : 'wc-processing'; }
    public function query($query) {
        global $order, $products;
        if ($query === 'START TRANSACTION') { $this->snapshot = serialize([$order, $products]); }
        if ($query === 'ROLLBACK' && $this->snapshot) { [$order, $products] = unserialize($this->snapshot); }
        if (in_array($query, ['ROLLBACK', 'COMMIT'], true)) { $this->snapshot = null; }
        return 1;
    }
};
require __DIR__ . '/../includes/class-ct-woo-stock-resolution.php';
function check($condition, $message) { if (!$condition) { throw new RuntimeException($message); } }
function reset_fixture() {
    global $order, $products, $stock_writes, $checkout_holds, $enabled;
    $order = new WC_Order(); $products = [7 => new Product(7, 'REPLACEMENT'), 8 => new Product(8, 'EMPTY')];
    $products[8]->stock = 0; $stock_writes = 0; $checkout_holds = []; $enabled = true;
    $a = new WC_Order_Item_Product(); $a->id = 1; $a->product_id = 5; $a->quantity = 2;
    $a->subtotal = '20000.00'; $a->total = '20000.00'; $a->meta['_reduced_stock'] = 2;
    $b = new WC_Order_Item_Product(); $b->id = 2; $b->product_id = 6; $b->quantity = 1;
    $b->subtotal = '6000.00'; $b->total = '6000.00'; $b->meta['_reduced_stock'] = 1;
    $order->items = [1 => $a, 2 => $b];
}
$service = new CT_Woo_Stock_Resolution();
function request_body($service): array {
    $read = new Request(['id' => 41]); $preview = $service->handle($read);
    return ['action' => 'reserve', 'reservation_id' => '12345678-1234-1234-1234-123456789012', 'decision_hash' => str_repeat('a', 64),
        'source_version' => $preview['source_version'], 'currency' => 'NGN',
        'replacements' => [['product_id' => 7, 'variation_id' => 0, 'sku' => 'REPLACEMENT', 'quantity' => 1, 'unit_price' => '10000.00']]];
}
reset_fixture();
$request = new Request(['id' => 41]); $request->method = 'POST'; $request->body = request_body($service);
$reserved = $service->handle($request);
check(is_array($reserved) && $reserved['status'] === 'reserved', 'Native Woo reservation');
check($products[7]->stock === 9, 'Ten available becomes nine');
check($service->handle($request) === $reserved && $stock_writes === 1, 'Lost response reuses one durable reservation');
$changed = clone $request; $changed->body['replacements'][0]['quantity'] = 2;
check($service->handle($changed)->data['status'] === 409 && $stock_writes === 1, 'Same identity cannot change contents');
$request->body['action'] = 'apply'; $request->body['original_changes'] = [['line_id' => 1, 'remaining_quantity' => 1]]; $request->body['final_total'] = '27000.00';
$applied = $service->handle($request);
check(is_array($applied) && $applied['status'] === 'applied', 'Apply accepted replacement');
check($order->items[1]->quantity === 1 && $order->items[1]->meta['_reduced_stock'] === 1.0, 'Only unavailable original units removed, without restock');
check($order->items[2]->quantity === 1 && $order->items[2]->total === '6000.00', 'Unaffected products preserved');
check($order->get_total() === '27000.00' && $products[7]->stock === 9 && $stock_writes === 1, 'Shipping and price preserved; no second deduction');
check($service->handle($request) === $applied && count($order->items) === 3, 'Apply retry adds no second replacement');
reset_fixture(); $request->body = request_body($service); $checkout_holds = [7 => 10];
check($service->handle($request)->data['status'] === 409 && $stock_writes === 0, 'Competing native checkout holds are respected');
reset_fixture(); $request->body = request_body($service); $request->body['replacements'][] = ['product_id' => 8, 'variation_id' => 0, 'sku' => 'EMPTY', 'quantity' => 1, 'unit_price' => '10000.00'];
check($service->handle($request)->data['status'] === 409 && $products[7]->stock === 10 && $stock_writes === 0, 'Multi-product reservation is all or nothing');
reset_fixture(); $request->body = request_body($service); $enabled = false;
check($service->handle($request)->data['status'] === 503 && $stock_writes === 0, 'Writes disabled by default');
echo "stock-resolution-test: ok\n";
