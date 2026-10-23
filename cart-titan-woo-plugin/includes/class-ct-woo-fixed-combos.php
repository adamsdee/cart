<?php

if (!defined('ABSPATH')) {
    exit;
}

/** Fixed native Odoo recipes use Woo's own component reservation and stock lifecycle. */
final class CT_Woo_Fixed_Combos
{
    private bool $adding_component = false;
    private bool $syncing = false;

    public function register(): void
    {
        add_filter('woocommerce_add_to_cart_validation', [$this, 'validate_add'], 20, 6);
        add_filter('woocommerce_add_cart_item_data', [$this, 'validate_cart_data'], 20, 4);
        add_action('woocommerce_add_to_cart', [$this, 'add_components'], 20, 6);
        add_action('woocommerce_after_cart_item_quantity_update', [$this, 'sync_quantity'], 20, 4);
        add_filter('woocommerce_update_cart_validation', [$this, 'validate_update'], 20, 4);
        add_action('woocommerce_cart_item_removed', [$this, 'remove_components'], 20, 2);
        add_action('woocommerce_cart_item_restored', [$this, 'restore_components'], 20, 2);
        add_action('woocommerce_check_cart_items', [$this, 'validate_cart'], 20);
        add_action('woocommerce_before_calculate_totals', [$this, 'price_components'], 5);
        add_action('woocommerce_checkout_create_order_line_item', [$this, 'order_item'], 20, 4);
        foreach (['stock_quantity', 'stock_status', 'manage_stock'] as $property) {
            add_filter('woocommerce_product_get_' . $property, [$this, $property], 20, 2);
        }
        add_action('woocommerce_product_set_stock', [$this, 'refresh_dependents']);
        add_action('woocommerce_variation_set_stock', [$this, 'refresh_dependents']);
        add_action('woocommerce_update_product', [$this, 'refresh_product']);
        add_action('woocommerce_create_refund', [$this, 'refund_components'], 20, 2);
        add_filter('woocommerce_order_is_partially_refunded', [$this, 'refund_is_partial'], 20, 3);
        add_action('woocommerce_refund_created', [$this, 'restock_refund_components'], 20, 2);
    }

    /** Empty means ordinary or legacy product. Invalid opted-in recipes fail closed. */
    public static function recipe($product): ?array
    {
        if (!$product instanceof WC_Product) { return null; }
        $config = $product->get_meta('_bb_combo_config', true);
        if (is_string($config)) { $config = json_decode($config, true); }
        if (!is_array($config) || ($config['version'] ?? null) !== 2 || ($config['inventory_mode'] ?? '') !== 'components') {
            return null;
        }
        $recipe = [];
        $seen = [];
        foreach ($config['groups'] ?? [] as $group) {
            $options = $group['options'] ?? [];
            if (count($options) !== 1 || (int)($group['qty_max'] ?? 0) !== 1 || (int)($group['qty_free'] ?? 0) !== 1) { return []; }
            $option = reset($options);
            foreach (['product_id', 'odoo_product_id', 'odoo_combo_id', 'odoo_combo_item_id'] as $field) {
                if (empty($option[$field]) || !ctype_digit((string)$option[$field])) { return []; }
                $option[$field] = (int)$option[$field];
            }
            $component = wc_get_product($option['product_id']);
            if ($component && $component->get_meta('_bb_combo_config', true)) { return []; }
            if (!$component || $component->get_id() === $product->get_id() || !$component->managing_stock()
                || $component->get_status() !== 'publish' || isset($seen[$option['odoo_combo_id']])
                || (int)($group['odoo_combo_id'] ?? 0) !== $option['odoo_combo_id']) { return []; }
            // Nested combos cannot be components of this one-unit fixed recipe.
            $nested = $component->get_meta('_bb_combo_config', true);
            if ($nested) { return []; }
            $seen[$option['odoo_combo_id']] = true;
            $recipe[] = $option;
        }
        return $recipe;
    }

    public static function capacity(WC_Product $product): int
    {
        $recipe = self::recipe($product);
        if (!$recipe) { return 0; }
        $demand = [];
        foreach ($recipe as $option) {
            $p = wc_get_product($option['product_id']);
            $stock_id = $p->get_stock_managed_by_id();
            $demand[$stock_id] = ($demand[$stock_id] ?? 0) + 1;
        }
        $sets = PHP_INT_MAX;
        foreach ($demand as $stock_id => $units) {
            $p = wc_get_product($stock_id);
            $available = (float)$p->get_stock_quantity();
            $sets = min($sets, (int)floor(max(0, $available) / $units));
        }
        return $sets;
    }

    public function stock_quantity($value, $product) { return self::recipe($product) !== null ? self::capacity($product) : $value; }
    public function stock_status($value, $product) { return self::recipe($product) !== null ? (self::capacity($product) > 0 ? 'instock' : 'outofstock') : $value; }
    public function manage_stock($value, $product) { return self::recipe($product) !== null ? false : $value; }

    public function validate_add($valid, $product_id, $quantity, $variation_id = 0, $variations = [], $data = []): bool
    {
        if (!$valid || $this->adding_component) { return (bool)$valid; }
        $product = wc_get_product($variation_id ?: $product_id);
        $recipe = self::recipe($product);
        if ($recipe === null) { return true; }
        if (!$recipe || !$this->has_capacity($recipe, (int)$quantity)) {
            wc_add_notice('This combo does not have enough stock of every included product.', 'error');
            return false;
        }
        return true;
    }

    public function validate_cart_data($data, $product_id, $variation_id, $quantity): array
    {
        if (!$this->validate_add(true, $product_id, $quantity, $variation_id)) {
            throw new Exception('This combo does not have enough stock of every included product.');
        }
        return $data;
    }

    private function has_capacity(array $recipe, int $quantity, ?string $exclude_parent = null): bool
    {
        $demand = [];
        foreach ($recipe as $option) {
            $p = wc_get_product($option['product_id']);
            $id = $p->get_stock_managed_by_id();
            $demand[$id] = ($demand[$id] ?? 0) + $quantity;
        }
        foreach (WC()->cart->get_cart() as $key => $line) {
            if ($exclude_parent !== null && ($key === $exclude_parent || ($line['bb_combo_parent'] ?? null) === $exclude_parent)) { continue; }
            $p = $line['data'];
            if ($p->managing_stock()) {
                $id = $p->get_stock_managed_by_id();
                $demand[$id] = ($demand[$id] ?? 0) + (int)$line['quantity'];
            }
        }
        foreach ($demand as $id => $units) {
            $p = wc_get_product($id);
            if ((float)$p->get_stock_quantity() - (float)wc_get_held_stock_quantity($p) < $units) { return false; }
        }
        return true;
    }

    public function add_components($key, $product_id, $quantity, $variation_id, $variations, $data): void
    {
        if ($this->adding_component) { return; }
        $recipe = self::recipe(wc_get_product($product_id));
        if ($recipe === null) { return; }
        $this->adding_component = true;
        try {
            // add_to_cart may merge into an existing parent; synchronize total units.
            $total = WC()->cart->cart_contents[$key]['quantity'];
            foreach ($recipe as $option) {
                $component_key = null;
                foreach (WC()->cart->get_cart() as $child_key => $line) {
                    if (($line['bb_combo_parent'] ?? null) === $key && (int)($line['bb_combo_item'] ?? 0) === $option['odoo_combo_item_id']) { $component_key = $child_key; break; }
                }
                if ($component_key !== null) { WC()->cart->set_quantity($component_key, $total, false); continue; }
                $p = wc_get_product($option['product_id']);
                $component_key = WC()->cart->add_to_cart($p->get_parent_id() ?: $p->get_id(), $total,
                    $p->is_type('variation') ? $p->get_id() : 0,
                    $p->is_type('variation') ? $p->get_variation_attributes() : [],
                    ['bb_combo_parent' => $key, 'bb_combo_item' => $option['odoo_combo_item_id']]);
                if (!$component_key) { throw new RuntimeException('An included product could not be added. Please try the combo again.'); }
            }
        } catch (Throwable $e) {
            WC()->cart->remove_cart_item($key);
            wc_add_notice($e->getMessage(), 'error');
        } finally { $this->adding_component = false; }
    }

    public function validate_update($valid, $key, $line, $quantity): bool
    {
        if (!empty($line['bb_combo_parent'])) { return false; }
        $recipe = self::recipe($line['data']);
        return $recipe === null ? (bool)$valid : (bool)$valid && $this->has_capacity($recipe, (int)$quantity, $key);
    }

    public function sync_quantity($key, $quantity, $old_quantity, $cart): void
    {
        if ($this->syncing || $this->adding_component) { return; }
        $this->syncing = true;
        try {
            foreach ($cart->get_cart() as $child_key => $line) {
                if (($line['bb_combo_parent'] ?? null) === $key) { $cart->set_quantity($child_key, $quantity, false); }
            }
        } finally { $this->syncing = false; }
    }

    public function remove_components($key, $cart): void
    {
        if ($this->syncing) { return; }
        $this->syncing = true;
        try {
            $removed = $cart->removed_cart_contents[$key] ?? [];
            // Removing an included item removes its whole combo, avoiding incomplete kits.
            if (!empty($removed['bb_combo_parent'])) { $cart->remove_cart_item($removed['bb_combo_parent']); $key = $removed['bb_combo_parent']; }
            foreach ($cart->get_cart() as $child_key => $line) {
                if (($line['bb_combo_parent'] ?? null) === $key) { $cart->remove_cart_item($child_key); }
            }
        } finally { $this->syncing = false; }
    }

    public function restore_components($key, $cart): void
    {
        if ($this->syncing) { return; }
        foreach ($cart->removed_cart_contents as $child_key => $line) {
            if (($line['bb_combo_parent'] ?? null) === $key) { $cart->restore_cart_item($child_key); }
        }
    }

    public function validate_cart(): void
    {
        $cart = WC()->cart->get_cart();
        foreach ($cart as $key => $line) {
            $recipe = self::recipe($line['data']);
            if ($recipe === null) { continue; }
            $expected = [];
            foreach ($recipe as $option) { $expected[$option['odoo_combo_item_id']] = $option['product_id']; }
            $actual = [];
            foreach ($cart as $child) {
                if (($child['bb_combo_parent'] ?? null) !== $key) { continue; }
                if ($child['quantity'] !== $line['quantity']) { wc_add_notice('Please remove and re-add the incomplete combo.', 'error'); return; }
                $actual[(int)$child['bb_combo_item']] = (int)($child['variation_id'] ?: $child['product_id']);
            }
            if (!$expected || $expected !== $actual) { wc_add_notice('Please remove and re-add the combo because its included products changed.', 'error'); }
        }
        foreach ($cart as $line) {
            if (!empty($line['bb_combo_parent']) && !isset($cart[$line['bb_combo_parent']])) { wc_add_notice('Please remove the included product and re-add its combo.', 'error'); }
        }
    }

    public function price_components($cart): void
    {
        foreach ($cart->get_cart() as $key => $line) {
            if (!empty($line['bb_combo_parent'])) {
                // Clone to avoid zeroing the price of a separate purchase of the same product.
                $cart->cart_contents[$key]['data'] = clone $line['data'];
                $cart->cart_contents[$key]['data']->set_price(0);
            }
        }
    }

    public function order_item($item, $key, $line, $order): void
    {
        if (!empty($line['bb_combo_parent'])) {
            $item->add_meta_data('_bb_combo_parent_key', $line['bb_combo_parent']);
            $item->add_meta_data('_bb_combo_item_id', $line['bb_combo_item']);
            return;
        }
        $recipe = self::recipe($line['data']);
        if ($recipe !== null) {
            $item->add_meta_data('_bb_combo_key', $key);
            $item->add_meta_data('_bb_combo_choices', wp_json_encode($recipe));
        }
    }

    public function refresh_dependents($component): void
    {
        $ids = get_posts(['post_type' => 'product', 'post_status' => ['publish', 'draft', 'private', 'pending'],
            'posts_per_page' => -1, 'fields' => 'ids', 'meta_key' => '_bb_combo_config']);
        foreach ($ids as $id) {
            $p = wc_get_product($id);
            $recipe = self::recipe($p);
            if ($recipe === null) { continue; }
            $this->refresh_product($id);
        }
    }

    public function refresh_product($id): void
    {
        if ($this->syncing) { return; }
        $p = wc_get_product($id);
        if (!$p || $p->get_status() === 'trash' || self::recipe($p) === null) { return; }
        $this->syncing = true;
        try {
            $capacity = self::capacity($p);
            $p->set_manage_stock(false);
            $p->set_stock_quantity($capacity);
            $p->set_stock_status($capacity > 0 ? 'instock' : 'outofstock');
            $p->save();
            wc_delete_product_transients($id);
        } finally { $this->syncing = false; }
    }

    public function refund_is_partial($partial, $order_id, $refund_id): bool
    {
        $refund = wc_get_order($refund_id);
        if (!$refund || !$refund->get_items()) { return (bool)$partial; }
        $order = wc_get_order($order_id);
        $has_components = false;
        $has_free_commercial_item = false;
        $remaining_items = 0;
        foreach ($order->get_items() as $id => $item) {
            if ($item->get_meta('_bb_combo_parent_key', true)) { $has_components = true; continue; }
            $has_free_commercial_item = $has_free_commercial_item || (float)$item->get_total() === 0.0;
            $remaining_items += $item->get_quantity() + $order->get_qty_refunded_for_item($id);
        }
        if (!$has_components) { return (bool)$partial; }
        // Included stock rows are not separately priced gifts. Preserve Woo's
        // full/partial refund rule for the commercial basket, including real gifts.
        return $order->get_remaining_refund_amount() > 0 || ($has_free_commercial_item && $remaining_items > 0);
    }

    public function refund_components($refund, $args): void
    {
        $order = wc_get_order($args['order_id']);
        foreach ($order->get_items() as $parent_id => $parent) {
            $key = $parent->get_meta('_bb_combo_key', true);
            $quantity = (float)($args['line_items'][$parent_id]['qty'] ?? 0);
            if (!$key || $quantity <= 0) { continue; }
            foreach ($order->get_items() as $child_id => $child) {
                if ($child->get_meta('_bb_combo_parent_key', true) !== $key || isset($args['line_items'][$child_id])) { continue; }
                $remaining = $child->get_quantity() + $order->get_qty_refunded_for_item($child_id);
                if ($quantity > $remaining) { throw new RuntimeException('The combo refund exceeds its remaining included quantity.'); }
                $item = new WC_Order_Item_Product($child);
                $item->set_id(0);
                $item->add_meta_data('_refunded_item_id', $child_id, true);
                $item->add_meta_data('_bb_combo_parent_key', $key, true);
                $item->set_quantity(-$quantity);
                $item->set_total(0);
                $item->set_subtotal(0);
                $refund->add_item($item);
            }
        }
    }

    public function restock_refund_components($refund_id, $args): void
    {
        if (empty($args['restock_items'])) { return; }
        $refund = wc_get_order($refund_id);
        if ($refund->get_meta('_bb_combo_restocked', true)) { return; }
        $order = wc_get_order($args['order_id']);
        $lines = [];
        foreach ($refund->get_items() as $item) {
            $original_id = (int)$item->get_meta('_refunded_item_id', true);
            if (!$item->get_meta('_bb_combo_parent_key', true) || isset($args['line_items'][$original_id])) { continue; }
            $original = $order->get_item($original_id);
            $quantity = min(abs($item->get_quantity()), max(0, (float)$original->get_meta('_reduced_stock', true)));
            if ($quantity > 0) { $lines[$original_id] = ['qty' => $quantity]; }
        }
        wc_restock_refunded_items($order, $lines);
        $refund->update_meta_data('_bb_combo_restocked', 'yes');
        $refund->save();
    }
}
