<?php

if (! defined('ABSPATH')) {
    exit;
}

final class CT_Woo_Product_Barcodes
{
    public static function for_product($product): array
    {
        if (! $product) {
            return [];
        }
        // Read the actual variation; never substitute its parent or SKU.
        $primary = trim((string) $product->get_global_unique_id());
        $result = ['barcode' => $primary];
        if ($product->meta_exists('_buybetter_alternate_barcodes')) {
            $values = $product->get_meta('_buybetter_alternate_barcodes', true);
            if (is_array($values)) {
                $values = array_filter(array_map(static fn ($v) => is_string($v) ? trim($v) : '', $values),
                    static fn ($v) => $v !== '' && $v !== $primary);
                $values = array_values(array_unique($values));
                sort($values, SORT_STRING);
                $result['alternate_barcodes'] = $values;
            }
        }
        return $result;
    }

    public static function invoice_column(array $column, array $setting, array $item, $document): array
    {
        if ($document->get_type() !== 'invoice' || ($setting['type'] ?? '') !== 'product') {
            return $column;
        }
        $column['data'] = ($column['data'] ?? '') . self::product_html($item['product'] ?? null);
        return $column;
    }

    public static function invoice_item_meta($document_type, $item, $order): void
    {
        if ($document_type === 'invoice') {
            echo self::product_html($item['product'] ?? null);
        }
    }

    private static function product_html($product): string
    {
        $values = self::for_product($product);
        $html = '<div class="ct-product-barcodes"><strong>Barcode:</strong> '
            . esc_html($values['barcode'] ?? '') . '</div>';
        if (empty($values['barcode'])) {
            $html = '<div class="ct-product-barcodes"><strong>Barcode:</strong> Unavailable</div>';
        }
        if (! empty($values['alternate_barcodes'])) {
            $html .= '<div class="ct-product-barcodes"><strong>Alternate barcodes:</strong> '
                . implode(', ', array_map('esc_html', $values['alternate_barcodes'])) . '</div>';
        }
        return $html;
    }
}
